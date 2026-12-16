"""Avisos de T-34 por el canal T-03 (evento `notificacion`, tipo `tarea`), FUERA del chat.
El servicio de notificaciones vive en el chat (POST /api/chat/notificaciones, sin sesión): se autentica con la cabecera
X-Notif-Secret = NOTIF_SECRET (mismo valor en el .env del backend y del chat). Nunca rompe la operación.
Además de la app (T-03), cada aviso llega por CORREO (remitente ORG_REMITENTE_TAREAS, SMTP local) y a la
campanita de Raíces (tabla `notifications` de la BD nomina, usuario por correo institucional). 28/08/2026.
"""

import logging
import os

import httpx

# Cache del directorio de la organizacion (correo -> nombre). Son datos
# personales: vive en el directorio de datos del servicio, NUNCA en el arbol
# de codigo, que se publica.
RUTA_NOMBRES = "/var/lib/maquita-webmail/nombres.json"

from app import organizacion  # noqa: E402

log = logging.getLogger(__name__)
CHAT = organizacion.url_correo()
URL_TAREAS = CHAT + "/webmail/tasks?app=1&vista=seguimiento"


def url_tarea(tarea_id) -> str:
    return f"{URL_TAREAS}&tarea={tarea_id}"


_nombres = {"t": 0, "d": {}}


def nombre(correo: str) -> str:
    """Nombre real según nómina (nombres.json, lo escribe jefes.py cada hora); si no está, se deriva del correo."""
    import json
    import time

    if time.time() - _nombres["t"] > 600:
        try:
            _nombres["d"] = json.load(open(RUTA_NOMBRES, encoding="utf-8"))
        except Exception:
            pass
        _nombres["t"] = time.time()
    return (
        _nombres["d"].get((correo or "").lower())
        or (correo or "").split("@")[0].replace(".", " ").title()
    )


# Lo que siempre va también por correo, quiera o no avisos por correo: hay algo que hacer o se pasó el plazo
# (fase 4, 05/11/2026). Lo demás (estados, comentarios, completada, aceptada, rechazada, recordatorio, eliminada) va
# por correo solo a quien activó «Avisos por correo» en la ⚙ de Tareas; en pantalla y en la campanita, siempre.
SIEMPRE_CORREO = frozenset(
    {
        "asignada",
        "activada",
        "vencida",
        "vencida_asignador",
        "escalada",
        "asignado_salio",
        "alerta",  # alerta de quien asignó (alertas.py, 27/11/2026)
        "conocimiento",  # te pusieron en conocimiento de una tarea (16/12/2026)
    }
)


async def _con_correo(db, correos: list[str], tipo: str) -> list[str]:
    """De `correos`, a quiénes enviar también el correo de este aviso."""
    if tipo in SIEMPRE_CORREO or db is None:
        return correos
    try:
        quieren = {
            r["user_email"].lower()
            for r in await db.fetch(
                "SELECT user_email FROM task_preferencias WHERE avisos_correo AND lower(user_email) = ANY($1::text[])",
                [c.lower() for c in correos],
            )
        }
    except Exception as e:  # sin preferencias legibles: como antes, correo a todos
        log.warning("preferencias de aviso: %s", e)
        return correos
    return [c for c in correos if c.lower() in quieren]


async def emitir(
    correos,
    titulo: str,
    texto: str,
    url: str,
    en_nombre_de: str,
    extra: dict | None = None,
    db=None,
    card_id=None,
    tipo_registro: str = "tarea",
    incluir_originador: bool = False,
) -> int:
    """Envía el aviso `tarea` a los correos indicados (se descarta al propio originador). Devuelve destinatarios."""
    correos = sorted(
        {c for c in (correos or []) if c and (incluir_originador or c != en_nombre_de)}
    )
    if not correos:
        return 0
    # A cada empresa, el enlace con el nombre de su portal. Lo normal es un solo grupo.
    if db is not None:
        from app.portales import direcciones

        grupos = await direcciones.agrupar_por_url(db, correos)
    else:
        grupos = {CHAT: correos}
    n = 0
    for base, del_grupo in grupos.items():
        url_grupo = url
        if base != CHAT and url.startswith(CHAT + "/"):
            url_grupo = base + url[len(CHAT) :]
        cuerpo = {
            "correos": del_grupo,
            "tipo": "tarea",
            "titulo": titulo[:120],
            "texto": texto[:300],
            "url": url_grupo,
            "origen": "tareas",
            **(extra or {}),
        }
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.post(
                    f"{CHAT}/api/chat/notificaciones",
                    json=cuerpo,
                    headers={"X-Notif-Secret": _secreto()},
                )
                if r.status_code == 200:
                    n += int((r.json() or {}).get("destinatarios") or 0)
                else:
                    log.warning(
                        "aviso tarea %s: %s %s",
                        tipo_registro,
                        r.status_code,
                        r.text[:120],
                    )
        except Exception as e:
            log.warning("aviso tarea %s: %s", tipo_registro, e)
        por_correo = await _con_correo(db, del_grupo, tipo_registro)
        if por_correo:
            await _correo(por_correo, titulo, texto, url_grupo)
        await _campanita(del_grupo, titulo, texto, url_grupo)
    if db is not None:
        try:
            for a in correos:
                await db.execute(
                    "INSERT INTO task_avisos (card_id, tipo, a, texto, enviado) VALUES ($1,$2,$3,$4,$5)",
                    card_id,
                    tipo_registro,
                    a,
                    texto[:300],
                    n > 0,
                )
        except Exception as e:
            log.warning("registro aviso: %s", e)
    return n


def _secreto() -> str:
    if os.getenv("NOTIF_SECRET"):
        return os.environ["NOTIF_SECRET"]
    for l in open("/opt/maquita-webmail/backend/.env", encoding="utf-8"):
        if l.startswith("NOTIF_SECRET="):
            return l.split("=", 1)[1].strip()
    return ""


REMITENTE = organizacion.remitente("ORG_REMITENTE_TAREAS", "Tareas", "tareas")
PIE = (
    "Este aviso también llega a la app de escritorio para Windows, con notificaciones: "
    f"descárgala en {CHAT}/app"
)


async def _correo(correos, titulo, texto, url):
    """Correo por cada aviso (SMTP local, sin TLS ni clave: el servidor de correo es esta misma máquina)."""
    try:
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText
        from email.utils import formatdate, make_msgid
        from html import escape

        import aiosmtplib

        msg = MIMEMultipart("alternative")
        # «Raíces Tareas <tareas@…>» con tilde: el nombre se codifica aparte; asignado entero quedaba
        # como una sola palabra codificada y los programas de correo no veían la dirección (27/11/2026).
        from email.utils import formataddr, parseaddr

        msg["From"] = formataddr(parseaddr(REMITENTE), charset="utf-8")
        msg["To"] = ", ".join(correos)
        msg["Subject"] = f"[Tareas] {titulo}"
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain=organizacion.dominio_principal())
        msg.attach(
            MIMEText(
                f"{titulo}\n\n{texto}\n\nAbrir la tarea: {url}\n\n{PIE}",
                "plain",
                "utf-8",
            )
        )
        msg.attach(
            MIMEText(
                f'<div style="font-family:Segoe UI,Arial,sans-serif;font-size:15px;color:#233">'
                f'<h3 style="margin:0 0 8px;color:#1b5e3a">{escape(titulo)}</h3><p>{escape(texto)}</p>'
                f'<p><a href="{escape(url)}" style="background:#1b7f4a;color:#ffffff !important;padding:10px 18px;border-radius:8px;text-decoration:none;font-weight:600">'
                '<span style="color:#ffffff !important">Abrir la tarea</span></a></p>'
                f'<p style="color:#667;font-size:13px">{escape(PIE)}</p></div>',
                "html",
                "utf-8",
            )
        )
        await aiosmtplib.send(
            msg, hostname="127.0.0.1", port=25, start_tls=False, timeout=15
        )
    except Exception as e:
        log.warning("correo de aviso: %s", e)


async def _campanita(correos, titulo, texto, url):
    """Notificación en la campanita de Raíces (misma tabla que usa el sistema: notifications de la BD nomina)."""
    try:
        import asyncpg

        from app.tareas.servicio import _nomina_dsn

        con = await asyncpg.connect(_nomina_dsn(), timeout=5)
        try:
            for c in correos:
                uid = await con.fetchval(
                    """SELECT u.id FROM usuarios u LEFT JOIN trabajadores t ON t.id = u.trabajador_id
                                            WHERE lower(u.email) = $1 OR lower(t.email_institucional) = $1
                                            ORDER BY u.active DESC NULLS LAST, u.last_login DESC NULLS LAST LIMIT 1""",
                    c.lower(),
                )
                if uid:
                    await con.execute(
                        """INSERT INTO notifications (user_id, type, title, message, action_url, reference_type, is_read, created_at)
                                         VALUES ($1, 'tarea', $2, $3, $4, 'tarea', false, now())""",
                        uid,
                        titulo[:255],
                        texto,
                        url,
                    )
        finally:
            await con.close()
    except Exception as e:
        log.warning("campanita de aviso: %s", e)
