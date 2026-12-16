"""Quién hizo cada tarea asignada (16/12/2026).

Lo ideal es que la tarea la cumpla quien la recibió; si no puede, quien la asignó también puede completarla o
marcar sus subtareas, pero queda registrado quién lo hizo. Este módulo da el resumen por persona para
«Asignadas por mí»: hechas por la persona asignada, hechas por quien asignó (u otra persona) y pendientes.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.tareas import conocimiento

# Quién marcó cada subtarea (antes solo se guardaba si estaba hecha).
DDL = """
ALTER TABLE task_steps ADD COLUMN IF NOT EXISTS completed_by TEXT;
ALTER TABLE task_steps ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ;
"""

_RESUMEN = f"""
SELECT a.email AS persona,
       count(*) FILTER (WHERE c.completed AND c.completed_by = a.email)              AS por_persona,
       count(*) FILTER (WHERE c.completed AND c.completed_by IS DISTINCT FROM a.email) AS por_otros,
       count(*) FILTER (WHERE NOT c.completed)                                       AS pendientes,
       (SELECT count(*) FROM task_steps s JOIN task_cards c2 ON c2.id = s.card_id
         JOIN task_asignados a2 ON a2.card_id = c2.id AND a2.email = a.email
         WHERE c2.asignada AND c2.created_at >= $2 AND s.completed AND s.completed_by = a.email
           AND (c2.created_by = $1 OR EXISTS (SELECT 1 FROM task_conocimiento k WHERE k.card_id = c2.id AND k.email = $1))
       ) AS pasos_persona,
       (SELECT count(*) FROM task_steps s JOIN task_cards c2 ON c2.id = s.card_id
         JOIN task_asignados a2 ON a2.card_id = c2.id AND a2.email = a.email
         WHERE c2.asignada AND c2.created_at >= $2 AND s.completed AND s.completed_by IS NOT NULL
           AND s.completed_by <> a.email
           AND (c2.created_by = $1 OR EXISTS (SELECT 1 FROM task_conocimiento k WHERE k.card_id = c2.id AND k.email = $1))
       ) AS pasos_otros
  FROM task_cards c
  JOIN task_asignados a ON a.card_id = c.id
 WHERE c.asignada AND c.created_at >= $2
   AND (c.created_by = $1 OR {conocimiento.ES_DE})
 GROUP BY a.email
 ORDER BY a.email
"""


async def resumen(db, user: str, dias: int = 30) -> list[dict]:
    desde = datetime.now(timezone.utc) - timedelta(days=max(1, min(dias, 366)))
    return [dict(r) for r in await db.fetch(_RESUMEN, user, desde)]
