"""Pure SMTP client — handles email sending only.

Supports text+HTML multipart, file attachments, inline CID images.

╔══════════════════════════════════════════════════════════════════════╗
║  CRITICAL: NO MODIFICAR SIN CORRER LOS TESTS DE ENTREGABILIDAD    ║
║                                                                      ║
║  Este módulo construye los correos MIME que salen al mundo.          ║
║  Cualquier cambio incorrecto ENVÍA CORREOS A SPAM.                   ║
║                                                                      ║
║  Auditoría: 14-Abril-2026 — Score 10/10 en mail-tester.com          ║
║  Reglas que NO se deben romper:                                      ║
║    1. Siempre generar text/plain real (nunca vacío)                  ║
║    2. Siempre envolver HTML en DOCTYPE + <html> + <body>             ║
║    3. NUNCA X-MSMail-Priority. Importance y X-Priority SOLO si       ║
║       la persona elige Alta o Baja (28/10/2026)                      ║
║    4. Content-Type DEBE ser multipart/alternative o multipart/mixed  ║
║    5. Charset DEBE ser utf-8                                         ║
║                                                                      ║
║  Antes de modificar, ejecutar:                                       ║
║    python3 backend/tests/test_mime_deliverability.py                 ║
║                                                                      ║
╚══════════════════════════════════════════════════════════════════════╝
"""

import hmac
import os as _os
import re as _re
from dataclasses import dataclass, field, replace
from email import encoders
from email.header import Header
from email.mime.base import MIMEBase
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, parseaddr

import aiosmtplib

# Tiempo máximo de la sesión SMTP (05/11/2026): aiosmtplib cortaba a los 60 s por defecto mientras los
# milters aún analizaban adjuntos y el usuario veía «error» con el correo ya encolado.
SMTP_ENVIO_TIMEOUT_S = int(_os.getenv("SMTP_ENVIO_TIMEOUT_S", "180"))

from app.branding.service import app_name_cacheado, org_name_cacheado
from app.config import get_settings
from app.mail.clients.parte_correo_adjunto import (
    construir_parte_correo,
    es_correo_adjunto,
)
from app.mail.msgid import msgid_del_remitente

# ─── Headers que NUNCA deben estar en un correo saliente ───
# Agregar cualquiera de estos sube el score de SpamAssassin y envía a spam.
_FORBIDDEN_HEADERS = frozenset(
    {
        "X-MSMail-Priority",
        "X-MimeOLE",
        "X-Mailer-Version",
    }
)

# Importancia elegida por la persona al redactar (28/10/2026). Solo se marca cuando elige Alta o
# Baja, como hace Outlook; en Normal no se agrega nada. Lo que llevaba los correos a spam en abril
# era poner estas cabeceras en TODOS los correos. X-MSMail-Priority sigue prohibida (dispara
# MISSING_MIMEOLE en SpamAssassin).
_CABECERAS_IMPORTANCIA = {
    "high": (("Importance", "high"), ("X-Priority", "1 (Highest)")),
    "low": (("Importance", "low"), ("X-Priority", "5 (Lowest)")),
}
_VALORES_IMPORTANCIA = {
    "Importance": frozenset({"high", "low"}),
    "X-Priority": frozenset({"1 (Highest)", "5 (Lowest)"}),
}


def _html_to_text(html: str) -> str:
    """Convert HTML to plain text for multipart/alternative.

    CRITICAL: Esta función DEBE retornar texto real, nunca string vacío
    cuando se le pasa HTML con contenido. Si retorna vacío, SpamAssassin
    penaliza con MPART_ALT_DIFF y MIME_HTML_ONLY (+0.1 a +1.1 puntos).
    """
    text = _re.sub(r"<br\s*/?>|</p>|</div>|</li>", "\n", html)
    text = _re.sub(r"<[^>]+>", "", text)
    text = _re.sub(r"&nbsp;", " ", text)
    text = _re.sub(r"&amp;", "&", text)
    text = _re.sub(r"&lt;", "<", text)
    text = _re.sub(r"&gt;", ">", text)
    text = _re.sub(r"&quot;", '"', text)
    text = _re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _wrap_html(html: str) -> str:
    """Ensure HTML has proper document structure.

    CRITICAL: Sin DOCTYPE + <html> + <body>, SpamAssassin penaliza con
    HTML_MIME_NO_HTML_TAG (+0.377 puntos). Gmail y Outlook también
    pueden renderizar mal el correo.
    """
    stripped = html.strip()
    if stripped.lower().startswith("<!doctype") or stripped.lower().startswith("<html"):
        return stripped
    return (
        "<!DOCTYPE html>\n"
        '<html lang="es">\n'
        '<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"></head>\n'
        '<body style="font-family: Calibri, Arial, sans-serif; font-size: 14px; color: #333;">\n'
        f"{stripped}\n"
        "</body>\n"
        "</html>"
    )


@dataclass
class EmailAttachment:
    filename: str
    content: bytes
    content_type: str = "application/octet-stream"
    is_inline: bool = False
    cid: str = ""


@dataclass
class OutgoingEmail:
    from_addr: str
    to: list[str]
    subject: str
    text_body: str = ""
    html_body: str = ""
    cc: list[str] = field(default_factory=list)
    bcc: list[str] = field(default_factory=list)
    in_reply_to: str = ""
    references: str = ""
    attachments: list[EmailAttachment] = field(default_factory=list)
    request_read_receipt: bool = False
    request_delivery_receipt: bool = False
    importance: str = "normal"  # normal | high | low


def _cabecera_direcciones(valores: list[str] | str) -> str:
    """«Nombre <correo>» con el nombre codificado (RFC 2047) y la dirección SIEMPRE en claro.

    Antes se asignaba la cadena entera y, con un nombre con tildes («Gestión TI <a@b.org>»),
    la librería codificaba todo —dirección incluida— en una sola encoded-word, que no es válida
    (RFC 2047 §5) y despista a filtros y clientes (08/10/2026).
    """
    if isinstance(valores, str):
        valores = [valores]
    partes = []
    for v in valores:
        nombre, direccion = parseaddr(v)
        if not direccion or "@" not in direccion:
            continue  # texto a medio escribir («Rosa»), no es una dirección
        if nombre and not nombre.isascii():
            nombre = str(Header(nombre, "utf-8"))
        if not direccion.isascii():
            direccion = _direccion_ascii(direccion)
            if not direccion:
                continue
        partes.append(formataddr((nombre, direccion)))
    return ", ".join(partes)


def _direccion_ascii(direccion: str) -> str:
    """Deja la dirección en ASCII: dominio en IDNA. Si no hay «@» o la parte local tiene
    caracteres no ASCII (p. ej. «Ramírez», un nombre a medio escribir que el autoguardado del
    borrador manda como destinatario) devuelve «» y se omite: antes `formataddr` lanzaba
    UnicodeEncodeError y el envío o el borrador fallaban con 500 (05/11/2026)."""
    if "@" not in direccion:
        return ""
    local, _, dominio = direccion.rpartition("@")
    if not local.isascii():
        return ""
    try:
        return local + "@" + dominio.encode("idna").decode("ascii")
    except Exception:
        return ""


def build_mime_message(email_data: OutgoingEmail) -> MIMEMultipart:
    """Build a MIME message optimized for maximum deliverability.

    INVARIANTES (no romper):
    - Siempre multipart/alternative (o mixed si hay adjuntos)
    - Siempre text/plain + text/html (text/plain NUNCA vacío si hay HTML)
    - HTML siempre con DOCTYPE + <html> + <body>
    - Sin headers prohibidos (_FORBIDDEN_HEADERS)
    """
    settings = get_settings()
    # Los enlaces de nuestra pasarela salen con su destino real: quien recibe fuera no depende de
    # nuestro servidor para abrirlos (app/safelinks/salida.py, 12/11/2026).
    from app.safelinks import salida

    html_real, _ = salida.desenvolver_html(email_data.html_body)
    texto_real, _ = salida.desenvolver_texto(email_data.text_body)
    if html_real != email_data.html_body or texto_real != email_data.text_body:
        email_data = replace(
            email_data, html_body=html_real or "", text_body=texto_real or ""
        )
    has_attachments = any(not a.is_inline for a in email_data.attachments)
    has_inline = any(a.is_inline for a in email_data.attachments)

    msg = MIMEMultipart("mixed") if has_attachments else MIMEMultipart("alternative")

    # ─── Headers estándar (SOLO estos, no agregar más sin verificar spam score) ───
    msg["From"] = _cabecera_direcciones(email_data.from_addr)
    msg["To"] = _cabecera_direcciones(email_data.to)
    msg["Subject"] = email_data.subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = msgid_del_remitente(email_data.from_addr, settings.mail_domain)
    # Marca: este punto no tiene la base a mano, asi que se lee de la cache de
    # proceso. Si aun no esta rellena se usan los valores por defecto: un correo
    # nunca debe dejar de salir por consultar el nombre de la organizacion.
    msg["X-Mailer"] = f"{app_name_cacheado()}/1.0"
    msg["Organization"] = org_name_cacheado()

    if email_data.cc:
        msg["Cc"] = _cabecera_direcciones(email_data.cc)
    if email_data.in_reply_to:
        msg["In-Reply-To"] = email_data.in_reply_to
    if email_data.references:
        msg["References"] = email_data.references

    if email_data.request_read_receipt:
        msg["Disposition-Notification-To"] = email_data.from_addr
    if email_data.request_delivery_receipt:
        msg["Return-Receipt-To"] = email_data.from_addr
    for nombre, valor in _CABECERAS_IMPORTANCIA.get(email_data.importance, ()):
        msg[nombre] = valor

    body_part = MIMEMultipart("alternative") if has_attachments else msg

    # ─── REGLA 1: text/plain SIEMPRE real (nunca vacío si hay HTML) ───
    text_body = email_data.text_body or (
        _html_to_text(email_data.html_body) if email_data.html_body else ""
    )
    if text_body:
        body_part.attach(MIMEText(text_body, "plain", "utf-8"))

    # ─── REGLA 2: HTML siempre con estructura DOCTYPE completa ───
    if email_data.html_body:
        wrapped_html = _wrap_html(email_data.html_body)
        if has_inline:
            related = MIMEMultipart("related")
            related.attach(MIMEText(wrapped_html, "html", "utf-8"))
            n_inline = 0
            for att in email_data.attachments:
                if att.is_inline and att.cid:
                    n_inline += 1
                    img_part = _build_attachment_part(att)
                    img_part.add_header("Content-ID", f"<{att.cid}>")
                    # Inline con nombre: Outlook, Gmail y Apple Mail la muestran dentro del
                    # texto y no como archivo para descargar (16/09/2026).
                    ext = (
                        att.content_type.split("/", 1)[1]
                        if "/" in att.content_type
                        else "png"
                    ).split("+")[0]
                    nombre = att.filename or f"imagen-{n_inline}.{ext}"
                    img_part.add_header(
                        "Content-Disposition", "inline", filename=nombre
                    )
                    related.attach(img_part)
            body_part.attach(related)
        else:
            body_part.attach(MIMEText(wrapped_html, "html", "utf-8"))
    elif not text_body:
        body_part.attach(MIMEText("", "plain", "utf-8"))

    if has_attachments and body_part is not msg:
        msg.attach(body_part)

    for att in email_data.attachments:
        if not att.is_inline:
            part = _build_attachment_part(att)
            part.add_header("Content-Disposition", "attachment", filename=att.filename)
            msg.attach(part)

    # ─── REGLA 3: Validación final — rechazar headers prohibidos ───
    _assert_no_forbidden_headers(msg)

    return msg


def _assert_no_forbidden_headers(msg: MIMEMultipart) -> None:
    """Safety check: asegurar que no se colaron headers que causan spam.

    Si alguien agrega un header prohibido por error, este check lo detecta
    ANTES de que el correo salga. Falla ruidosamente para que se note.
    """
    for nombre, permitidos in _VALORES_IMPORTANCIA.items():
        valores = msg.get_all(nombre) or []
        if len(valores) > 1 or any(v not in permitidos for v in valores):
            raise ValueError(
                f"HEADER PROHIBIDO detectado: '{nombre}: {valores}'. Solo se permite con la "
                "importancia elegida al redactar (Alta o Baja) y con sus valores exactos."
            )
    for header_name in _FORBIDDEN_HEADERS:
        if msg.get(header_name):
            raise ValueError(
                f"HEADER PROHIBIDO detectado: '{header_name}'. "
                f"Este header causa que los correos vayan a spam. "
                f"Ver documentación en 09-AUDITORIA-ENTREGABILIDAD-20260414.md"
            )


def _build_attachment_part(att: EmailAttachment) -> MIMEBase:
    maintype, subtype = (
        att.content_type.split("/", 1)
        if "/" in att.content_type
        else ("application", "octet-stream")
    )
    if es_correo_adjunto(att.content_type):
        # Correo reenviado como adjunto (.eml): anidado, nunca en base64 (RFC 2046).
        parte_correo = construir_parte_correo(att.content)
        if parte_correo is not None:
            return parte_correo
    if maintype == "image":
        part = MIMEImage(att.content, _subtype=subtype)
    else:
        part = MIMEBase(maintype, subtype)
        part.set_payload(att.content)
        encoders.encode_base64(part)
    return part


async def send_email(email_data: OutgoingEmail, password: str, tramos=None) -> dict:
    """Entrega el correo por SMTP (587 + STARTTLS + AUTH).

    `tramos` (opcional, `Tramos` de tramos_envio) mide cada paso por separado (17/12/2026): armar el
    MIME, conectar + STARTTLS, autenticar y entregar los datos (en este último esperan los milters
    de Postfix). Antes era una sola llamada a `aiosmtplib.send`, que hace exactamente lo mismo.
    """
    settings = get_settings()
    msg = build_mime_message(email_data)
    _marcar(tramos, "smtp_mime")
    all_recipients = list(email_data.to) + email_data.cc + email_data.bcc

    import ssl

    tls_context = ssl.create_default_context()
    if settings.smtp_host in ("127.0.0.1", "localhost"):
        tls_context.check_hostname = False
        tls_context.verify_mode = ssl.CERT_NONE

    # En sesión impersonada (admin abre el buzón de un usuario) el password es el
    # master de Dovecot, que exige el formato usuario*admin para el SASL SMTP
    # (igual que el login IMAP). Si no, Dovecot responde 535 auth failed.
    auth_user = parseaddr(email_data.from_addr)[1] or email_data.from_addr
    if password and hmac.compare_digest(  # [H-04] tiempo constante
        password.encode(), settings.master_password.encode()
    ):
        auth_user = f"{auth_user}*admin"

    # Confirmación de entrega real (09/11/2026): DSN del SMTP (RFC 3461). Postfix avisa al remitente
    # cuando entrega el correo (buzones de la casa, y los externos cuyo servidor lo soporte).
    # La cabecera Return-Receipt-To se mantiene por compatibilidad, pero no basta por sí sola.
    opciones_dsn = (
        ["NOTIFY=SUCCESS,FAILURE"] if email_data.request_delivery_receipt else None
    )
    # Mismos pasos que aiosmtplib.send (connect + STARTTLS, login, send_message, quit), por separado
    # para medirlos. Sin usuario/clave en el constructor, connect() no autentica: lo hace login().
    smtp = aiosmtplib.SMTP(
        hostname=settings.smtp_host,
        port=settings.smtp_port,
        start_tls=True,
        tls_context=tls_context,
        timeout=SMTP_ENVIO_TIMEOUT_S,
    )
    await smtp.connect()
    try:
        _marcar(tramos, "smtp_conexion")
        await smtp.login(auth_user, password)
        _marcar(tramos, "smtp_auth")
        await smtp.send_message(
            msg,
            recipients=all_recipients,
            rcpt_options=opciones_dsn,
            mail_options=["RET=HDRS"] if opciones_dsn else None,
        )
        _marcar(tramos, "smtp_datos")
    finally:
        try:
            await smtp.quit()
        except Exception:  # noqa: BLE001
            smtp.close()

    return {
        "message_id": msg["Message-ID"],
        "status": "sent",
        "raw_message": msg.as_string(),
    }


def _marcar(tramos, nombre: str) -> None:
    if tramos is not None:
        tramos.marca(nombre)


def build_draft_message(email_data: OutgoingEmail) -> str:
    """Build MIME message for saving as draft. Returns raw string."""
    return build_mime_message(email_data).as_string()
