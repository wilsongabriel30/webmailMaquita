"""«Mi día» para las tareas de T-34 (27/11/2026). Se monta dentro de /api/tareas.

    PATCH /{tarea_id}/mi-dia   agrega la tarea a «Mi día» de hoy o la quita → {"en_mi_dia": bool}

Usa el mismo «Mi día» por persona y fecha que las tareas personales (`app/tasks/mi_dia.py`, tabla
`task_mi_dia`): se vacía solo a medianoche de Guayaquil y la tarea sigue en su lista.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request

from app.auth.dependencies import get_current_user

router = APIRouter()


@router.patch("/{tarea_id}/mi-dia")
async def alternar_mi_dia(
    tarea_id: uuid.UUID, request: Request, user: str = Depends(get_current_user)
):
    from app.tareas.servicio import servicio_tareas as svc
    from app.tasks import mi_dia

    db = request.app.state.db_pool
    try:
        row = await svc.obtener(db, tarea_id, user)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except PermissionError as e:
        raise HTTPException(403, str(e))
    if user not in (row["asignados"] or []):
        raise HTTPException(
            403, "Solo las personas asignadas pueden ponerla en su «Mi día»"
        )
    return {"en_mi_dia": await mi_dia.alternar(db, user, tarea_id)}
