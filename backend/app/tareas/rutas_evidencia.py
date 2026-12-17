"""Rutas de la evidencia de las tareas con seguimiento (17/12/2026). Prefijo /api/tareas, como el resto de T-34.

Solo quienes participan en la tarea (quien la asignó, quienes la recibieron y el jefe de escalamiento) ven, suben y
descargan su evidencia. Ver app/tareas/evidencia.py.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from app.auth.dependencies import get_current_user
from app.tareas import evidencia
from app.tareas.evidencia import CorreoNuevo, EnlaceNuevo, Evidencia
from app.tareas.servicio import servicio_tareas as svc
from app.tasks import adjuntos

router = APIRouter()


def _db(r: Request):
    return r.app.state.db_pool


def _http(e: Exception) -> HTTPException:
    if isinstance(e, adjuntos.Rechazado):
        return HTTPException(e.status, e.detalle)
    if isinstance(e, LookupError):
        return HTTPException(404, str(e))
    if isinstance(e, PermissionError):
        return HTTPException(403, str(e))
    return HTTPException(400, str(e))


async def _tarea(db, tarea_id, user):
    try:
        return await svc.obtener(db, tarea_id, user)
    except Exception as e:
        raise _http(e)


async def _tarea_para_entregar(db, tarea_id, user):
    """Entregan evidencia quienes recibieron la tarea o quien la asignó (no los supervisores en conocimiento)."""
    row = await _tarea(db, tarea_id, user)
    if user != row["created_by"] and user not in (row["asignados"] or []):
        raise HTTPException(
            403, "Solo quienes recibieron la tarea o quien la asignó entregan evidencia"
        )
    return row


async def _avisar(db, request, user, row, que: str) -> None:
    """Aviso a quien asignó cuando quien la recibió entrega evidencia (no al revés: no hace falta)."""
    if user == row["created_by"]:
        return
    try:
        from app.tareas import avisos

        await avisos.emitir(
            [row["created_by"]],
            f"{avisos.nombre(user)} entregó evidencia",
            f'{row["title"]}: {que}',
            avisos.url_tarea(row["id"]),
            user,
            {"tarea_id": str(row["id"]), "accion": "evidencia"},
            db,
            row["id"],
            "evidencia",
        )
    except Exception:
        pass  # el aviso no debe impedir guardar la evidencia


@router.get("/{tarea_id}/evidencias", response_model=list[Evidencia])
async def listar(
    tarea_id: uuid.UUID, request: Request, user: str = Depends(get_current_user)
):
    db = _db(request)
    await _tarea(db, tarea_id, user)
    return await evidencia.de_tarea(db, tarea_id)


@router.post(
    "/{tarea_id}/evidencias/archivo", response_model=Evidencia, status_code=201
)
async def subir_archivo(
    tarea_id: uuid.UUID,
    request: Request,
    archivo: UploadFile = File(...),
    nota: str = Form(""),
    user: str = Depends(get_current_user),
):
    db = _db(request)
    row = await _tarea_para_entregar(db, tarea_id, user)
    contenido = await archivo.read(evidencia.MAX_ARCHIVO + 1)
    try:
        ev = await evidencia.subir_archivo(
            db, tarea_id, user, archivo.filename, archivo.content_type, contenido, nota
        )
    except Exception as e:
        raise _http(e)
    await _avisar(db, request, user, row, f"archivo «{ev.titulo}»")
    return ev


@router.post("/{tarea_id}/evidencias/enlace", response_model=Evidencia, status_code=201)
async def agregar_enlace(
    tarea_id: uuid.UUID,
    d: EnlaceNuevo,
    request: Request,
    user: str = Depends(get_current_user),
):
    db = _db(request)
    row = await _tarea_para_entregar(db, tarea_id, user)
    try:
        ev = await evidencia.agregar_enlace(db, tarea_id, user, d)
    except Exception as e:
        raise _http(e)
    await _avisar(db, request, user, row, f"enlace «{ev.titulo}»")
    return ev


@router.post("/{tarea_id}/evidencias/correo", response_model=Evidencia, status_code=201)
async def agregar_correo(
    tarea_id: uuid.UUID,
    d: CorreoNuevo,
    request: Request,
    user: str = Depends(get_current_user),
):
    from app.core.session import get_imap_login_user, get_user_password
    from app.mail.clients.imap_client import fetch_raw_message
    from app.mail.clients.imap_pool import get_pooled_imap
    from app.mail.nombre_carpeta import nombre_valido

    db = _db(request)
    row = await _tarea_para_entregar(db, tarea_id, user)
    if not nombre_valido(d.carpeta) or d.uid <= 0:
        raise HTTPException(400, "Correo no válido")
    # Se lee del buzón de quien lo elige, con su propia sesión: nadie puede adjuntar correos ajenos.
    password = await get_user_password(request, user)
    login_user = await get_imap_login_user(request, user)
    async with get_pooled_imap(login_user, password) as imap:
        crudo = await fetch_raw_message(imap, d.carpeta, d.uid)
    if crudo is None:
        raise HTTPException(404, "No se encontró el correo")
    if isinstance(crudo, str):
        crudo = crudo.encode("utf-8", "surrogateescape")
    try:
        ev = await evidencia.agregar_correo(db, tarea_id, user, crudo, d.nota)
    except Exception as e:
        raise _http(e)
    await _avisar(db, request, user, row, f"correo «{ev.titulo}»")
    return ev


@router.get("/{tarea_id}/evidencias/{evidencia_id}/descargar")
async def descargar(
    tarea_id: uuid.UUID,
    evidencia_id: uuid.UUID,
    request: Request,
    user: str = Depends(get_current_user),
):
    db = _db(request)
    await _tarea(db, tarea_id, user)
    ev = await evidencia.una(db, tarea_id, evidencia_id)
    adj = await adjuntos.uno(db, ev["adjunto_id"]) if ev and ev["adjunto_id"] else None
    ruta = adjuntos.ruta_de(adj) if adj else None
    if ruta is None or not ruta.is_file():
        raise HTTPException(404, "Archivo no encontrado")
    # Siempre como descarga: un HTML o SVG subido no se abre dentro del webmail.
    return FileResponse(
        path=str(ruta),
        filename=adj["nombre"],
        media_type="application/octet-stream",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.delete("/{tarea_id}/evidencias/{evidencia_id}", status_code=204)
async def quitar(
    tarea_id: uuid.UUID,
    evidencia_id: uuid.UUID,
    request: Request,
    user: str = Depends(get_current_user),
):
    db = _db(request)
    row = await _tarea(db, tarea_id, user)
    try:
        await evidencia.quitar(db, row, user, evidencia_id)
    except Exception as e:
        raise _http(e)
