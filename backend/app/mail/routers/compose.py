"""Compose router — send, drafts, upload attachments, schedule."""

import asyncio
import base64
import json
import re
from typing import Optional

import nh3
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

from app.auth.dependencies import get_current_user
from app.core.session import get_imap_login_user, get_user_password
from app.mail.clients.imap_client import get_imap_connection
from app.mail.clients.smtp_client import EmailAttachment, OutgoingEmail
from app.mail.firmas import preparar_envio
from app.mail.imagenes_cuerpo import incrustar_imagenes_data
from app.mail.schemas.messages import ComposeRequest, DraftRequest, ScheduleRequest
from app.mail.services import borrador_cadena
from app.mail.services.adjuntos_borrador import (
    adjuntos_del_borrador_anterior,
    adjuntos_desde_peticion,
)
from app.mail.services.adjuntos_seguros import rechazar_peligrosos
from app.mail.services.draft_service import delete_draft, save_draft
from app.mail.services.large_attachments import (
    SIZE_THRESHOLD,
    format_link_html,
    upload_and_share,
)
from app.mail.services.nombre_remitente import nombre_para_envio  # 06/11/2026
from app.mail.services.send_service import send_and_save
from app.security.account_protection import check_send_anomaly


async def _save_sent_recipients(db, sender: str, recipients: list[str]):
    """Auto-save recipients to sent_recipients for future autocomplete."""
    for email in recipients:
        if not email or not email.strip():
            continue
        email = email.strip().lower()
        # Extract name from "Name <email>" format
        name = ""
        if "<" in email:
            import re

            m = re.match(r'^"?([^"<]+)"?\s*<([^>]+)>', email)
            if m:
                name = m.group(1).strip()
                email = m.group(2).strip()
        try:
            await db.execute(
                """
                INSERT INTO sent_recipients (sender, recipient_email, recipient_name, last_sent_at)
                VALUES ($1, $2, $3, NOW())
                ON CONFLICT (sender, recipient_email)
                DO UPDATE SET last_sent_at = NOW(),
                    recipient_name = CASE WHEN $3 != '' THEN $3 ELSE sent_recipients.recipient_name END
            """,
                sender,
                email,
                name,
            )
        except Exception:
            pass


async def _devolver_cupo_envio(request, username: str) -> None:
    """Resta 1 a los contadores del límite cuando el envío no se concretó (05/11/2026)."""
    try:
        redis = request.app.state.redis
        for k in (
            f"send_rl:min:{username}",
            f"send_rl:hour:{username}",
            f"send_rl:day:{username}",
        ):
            if int(await redis.get(k) or 0) > 0:
                await redis.decr(k)
    except Exception:  # noqa: BLE001
        pass


async def _check_send_rate(request, username: str):
    """Rate limit email sending: 10/min, 50/hour per user."""
    redis = request.app.state.redis
    # Per-minute
    min_key = f"send_rl:min:{username}"
    min_count = await redis.incr(min_key)
    if min_count == 1:
        await redis.expire(min_key, 60)
    if min_count > 5:
        raise HTTPException(
            status_code=429, detail="Límite de envío: máximo 5 correos por minuto"
        )

    # Per-hour
    hour_key = f"send_rl:hour:{username}"
    hour_count = await redis.incr(hour_key)
    if hour_count == 1:
        await redis.expire(hour_key, 3600)
    if hour_count > 30:
        raise HTTPException(
            status_code=429, detail="Límite de envío: máximo 30 correos por hora"
        )

    # Per-day
    day_key = f"send_rl:day:{username}"
    day_count = await redis.incr(day_key)
    if day_count == 1:
        await redis.expire(day_key, 86400)
    if day_count > 200:
        raise HTTPException(
            status_code=429, detail="Límite de envío: máximo 200 correos por día"
        )


router = APIRouter(prefix="/api/mail", tags=["mail-compose"])


@router.post("/send")
async def send(
    request: Request,
    body: ComposeRequest,
    username: str = Depends(get_current_user),
):
    from app.mail.services.tramos_envio import Tramos

    _tr = Tramos(username)
    password = await get_user_password(request, username)
    await _check_send_rate(request, username)

    # ── Detección de envío masivo anómalo (protección anti-compromiso) ──
    all_rcpts = list(body.to or []) + list(body.cc or []) + list(body.bcc or [])
    anomaly = await check_send_anomaly(request.app.state.redis, username, all_rcpts)
    if not anomaly["allowed"]:
        # Respuesta automatica a incidentes (AIR): registrar alerta y, si esta
        # activado en el panel de amenazas, deshabilitar el buzon comprometido.
        try:
            _adb = request.app.state.db_pool
            await _adb.execute(
                "INSERT INTO fraud_alerts (alert_type, severity, username, description, details, status) "
                "VALUES ('mass_send','high',$1,$2,$3::jsonb,'open')",
                username,
                anomaly.get("reason", "Envio masivo anomalo"),
                json.dumps({"recipients": len(all_rcpts)}),
            )
            _tc = await _adb.fetchrow(
                "SELECT auto_disable_on_compromise FROM threat_config WHERE id = 1"
            )
            if _tc and _tc["auto_disable_on_compromise"]:
                await _adb.execute(
                    "UPDATE mailbox SET active = false, modified = now() WHERE username = $1",
                    username,
                )
                await _adb.execute(
                    "INSERT INTO threat_actions (action, target, detail, actor, auto) "
                    "VALUES ('disable_mailbox',$1,$2,'sistema',true)",
                    username,
                    "Auto-deshabilitado por envio masivo anomalo",
                )
        except Exception:
            pass
        raise HTTPException(status_code=429, detail=anomaly["reason"])

    _tr.marca("limites")
    # -- DLP: prevencion de fuga de datos sensibles (salientes) --
    from app.dlp import policy as dlp_policy
    from app.dlp import service as dlp_service

    _dlp_db = request.app.state.db_pool
    _dlp = await dlp_service.scan(_dlp_db, body.subject, body.text_body, body.html_body)
    if _dlp["findings"]:
        _dlp = await dlp_policy.decide(
            _dlp_db,
            _dlp,
            all_rcpts,
            await dlp_policy.is_admin(_dlp_db, username),
            sender=username,
        )
        _ext = bool(_dlp.get("external"))
        _ovr = bool(getattr(body, "dlp_override", False))
        _reason = (getattr(body, "dlp_reason", None) or "").strip()[:300]
        if _dlp["action"] == "block":
            # Solo un administrador puede forzar el envio a externos, y con motivo.
            if not (_ovr and _dlp.get("can_override") and _reason):
                await dlp_service.log_violation(
                    _dlp_db,
                    username,
                    all_rcpts,
                    body.subject,
                    _dlp["findings"],
                    "block",
                    False,
                    None,
                    _ext,
                )
                raise HTTPException(
                    status_code=422,
                    detail={
                        "dlp_blocked": True,
                        "findings": _dlp["findings"],
                        "external": _dlp.get("external", []),
                        "can_override": bool(_dlp.get("can_override")),
                    },
                )
        await dlp_service.log_violation(
            _dlp_db,
            username,
            all_rcpts,
            body.subject,
            _dlp["findings"],
            _dlp["action"],
            _ovr,
            _reason or None,
            _ext,
        )

    _tr.marca("dlp_cuerpo")
    # -- Communication Compliance: monitoreo segun politicas (no bloquea) --
    try:
        from app.comm_compliance import service as cc_service

        await cc_service.scan(
            request.app.state.db_pool,
            username,
            "outbound",
            all_rcpts,
            body.subject,
            body.text_body,
            body.html_body,
        )
    except Exception:
        pass

    _tr.marca("cumplimiento")
    # -- Etiqueta de sensibilidad: control de salida (B) + marca visible (A) --
    from app.mail import sensitivity as _sens

    _label = _sens.normalize(getattr(body, "sensitivity", ""))
    if _label and _sens.blocks_external(_label):
        _sx = await dlp_policy.external_recipients(_dlp_db, all_rcpts)
        if _sx:
            _sovr = bool(getattr(body, "dlp_override", False))
            _sreason = (getattr(body, "dlp_reason", None) or "").strip()
            _scan_ovr = await dlp_policy.is_admin(_dlp_db, username)
            if not (_sovr and _scan_ovr and _sreason):
                raise HTTPException(
                    status_code=422,
                    detail={
                        "sensitivity_blocked": True,
                        "label": _label,
                        "external": _sx,
                        "can_override": _scan_ovr,
                    },
                )
    if _label:
        body.html_body = _sens.banner_html(_label) + (body.html_body or "")

    login_user = await get_imap_login_user(request, username)
    imap = await get_imap_connection(login_user, password)
    _tr.marca("buzon")
    try:
        # Nombre del remitente: el de sus preferencias o, si no lo puso, el de su buzón (06/11/2026)
        db = request.app.state.db_pool
        display_name = await nombre_para_envio(db, username)

        # Remitente elegido (cuenta delegada, alias o identidad): validado aquí igual que
        # lo hará Postfix. Si es una cuenta delegada, la copia va a SU Enviados.
        from app.mail.services.remitente_autorizado import resolver_remitente

        from_addr, display_name, imap_remitente, password_envio = (
            await resolver_remitente(db, username, body.from_email, display_name)
        )

        _tr.marca("remitente")
        # Tipos de archivo que nunca salen (ejecutables, scripts, .dat...)
        rechazar_peligrosos(a.filename for a in (body.attachments or []))
        # Decodificar adjuntos base64 — los grandes van al Almacén (Drive)
        attachments = []
        large_links_html = []
        _alm_token = request.cookies.get("access_token")
        if body.attachments:
            for att in body.attachments:
                _b64 = att.content_b64 or ""
                # Quitar un posible prefijo data-URL ("data:...;base64,")
                if _b64[:5] == "data:" and "base64," in _b64[:128]:
                    _b64 = _b64.split("base64,", 1)[1]
                try:
                    content = base64.b64decode(_b64)
                except Exception:
                    content = b""
                # GARANTIA DE INTEGRIDAD (03/12/2026, incidente adjuntos a 0 bytes):
                # nunca enviar un adjunto vacio/corrupto en silencio. Si un adjunto NO
                # inline llega vacio o infimo, se CANCELA el envio (nada sale).
                if not (att.is_inline or False) and len(content) < 64:
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            "El adjunto \u00ab"
                            + str(att.filename)
                            + "\u00bb lleg\u00f3 "
                            "incompleto o vac\u00edo ("
                            + str(len(content))
                            + " bytes): NO se "
                            "envi\u00f3 el correo. Vuelva a adjuntarlo y reenv\u00ede."
                        ),
                    )
                if len(content) >= SIZE_THRESHOLD and not (att.is_inline or False):
                    # Subir al Almacén y obtener el enlace de descarga
                    share_url = await upload_and_share(
                        _alm_token,
                        att.filename,
                        content,
                        cuenta=getattr(request.state, "cuenta_activa", None),
                    )
                    if share_url:
                        large_links_html.append(
                            format_link_html(att.filename, len(content), share_url)
                        )
                        continue  # skip inline attachment
                attachments.append(
                    {
                        "filename": att.filename,
                        "content": content,
                        "content_type": att.content_type or "application/octet-stream",
                        "is_inline": att.is_inline or False,
                        "cid": att.cid or "",
                    }
                )
        # Adjuntar los enlaces del Almacén al cuerpo HTML
        if large_links_html:
            links_block = "<br>".join(large_links_html)
            body.html_body = (body.html_body or "") + "<br>" + links_block

        _tr.marca("adjuntos")
        # Firma normalizada y con sus imágenes incrustadas (cid); citado con tamaño acotado
        body.html_body, _inline_firma, _ = await asyncio.to_thread(
            preparar_envio, body.html_body or ""
        )
        attachments.extend(_inline_firma)

        _tr.marca("firma")
        # -- DLP Nivel 2: datos sensibles DENTRO de los adjuntos (fail-open) --
        if attachments and (await dlp_service.get_config(_dlp_db)).get(
            "scan_attachments", True
        ):
            try:
                from app.dlp import attachments as dlp_att

                _txt, _unins = await asyncio.to_thread(dlp_att.extract_all, attachments)
                _d2 = (
                    await dlp_service.scan(_dlp_db, "", _txt, "")
                    if _txt
                    else {"findings": [], "action": "allow"}
                )
                for _f in _d2["findings"]:
                    _f["label"] = _f["label"] + " (en adjunto)"
                if _unins:
                    _d2["findings"].append(
                        {
                            "type": "adjunto",
                            "label": "Adjunto no inspeccionable: "
                            + "; ".join(_unins[:5]),
                            "sample": "",
                            "count": len(_unins),
                            "action": "warn",
                        }
                    )
                if _d2["findings"]:
                    _d2["action"] = max(
                        (f["action"] for f in _d2["findings"]),
                        key=lambda a: {
                            "allow": 0,
                            "audit": 1,
                            "warn": 2,
                            "block": 3,
                        }.get(a, 0),
                    )
                    _d2 = await dlp_policy.decide(
                        _dlp_db,
                        _d2,
                        all_rcpts,
                        await dlp_policy.is_admin(_dlp_db, username),
                        sender=username,
                    )
                    _ext2 = bool(_d2.get("external"))
                    _ovr2 = bool(getattr(body, "dlp_override", False))
                    _reason2 = (getattr(body, "dlp_reason", None) or "").strip()[:300]
                    if _d2["action"] == "block" and not (
                        _ovr2 and _d2.get("can_override") and _reason2
                    ):
                        await dlp_service.log_violation(
                            _dlp_db,
                            username,
                            all_rcpts,
                            body.subject,
                            _d2["findings"],
                            "block",
                            False,
                            None,
                            _ext2,
                        )
                        raise HTTPException(
                            status_code=422,
                            detail={
                                "dlp_blocked": True,
                                "findings": _d2["findings"],
                                "external": _d2.get("external", []),
                                "can_override": bool(_d2.get("can_override")),
                            },
                        )
                    await dlp_service.log_violation(
                        _dlp_db,
                        username,
                        all_rcpts,
                        body.subject,
                        _d2["findings"],
                        _d2["action"],
                        _ovr2,
                        _reason2 or None,
                        _ext2,
                    )
            except HTTPException:
                raise
            except Exception:
                pass

        _tr.marca("dlp_adjuntos")
        # Anti-malware de adjuntos salientes (safeattach: ClamAV + oletools + file-type).
        # Decision de diseno (no es hallazgo): fail-open. Un motor caido no detiene el correo
        # institucional; solo bloquea con veredicto malicioso y enforce. Ver docs/REVISIONES-DE-SEGURIDAD.md.
        # Escanea y registra; bloquea solo si es malicioso Y enforce. Fail-open.
        if attachments:
            try:
                _sa = await db.fetchrow(
                    "SELECT enabled, enforce FROM safeattach_config WHERE id=1"
                )
                if _sa and _sa["enabled"]:
                    import json as _json

                    from app.mail.services.adjuntos_ya_analizados import (
                        analizar_con_memoria,
                    )
                    from app.security.router import deep_scan_attachment

                    # Lo que ya salió limpio (aquí o en el filtro de Postfix) no se analiza otra vez.
                    _redis_adj = getattr(request.app.state, "redis", None)
                    for _a in attachments:
                        _scan = await analizar_con_memoria(
                            _redis_adj,
                            _a["content"],
                            _a["filename"],
                            _a["content_type"],
                            deep_scan_attachment,
                        )
                        if _scan["result"] in ("malicious", "suspicious"):
                            try:
                                await db.execute(
                                    """INSERT INTO attachment_scans
                                       (message_id, filename, content_type, size, scan_result, threats_found, scan_details)
                                       VALUES ($1,$2,$3,$4,$5,$6::jsonb,$7::jsonb)""",
                                    f"outbound:{username}",
                                    _a["filename"],
                                    _a["content_type"],
                                    len(_a["content"]),
                                    _scan["result"],
                                    _json.dumps(_scan["threats"]),
                                    _json.dumps(_scan["details"]),
                                )
                            except Exception:
                                pass
                        if (
                            _scan["result"] == "malicious"
                            and _sa["enforce"]
                            and not getattr(body, "dlp_override", False)
                        ):
                            raise HTTPException(
                                status_code=422,
                                detail={
                                    "attachment_blocked": True,
                                    "filename": _a["filename"],
                                    "threats": _scan["threats"],
                                },
                            )
            except HTTPException:
                raise
            except Exception:
                pass  # fail-open: el escaner no debe romper el envio
        _tr.marca("antimalware")
        _tr.datos(
            dest=len(all_rcpts),
            adjuntos=len(attachments),
            kb=sum(len(a.get("content") or b"") for a in attachments) // 1024,
        )
        try:
            result = await send_and_save(
                imap=imap_remitente or imap,
                password=password_envio or password,
                from_addr=from_addr,
                to=body.to,
                subject=body.subject,
                text_body=body.text_body,
                html_body=body.html_body,
                cc=body.cc,
                bcc=body.bcc,
                in_reply_to=body.in_reply_to,
                references=body.references,
                # El UID que trae la ventana puede ser de un guardado anterior: se borra el vigente.
                draft_uid=await borrador_cadena.vigente(
                    request.app.state.redis, username, body.draft_uid
                ),
                display_name=display_name,
                db=db,
                attachments=attachments,
                request_read_receipt=body.request_read_receipt,
                request_delivery_receipt=body.request_delivery_receipt,
                importance=body.importance,
                tramos=_tr,
            )
        except Exception as smtp_err:
            _tr.datos(error=type(smtp_err).__name__)
            import logging

            logging.getLogger("compose").error(
                f"Send failed for {username}: {smtp_err}"
            )
            # Un envío fallido no consume cupo del límite (05/11/2026): antes cada reintento contaba.
            await _devolver_cupo_envio(request, username)
            if "authentication" in str(smtp_err).lower():
                raise HTTPException(
                    status_code=401,
                    detail="Sesión SMTP expirada. Cierra sesión y vuelve a iniciar.",
                )
            from app.mail.services import envio_tardio

            if envio_tardio.es_tiempo_agotado(smtp_err):
                # El correo casi seguro ya está en cola de Postfix (05/11/2026): avisar, no «error» a secas.
                raise HTTPException(
                    status_code=envio_tardio.CODIGO, detail=envio_tardio.MENSAJE
                )
            from app.mail.services import rechazo_smtp

            # Rechazo DEFINITIVO del servidor de correo (5xx: política de datos, destinatario inválido…):
            # 422, no 500, para que la cola de salida no lo reintente cada minuto (05/11/2026, caso Jessica
            # Aroca: 48 reintentos de un correo bloqueado por DLP agotaron el límite y llenaron Borradores).
            definitivo = rechazo_smtp.mensaje_definitivo(smtp_err)
            if definitivo:
                raise HTTPException(status_code=422, detail=definitivo)
            raise HTTPException(
                status_code=500, detail=f"Error al enviar: {str(smtp_err)[:200]}"
            )

        # Auto-save all recipients for future autocomplete
        all_recipients = list(body.to or [])
        if body.cc:
            all_recipients.extend(body.cc)
        if body.bcc:
            all_recipients.extend(body.bcc)
        await _save_sent_recipients(db, username, all_recipients)

        return result
    finally:
        _tr.cerrar()
        for _c in (imap, locals().get("imap_remitente")):
            try:
                if _c is not None:
                    await _c.logout()
            except Exception:
                pass


@router.post("/send-multipart")
async def send_multipart(
    request: Request,
    to: str = Form(...),
    subject: str = Form(""),
    html_body: str = Form(""),
    text_body: str = Form(""),
    cc: str = Form(""),
    bcc: str = Form(""),
    in_reply_to: str = Form(""),
    references: str = Form(""),
    draft_uid: Optional[int] = Form(None),
    files: list[UploadFile] = File(default=[]),
    username: str = Depends(get_current_user),
):
    """Alternative multipart/form-data endpoint for large attachments."""
    password = await get_user_password(request, username)
    await _check_send_rate(request, username)

    # Parse recipients from form parameters
    to_list = [s.strip() for s in to.split(",") if s.strip()]
    cc_list = [s.strip() for s in cc.split(",") if s.strip()] if cc else []
    bcc_list = [s.strip() for s in bcc.split(",") if s.strip()] if bcc else []

    # ── Detección de envío masivo anómalo (protección anti-compromiso) ──
    all_rcpts = to_list + cc_list + bcc_list
    anomaly = await check_send_anomaly(request.app.state.redis, username, all_rcpts)
    if not anomaly["allowed"]:
        raise HTTPException(status_code=429, detail=anomaly["reason"])

    login_user = await get_imap_login_user(request, username)
    imap = await get_imap_connection(login_user, password)
    try:
        db = request.app.state.db_pool
        display_name = await nombre_para_envio(db, username)  # 06/11/2026

        attachments = []
        html_body, _inline_firma, _ = await asyncio.to_thread(
            preparar_envio, html_body or ""
        )
        attachments.extend(_inline_firma)
        for f in files:
            content = await f.read()
            attachments.append(
                {
                    "filename": f.filename or "attachment",
                    "content": content,
                    "content_type": f.content_type or "application/octet-stream",
                    "is_inline": False,
                    "cid": "",
                }
            )

        result = await send_and_save(
            imap=imap,
            password=password,
            from_addr=username,
            to=to_list,
            subject=subject,
            text_body=text_body,
            html_body=html_body,
            cc=cc_list,
            bcc=bcc_list,
            in_reply_to=in_reply_to,
            references=references,
            draft_uid=await borrador_cadena.vigente(
                request.app.state.redis, username, draft_uid
            ),
            display_name=display_name,
            attachments=attachments,
        )

        # Auto-save all recipients for future autocomplete
        all_recipients = to_list + cc_list + bcc_list
        await _save_sent_recipients(db, username, all_recipients)

        return result
    finally:
        try:
            await imap.logout()
        except Exception:
            pass


@router.post("/drafts")
async def create_draft(
    request: Request,
    body: DraftRequest,
    username: str = Depends(get_current_user),
):
    password = await get_user_password(request, username)

    login_user = await get_imap_login_user(request, username)
    imap = await get_imap_connection(login_user, password)
    redis = request.app.state.redis
    marca = borrador_cadena.huella(body.subject, body.to, body.in_reply_to)
    try:
        rechazar_peligrosos(a.filename for a in body.attachments)
        adjuntos = adjuntos_desde_peticion(body.attachments)
        async with borrador_cadena.candado(redis, username):
            # El UID que llega puede ser viejo (otro guardado lo reemplazó) o faltar (dos guardados
            # «nuevos» casi a la vez): se usa el vigente para no dejar dos borradores iguales.
            if body.existing_draft_uid:
                uid_previo = await borrador_cadena.vigente(
                    redis, username, body.existing_draft_uid
                )
            else:
                uid_previo = await borrador_cadena.recien_creado(redis, username, marca)
            if not adjuntos and body.mantener_adjuntos and uid_previo:
                adjuntos = await adjuntos_del_borrador_anterior(imap, uid_previo)
            # Imágenes pegadas o citadas (data:) como partes cid, igual que al enviar (18/12/2026):
            # guardadas como data:, al reabrir el borrador el saneado les quitaba el src y el
            # correo salía con huecos (reenvíos de tablas pegadas de Tesorería, 16/12/2026).
            html_borrador, _pegadas = incrustar_imagenes_data(body.html_body or "")
            adjuntos = list(adjuntos) + [EmailAttachment(**p) for p in _pegadas]
            email_data = OutgoingEmail(
                from_addr=username,
                to=body.to,
                subject=body.subject,
                text_body=body.text_body,
                html_body=html_borrador,
                cc=body.cc or [],
                bcc=body.bcc or [],
                in_reply_to=body.in_reply_to,
                references=body.references,
                attachments=adjuntos,
            )
            new_uid = await save_draft(imap, email_data, uid_previo)
            await borrador_cadena.anotar(
                redis, username, marca, new_uid, uid_previo, body.existing_draft_uid
            )
            return {"status": "saved", "draft_uid": new_uid}
    finally:
        try:
            await imap.logout()
        except Exception:
            pass


@router.delete("/drafts/{uid}")
async def remove_draft(
    uid: int,
    request: Request,
    username: str = Depends(get_current_user),
):
    password = await get_user_password(request, username)

    login_user = await get_imap_login_user(request, username)
    imap = await get_imap_connection(login_user, password)
    try:
        ok = await delete_draft(imap, uid)
        if not ok:
            from fastapi import HTTPException

            raise HTTPException(status_code=400, detail="Failed to delete draft")
        return {"status": "deleted"}
    finally:
        try:
            await imap.logout()
        except Exception:
            pass


# -- Scheduled emails ----------------------------------------------------------


async def _ensure_scheduled_table(db):
    # Tabla creada por migrations/init_tables.sql (Fase 3)
    # scheduled_emails
    pass


@router.post("/schedule")
async def schedule_send(
    request: Request,
    body: ScheduleRequest,
    username: str = Depends(get_current_user),
):
    """Schedule an email for future sending."""
    db = request.app.state.db_pool
    await _ensure_scheduled_table(db)

    from datetime import datetime as _dt

    try:
        sched_dt = _dt.fromisoformat(body.scheduled_at.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(
            status_code=400, detail="Fecha de envío programado inválida (use ISO 8601)"
        )

    row = await db.fetchrow(
        """
        INSERT INTO scheduled_emails
            (username, to_list, cc_list, bcc_list, subject, html_body, text_body,
             in_reply_to, "references", scheduled_at, status,
             request_read_receipt, request_delivery_receipt, importance)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::timestamptz, 'pending', $11, $12, $13)
        RETURNING id, scheduled_at
    """,
        username,
        json.dumps(body.to),
        json.dumps(body.cc or []),
        json.dumps(body.bcc or []),
        body.subject,
        body.html_body,
        body.text_body or "",
        body.in_reply_to or "",
        body.references or "",
        sched_dt,
        body.request_read_receipt,
        body.request_delivery_receipt,
        body.importance,
    )

    return {
        "status": "scheduled",
        "id": row["id"],
        "scheduled_at": str(row["scheduled_at"]),
    }


@router.get("/scheduled")
async def list_scheduled(
    request: Request,
    username: str = Depends(get_current_user),
):
    """List pending scheduled emails for current user."""
    db = request.app.state.db_pool
    await _ensure_scheduled_table(db)

    rows = await db.fetch(
        """
        SELECT id, to_list, cc_list, bcc_list, subject, scheduled_at, status, created_at
        FROM scheduled_emails
        WHERE username = $1 AND status = 'pending'
        ORDER BY scheduled_at ASC
    """,
        username,
    )

    return [
        {
            "id": r["id"],
            "to": (
                json.loads(r["to_list"])
                if isinstance(r["to_list"], str)
                else r["to_list"]
            ),
            "cc": (
                json.loads(r["cc_list"])
                if isinstance(r["cc_list"], str)
                else r["cc_list"]
            ),
            "bcc": (
                json.loads(r["bcc_list"])
                if isinstance(r["bcc_list"], str)
                else r["bcc_list"]
            ),
            "subject": r["subject"],
            "scheduled_at": str(r["scheduled_at"]),
            "status": r["status"],
            "created_at": str(r["created_at"]),
        }
        for r in rows
    ]


@router.delete("/scheduled/{email_id}")
async def cancel_scheduled(
    email_id: int,
    request: Request,
    username: str = Depends(get_current_user),
):
    """Cancel a scheduled email."""
    db = request.app.state.db_pool
    await _ensure_scheduled_table(db)

    result = await db.execute(
        """
        UPDATE scheduled_emails SET status = 'cancelled'
        WHERE id = $1 AND username = $2 AND status = 'pending'
    """,
        email_id,
        username,
    )

    if result == "UPDATE 0":
        raise HTTPException(
            status_code=404, detail="Scheduled email not found or already sent"
        )

    return {"status": "cancelled", "id": email_id}


# -- Email Templates -----------------------------------------------------------

from pydantic import BaseModel, field_validator


class TemplateCreate(BaseModel):
    name: str
    subject: str = ""
    html_body: str = ""
    category: str = ""

    @field_validator("subject", mode="before")
    @classmethod
    def strip_html_subject(cls, v):
        # Strip ALL HTML from subject
        return re.sub(r"<[^>]+>", "", v).strip() if v else ""

    @field_validator("html_body", mode="before")
    @classmethod
    def sanitize_body(cls, v):
        if not v:
            return ""
        return nh3.clean(
            v,
            tags={
                "p",
                "br",
                "strong",
                "em",
                "u",
                "s",
                "a",
                "ul",
                "ol",
                "li",
                "h1",
                "h2",
                "h3",
                "h4",
                "blockquote",
                "img",
                "table",
                "tr",
                "td",
                "th",
                "thead",
                "tbody",
                "span",
                "div",
                "sub",
                "sup",
                "hr",
            },
            attributes={
                "a": {"href", "title", "target"},
                "img": {"src", "alt", "width", "height"},
                "td": {"colspan", "rowspan"},
                "th": {"colspan", "rowspan"},
            },
            url_schemes={"http", "https", "mailto"},
        )

    @field_validator("name", "category", mode="before")
    @classmethod
    def strip_html_text(cls, v):
        return re.sub(r"<[^>]+>", "", v).strip() if v else ""


async def _ensure_templates_table(db):
    # Tabla creada por migrations/init_tables.sql (Fase 3)
    # email_templates + índice
    # Seed de defaults se mantiene:
    # Seed default templates if none exist for __default__
    count = await db.fetchval(
        "SELECT COUNT(*) FROM email_templates WHERE owner = '__default__'"
    )
    if count == 0:
        defaults = [
            (
                "Solicitud de información",
                "Solicitud de información",
                """<p>Estimado/a <strong>[NOMBRE]</strong>,</p>

<p>Reciba un cordial saludo de parte de <strong>la organización</strong>.</p>
<p>Por medio de la presente, me permito solicitar información sobre <strong>[TEMA]</strong>, con el fin de dar seguimiento a las actividades programadas.</p>
<p>Agradezco de antemano su pronta respuesta y quedo atento/a a cualquier indicación adicional.</p>
<p>Atentamente,</p>
<p><br></p>""",
                "General",
            ),
            (
                "Confirmación de recepción",
                "Confirmación de recepción",
                """<p>Estimado/a <strong>[NOMBRE]</strong>,</p>
<p>Por medio del presente correo, confirmo la recepción de la documentación/información referente a <strong>[TEMA]</strong>, enviada con fecha <strong>[FECHA]</strong>.</p>
<p>En caso de requerir información adicional, no dude en contactarnos.</p>
<p>Agradezco su atención y quedo a su disposición.</p>
<p>Atentamente,</p>
<p><br></p>""",
                "General",
            ),
            (
                "Convocatoria a reunión",
                "Convocatoria a reunión",
                """<p>Estimado/a <strong>[NOMBRE]</strong>,</p>
<p>Reciba un cordial saludo. Me permito convocarle a una reunión de trabajo con los siguientes detalles:</p>
<ul>
<li><strong>Tema:</strong> [TEMA]</li>
<li><strong>Fecha:</strong> [FECHA]</li>
<li><strong>Hora:</strong> [HORA]</li>
<li><strong>Lugar/Enlace:</strong> [LUGAR]</li>
</ul>
<p>Su presencia y participación son de suma importancia para el avance de las actividades planificadas.</p>
<p>Agradezco confirmar su asistencia a la brevedad posible.</p>
<p>Atentamente,</p>
<p><br></p>""",
                "Reuniones",
            ),
        ]
        for name, subject, html_body, category in defaults:
            await db.execute(
                """INSERT INTO email_templates (owner, name, subject, html_body, category)
                   VALUES ('__default__', $1, $2, $3, $4)""",
                name,
                subject,
                html_body,
                category,
            )


@router.get("/templates")
async def list_templates(
    request: Request,
    username: str = Depends(get_current_user),
):
    """List templates for current user (own + defaults)."""
    db = request.app.state.db_pool
    await _ensure_templates_table(db)

    rows = await db.fetch(
        """
        SELECT id, owner, name, category, subject, html_body, created_at
        FROM email_templates
        WHERE owner = $1 OR owner = '__default__'
        ORDER BY
            CASE WHEN owner = '__default__' THEN 1 ELSE 0 END,
            created_at DESC
    """,
        username,
    )

    return [
        {
            "id": r["id"],
            "name": r["name"],
            "category": r["category"],
            "subject": r["subject"],
            "html_body": r["html_body"],
            "is_default": r["owner"] == "__default__",
            "created_at": str(r["created_at"]),
        }
        for r in rows
    ]


@router.post("/templates")
async def create_template(
    request: Request,
    body: TemplateCreate,
    username: str = Depends(get_current_user),
):
    """Create a new email template for the current user."""
    db = request.app.state.db_pool
    await _ensure_templates_table(db)

    row = await db.fetchrow(
        """
        INSERT INTO email_templates (owner, name, subject, html_body, category)
        VALUES ($1, $2, $3, $4, $5)
        RETURNING id, created_at
    """,
        username,
        body.name,
        body.subject,
        body.html_body,
        body.category,
    )

    return {
        "status": "created",
        "id": row["id"],
        "created_at": str(row["created_at"]),
    }


@router.delete("/templates/{template_id}")
async def delete_template(
    template_id: int,
    request: Request,
    username: str = Depends(get_current_user),
):
    """Delete a user-owned template (cannot delete defaults)."""
    db = request.app.state.db_pool
    await _ensure_templates_table(db)

    result = await db.execute(
        """
        DELETE FROM email_templates
        WHERE id = $1 AND owner = $2
    """,
        template_id,
        username,
    )

    if result == "DELETE 0":
        raise HTTPException(
            status_code=404, detail="Plantilla no encontrada o es predeterminada"
        )

    return {"status": "deleted", "id": template_id}
