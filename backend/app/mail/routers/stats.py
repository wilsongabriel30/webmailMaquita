import json

"""Stats router — mailbox statistics for the sidebar widget."""
import asyncio
import logging
import re
import time
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Request

from app.auth.dependencies import get_current_user
from app.core.session import get_imap_login_user, get_user_password
from app.mail.clients.imap_client import _quote_folder, get_imap_connection
from app.mail.clients.imap_pool import get_pooled_imap

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/mail", tags=["mail-stats"])


def _decode_lines(lines) -> list[str]:
    result = []
    for line in lines:
        if isinstance(line, (bytes, bytearray)):
            result.append(line.decode("utf-8", errors="replace"))
        elif isinstance(line, str):
            result.append(line)
    return result


async def _get_folder_status(imap, folder_name: str) -> dict:
    """Get MESSAGES and UNSEEN counts for a folder."""
    try:
        resp = await imap.status(_quote_folder(folder_name), "(MESSAGES UNSEEN)")
        if resp.result == "OK":
            for line in _decode_lines(resp.lines):
                messages_m = re.search(r"MESSAGES\s+(\d+)", line)
                unseen_m = re.search(r"UNSEEN\s+(\d+)", line)
                return {
                    "messages": int(messages_m.group(1)) if messages_m else 0,
                    "unseen": int(unseen_m.group(1)) if unseen_m else 0,
                }
    except Exception as e:
        logger.debug(f"Status check failed for {folder_name}: {e}")
    return {"messages": 0, "unseen": 0}


async def _contar_desde(imap, since_date: str) -> int:
    """Cuenta los mensajes de la carpeta YA seleccionada desde una fecha IMAP."""
    try:
        search_resp = await imap.uid_search("SINCE", since_date)
        if search_resp.result != "OK":
            return 0
        count = 0
        for line in _decode_lines(search_resp.lines):
            line = line.strip()
            if line and not line.endswith("completed."):
                count += len([x for x in line.split() if x.isdigit()])
        return count
    except Exception as e:
        logger.debug(f"Sent count failed: {e}")
        return 0


async def _count_sent_since(imap, since_date: str) -> int:
    """Count messages in Sent folder since a given IMAP date string."""
    try:
        resp = await imap.select("Sent")
        if resp.result != "OK":
            return 0
    except Exception as e:
        logger.debug(f"Sent count failed: {e}")
        return 0
    return await _contar_desde(imap, since_date)


async def _get_quota(imap) -> dict:
    """Get storage used/limit via IMAP GETQUOTAROOT."""
    storage_kb = 0
    storage_limit_kb = 0
    message_count = 0
    message_limit = 0
    try:
        import aioimaplib

        cmd = aioimaplib.Command(
            "GETQUOTAROOT",
            imap.protocol.new_tag(),
            "INBOX",
            untagged_resp_name="QUOTA",
        )
        resp = await imap.protocol.execute(cmd)
        if resp.result == "OK":
            for line in _decode_lines(resp.lines):
                # QUOTA "" (STORAGE 19923876 0) or (STORAGE 19923876)
                storage_m = re.search(r"STORAGE\s+(\d+)\s+(\d+)", line)
                if storage_m:
                    storage_kb = int(storage_m.group(1))
                    storage_limit_kb = int(storage_m.group(2))
                elif not storage_kb:
                    storage_m2 = re.search(r"STORAGE\s+(\d+)", line)
                    if storage_m2:
                        storage_kb = int(storage_m2.group(1))
                msg_m = re.search(r"MESSAGE\s+(\d+)\s+(\d+)", line)
                if msg_m:
                    message_count = int(msg_m.group(1))
                    message_limit = int(msg_m.group(2))
                elif not message_count:
                    msg_m2 = re.search(r"MESSAGE\s+(\d+)", line)
                    if msg_m2:
                        message_count = int(msg_m2.group(1))
    except Exception as e:
        logger.debug(f"GETQUOTAROOT failed: {e}")
    return {
        "storage_kb": storage_kb,
        "storage_limit_kb": storage_limit_kb,
        "message_count": message_count,
        "message_limit": message_limit,
    }


async def _get_top_senders(imap, limit: int = 5) -> list[dict]:
    """Get top senders from INBOX in last 30 days."""
    try:
        resp = await imap.select("INBOX")
        if resp.result != "OK":
            return []

        since = (datetime.now() - timedelta(days=30)).strftime("%d-%b-%Y")
        search_resp = await imap.uid_search("SINCE", since)
        if search_resp.result != "OK":
            return []

        uids = []
        for line in _decode_lines(search_resp.lines):
            line = line.strip()
            if line and not line.endswith("completed."):
                uids.extend(int(x) for x in line.split() if x.isdigit())

        if not uids:
            return []

        # Limit to last 200 messages for performance
        uids.sort(reverse=True)
        uids = uids[:200]
        uid_set = ",".join(str(u) for u in uids)

        fetch_resp = await imap.uid(
            "fetch", uid_set, "(BODY.PEEK[HEADER.FIELDS (FROM)])"
        )
        if fetch_resp.result != "OK":
            return []

        sender_counts: dict[str, dict] = {}
        for line in _decode_lines(fetch_resp.lines):
            from_m = re.search(r"From:\s*(.+)", line, re.IGNORECASE)
            if from_m:
                raw_from = from_m.group(1).strip()
                addr_m = re.search(r"<([^>]+)>", raw_from)
                if addr_m:
                    email = addr_m.group(1).lower()
                    name = (
                        re.sub(r"\s*<[^>]+>\s*", "", raw_from)
                        .strip()
                        .strip('"')
                        .strip("'")
                    )
                else:
                    email = raw_from.lower().strip()
                    name = ""

                if email in sender_counts:
                    sender_counts[email]["count"] += 1
                else:
                    sender_counts[email] = {"email": email, "name": name, "count": 1}

        top = sorted(sender_counts.values(), key=lambda x: x["count"], reverse=True)
        return top[:limit]
    except Exception as e:
        logger.debug(f"Top senders failed: {e}")
        return []


# 15/12/2026 — Rendimiento (PLAN-RENDIMIENTO-CORREO-PVE-MAIL-20261215, fase 2).
# Los contadores se dividen en dos partes con caché propia en Redis:
#   - rápida (`stats:{u}`, 60 s): estado de INBOX/Drafts/Trash/Sent y cuota. Se borra al leer o
#     marcar un correo (messages.py, cache_uids.py), como hasta ahora.
#   - lenta (`stats_lento:{u}`): enviados hoy/semana/mes y principales remitentes (lee 200
#     cabeceras). No depende de «leído», así que NO se borra al abrir un correo: se sirve la copia
#     guardada y, si tiene más de 5 min, se renueva en segundo plano sin hacer esperar a nadie.
STATS_TTL = 60
LENTO_FRESCO = 300
LENTO_TTL = 3600
_tareas_lento: set = set()


async def _parte_lenta(imap) -> dict:
    hoy = datetime.now()
    enviados = {"sent_today": 0, "sent_week": 0, "sent_month": 0}
    try:
        resp = await imap.select("Sent")
        if resp.result == "OK":
            for clave, dias in (
                ("sent_today", 0),
                ("sent_week", 7),
                ("sent_month", 30),
            ):
                desde = (hoy - timedelta(days=dias)).strftime("%d-%b-%Y")
                enviados[clave] = await _contar_desde(imap, desde)
    except Exception as e:
        logger.debug(f"Sent counts failed: {e}")
    top_senders = await _get_top_senders(imap, limit=5)
    return {**enviados, "top_senders": top_senders, "_ts": time.time()}


async def _renovar_lento(redis, login_user: str, password: str, username: str) -> None:
    candado = f"stats_lento_lock:{username}"
    try:
        if not await redis.set(candado, "1", ex=60, nx=True):
            return  # ya hay otra renovación en curso
        try:
            async with get_pooled_imap(login_user, password) as imap:
                lento = await _parte_lenta(imap)
            await redis.set(f"stats_lento:{username}", json.dumps(lento), ex=LENTO_TTL)
        finally:
            await redis.delete(candado)
    except Exception as e:
        logger.debug(f"Renovación de contadores lentos falló: {e}")


@router.get("/stats")
async def get_mail_stats(request: Request, username: str = Depends(get_current_user)):
    redis = request.app.state.redis
    cache_key = f"stats:{username}"
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)

    password = await get_user_password(request, username)
    login_user = await get_imap_login_user(request, username)

    lento = None
    crudo = await redis.get(f"stats_lento:{username}")
    if crudo:
        try:
            lento = json.loads(crudo)
        except ValueError:
            lento = None

    async with get_pooled_imap(login_user, password) as imap:
        inbox_status = await _get_folder_status(imap, "INBOX")
        drafts_status = await _get_folder_status(imap, "Drafts")
        trash_status = await _get_folder_status(imap, "Trash")
        sent_status = await _get_folder_status(imap, "Sent")
        quota = await _get_quota(imap)
        if lento is None:
            lento = await _parte_lenta(imap)
            await redis.set(f"stats_lento:{username}", json.dumps(lento), ex=LENTO_TTL)

    if time.time() - float(lento.get("_ts", 0)) > LENTO_FRESCO:
        tarea = asyncio.create_task(
            _renovar_lento(redis, login_user, password, username)
        )
        _tareas_lento.add(tarea)
        tarea.add_done_callback(_tareas_lento.discard)

    storage_used_mb = round(quota["storage_kb"] / 1024, 1)
    storage_limit_mb = (
        round(quota["storage_limit_kb"] / 1024, 1) if quota["storage_limit_kb"] else 0
    )
    result = {
        "inbox_total": inbox_status["messages"],
        "inbox_unread": inbox_status["unseen"],
        "sent_total": sent_status["messages"],
        "sent_today": lento.get("sent_today", 0),
        "sent_week": lento.get("sent_week", 0),
        "sent_month": lento.get("sent_month", 0),
        "drafts": drafts_status["messages"],
        "trash": trash_status["messages"],
        "storage_used_mb": storage_used_mb,
        "storage_limit_mb": storage_limit_mb,
        "top_senders": lento.get("top_senders", []),
    }
    await redis.set(cache_key, json.dumps(result), ex=STATS_TTL)
    return result
