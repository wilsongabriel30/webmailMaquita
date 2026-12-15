"""Threads router — get messages grouped by thread."""

from fastapi import APIRouter, Depends, Request

from app.auth.dependencies import get_current_user
from app.core.session import get_imap_login_user, get_user_password
from app.mail.clients.imap_client import get_imap_connection
from app.mail.services import hilo_busqueda
from app.mail.services.imagenes_remotas import debe_bloquear
from app.mail.services.message_service import get_message, list_messages
from app.mail.services.thread_service import group_by_thread

router = APIRouter(prefix="/api/mail", tags=["mail-threads"])


@router.get("/threads/{folder}")
async def get_threads(
    folder: str,
    request: Request,
    page: int = 1,
    per_page: int = 50,
    username: str = Depends(get_current_user),
):
    password = await get_user_password(request, username)
    login_user = await get_imap_login_user(request, username)
    imap = await get_imap_connection(login_user, password)
    try:
        result = await list_messages(imap, folder, page, per_page)
        threads = group_by_thread(result["messages"])
        return {
            "threads": threads,
            "total": result["total"],
            "page": page,
            "per_page": per_page,
        }
    finally:
        try:
            await imap.logout()
        except Exception:
            pass


@router.get("/threads/{folder}/{thread_id}")
async def get_thread_messages(
    folder: str,
    thread_id: str,
    request: Request,
    username: str = Depends(get_current_user),
):
    """Get all messages in a thread by thread_id, sorted by date ascending.

    Busca en la carpeta actual Y en Sent/Elementos enviados para mostrar
    la conversacion completa (recibidos + respuestas enviadas).
    Bug 2026-04-10: solo buscaba en la carpeta actual, las respuestas
    enviadas no aparecian en la vista de conversacion.
    """
    password = await get_user_password(request, username)
    login_user = await get_imap_login_user(request, username)
    imap = await get_imap_connection(login_user, password)
    try:
        # Carpetas de enviados conocidas
        _SENT_FOLDERS = {"Sent", "Elementos enviados"}

        # 12/12/2026: búsqueda directa en el servidor (services/hilo_busqueda.py); antes se
        # listaban 500 + 200 correos en cada clic (1,4-2,1 s). Hilos por asunto: camino antiguo.
        directo = hilo_busqueda.aplica(thread_id)

        # 1. Buscar en la carpeta actual
        if directo:
            thread_msgs = (
                await hilo_busqueda.resumenes_del_hilo(imap, folder, thread_id) or []
            )
        else:
            result = await list_messages(imap, folder, 1, 500)
            thread_msgs = [
                m for m in result["messages"] if m.get("thread_id") == thread_id
            ]

        # 2. Buscar tambien en carpetas de enviados (si no estamos ya ahi)
        seen_uids_by_folder: dict[str, set] = {folder: {m["uid"] for m in thread_msgs}}
        for sent_folder in _SENT_FOLDERS:
            if sent_folder == folder:
                continue
            try:
                if directo:
                    sent_thread = (
                        await hilo_busqueda.resumenes_del_hilo(
                            imap, sent_folder, thread_id
                        )
                        or []
                    )
                else:
                    sent_result = await list_messages(imap, sent_folder, 1, 200)
                    sent_thread = [
                        m
                        for m in sent_result["messages"]
                        if m.get("thread_id") == thread_id
                    ]
                for m in sent_thread:
                    m["_source_folder"] = sent_folder
                thread_msgs.extend(sent_thread)
            except hilo_busqueda.HiloLento:
                raise  # la conexión quedó a mitad de una orden: no seguir usándola
            except Exception:
                # Carpeta no existe, ignorar
                pass

        # Sort by date ascending (oldest first)
        thread_msgs.sort(key=lambda m: m.get("date") or "")

        # Fetch full content for each message in thread
        full_messages = []
        for summary in thread_msgs:
            msg_folder = summary.get("_source_folder", folder)
            bloquear = await debe_bloquear(
                request.app.state.db_pool, username, msg_folder
            )
            full = await get_message(
                imap, msg_folder, summary["uid"], block_remote_images=bloquear
            )
            if full:
                full_messages.append(full)

        return {
            "thread_id": thread_id,
            "messages": full_messages,
            "count": len(full_messages),
        }
    except hilo_busqueda.HiloLento:
        # Sin hilo antes que dejar a la persona esperando: el correo abierto se ve solo (12/12/2026).
        return {"thread_id": thread_id, "messages": [], "count": 0}
    finally:
        try:
            await imap.logout()
        except Exception:
            pass
