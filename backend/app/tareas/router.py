"""API JSON de T-34 (prefijo /api/tareas; misma sesión que el resto del correo)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user, require_admin
from app.tareas import (
    archivo,
    conocimiento,
    cumplimiento,
    desde_tarea,
    evidencia,
    jornada,
    personal_activo,
)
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
    if isinstance(e, evidencia.FaltaEvidencia):
        return HTTPException(409, str(e))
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


@router.get("/cumplimiento")
async def resumen_cumplimiento(
    request: Request, dias: int = 30, user: str = Depends(get_current_user)
):
    """Por persona asignada: cuántas hizo ella, cuántas hizo otra persona (quien asignó) y cuántas faltan."""
    return await cumplimiento.resumen(_db(request), user, dias)


@router.get("/nombres")
async def nombres(request: Request, user: str = Depends(get_current_user)):
    """Correo → nombre real (del directorio de nómina) para mostrar quién asignó y a quién (16/12/2026)."""
    db = _db(request)
    # Para MOSTRAR nombres también sirven los buzones (tareas antiguas de quien ya salió); la nómina manda.
    from app.tareas import directorio

    nombres_ = {
        b["email"]: b["nombre"] for b in await directorio.buzones(db) if b.get("nombre")
    }
    nombres_.update(
        {
            p["email"]: p["nombre"]
            for p in await svc.personas(db, "", limite=100000)
            if p.get("nombre")
        }
    )
    return nombres_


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


async def _con_conocimiento(request: Request, user: str, t, correos):
    """Guarda «En conocimiento» de la tarea t, avisa a quienes se agregaron y devuelve la tarea al día."""
    if not correos and not t.conocimiento:
        return t
    db = _db(request)
    nuevos = await conocimiento.guardar(
        db, t.id, correos, user, [*t.asignados, t.asignado_por]
    )
    await conocimiento.avisar(db, user, t, nuevos)
    return a_salida(await svc.obtener(db, t.id, user, solo_ver=True))


async def _agenda(
    request: Request, user: str, tarea_id, duracion=None, replanificar=False
):
    """Guarda el tiempo estimado y deja el bloque de la agenda al día (también comparte con los supervisores)."""
    db = _db(request)
    if duracion is not None:
        if not 15 <= int(duracion) <= 480:
            raise ValueError("El tiempo estimado debe estar entre 15 minutos y 8 horas")
        await db.execute(
            "UPDATE task_cards SET duracion_min = $2 WHERE id = $1",
            tarea_id,
            int(duracion),
        )
    if replanificar:  # el jefe cambió el plazo: el bloque vuelve a terminar en el plazo
        await db.execute(
            "UPDATE task_cards SET inicio_plan = NULL WHERE id = $1", tarea_id
        )
    row = await svc.obtener(db, tarea_id, user, solo_ver=True)
    if row["estado"] not in ("espera", "completada"):
        await svc._calendario(db, _redis(request), row, row["created_by"])
    return a_salida(row)


@router.post("/asignar", response_model=TareaOut, status_code=201)
async def asignar(
    d: TareaAsignar, request: Request, user: str = Depends(get_current_user)
):
    try:
        jornada.validar_plazo(d.plazo)
        await personal_activo.validar(
            svc, _db(request), user, [*d.asignados, *d.conocimiento]
        )
        t = await svc.asignar(_db(request), _redis(request), user, d)
        t = await _con_conocimiento(request, user, t, d.conocimiento)
        return await _agenda(request, user, t.id, d.duracion_min)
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
        jornada.validar_plazo(d.plazo)
        await personal_activo.validar(
            svc, _db(request), user, [*d.asignados, *d.conocimiento]
        )
        row = await desde_tarea.convertir(
            svc, _db(request), _redis(request), user, card_id, d
        )
        t = await _con_conocimiento(request, user, a_salida(row), d.conocimiento)
        return await _agenda(request, user, t.id, d.duracion_min)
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
        return a_salida(await svc.obtener(_db(request), tarea_id, user, solo_ver=True))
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
        jornada.validar_plazo(d.plazo)
        # Solo se revisa a quien se AGREGA: quien ya estaba y luego salió no bloquea editar la tarea.
        actual = await svc.obtener(_db(request), tarea_id, user, solo_ver=True)
        nuevos = set(d.asignados or []) - set(actual["asignados"] or [])
        nuevos |= set(d.conocimiento or []) - set(conocimiento.de_fila(actual))
        await personal_activo.validar(svc, _db(request), user, nuevos)
        t = await svc.editar(_db(request), _redis(request), user, tarea_id, d)
        if d.conocimiento is not None:
            t = await _con_conocimiento(request, user, t, d.conocimiento)
        cambio_plazo = d.quitar_plazo or (
            d.plazo is not None and d.plazo != actual["due_date"]
        )
        return await _agenda(
            request, user, tarea_id, d.duracion_min, replanificar=cambio_plazo
        )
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


# Evidencia al completar (17/12/2026): rutas en su propio módulo.
from app.tareas.rutas_evidencia import router as _rutas_evidencia  # noqa: E402

router.include_router(_rutas_evidencia)
