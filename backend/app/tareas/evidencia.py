"""Evidencia de las tareas con seguimiento (17/12/2026).

Quien asigna puede marcar que la tarea «pide evidencia». Quien la recibe la entrega de tres formas:

- **archivo**: un archivo pequeño (hasta MAX_ARCHIVO). Se guarda con los adjuntos de la tarea (`adjuntos.guardar`:
  extensiones peligrosas fuera y análisis antimalware, como en el correo).
- **correo**: un correo de su buzón (p. ej. el reporte que envió). Se guarda una COPIA .eml con los adjuntos de la
  tarea, para que quien asignó la vea aunque el correo no esté en su buzón y aunque después se borre del original.
- **enlace**: un enlace del Drive Maquita (o de otro sitio de la casa) para lo que pesa más. Solo https y solo
  dominios de la casa (ORG_DOMINIOS_ENLACES_EVIDENCIA; si no está, los dominios propios).

Los archivos grandes NO se guardan en el servidor de correo: van al Drive y aquí queda el enlace.
Una tarea que pide evidencia no se completa sin al menos una (salvo que la cierre quien la asignó).
La evidencia la ven y la descargan quienes participan en la tarea (`servicio_tareas.obtener`).
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from email import message_from_bytes, policy
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

from pydantic import BaseModel

from app import organizacion
from app.core.sanitize import strip_html
from app.tasks import adjuntos

MAX_ARCHIVO = 10 * 1024 * 1024  # «archivo pequeño»: lo grande va al Drive con un enlace
MAX_POR_TAREA = 20
TIPOS = ("archivo", "correo", "enlace")

DDL = """
ALTER TABLE task_cards ADD COLUMN IF NOT EXISTS pide_evidencia BOOLEAN NOT NULL DEFAULT FALSE;
CREATE TABLE IF NOT EXISTS task_evidencias (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    card_id     UUID NOT NULL REFERENCES task_cards(id) ON DELETE CASCADE,
    tipo        TEXT NOT NULL,
    adjunto_id  UUID REFERENCES task_adjuntos(id) ON DELETE CASCADE,
    url         TEXT,
    titulo      TEXT NOT NULL DEFAULT '',
    correo      JSONB,
    nota        TEXT NOT NULL DEFAULT '',
    subido_por  TEXT NOT NULL,
    creado_en   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_task_evidencias_card ON task_evidencias(card_id);
"""


class FaltaEvidencia(ValueError):
    """La tarea pide evidencia y no tiene ninguna."""


class Evidencia(BaseModel):
    id: uuid.UUID
    tipo: str
    titulo: str
    url: str | None = None
    adjunto_id: uuid.UUID | None = None
    tamano: int | None = None
    correo: dict | None = None
    nota: str = ""
    subido_por: str
    creado_en: datetime


class EnlaceNuevo(BaseModel):
    url: str
    titulo: str = ""
    nota: str = ""


class CorreoNuevo(BaseModel):
    carpeta: str
    uid: int
    nota: str = ""


MENSAJE_FALTA = "Esta tarea pide evidencia: antes de completarla sube un archivo, elige un correo o pon un enlace del Drive."

_SELECT = """SELECT e.*, a.tamano FROM task_evidencias e
             LEFT JOIN task_adjuntos a ON a.id = e.adjunto_id"""


def _salida(row) -> Evidencia:
    correo = row["correo"]
    if isinstance(correo, str):
        correo = json.loads(correo)
    return Evidencia(
        id=row["id"],
        tipo=row["tipo"],
        titulo=row["titulo"],
        url=row["url"],
        adjunto_id=row["adjunto_id"],
        tamano=row["tamano"],
        correo=correo,
        nota=row["nota"],
        subido_por=row["subido_por"],
        creado_en=row["creado_en"],
    )


def _nota(texto: str) -> str:
    return (strip_html(texto or "") or "").strip()[:500]


async def de_tarea(db, card_id) -> list[Evidencia]:
    rows = await db.fetch(
        _SELECT + " WHERE e.card_id = $1 ORDER BY e.creado_en", card_id
    )
    return [_salida(r) for r in rows]


async def cuantas(db, card_id) -> int:
    return int(
        await db.fetchval(
            "SELECT count(*) FROM task_evidencias WHERE card_id = $1", card_id
        )
        or 0
    )


async def exigir_si_falta(db, row, user: str) -> None:
    """Antes de completar: si la tarea pide evidencia, quien la recibió debe haber entregado al menos una.

    Quien la asignó puede cerrarla igual (es quien decide si le basta).
    """
    if not row.get("pide_evidencia"):
        return
    if user == row["created_by"] and user not in (row["asignados"] or []):
        return
    if await cuantas(db, row["id"]) == 0:
        raise FaltaEvidencia(MENSAJE_FALTA)


async def _hay_cupo(db, card_id) -> None:
    if await cuantas(db, card_id) >= MAX_POR_TAREA:
        raise ValueError(f"Una tarea admite hasta {MAX_POR_TAREA} evidencias")


async def _insertar(
    db, card_id, user, tipo, *, titulo, url=None, adjunto_id=None, correo=None, nota=""
):
    row = await db.fetchrow(
        """INSERT INTO task_evidencias (card_id, tipo, adjunto_id, url, titulo, correo, nota, subido_por)
           VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7, $8) RETURNING id""",
        card_id,
        tipo,
        adjunto_id,
        url,
        titulo[:300],
        json.dumps(correo) if correo else None,
        _nota(nota),
        user,
    )
    return _salida(await db.fetchrow(_SELECT + " WHERE e.id = $1", row["id"]))


# ---------- archivo ----------
async def subir_archivo(
    db, card_id, user, nombre, tipo, contenido: bytes, nota=""
) -> Evidencia:
    if len(contenido) > MAX_ARCHIVO:
        raise adjuntos.Rechazado(
            413,
            f"El archivo supera {MAX_ARCHIVO // (1024 * 1024)} MB. Súbelo al Drive Maquita y pon aquí el enlace.",
        )
    await _hay_cupo(db, card_id)
    adj = await adjuntos.guardar(db, user, card_id, nombre, tipo, contenido)
    return await _insertar(
        db, card_id, user, "archivo", titulo=adj.nombre, adjunto_id=adj.id, nota=nota
    )


# ---------- enlace ----------
def dominios_permitidos() -> frozenset:
    return organizacion.dominios("ORG_DOMINIOS_ENLACES_EVIDENCIA")


def validar_enlace(url: str) -> str:
    """Solo https y solo sitios de la casa (el Drive Maquita y similares). Devuelve el enlace limpio."""
    url = (url or "").strip()
    if len(url) > 2000:
        raise ValueError("El enlace es demasiado largo")
    partes = urlsplit(url)
    host = (partes.hostname or "").lower().rstrip(".")
    if partes.scheme != "https" or not host or partes.username or partes.password:
        raise ValueError("Pon un enlace que empiece con https://")
    if not any(host == d or host.endswith("." + d) for d in dominios_permitidos()):
        raise ValueError(
            "Solo se aceptan enlaces del Drive Maquita o de otros sitios de la casa"
        )
    return url


async def agregar_enlace(db, card_id, user, d: EnlaceNuevo) -> Evidencia:
    url = validar_enlace(d.url)
    await _hay_cupo(db, card_id)
    titulo = (strip_html(d.titulo or "") or "").strip() or urlsplit(url).hostname or url
    return await _insertar(
        db, card_id, user, "enlace", titulo=titulo, url=url, nota=d.nota
    )


# ---------- correo ----------
def datos_del_correo(crudo: bytes) -> dict:
    """Asunto, remitente, destinatarios y fecha de la copia .eml (para mostrarlos sin abrir el archivo)."""
    msg = message_from_bytes(crudo, policy=policy.default)

    def cab(nombre: str) -> str:
        try:
            return " ".join(str(msg.get(nombre, "") or "").split())[:500]
        except Exception:
            return ""

    fecha = ""
    try:
        if msg.get("Date"):
            fecha = parsedate_to_datetime(str(msg["Date"])).isoformat()
    except Exception:
        fecha = ""
    return {
        "asunto": cab("Subject"),
        "de": cab("From"),
        "para": cab("To"),
        "fecha": fecha,
        "message_id": cab("Message-ID")[:300],
    }


def nombre_eml(asunto: str) -> str:
    base = adjuntos.nombre_limpio(asunto or "correo")[:150].rstrip(" .") or "correo"
    return f"{base}.eml"


async def agregar_correo(db, card_id, user, crudo: bytes, nota="") -> Evidencia:
    """Guarda la copia del correo (ya leído del buzón de quien lo elige) como evidencia."""
    if not crudo:
        raise LookupError("No se encontró el correo")
    if len(crudo) > MAX_ARCHIVO:
        raise adjuntos.Rechazado(
            413,
            f"El correo pesa más de {MAX_ARCHIVO // (1024 * 1024)} MB con sus adjuntos. Sube el reporte al Drive Maquita "
            "y pon aquí el enlace.",
        )
    await _hay_cupo(db, card_id)
    datos = datos_del_correo(crudo)
    adj = await adjuntos.guardar(
        db, user, card_id, nombre_eml(datos["asunto"]), "message/rfc822", crudo
    )
    return await _insertar(
        db,
        card_id,
        user,
        "correo",
        titulo=datos["asunto"] or "(sin asunto)",
        adjunto_id=adj.id,
        correo=datos,
        nota=nota,
    )


# ---------- quitar ----------
async def una(db, card_id, evidencia_id):
    return await db.fetchrow(
        "SELECT * FROM task_evidencias WHERE id = $1 AND card_id = $2",
        evidencia_id,
        card_id,
    )


async def quitar(db, row_tarea, user, evidencia_id) -> None:
    """Quita una evidencia: quien la subió, mientras la tarea no esté completada (luego queda como constancia)."""
    ev = await una(db, row_tarea["id"], evidencia_id)
    if ev is None:
        raise LookupError("Evidencia no encontrada")
    if ev["subido_por"] != user:
        raise PermissionError("Solo quien subió la evidencia puede quitarla")
    if row_tarea["completed"]:
        raise PermissionError(
            "La tarea ya está completada: su evidencia queda como constancia"
        )
    if ev["adjunto_id"]:
        adj = await adjuntos.uno(db, ev["adjunto_id"])
        if adj is not None:
            await adjuntos.borrar(
                db, adj
            )  # borra también la evidencia (ON DELETE CASCADE)
            return
    await db.execute("DELETE FROM task_evidencias WHERE id = $1", evidencia_id)
