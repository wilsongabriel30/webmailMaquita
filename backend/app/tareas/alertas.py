"""Alertas de quien asignó una tarea (T-34, 27/11/2026): «enviar ahora» y alertas programadas.

Cada alerta llega a TODOS los asignados por el camino de siempre (`avisos.emitir`: teléfono por el
canal de avisos del chat, campanita de Raíces y, siempre, correo) y queda en la tarea como comentario
«🔔 Alerta: …», para que se vea en el historial.

Las programadas las envía el cron de recordatorios (`recordatorios.py`, cada 5 min): llegan aunque el
teléfono o el equipo de quien las programó estén apagados. Si al llegar la hora la tarea ya se
completó o se eliminó, la alerta se cancela sin enviar nada.

Solo quien asignó la tarea (o quien la creó, si es otra persona) puede enviar o programar alertas.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from app.tareas import avisos

log = logging.getLogger(__name__)

EC = timezone(timedelta(hours=-5))
PREFIJO = "🔔 Alerta: "
MAX_PROGRAMADAS = 200  # pendientes por tarea (las repetidas, p. ej. «cada hora en horario laboral», generan una por envío)
MAX_TEXTO = 1000
HORIZONTE = timedelta(days=366)
MARGEN_PASADO = timedelta(
    minutes=5
)  # una hora «ya pasada» por segundos se envía en la próxima vuelta
PAUSA_MANUAL = timedelta(minutes=2)  # evita la doble pulsación y el envío en ráfaga
ENVIANDO_VENCIDO = timedelta(
    minutes=15
)  # reclamada y no terminada (cron caído a medias): se reintenta

DDL = """
CREATE TABLE IF NOT EXISTS task_alertas (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    card_id          UUID NOT NULL REFERENCES task_cards(id) ON DELETE CASCADE,
    creada_por       TEXT NOT NULL,
    programada_para  TIMESTAMPTZ NOT NULL,
    texto            TEXT NOT NULL DEFAULT '',
    manual           BOOLEAN NOT NULL DEFAULT FALSE,
    estado           TEXT NOT NULL DEFAULT 'programada',  -- programada | enviando | enviada | cancelada
    reclamada_en     TIMESTAMPTZ,
    enviada_en       TIMESTAMPTZ,
    destinatarios    INT NOT NULL DEFAULT 0,
    motivo           TEXT NOT NULL DEFAULT '',
    creada_en        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_task_alertas_pendientes ON task_alertas(programada_para) WHERE estado = 'programada';
CREATE INDEX IF NOT EXISTS idx_task_alertas_card ON task_alertas(card_id);
"""

COLUMNAS = "id, programada_para, texto, manual, estado, enviada_en, destinatarios, motivo, creada_por, automatica"


def _min(c: str | None) -> str:
    return (c or "").strip().lower()


def puede_alertar(row, user: str) -> bool:
    return _min(user) in {_min(row["created_by"]), _min(row["creada_por"])} - {""}


def pendiente(row) -> bool:
    return not row["completed"] and row["estado"] != "completada"


def texto_por_omision(row, ahora: datetime | None = None) -> str:
    titulo = row["title"]
    plazo = row["due_date"]
    if not plazo:
        return f"Recordatorio: la tarea «{titulo}» sigue pendiente."
    ahora = ahora or datetime.now(timezone.utc)
    local = plazo.astimezone(EC)
    if plazo <= ahora:
        return f"Recordatorio: la tarea «{titulo}» venció el {local:%d/%m} a las {local:%H:%M} y sigue pendiente."
    return (
        f"Recordatorio: la tarea «{titulo}» vence el {local:%d/%m} a las {local:%H:%M}."
    )


def _a_utc(f: datetime) -> datetime:
    """Una fecha sin zona se entiende en hora de Ecuador."""
    if f.tzinfo is None:
        f = f.replace(tzinfo=EC)
    return f.astimezone(timezone.utc)


def normalizar_fechas(fechas, ahora: datetime | None = None) -> list[datetime]:
    """Valida y ordena las horas pedidas (por minuto, sin repetir). Lanza ValueError con un texto claro."""
    ahora = ahora or datetime.now(timezone.utc)
    vistas, salida = set(), []
    for f in fechas or []:
        f = _a_utc(f).replace(second=0, microsecond=0)
        if f < ahora - MARGEN_PASADO:
            raise ValueError("La hora de la alerta ya pasó: elija una hora futura.")
        if f > ahora + HORIZONTE:
            raise ValueError("La alerta no puede programarse a más de un año.")
        if f not in vistas:
            vistas.add(f)
            salida.append(f)
    if not salida:
        raise ValueError("Indique al menos una fecha y hora para la alerta.")
    return sorted(salida)


async def _enviar(db, row, autor: str, texto: str) -> int:
    """Comentario en la tarea + aviso a todos los asignados (teléfono, campanita y correo). Devuelve a cuántos."""
    texto = (texto or "").strip()[:MAX_TEXTO] or texto_por_omision(row)
    destinatarios = sorted(
        {a for a in (row["asignados"] or []) if _min(a) != _min(autor)}
    )
    await db.execute(
        "INSERT INTO task_comentarios (card_id, autor, texto) VALUES ($1, $2, $3)",
        row["id"],
        autor,
        PREFIJO + texto,
    )
    await db.execute(
        "UPDATE task_cards SET updated_at = NOW() WHERE id = $1", row["id"]
    )
    propia = not destinatarios and _min(autor) in {
        _min(a) for a in (row["asignados"] or [])
    }
    if propia:  # tarea propia (27/11/2026): la alerta es para uno mismo
        destinatarios = [autor]
    if destinatarios:
        await avisos.emitir(
            destinatarios,
            f"Alerta de tarea: {row['title']}",
            texto,
            avisos.url_tarea(row["id"]),
            autor,
            {"tarea_id": str(row["id"]), "accion": "alerta"},
            db,
            row["id"],
            "alerta",
            incluir_originador=propia,
        )
    return len(destinatarios)


async def _tarea(db, tarea_id):
    from app.tareas.servicio import SELECT

    return await db.fetchrow(SELECT + " WHERE c.id = $1 AND c.asignada", tarea_id)


async def _exigir_quien_asigno(db, user, tarea_id):
    from app.tareas.servicio import servicio_tareas as svc

    row = await svc.obtener(db, tarea_id, user)
    if not puede_alertar(row, user):
        raise PermissionError(
            "Solo quien asignó la tarea puede enviar o programar alertas"
        )
    return row


async def enviar_ahora(db, user, tarea_id, texto: str = "") -> dict:
    row = await _exigir_quien_asigno(db, user, tarea_id)
    if not pendiente(row):
        raise ValueError("La tarea ya está completada: no se envían alertas.")
    reciente = await db.fetchval(
        "SELECT 1 FROM task_alertas WHERE card_id = $1 AND manual AND enviada_en > NOW() - $2::interval LIMIT 1",
        tarea_id,
        PAUSA_MANUAL,
    )
    if reciente:
        raise ValueError(
            "Ya se envió una alerta de esta tarea hace un momento. Espere unos minutos."
        )
    n = await _enviar(db, row, user, texto)
    await db.execute(
        """INSERT INTO task_alertas (card_id, creada_por, programada_para, texto, manual, estado, enviada_en, destinatarios)
           VALUES ($1, $2, NOW(), $3, TRUE, 'enviada', NOW(), $4)""",
        tarea_id,
        user,
        (texto or "").strip()[:MAX_TEXTO],
        n,
    )
    log.info("alerta manual de %s en %s a %s personas", user, tarea_id, n)
    return {"destinatarios": n}


async def programar(db, user, tarea_id, fechas, texto: str = "") -> list:
    row = await _exigir_quien_asigno(db, user, tarea_id)
    if not pendiente(row):
        raise ValueError("La tarea ya está completada: no se programan alertas.")
    horas = normalizar_fechas(fechas)
    ya = await db.fetchval(
        "SELECT count(*) FROM task_alertas WHERE card_id = $1 AND estado = 'programada'",
        tarea_id,
    )
    if ya + len(horas) > MAX_PROGRAMADAS:
        raise ValueError(
            f"Una tarea puede tener hasta {MAX_PROGRAMADAS} alertas programadas."
        )
    for h in horas:
        await db.execute(
            "INSERT INTO task_alertas (card_id, creada_por, programada_para, texto) VALUES ($1, $2, $3, $4)",
            tarea_id,
            user,
            h,
            (texto or "").strip()[:MAX_TEXTO],
        )
    # Quien asigna programó las suyas: las automáticas dejan de hacer falta (alertas_auto.py).
    from app.tareas import alertas_auto

    await alertas_auto.cancelar_pendientes(
        db, tarea_id, "quien asignó programó sus propias alertas"
    )
    return await listar(db, user, tarea_id)


async def listar(db, user, tarea_id) -> list:
    from app.tareas.servicio import servicio_tareas as svc

    row = await svc.obtener(db, tarea_id, user)
    if not pendiente(row):
        await db.execute(
            "UPDATE task_alertas SET estado = 'cancelada', motivo = 'tarea completada' WHERE card_id = $1 AND estado = 'programada'",
            tarea_id,
        )
    return [
        dict(r)
        for r in await db.fetch(
            f"SELECT {COLUMNAS} FROM task_alertas WHERE card_id = $1 ORDER BY programada_para",
            tarea_id,
        )
    ]


async def cancelar(db, user, tarea_id, alerta_id) -> None:
    await _exigir_quien_asigno(db, user, tarea_id)
    r = await db.execute(
        "UPDATE task_alertas SET estado = 'cancelada', motivo = 'cancelada' WHERE id = $1 AND card_id = $2 AND estado = 'programada'",
        alerta_id,
        tarea_id,
    )
    if r.endswith(" 0"):
        raise LookupError("Alerta no encontrada o ya enviada")


async def enviar_pendientes(db) -> int:
    """Cron: envía las alertas cuya hora llegó. Una por tarea y vuelta (las demás de la misma tarea se agrupan)."""
    await db.execute(DDL)
    await db.execute(
        "UPDATE task_alertas SET estado = 'programada' WHERE estado = 'enviando' AND reclamada_en < NOW() - $1::interval",
        ENVIANDO_VENCIDO,
    )
    filas = await db.fetch(
        """UPDATE task_alertas SET estado = 'enviando', reclamada_en = NOW()
           WHERE id IN (SELECT id FROM task_alertas WHERE estado = 'programada' AND programada_para <= NOW()
                        ORDER BY programada_para LIMIT 200 FOR UPDATE SKIP LOCKED)
           RETURNING *"""
    )
    enviadas, vistas = 0, set()
    for a in sorted(filas, key=lambda x: x["programada_para"]):
        try:
            if a["card_id"] in vistas:
                await _cerrar(
                    db,
                    a["id"],
                    "cancelada",
                    "agrupada con otra alerta de la misma hora",
                )
                continue
            vistas.add(a["card_id"])
            row = await _tarea(db, a["card_id"])
            if row is None or not pendiente(row):
                await _cerrar(db, a["id"], "cancelada", "tarea completada o eliminada")
                continue
            n = await _enviar(db, row, a["creada_por"], a["texto"])
            await db.execute(
                "UPDATE task_alertas SET estado = 'enviada', enviada_en = NOW(), destinatarios = $2 WHERE id = $1",
                a["id"],
                n,
            )
            enviadas += 1
        except (
            Exception
        ) as e:  # una alerta rota no frena a las demás; se reintenta en la próxima vuelta
            log.warning("alerta %s: %s", a["id"], e)
            await db.execute(
                "UPDATE task_alertas SET estado = 'programada' WHERE id = $1", a["id"]
            )
    return enviadas


async def _cerrar(db, alerta_id, estado, motivo):
    await db.execute(
        "UPDATE task_alertas SET estado = $2, motivo = $3 WHERE id = $1",
        alerta_id,
        estado,
        motivo,
    )
