"""Alertas AUTOMÁTICAS de una tarea asignada (T-34, 27/11/2026).

Si quien asigna no programa alertas, el sistema pone unas según lo lejos que esté el plazo:
    plazo a más de 8 días   → 7 días antes y 3 días antes, a las 08:00, y el día del plazo
    plazo a más de 4 días   → 3 días antes a las 08:00 y el día del plazo
    plazo más cercano       → el día del plazo
«El día del plazo» es a las 08:00 si el plazo es después de las 10:00; si no, 2 horas antes.
La víspera ya la cubre el aviso «Vence mañana» de recordatorios.py, así que no se duplica.
Las de días antes que caen en sábado o domingo se adelantan al viernes.

Reglas:
- En cuanto quien asigna programa sus propias alertas, las automáticas pendientes se cancelan.
- Si cambia el plazo, las automáticas pendientes se cancelan y se calculan de nuevo.
- Quien asigna puede quitarlas (`alertas_auto_off`); entonces no se vuelven a poner.
Las calcula el cron de recordatorios (cada 5 min); se envían como cualquier alerta (alertas.py).
"""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

EC = timezone(timedelta(hours=-5))
HORA = time(8, 0)
ANTELACION_MINIMA = timedelta(hours=1)

DDL = """
ALTER TABLE task_alertas ADD COLUMN IF NOT EXISTS automatica BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE task_cards ADD COLUMN IF NOT EXISTS alertas_auto_plazo TIMESTAMPTZ;
ALTER TABLE task_cards ADD COLUMN IF NOT EXISTS alertas_auto_off BOOLEAN NOT NULL DEFAULT FALSE;
"""


def _a_las_8(dia) -> datetime:
    return datetime.combine(dia, HORA, tzinfo=EC)


def _laborable_anterior(dia):
    while dia.weekday() >= 5:  # sábado o domingo → viernes
        dia -= timedelta(days=1)
    return dia


def calcular(plazo: datetime, ahora: datetime | None = None) -> list[datetime]:
    """Horas (UTC) de las alertas automáticas para un plazo. Nunca en el pasado ni después del plazo."""
    ahora = ahora or datetime.now(timezone.utc)
    if plazo is None or plazo <= ahora + ANTELACION_MINIMA:
        return []
    local = plazo.astimezone(EC)
    falta = plazo - ahora
    horas = []
    if falta > timedelta(days=8):
        horas.append(_a_las_8(_laborable_anterior(local.date() - timedelta(days=7))))
    if falta > timedelta(days=4):
        horas.append(_a_las_8(_laborable_anterior(local.date() - timedelta(days=3))))
    if local.time() > time(10, 0):
        horas.append(_a_las_8(local.date()))
    else:
        horas.append(local - timedelta(hours=2))
    salida = sorted(
        {
            h.astimezone(timezone.utc)
            for h in horas
            if ahora + ANTELACION_MINIMA <= h < plazo
        }
    )
    return salida


async def cancelar_pendientes(db, tarea_id, motivo: str) -> None:
    await db.execute(
        "UPDATE task_alertas SET estado = 'cancelada', motivo = $2 WHERE card_id = $1 AND automatica AND estado = 'programada'",
        tarea_id,
        motivo,
    )


async def quitar(db, tarea_id) -> None:
    """Quien asigna no quiere alertas automáticas en esta tarea."""
    await cancelar_pendientes(db, tarea_id, "quitadas por quien asignó")
    await db.execute(
        "UPDATE task_cards SET alertas_auto_off = TRUE WHERE id = $1", tarea_id
    )


async def sincronizar(db) -> int:
    """Cron: pone (o recalcula si cambió el plazo) las automáticas de las tareas sin alertas propias."""
    await db.execute(DDL)
    filas = await db.fetch("""SELECT c.id, c.created_by, c.due_date FROM task_cards c
           WHERE c.asignada AND NOT c.completed AND c.estado NOT IN ('espera', 'completada')
             AND NOT c.alertas_auto_off AND c.due_date IS NOT NULL AND c.due_date > NOW()
             AND c.alertas_auto_plazo IS DISTINCT FROM c.due_date
             -- quien asignó ya programó las suyas (aunque ya se hayan enviado): mandan las suyas
             AND NOT EXISTS (SELECT 1 FROM task_alertas a WHERE a.card_id = c.id AND NOT a.automatica AND NOT a.manual)
           LIMIT 500""")
    puestas = 0
    for f in filas:
        await cancelar_pendientes(db, f["id"], "plazo cambiado")
        for h in calcular(f["due_date"]):
            await db.execute(
                "INSERT INTO task_alertas (card_id, creada_por, programada_para, automatica) VALUES ($1, $2, $3, TRUE)",
                f["id"],
                f["created_by"],
                h,
            )
            puestas += 1
        await db.execute(
            "UPDATE task_cards SET alertas_auto_plazo = due_date WHERE id = $1", f["id"]
        )
    return puestas
