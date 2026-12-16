"""Agenda de tareas: cada tarea asignada es un BLOQUE de trabajo en el calendario (16/12/2026).

Pedido de Wilson: «que las tareas se asignen al calendario para saber qué tenemos y cuándo; una agenda más completa
y controlada, pero no rígida: se puede modificar o mover cosas, así sabremos cuándo poner las reuniones».

- Cada persona tiene un calendario propio «Agenda de tareas», aparte del personal: quien asigna y los supervisores
  (En conocimiento) lo ven superpuesto en «Compartidos conmigo», en solo lectura, sin ver las citas privadas.
- El bloque dura el tiempo estimado (por defecto 1 h) y termina en el plazo, salvo que se haya planificado otra hora.
- Quien recibió la tarea puede arrastrar o alargar el bloque: cambia el horario planificado. Si lo lleva más allá
  del plazo, el plazo se mueve con él (siempre dentro de la jornada) y se avisa a quien asignó y a los supervisores.
- Al completar o borrar la tarea el bloque se retira y el tiempo queda libre.

Ofrece las mismas funciones que `app.tasks.task_calendar_sync` (sync/remove), para que el servicio de tareas solo
cambie la importación. El evento antiguo en el calendario personal se limpia al pasar por aquí.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.tasks import task_calendar_sync as _antiguo

log = logging.getLogger(__name__)

EC = ZoneInfo("America/Guayaquil")
NOMBRE = "Agenda de tareas"
COLOR = "#8764b8"
DURACION_DEFECTO = 60

DDL = """
ALTER TABLE task_cards ADD COLUMN IF NOT EXISTS duracion_min INTEGER;
ALTER TABLE task_cards ADD COLUMN IF NOT EXISTS inicio_plan  TIMESTAMPTZ;
CREATE TABLE IF NOT EXISTS task_agenda (
    card_id  UUID NOT NULL REFERENCES task_cards(id) ON DELETE CASCADE,
    email    TEXT NOT NULL,
    event_id UUID NOT NULL,
    PRIMARY KEY (card_id, email)
);
CREATE INDEX IF NOT EXISTS task_agenda_evento ON task_agenda (event_id);
"""


def _campo(row, k, defecto=None):
    try:
        return row[k] if k in row.keys() else defecto
    except AttributeError:
        return row.get(k, defecto)


def bloque(row) -> tuple[datetime, datetime] | None:
    """Inicio y fin del bloque de trabajo de la tarea (o None si no tiene plazo)."""
    plazo = _campo(row, "due_date")
    if not plazo:
        return None
    if isinstance(plazo, str):
        plazo = datetime.fromisoformat(plazo.replace("Z", "+00:00"))
    dur = timedelta(minutes=int(_campo(row, "duracion_min") or DURACION_DEFECTO))
    inicio = _campo(row, "inicio_plan") or (plazo - dur)
    return inicio, inicio + dur


async def calendario(db, persona: str) -> uuid.UUID:
    fila = await db.fetchrow(
        "SELECT id FROM calendars WHERE owner_email = $1 AND name = $2 ORDER BY created_at LIMIT 1",
        persona,
        NOMBRE,
    )
    if fila:
        return fila["id"]
    from app.calendar.schemas import CalendarCreate
    from app.calendar.service import calendar_service

    cal = await calendar_service.create_calendar(
        db,
        persona,
        CalendarCreate(
            name=NOMBRE,
            color=COLOR,
            description="Bloques de trabajo de tus tareas asignadas. Puedes moverlos para organizar tu día.",
        ),
    )
    return cal.id


async def _compartir(db, persona: str, cal_id, lectores) -> None:
    from app.calendar.service import calendar_service

    for lector in {(x or "").lower() for x in lectores if x} - {persona.lower()}:
        ya = await db.fetchval(
            "SELECT 1 FROM calendar_shares WHERE calendar_id = $1 AND lower(shared_with) = $2",
            cal_id,
            lector,
        )
        if not ya:  # nunca se rebaja un permiso que la persona dio a mano
            try:
                await calendar_service.share_calendar(
                    db, persona, cal_id, lector, "read"
                )
            except Exception as e:
                log.warning("agenda: no se pudo compartir con %s: %s", lector, e)


def _textos(row) -> tuple[str, str]:
    from app.tareas import avisos

    plazo = _campo(row, "due_date")
    titulo = "[Tarea] " + (_campo(row, "title") or "Tarea")
    desc = (
        f"Bloque de trabajo de la tarea · plazo {plazo.astimezone(EC):%d/%m %H:%M}"
        f" · asignada por {avisos.nombre(_campo(row, 'created_by') or '')}.\n"
        "Puedes mover o alargar este bloque para organizar tu día. Si lo llevas más allá del plazo, el plazo se mueve"
        " con él (dentro de la jornada de 08:00 a 17:00) y se avisa a quien asignó.\n"
        f"Tarea ID: {_campo(row, 'id')}"
    )
    return titulo, desc


async def sync_task_to_calendar(db, redis, task_row: dict, created_by: str):
    """Pone o actualiza el bloque de la tarea en la «Agenda de tareas» de `assigned_to`."""
    persona = (task_row.get("assigned_to") or created_by or "").lower()
    card_id = task_row.get("id")
    try:
        await _antiguo.remove_task_from_calendar(
            db, task_row, persona
        )  # evento antiguo del calendario personal
    except Exception:
        pass
    b = bloque(task_row)
    if not b or not persona or not card_id:
        return
    from app.calendar.schemas import EventCreate, EventUpdate
    from app.calendar.service import calendar_service

    cal_id = await calendario(db, persona)
    titulo, desc = _textos(task_row)
    ev_id = await db.fetchval(
        "SELECT event_id FROM task_agenda WHERE card_id = $1 AND email = $2",
        card_id,
        persona,
    )
    if ev_id and await db.fetchval("SELECT 1 FROM events WHERE id = $1", ev_id):
        await calendar_service.update_event(
            db,
            persona,
            ev_id,
            EventUpdate(
                summary=titulo,
                description=desc,
                dtstart=b[0],
                dtend=b[1],
                all_day=False,
            ),
        )
    else:
        ev = await calendar_service.create_event(
            db,
            persona,
            EventCreate(
                calendar_id=cal_id,
                summary=titulo,
                description=desc,
                dtstart=b[0],
                dtend=b[1],
            ),
        )
        await db.execute(
            """INSERT INTO task_agenda (card_id, email, event_id) VALUES ($1, $2, $3)
               ON CONFLICT (card_id, email) DO UPDATE SET event_id = EXCLUDED.event_id""",
            card_id,
            persona,
            ev.id,
        )
    lectores = [
        _campo(task_row, "created_by"),
        *(_campo(task_row, "conocimiento") or []),
    ]
    await _compartir(db, persona, cal_id, lectores)


async def remove_task_from_calendar(db, task_row: dict, assigned_to: str):
    """Retira el bloque (tarea completada, borrada o reasignada) y el evento antiguo si quedaba."""
    try:
        await _antiguo.remove_task_from_calendar(db, task_row, assigned_to)
    except Exception:
        pass
    card_id = task_row.get("id")
    persona = (assigned_to or "").lower()
    ev_id = await db.fetchval(
        "SELECT event_id FROM task_agenda WHERE card_id = $1 AND email = $2",
        card_id,
        persona,
    )
    if not ev_id:
        return
    from app.calendar.service import calendar_service

    try:
        await calendar_service.delete_event(db, persona, ev_id)
    except Exception as e:
        log.warning("agenda: no se pudo quitar el bloque %s: %s", ev_id, e)
    await db.execute(
        "DELETE FROM task_agenda WHERE card_id = $1 AND email = $2", card_id, persona
    )


# ---------- cuando la persona mueve el bloque en el calendario ----------


async def antes_de_mover(db, event_id, dtend) -> None:
    """Si el bloque de una tarea pasa del plazo, el nuevo plazo (= fin del bloque) debe caer en la jornada."""
    fila = await db.fetchrow(
        "SELECT c.due_date FROM task_agenda m JOIN task_cards c ON c.id = m.card_id WHERE m.event_id = $1",
        event_id,
    )
    if not fila or not dtend:
        return
    fin = dtend if dtend.tzinfo else dtend.replace(tzinfo=timezone.utc)
    if fila["due_date"] and fin > fila["due_date"]:
        from fastapi import HTTPException

        from app.tareas import jornada

        try:
            jornada.validar_plazo(fin)
        except ValueError:
            raise HTTPException(
                400,
                "Este bloque pasaría el plazo de la tarea: el nuevo plazo debe quedar dentro de la jornada, de 08:00 a 17:00.",
            )


async def tras_mover(db, user: str, ev) -> None:
    """Guarda el horario planificado; si el bloque pasó del plazo, mueve el plazo y avisa."""
    fila = await db.fetchrow(
        """SELECT m.card_id, c.due_date, c.title, c.created_by FROM task_agenda m
             JOIN task_cards c ON c.id = m.card_id WHERE m.event_id = $1""",
        ev.id,
    )
    if not fila:
        return
    inicio, fin = ev.dtstart, ev.dtend
    minutos = max(15, int((fin - inicio).total_seconds() // 60))
    nuevo_plazo = fin if fila["due_date"] and fin > fila["due_date"] else None
    if nuevo_plazo:
        await db.execute(
            """UPDATE task_cards SET inicio_plan = $2, duracion_min = $3, due_date = $4, aviso_24h_en = NULL,
                      aviso_vencida_en = NULL, escalado_en = NULL,
                      estado = CASE WHEN estado = 'vencida' THEN 'pendiente' ELSE estado END, updated_at = NOW()
                WHERE id = $1""",
            fila["card_id"],
            inicio,
            minutos,
            nuevo_plazo,
        )
        from app.tareas import avisos, conocimiento

        destino = [
            fila["created_by"],
            *await conocimiento.de_tarea(db, fila["card_id"]),
        ]
        await avisos.emitir(
            destino,
            f"{avisos.nombre(user)} movió el plazo de una tarea",
            f'{fila["title"]} — nuevo plazo {nuevo_plazo.astimezone(EC):%d/%m %H:%M} (lo movió en su agenda)',
            avisos.url_tarea(fila["card_id"]),
            user,
            {"tarea_id": str(fila["card_id"]), "accion": "plazo_movido"},
            db,
            fila["card_id"],
            "plazo_movido",
        )
    else:
        await db.execute(
            "UPDATE task_cards SET inicio_plan = $2, duracion_min = $3, updated_at = NOW() WHERE id = $1",
            fila["card_id"],
            inicio,
            minutos,
        )
