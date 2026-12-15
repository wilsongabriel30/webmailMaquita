"""API JSON de T-34 (prefijo /api/tareas; misma sesión que el resto del correo)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user, require_admin
from app.tareas import archivo, desde_tarea
from app.tareas.esquemas import (
    CambioEstado,
    ComentarioNuevo,
    ComentarioOut,
    EscalamientoConfig,
    Rechazo,
    TareaAsignar,
    TareaEditar,
    TareaOut,
)
from app.tareas.servicio import a_salida
from app.tareas.servicio import servicio_tareas as svc

router = APIRouter()
# Alertas de quien asignó (27/11/2026): rutas /{tarea_id}/alertas en su propio módulo.
from app.tareas.router_alertas import router as _router_alertas  # noqa: E402

router.include_router(_router_alertas)
from app.tareas.router_mi_dia import router as _router_mi_dia  # noqa: E402

router.include_router(_router_mi_dia)


def _db(r: Request):
    return r.app.state.db_pool


def _redis(r: Request):
    return r.app.state.redis


def _http(e):
    if isinstance(e, LookupError):
        return HTTPException(404, str(e))
    if isinstance(e, PermissionError):
        return HTTPException(403, str(e))
    return HTTPException(400, str(e))


@router.get("/mis", response_model=list[TareaOut])
async def mis(
    request: Request,
    completadas: bool = False,
    archivadas: bool = False,
    user: str = Depends(get_current_user),
):
    return await svc.mis(_db(request), user, completadas, archivadas)


@router.get("/asignadas-por-mi", response_model=list[TareaOut])
async def asignadas_por_mi(
    request: Request,
    completadas: bool = False,
    archivadas: bool = False,
    user: str = Depends(get_current_user),
):
    return await svc.asignadas_por_mi(_db(request), user, completadas, archivadas)


@router.get("/mi-dia", response_model=list[TareaOut])
async def mi_dia(request: Request, user: str = Depends(get_current_user)):
    return await svc.mi_dia(_db(request), user)


@router.get("/personas")
async def personas(
    request: Request, q: str = Query(""), user: str = Depends(get_current_user)
):
    return [dict(r) for r in await svc.personas(_db(request), q)]


@router.get("/escalamiento")
async def escalamiento_listar(request: Request, user: str = Depends(get_current_user)):
    return [dict(r) for r in await svc.escalamiento_listar(_db(request))]


@router.put("/escalamiento")
async def escalamiento_guardar(
    cfg: EscalamientoConfig, request: Request, user: str = Depends(require_admin)
):
    return dict(await svc.escalamiento_guardar(_db(request), user, cfg))


@router.delete("/escalamiento/{departamento}", status_code=204)
async def escalamiento_borrar(
    departamento: str, request: Request, user: str = Depends(require_admin)
):
    await svc.escalamiento_borrar(_db(request), departamento)


@router.post("/asignar", response_model=TareaOut, status_code=201)
async def asignar(
    d: TareaAsignar, request: Request, user: str = Depends(get_current_user)
):
    try:
        return await svc.asignar(_db(request), _redis(request), user, d)
    except Exception as e:
        raise _http(e)


@router.post("/desde-tarea/{card_id}", response_model=TareaOut)
async def asignar_desde_tarea(
    card_id: uuid.UUID,
    d: TareaAsignar,
    request: Request,
    user: str = Depends(get_current_user),
):
    """«Asignar tarea a:» de una tarea de lista: la misma tarea pasa a tener seguimiento (fase 2, 05/11/2026)."""
    try:
        row = await desde_tarea.convertir(
            svc, _db(request), _redis(request), user, card_id, d
        )
        return a_salida(row)
    except Exception as e:
        raise _http(e)


class Archivar(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=archivo.MAX_IDS)


@router.post("/archivar")
async def archivar(
    d: Archivar, request: Request, user: str = Depends(get_current_user)
):
    """Quita del tablero de quien lo pide las completadas indicadas (no las borra)."""
    return {"archivadas": await archivo.archivar(_db(request), user, d.ids)}


@router.post("/{tarea_id}/restaurar", status_code=204)
async def restaurar(
    tarea_id: uuid.UUID, request: Request, user: str = Depends(get_current_user)
):
    """Devuelve una tarea archivada al tablero de quien lo pide."""
    try:
        await archivo.restaurar(_db(request), user, tarea_id)
    except LookupError as e:
        raise _http(e)


@router.get("/{tarea_id}", response_model=TareaOut)
async def obtener(
    tarea_id: uuid.UUID, request: Request, user: str = Depends(get_current_user)
):
    try:
        return a_salida(await svc.obtener(_db(request), tarea_id, user))
    except Exception as e:
        raise _http(e)


@router.patch("/{tarea_id}", response_model=TareaOut)
async def editar(
    tarea_id: uuid.UUID,
    d: TareaEditar,
    request: Request,
    user: str = Depends(get_current_user),
):
    try:
        return await svc.editar(_db(request), _redis(request), user, tarea_id, d)
    except Exception as e:
        raise _http(e)


@router.delete("/{tarea_id}", status_code=204)
async def eliminar(
    tarea_id: uuid.UUID, request: Request, user: str = Depends(get_current_user)
):
    try:
        await svc.eliminar(_db(request), user, tarea_id)
    except Exception as e:
        raise _http(e)


@router.patch("/{tarea_id}/estado", response_model=TareaOut)
async def estado(
    tarea_id: uuid.UUID,
    d: CambioEstado,
    request: Request,
    user: str = Depends(get_current_user),
):
    try:
        return await svc.cambiar_estado(
            _db(request), _redis(request), user, tarea_id, d.estado
        )
    except Exception as e:
        raise _http(e)


@router.post("/{tarea_id}/completar", response_model=TareaOut)
async def completar(
    tarea_id: uuid.UUID, request: Request, user: str = Depends(get_current_user)
):
    try:
        return await svc.completar(_db(request), _redis(request), user, tarea_id)
    except Exception as e:
        raise _http(e)


@router.post("/{tarea_id}/aceptar", response_model=TareaOut)
async def aceptar(
    tarea_id: uuid.UUID, request: Request, user: str = Depends(get_current_user)
):
    try:
        return await svc.aceptar(_db(request), user, tarea_id)
    except Exception as e:
        raise _http(e)


@router.post("/{tarea_id}/rechazar", response_model=TareaOut)
async def rechazar(
    tarea_id: uuid.UUID,
    d: Rechazo,
    request: Request,
    user: str = Depends(get_current_user),
):
    try:
        return await svc.rechazar(_db(request), user, tarea_id, d.motivo)
    except Exception as e:
        raise _http(e)


@router.get("/{tarea_id}/comentarios", response_model=list[ComentarioOut])
async def comentarios(
    tarea_id: uuid.UUID, request: Request, user: str = Depends(get_current_user)
):
    try:
        return [_com(r) for r in await svc.comentarios(_db(request), user, tarea_id)]
    except Exception as e:
        raise _http(e)


@router.post("/{tarea_id}/comentarios", response_model=ComentarioOut, status_code=201)
async def comentar(
    tarea_id: uuid.UUID,
    d: ComentarioNuevo,
    request: Request,
    user: str = Depends(get_current_user),
):
    try:
        return _com(await svc.comentar(_db(request), user, tarea_id, d.texto))
    except Exception as e:
        raise _http(e)


def _com(r):
    import json

    m = r["menciones"]
    return ComentarioOut(
        id=r["id"],
        autor=r["autor"],
        texto=r["texto"],
        menciones=json.loads(m) if isinstance(m, str) else list(m or []),
        creado_en=r["creado_en"],
    )
