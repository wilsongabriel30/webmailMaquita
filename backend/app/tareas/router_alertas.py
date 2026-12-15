"""API de las alertas de quien asignó una tarea (T-34, 27/11/2026). Se monta dentro de /api/tareas.

GET    /{tarea_id}/alertas               alertas de la tarea (programadas, enviadas y canceladas)
POST   /{tarea_id}/alertas               programar: {"fechas": [ISO 8601], "texto": ""}
POST   /{tarea_id}/alertas/ahora         enviar ya: {"texto": ""} → {"destinatarios": n}
DELETE /{tarea_id}/alertas/{alerta_id}   cancelar una programada
POST   /{tarea_id}/alertas/quitar-automaticas   quitar las automáticas (alertas_auto.py)
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.tareas import alertas

router = APIRouter()


class AlertasProgramar(BaseModel):
    fechas: list[datetime] = Field(
        ..., min_length=1, max_length=alertas.MAX_PROGRAMADAS
    )
    texto: str = Field("", max_length=alertas.MAX_TEXTO)


class AlertaAhora(BaseModel):
    texto: str = Field("", max_length=alertas.MAX_TEXTO)


class AlertaOut(BaseModel):
    id: uuid.UUID
    programada_para: datetime
    texto: str
    manual: bool
    estado: str
    enviada_en: Optional[datetime]
    destinatarios: int
    motivo: str
    creada_por: str
    automatica: bool = False


def _db(r: Request):
    return r.app.state.db_pool


def _http(e):
    if isinstance(e, LookupError):
        return HTTPException(404, str(e))
    if isinstance(e, PermissionError):
        return HTTPException(403, str(e))
    return HTTPException(400, str(e))


@router.get("/{tarea_id}/alertas", response_model=list[AlertaOut])
async def listar(
    tarea_id: uuid.UUID, request: Request, user: str = Depends(get_current_user)
):
    try:
        async with _db(request).acquire() as db:
            return await alertas.listar(db, user, tarea_id)
    except Exception as e:
        raise _http(e)


@router.post("/{tarea_id}/alertas", response_model=list[AlertaOut], status_code=201)
async def programar(
    tarea_id: uuid.UUID,
    d: AlertasProgramar,
    request: Request,
    user: str = Depends(get_current_user),
):
    try:
        async with _db(request).acquire() as db:
            return await alertas.programar(db, user, tarea_id, d.fechas, d.texto)
    except Exception as e:
        raise _http(e)


@router.post("/{tarea_id}/alertas/ahora")
async def enviar_ahora(
    tarea_id: uuid.UUID,
    d: AlertaAhora,
    request: Request,
    user: str = Depends(get_current_user),
):
    try:
        async with _db(request).acquire() as db:
            return await alertas.enviar_ahora(db, user, tarea_id, d.texto)
    except Exception as e:
        raise _http(e)


@router.post("/{tarea_id}/alertas/quitar-automaticas", response_model=list[AlertaOut])
async def quitar_automaticas(
    tarea_id: uuid.UUID, request: Request, user: str = Depends(get_current_user)
):
    """Quien asignó no quiere las alertas automáticas de esta tarea (no se vuelven a poner)."""
    from app.tareas import alertas_auto

    try:
        async with _db(request).acquire() as db:
            await alertas._exigir_quien_asigno(db, user, tarea_id)
            await alertas_auto.quitar(db, tarea_id)
            return await alertas.listar(db, user, tarea_id)
    except Exception as e:
        raise _http(e)


@router.delete("/{tarea_id}/alertas/{alerta_id}", status_code=204)
async def cancelar(
    tarea_id: uuid.UUID,
    alerta_id: uuid.UUID,
    request: Request,
    user: str = Depends(get_current_user),
):
    try:
        async with _db(request).acquire() as db:
            await alertas.cancelar(db, user, tarea_id, alerta_id)
    except Exception as e:
        raise _http(e)
