"""
Bandeja priorizada IA — Maquita Webmail
========================================
Clasifica correos usando VM 170 (LLM) y cachea resultados en PostgreSQL.
Endpoint: GET /api/mail/priority — devuelve correos separados por prioridad.
"""

import asyncio
import json
import logging
import re
import time
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request

from app.auth.dependencies import get_current_user
from app.config import get_settings
from app.core.session import get_imap_login_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/mail", tags=["priority"])

from app import organizacion
from app.config import get_settings as _gs

IA_CLASSIFY_URL = f"{_gs().ollama_url}/api/v1/email-assistant/classify/batch"
IA_TIMEOUT = 60.0
IA_HEADERS = {"X-API-Key": get_settings().ia_api_key}  # Securizado Fase 3


async def ensure_tables(db):
    # Tabla creada por migrations/init_tables.sql (Fase 3)
    # priority_cache + índice
    pass


def _es_dominio_prioritario(from_addr: str) -> bool:
    """¿El remitente es de un dominio de la casa? Lista ORG_DOMINIOS_PRIORIDAD de la configuración
    de la organización; si no está, todos sus dominios propios (antes: «maquita» en el dominio).
    """
    import re

    email_match = re.search(r"<([^>]+)>", from_addr)
    email = email_match.group(1).lower() if email_match else from_addr.strip().lower()
    domain = email.split("@")[-1] if "@" in email else ""
    return domain in organizacion.dominios("ORG_DOMINIOS_PRIORIDAD")


# 15/12/2026 — Rendimiento (PLAN-RENDIMIENTO-CORREO-PVE-MAIL-20261215, fase 2).
# Antes, cada petición abría una sesión IMAP nueva, volvía a listar los 50 mensajes y esperaba a
# la IA (hasta 60 s; con la VM 170 apagada, un intento fallido en cada petición). Ahora:
#   - usa la conexión IMAP compartida del usuario (get_pooled_imap);
#   - guarda la respuesta en Redis ligada al estado de la carpeta (MESSAGES/UIDNEXT) y a una
#     versión por usuario; si la carpeta no cambió, responde sin listar nada;
#   - la IA clasifica en segundo plano; lo aún no clasificado sale «normal» y se corrige en la
#     siguiente consulta. Si la IA no responde, no se reintenta durante 10 min.
PRIO_TTL = 600
IA_PAUSA = 600
_tareas_ia: set = set()


async def _estado_carpeta(imap, folder: str) -> str:
    from app.mail.clients.imap_client import _quote_folder

    try:
        resp = await imap.status(_quote_folder(folder), "(MESSAGES UIDNEXT)")
        if resp.result == "OK":
            for line in resp.lines:
                if isinstance(line, (bytes, bytearray)):
                    line = line.decode("utf-8", errors="replace")
                m = re.search(
                    r"MESSAGES\s+(\d+).*?UIDNEXT\s+(\d+)|UIDNEXT\s+(\d+).*?MESSAGES\s+(\d+)",
                    str(line),
                )
                if m:
                    return "-".join(g for g in m.groups() if g)
    except Exception as e:
        logger.debug(f"STATUS {folder} falló: {e}")
    return ""


async def _clasificar_ia(db, redis, user: str, folder: str, pendientes: list) -> None:
    """Clasifica con la IA (máx. 10) y guarda en priority_cache. Corre en segundo plano."""
    candado = f"prio_ia_lock:{user}:{folder}"
    try:
        if not await redis.set(candado, "1", ex=120, nx=True):
            return
        try:
            lote = pendientes[:10]
            batch_emails = [
                {
                    "subject": m.get("subject", ""),
                    "from_addr": m.get("from", ""),
                    "snippet": m.get("snippet", m.get("text_body", ""))[:200],
                    "to_addr": user,
                }
                for m in lote
            ]
            try:
                async with httpx.AsyncClient(timeout=IA_TIMEOUT) as client:
                    resp = await client.post(
                        IA_CLASSIFY_URL,
                        json={"emails": batch_emails},
                        headers=IA_HEADERS,
                    )
                    resp.raise_for_status()
                    classify_data = resp.json()
            except Exception as e:
                logger.warning(f"IA classify failed: {e}")
                await redis.set("prio_ia_caida", "1", ex=IA_PAUSA)
                return
            results = classify_data.get("results", [])
            for i, m in enumerate(lote):
                if i < len(results):
                    r = results[i]
                    priority = r.get("priority", "normal")
                    category = r.get("category", "other")
                    confidence = r.get("confidence", 0.5)
                    reason = r.get("reason", "")
                else:
                    priority, category, confidence, reason = "normal", "other", 0.3, ""
                await db.execute(
                    """INSERT INTO priority_cache (owner, folder, message_uid, priority, category, confidence, reason)
                       VALUES ($1, $2, $3, $4, $5, $6, $7)
                       ON CONFLICT (owner, folder, message_uid) DO UPDATE
                       SET priority = $4, category = $5, confidence = $6, reason = $7, classified_at = now()
                       WHERE priority_cache.category <> 'manual'""",
                    user,
                    folder,
                    m["uid"],
                    priority,
                    category,
                    confidence,
                    reason,
                )
            await redis.incr(f"prio_ver:{user}")
        finally:
            await redis.delete(candado)
    except Exception as e:
        logger.warning(f"Clasificación en segundo plano falló: {e}")


@router.get("/priority")
async def get_priority_inbox(
    request: Request,
    folder: str = "INBOX",
    limit: int = 50,
    user: str = Depends(get_current_user),
):
    """
    Devuelve correos del folder separados por prioridad.
    Lo que no tiene clasificación se clasifica en segundo plano.
    """
    db = request.app.state.db_pool
    redis = request.app.state.redis
    await ensure_tables(db)

    # IMPORTANTE: Las contraseñas en Redis están cifradas con Fernet: usar get_user_password().
    from app.core.session import get_user_password as _get_pass
    from app.mail.clients.imap_pool import get_pooled_imap
    from app.mail.services.message_service import list_messages

    password = await _get_pass(request, user)
    login_user = await get_imap_login_user(request, user)

    async with get_pooled_imap(login_user, password) as imap:
        estado = await _estado_carpeta(imap, folder)
        version = (await redis.get(f"prio_ver:{user}")) or b"0"
        if isinstance(version, (bytes, bytearray)):
            version = version.decode()
        clave = f"prio:{user}:{folder}:{limit}"
        if estado:
            guardado = await redis.get(clave)
            if guardado:
                try:
                    g = json.loads(guardado)
                    if g.get("estado") == estado and g.get("version") == version:
                        return g["respuesta"]
                except ValueError:
                    pass
        result = await list_messages(imap, folder, page=1, per_page=limit)
        messages = result.get("messages", [])

    if not messages:
        return {"high": [], "normal": [], "low": []}

    # Clasificaciones guardadas
    uids = [m["uid"] for m in messages]
    placeholders = ", ".join(f"${i+3}" for i in range(len(uids)))
    cached = await db.fetch(
        f"SELECT message_uid, priority, category, confidence, reason FROM priority_cache "
        f"WHERE owner = $1 AND folder = $2 AND message_uid IN ({placeholders})",
        user,
        folder,
        *uids,
    )
    cache_map = {r["message_uid"]: dict(r) for r in cached}

    # Dominios de la casa: prioritarios al instante (sin IA)
    pendientes = []
    for m in messages:
        if m["uid"] in cache_map:
            continue
        if _es_dominio_prioritario(m.get("from", "")):
            await db.execute(
                """INSERT INTO priority_cache (owner, folder, message_uid, priority, category, confidence, reason)
                   VALUES ($1, $2, $3, $4, $5, $6, $7)
                   ON CONFLICT (owner, folder, message_uid) DO NOTHING""",
                user,
                folder,
                m["uid"],
                "high",
                "domain_rule",
                1.0,
                "Dominio propio - clasificado automaticamente",
            )
            cache_map[m["uid"]] = {
                "message_uid": m["uid"],
                "priority": "high",
                "category": "domain_rule",
                "confidence": 1.0,
                "reason": "Dominio propio - clasificado automáticamente",
            }
        else:
            pendientes.append(m)

    ia_caida = bool(await redis.get("prio_ia_caida"))
    if pendientes and not ia_caida:
        tarea = asyncio.create_task(_clasificar_ia(db, redis, user, folder, pendientes))
        _tareas_ia.add(tarea)
        tarea.add_done_callback(_tareas_ia.discard)

    high, normal, low = [], [], []
    for m in messages:
        cached_info = cache_map.get(m["uid"], {})
        m["priority"] = cached_info.get("priority", "normal")
        m["category"] = cached_info.get("category", "other")
        m["priority_reason"] = cached_info.get("reason", "")
        if m["priority"] == "high":
            high.append(m)
        elif m["priority"] == "low":
            low.append(m)
        else:
            normal.append(m)
    respuesta = {"high": high, "normal": normal, "low": low}

    # Se guarda si no queda nada por clasificar o si la IA está en pausa (nada va a cambiar); si
    # hay una clasificación en curso, la próxima consulta debe ver su resultado.
    if estado and (not pendientes or ia_caida):
        await redis.set(
            clave,
            json.dumps(
                {"estado": estado, "version": version, "respuesta": respuesta},
                default=str,
            ),
            ex=PRIO_TTL,
        )
    return respuesta


@router.get("/priority/dominios")
async def dominios_prioritarios(user: str = Depends(get_current_user)):
    """Dominios de la casa: su correo va siempre a «Prioritarios» (06/11/2026, pestanaPrioritarios.ts)."""
    return {
        "dominios": sorted(
            organizacion.dominios("ORG_DOMINIOS_PRIORIDAD")
            | organizacion.dominios_propios()
        )
    }


@router.post("/priority/reclassify")
async def reclassify_message(
    request: Request,
    user: str = Depends(get_current_user),
):
    """Permite al usuario reclasificar manualmente un correo."""
    body = await request.json()
    folder = body.get("folder", "INBOX")
    uid = body.get("uid")
    new_priority = body.get("priority", "normal")

    if not uid:
        raise HTTPException(status_code=400, detail="uid requerido")
    if new_priority not in ("high", "normal", "low"):
        raise HTTPException(
            status_code=400, detail="priority debe ser high, normal o low"
        )

    db = request.app.state.db_pool
    await ensure_tables(db)

    await db.execute(
        """INSERT INTO priority_cache (owner, folder, message_uid, priority, category, confidence, reason)
           VALUES ($1, $2, $3, $4, 'manual', 1.0, 'Clasificado manualmente por el usuario')
           ON CONFLICT (owner, folder, message_uid) DO UPDATE
           SET priority = $4, category = 'manual', confidence = 1.0,
               reason = 'Clasificado manualmente por el usuario', classified_at = now()""",
        user,
        folder,
        uid,
        new_priority,
    )

    await request.app.state.redis.incr(f"prio_ver:{user}")
    return {"ok": True, "uid": uid, "priority": new_priority}


@router.delete("/priority/cache")
async def clear_priority_cache(
    request: Request,
    folder: str = "INBOX",
    user: str = Depends(get_current_user),
):
    """Limpia el cache de prioridades para forzar reclasificación."""
    db = request.app.state.db_pool
    await ensure_tables(db)
    result = await db.execute(
        "DELETE FROM priority_cache WHERE owner = $1 AND folder = $2", user, folder
    )
    await request.app.state.redis.incr(f"prio_ver:{user}")
    return {"ok": True, "deleted": result.split()[-1] if result else "0"}
