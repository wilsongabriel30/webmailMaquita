#!/opt/maquita-webmail/backend/venv/bin/python
"""Milter de Maquita — Fase 1 (DLP saliente) + Fase 2 (Safe Links entrante).

SALIENTE (remitente local): inspecciona y, si detecta datos sensibles, agrega la
cabecera X-DLP-Alert y lo registra. NO modifica el cuerpo. Solo visibilidad.

ENTRANTE (remitente externo, destinatario local): si el interruptor del panel
(safelinks_config.milter_inbound_enabled) está ENCENDIDO, reescribe los enlaces
<a href> a la pasarela de Safe Links para que TODOS los clientes (Outlook, móvil,
etc.) tengan protección al hacer clic. El reescritor valida el resultado parte
por parte; si algo no cuadra, deja el correo INTACTO.

Diseño FAIL-OPEN en todo: ante cualquier error -> el correo se entrega intacto.
NUNCA rechaza, NUNCA retiene, NUNCA corrompe.
"""
from __future__ import annotations
import asyncio
import json
import os
import re
import sys
import time
import logging
import uuid
from email import message_from_bytes

sys.path.insert(0, "/opt/maquita-webmail/backend")
sys.path.insert(0, "/opt/maquita-webmail/milter")

import asyncpg  # noqa: E402
from purepythonmilter import (  # noqa: E402
    PurePythonMilter, Continue, AppendHeader, ReplaceBodyChunk, RejectWithCode,
)
from purepythonmilter.api.models import connection_id_context  # noqa: E402

# 06/11/2026: purepythonmilter 0.0.1 marca «manipulaciones enviadas» por CONEXIÓN y nunca lo reinicia,
# y tampoco vacía la lista de manipulaciones pendientes. Postfix reutiliza la conexión del milter para
# varios mensajes de una misma sesión SMTP: del segundo mensaje en adelante se ignoraban las cabeceras
# y reescrituras nuevas (1.300-2.700 avisos/día «Adding manipulations after End of Message callback»)
# y se reenviaban las del primero. Se reinicia el estado en cada MAIL FROM.
from purepythonmilter.server import session as _ppm_session  # noqa: E402
_ppm_commands = _ppm_session.commands  # el módulo de comandos que ya usa la sesión

_handle_original = _ppm_session.MtaMilterSession.handle_command_in_app


async def _handle_reiniciando_por_mensaje(self, command):
    if isinstance(command, _ppm_commands.MailFrom):
        self._manipulations_sent = False
        self._pending_manipulations.clear()
    return await _handle_original(self, command)


_ppm_session.MtaMilterSession.handle_command_in_app = _handle_reiniciando_por_mensaje
from app.dlp import detectors  # noqa: E402
from app.safelinks import inbound_rewriter  # noqa: E402

from app import organizacion  # noqa: E402
import cuerpo_trozos  # noqa: E402  (05/11/2026: cuerpo reescrito en trozos de 64 KB)
import cuerpo_analisis  # noqa: E402  (13/12/2026: cuerpo completo para analizar, leído una vez)
import tiempo_analisis  # noqa: E402  (05/11/2026: presupuesto de tiempo por mensaje)

# Respaldo si la base no responde: ORG_DOMINIOS_ENLACES o todos los dominios propios.
LOCAL_DOMAINS = set(organizacion.dominios("ORG_DOMINIOS_ENLACES"))
MAX_BODY = 12_000_000   # cuerpos mayores no se reescriben (se entregan intactos)

log = logging.getLogger("maquita_milter")

# Cola de evidencia diferida de cuarentena: si el INSERT en la BD falla, se guarda
# un marcador JSON (atomico) con TODO lo necesario para reinsertarlo luego. Ruta
# configurable por env para replicas.
COLA_CUARENTENA = os.getenv("MILTER_COLA_CUARENTENA", "/var/lib/maquita-admin/cola-cuarentena")


def _encolar_cuarentena(mid, filename, content_type, size, reason):
    """Escribe atomicamente (temp+rename) un marcador JSON de evidencia diferida.
    No usa la BD (que es justo la que fallo). Best-effort: si el disco tambien falla,
    al menos queda el log ERROR."""
    try:
        os.makedirs(COLA_CUARENTENA, exist_ok=True)
        registro = {
            "message_id": mid, "filename": filename, "content_type": content_type,
            "size": size, "reason": reason, "scan_result": "quarantined", "ts": time.time(),
        }
        final = os.path.join(COLA_CUARENTENA, "%d-%s.json" % (int(time.time()), uuid.uuid4().hex))
        tmp = final + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(registro, fh, ensure_ascii=False)
        os.replace(tmp, final)
    except Exception as _e:
        log.error("MAQ_QUARANTINE_QUEUE_FAIL no se pudo encolar el marcador: %r", _e)

# Caché del interruptor del panel (evita consultar la BD en cada correo)
_toggle = {"val": False, "ts": 0.0}
_phish = {"mode": "off", "ext": False, "ts": 0.0}
_domains_cache = {"val": None, "ts": 0.0}


async def _local_domains(pool) -> set:
    """Dominios locales desde la tabla 'domain', cacheados 60s. Fallback al set fijo."""
    now = time.monotonic()
    if _domains_cache["val"] is not None and now - _domains_cache["ts"] < 60:
        return _domains_cache["val"]
    try:
        rows = await pool.fetch("SELECT domain FROM domain")
        vals = {(r["domain"] or "").lower() for r in rows if r["domain"]}
        if vals:
            _domains_cache["val"] = vals
    except Exception as _e:
        if _domains_cache["val"] is None:
            log.error("Dominios locales: fallo la PRIMERA carga desde la BD; uso el set fijo. "
                      "Sin lista real, interno/externo puede clasificarse mal: %r", _e)
        else:
            log.warning("Dominios locales: no se pudo refrescar; conservo la ultima lista: %r", _e)
    if _domains_cache["val"] is None:
        _domains_cache["val"] = set(LOCAL_DOMAINS)
    _domains_cache["ts"] = now
    return _domains_cache["val"]


_attach = {"on": False, "ts": 0.0}


async def _attach_scan_enabled(pool) -> bool:
    now = time.monotonic()
    if now - _attach["ts"] < 20:
        return _attach["on"]
    try:
        row = await pool.fetchrow("SELECT milter_attach_scan FROM safeattach_config WHERE id = 1")
        _attach["on"] = bool(row and row["milter_attach_scan"])
    except Exception:
        _attach["on"] = False
    _attach["ts"] = now
    return _attach["on"]


async def _inbound_attachments(st, pool) -> list:
    """Detecta adjuntos Office con macros -> cabecera X-Macro-Attachment. Fail-open."""
    try:
        if not await _attach_scan_enabled(pool):
            return []
        if any(n.lower() == "x-macro-attachment" for n, _ in st["headers"]):
            return []   # ya analizado (reinyeccion del content_filter)
        from app.security import cdr
        raw = _reconstruct(st["headers"], bytes(st["body"]))
        msg = message_from_bytes(raw)
        found = []
        for part in msg.walk():
            fn = part.get_filename()
            if not fn:
                continue
            payload = part.get_payload(decode=True) or b""
            if not payload or len(payload) > 8_000_000:
                continue
            if cdr.is_ooxml(fn, payload) and cdr.has_macros(payload, fn):
                found.append(fn)
        if found:
            return [AppendHeader(headername="X-Macro-Attachment",
                                 headertext="adjuntos con macros: " + ", ".join(found[:5]))]
        return []
    except Exception:
        return []


def _load_env_keys() -> None:
    """Carga claves del .env del webmail al entorno (el servicio milter no usa
    EnvironmentFile). Necesario para que el clasificador alcance el gateway."""
    keys = ("OLLAMA_URL", "IA_API_KEY", "PHISH_CLASSIFIER_KIND",
            "PHISH_CLASSIFIER_MODEL", "PHISH_CLASSIFIER_TIMEOUT")
    try:
        for line in open("/opt/maquita-webmail/backend/.env"):
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k in keys and k not in os.environ:
                os.environ[k] = v
    except Exception as _e:
        log.warning("No se pudo sembrar variables desde el .env: %r", _e)

_state: dict = {}
_pool = None
_pool_lock = asyncio.Lock()


def _dsn() -> str:
    try:
        for line in open("/opt/maquita-webmail/backend/.env"):
            if line.startswith("DATABASE_URL="):
                return line.split("=", 1)[1].strip()
    except Exception as _e:
        log.warning("No se pudo leer DATABASE_URL del .env, uso el entorno: %r", _e)
    return os.getenv("DATABASE_URL", "")


async def _get_pool():
    global _pool
    if _pool is None:
        async with _pool_lock:
            if _pool is None:
                _pool = await asyncpg.create_pool(_dsn(), min_size=1, max_size=4)
    return _pool


def _cid():
    try:
        return connection_id_context.get()
    except Exception:
        return "default"


def _st():
    k = _cid()
    s = _state.get(k)
    if s is None:
        s = {"from": "", "rcpts": [], "headers": [], "body": bytearray(), "trunc": False}
        _state[k] = s
    return s


async def _inbound_enabled(pool) -> bool:
    """Lee el interruptor del panel, cacheado 20s."""
    now = time.monotonic()
    if now - _toggle["ts"] < 20:
        return _toggle["val"]
    try:
        row = await pool.fetchrow("SELECT milter_inbound_enabled FROM safelinks_config WHERE id = 1")
        _toggle["val"] = bool(row and row["milter_inbound_enabled"])
    except Exception:
        _toggle["val"] = False
    _toggle["ts"] = now
    return _toggle["val"]


async def _phishing_config(pool):
    """(mode, external) del panel, cacheado 20s. mode: off|header."""
    now = time.monotonic()
    if now - _phish["ts"] < 20:
        return _phish["mode"], _phish["ext"]
    try:
        row = await pool.fetchrow("SELECT phishing_milter_mode, phishing_milter_external FROM safelinks_config WHERE id = 1")
        _phish["mode"] = (row and row["phishing_milter_mode"]) or "off"
        _phish["ext"] = bool(row and row["phishing_milter_external"])
    except Exception:
        _phish["mode"], _phish["ext"] = "off", False
    _phish["ts"] = now
    return _phish["mode"], _phish["ext"]


async def _inbound_phishing(st, pool) -> list:
    """Clasifica el entrante y devuelve manipulaciones (cabeceras). Heuristica en
    todos; escala al modelo solo en banda incierta [30,70). Fail-open."""
    try:
        mode, ext = await _phishing_config(pool)
        if mode == "off":
            return []
        if any(n.lower() == "x-maquita-phishing" for n, _ in st["headers"]):
            return []   # ya clasificado (reinyeccion del content_filter) -> no duplicar
        from app.safelinks import classifier
        sender = next((t for n, t in st["headers"] if n.lower() == "from"), "")
        subject = next((t for n, t in st["headers"] if n.lower() == "subject"), "")
        text = _extract_text(st["headers"], bytes(st["body"]), st)[:20000]
        res = await asyncio.to_thread(classifier.score_message, sender=sender,
                                      subject=subject, body=text, use_external=False)
        if ext and 30 <= res["score"] < 70:
            res = await asyncio.to_thread(classifier.score_message, sender=sender,
                                          subject=subject, body=text, use_external=True)
        return [AppendHeader(headername="X-Maquita-Phishing",
                             headertext=f"{res['label']}; score={res['score']}; src={res['source']}")]
    except Exception:
        return []


def _reconstruct(headers, body: bytes) -> bytes:
    return b"\r\n".join(f"{n}: {t}".encode("utf-8", "replace") for n, t in headers) + b"\r\n\r\n" + body


async def on_mail_from(cmd) -> Continue:
    _state[_cid()] = {"from": (cmd.address or "").lower(), "rcpts": [], "headers": [], "body": bytearray(), "trunc": False}
    return Continue()


async def on_rcpt(cmd) -> Continue:
    _st()["rcpts"].append((cmd.address or "").lower())
    return Continue()


async def on_header(cmd) -> Continue:
    st = _st()
    if len(st["headers"]) < 250:
        st["headers"].append((cmd.name, cmd.text))
    return Continue()


async def on_body_chunk(cmd) -> Continue:
    st = _st()
    # 13/12/2026: se guarda el cuerpo completo para analizar; MAX_BODY solo limita la reescritura.
    cuerpo_analisis.guardar_trozo(st, cmd.data_raw, MAX_BODY)
    return Continue()


def _extract_text(headers, body: bytes, st=None) -> str:
    subj = next((t for n, t in headers if n.lower() == "subject"), "")
    parts = [subj]
    _fallidas = 0
    try:
        if st is not None and "body" in st:
            msg = cuerpo_analisis.mensaje(st)   # ya interpretado: no se repite (13/12/2026)
        else:
            raw = b"\r\n".join(f"{n}: {t}".encode("utf-8", "replace") for n, t in headers) + b"\r\n\r\n" + body
            msg = message_from_bytes(raw)
        for p in msg.walk():
            ct = p.get_content_type()
            if ct in ("text/plain", "text/html"):
                try:
                    payload = p.get_payload(decode=True) or b""
                    s = payload.decode(p.get_content_charset() or "utf-8", "replace")
                    if ct == "text/html":
                        s = re.sub(r"<[^>]+>", " ", s)
                    parts.append(s)
                except Exception as _e:
                    _fallidas += 1
                    log.debug("No se pudo decodificar una parte %s: %r", ct, _e)
    except Exception:
        try:
            parts.append(body.decode("utf-8", "replace"))
        except Exception as _e2:
            _fallidas += 1
            log.debug("No se pudo decodificar el cuerpo completo: %r", _e2)
    if _fallidas and st is not None:
        # Contenido indecodificable = tecnica clasica de evasion de filtros. No se
        # bloquea, pero queda constancia (resumen + header X-Maquita-Scan: partial).
        st["scan_partial"] = True
        log.warning("Correo con %d parte(s) no inspeccionable(s) (posible evasion de filtros)", _fallidas)
    return " ".join(parts)


async def _outbound_dlp(st, sender) -> Continue:
    """SALIENTE: delega en milter/dlp_outbound.py (misma politica que el webmail)."""
    pool = await _get_pool()
    manips = await _inbound_safeattach(st, pool)   # Safe Attachments tambien en interno/saliente
    text = _extract_text(st["headers"], bytes(st["body"]), st)
    try:
        import dlp_outbound
        return await dlp_outbound.run(st, sender, pool, text, manips,
                                      legacy_block_cards=(await _security_config(pool))["block_cards"])
    except Exception as e:
        import logging as _lg
        _lg.warning("dlp_outbound: %r", e)
        return Continue(manipulations=manips) if manips else Continue()


_EXE_EXT = {".exe", ".scr", ".bat", ".cmd", ".com", ".pif", ".msi", ".js", ".jse",
            ".vbs", ".vbe", ".jar", ".ps1", ".lnk", ".hta", ".cpl", ".reg", ".wsf",
            ".msc", ".gadget", ".vb", ".ws", ".sct", ".inf"}


async def _inbound_safeattach(st, pool) -> list:
    """Safe Attachments INLINE: analiza cada adjunto (multi-motor estatico) y los ejecutables.
    Si es malicioso/sospechoso/ejecutable -> cabecera X-Maquita-Quarantine (sieve lo manda a Junk).
    Fail-open: si algo falla, el correo se entrega intacto."""
    import os as _os, asyncio as _aio, logging as _lg
    try:
        if not await _attach_scan_enabled(pool):
            return []
        if any(n.lower() == "x-maquita-quarantine" for n, _ in st["headers"]):
            return []
        msg = cuerpo_analisis.mensaje(st)
        mid = next((v for n, v in st["headers"] if n.lower() == "message-id"), "")
        flagged = []
        presupuesto = tiempo_analisis.Presupuesto()
        partes = [p for p in msg.walk() if p.get_filename()]
        # 06/11/2026: los adjuntos se analizan EN PARALELO (antes uno tras otro: 7 imágenes de firma
        # + 1 PDF = 13 s de espera al enviar) y un archivo idéntico ya analizado y limpio no se repite
        # (cache_adjuntos.py). Mismo presupuesto de tiempo y misma política fail-open/cerrada.
        import cache_adjuntos
        resultados = []   # (archivo, tipo, tamaño, motivo)
        trabajos = []
        for part in partes:
            fn = part.get_filename()
            ext = _os.path.splitext(fn)[1].lower()
            ct = part.get_content_type() or ""
            if ext in _EXE_EXT:
                resultados.append((fn, ct, 0, "ejecutable (" + ext + ")"))   # por extensión, siempre
                continue
            try:
                payload = part.get_payload(decode=True) or b""
            except Exception:
                continue
            if not payload:
                continue
            if len(payload) > cuerpo_analisis.MAX_ADJUNTO:
                # 13/12/2026: antes pasaba en silencio; ahora queda la marca sin-analizar.
                st["sin_analizar"] = st.get("sin_analizar", 0) + 1
                tiempo_analisis.anotar_sin_analizar(st.get("from", ""), fn, ValueError("adjunto mayor que el tope de análisis"))
                continue
            trabajos.append((fn, ct, payload))

        limite = _aio.Semaphore(int(_os.getenv("MILTER_ADJUNTOS_SIMULTANEOS", "4")))
        sin_analizar = [0]

        async def _analizar(fn, ct, payload):
            psize = len(payload)
            h = cache_adjuntos.huella(payload)
            if cache_adjuntos.es_limpio(h):
                tiempo_analisis.anotar_adjunto(fn, time.monotonic(), "limpio-ya-analizado", psize)
                return (fn, ct, psize, "")
            async with limite:
                t_adj = presupuesto.timeout_adjunto()
                if t_adj <= 0:
                    st["parcial_tiempo"] = True
                    sin_analizar[0] += 1
                    return (fn, ct, psize, "")
                t_ini = time.monotonic()
                try:
                    from app.safeattach import scan_attachment
                    rep = await _aio.wait_for(_aio.to_thread(scan_attachment, payload, fn, ct), timeout=t_adj)
                    res = (rep or {}).get("result")
                    errs = [str(e) for e in ((rep or {}).get("errors") or [])]
                    reason = ""
                    if res in ("malicious", "suspicious") or errs:
                        thr = "; ".join(str(t.get("threat", "")) for t in (rep.get("threats") or [])[:2])
                        reason = (res or "suspicious") + ": " + thr
                        if errs:
                            # R-04: un motor obligatorio caido es fallo CERRADO, no un adjunto limpio
                            reason += "; motor obligatorio caido: " + ",".join(errs)
                    elif res == "clean":
                        if str(((rep or {}).get("details") or {}).get("detonation", "")) == "timeout":
                            # 13/12/2026: la detonación no terminó. Se conserva el veredicto de los demás
                            # motores, pero el correo lleva la marca «sin-analizar» y no se guarda como limpio.
                            res = "clean-sin-detonar"
                            st["sin_analizar"] = st.get("sin_analizar", 0) + 1
                            tiempo_analisis.anotar_sin_analizar(st.get("from", ""), fn, TimeoutError("detonación sin terminar"))
                            _anotar_fallo_analisis()
                        else:
                            cache_adjuntos.guardar_limpio(h)
                    tiempo_analisis.anotar_adjunto(fn, t_ini, res or "limpio", psize)
                    return (fn, ct, psize, reason)
                except Exception as _e_scan:
                    tiempo_analisis.anotar_adjunto(fn, t_ini, "timeout" if isinstance(_e_scan, _aio.TimeoutError) else "error", psize)
                    # 15/11/2026: un adjunto que no se pudo analizar ya no pasa en silencio como limpio:
                    # cabecera X-Maquita-Scan: sin-analizar, línea en el registro y contador de la alerta.
                    st["sin_analizar"] = st.get("sin_analizar", 0) + 1
                    tiempo_analisis.anotar_sin_analizar(st.get("from", ""), fn, _e_scan)
                    _anotar_fallo_analisis()
                    return (fn, ct, psize, "")

        if trabajos:
            resultados += await _aio.gather(*(_analizar(*t) for t in trabajos))
        if sin_analizar[0]:
            tiempo_analisis.anotar_parcial(st.get("from", ""), sin_analizar[0], presupuesto)

        for fn, ct, psize, reason in resultados:
            if reason:
                flagged.append((fn, reason))
                try:
                    await pool.execute(
                        "INSERT INTO attachment_scans (message_id, filename, content_type, size, "
                        "scan_result, threats_found, scanned_by, scanned_at) "
                        "VALUES ($1,$2,$3,$4,$5,$6::jsonb,'milter',now())",
                        mid, fn, ct, psize, "quarantined", json.dumps([reason[:300]]))
                except Exception as _e:
                    log.error("MAQ_QUARANTINE_INSERT_FAIL mid=%s file=%s: %r", mid, fn, _e)
                    _encolar_cuarentena(mid, fn, ct, psize, reason[:300])
        if flagged:
            txt = "; ".join(fn + " [" + r + "]" for fn, r in flagged[:5])
            return [AppendHeader(headername="X-Maquita-Quarantine", headertext=txt[:400])]
        return []
    except Exception as _e:
        _lg.warning("Safe Attachments milter: %r", _e)
        return []


# Los términos de marca salen de security_config (panel → Anti-suplantación). Sin términos por
# omisión: los de la organización que desarrolla ponían en cuarentena correo legítimo en otras.
_secfg = {"ts": 0.0, "imp_on": True, "imp_terms": [], "block_cards": True}


async def _security_config(pool):
    """Lee security_config (panel :8443) con cache de 20s. Fail-safe a los valores por defecto."""
    now = time.monotonic()
    if now - _secfg["ts"] < 20:
        return _secfg
    try:
        row = await pool.fetchrow(
            "SELECT impersonation_enabled, impersonation_terms, dlp_block_cards_external FROM security_config WHERE id = 1")
        if row:
            _secfg["imp_on"] = bool(row["impersonation_enabled"])
            _secfg["imp_terms"] = list(row["impersonation_terms"] or [])
            _secfg["block_cards"] = bool(row["dlp_block_cards_external"])
    except Exception as _e:
        # Nunca fail-open: se conserva la ultima config valida en memoria (el default
        # arranca con DLP/impersonacion ENCENDIDOS). Config vacia jamas apaga el DLP.
        log.error("security_config: no se pudo recargar; conservo la ultima config valida: %r", _e)
    _secfg["ts"] = now
    return _secfg


async def _inbound_impersonation(st, pool, locals_) -> list:
    """Anti-impersonation: correo de dominio AJENO cuyo NOMBRE visible suplanta a Maquita
    (marca o dominio propio en el display-name) -> cuarentena en Junk. Fail-open."""
    try:
        from email.utils import parseaddr
        from email.header import decode_header, make_header
        cfg = await _security_config(pool)
        if not cfg["imp_on"]:
            return []
        if any(n.lower() == "x-maquita-quarantine" for n, _ in st["headers"]):
            return []
        from_hdr = next((v for n, v in st["headers"] if n.lower() == "from"), "")
        if not from_hdr:
            return []
        name, addr = parseaddr(from_hdr)
        try:
            name = str(make_header(decode_header(name))) if name else ""
        except Exception as _e:
            log.warning("No se pudo decodificar el nombre del remitente: %r", _e)
        if not name:
            return []
        addr_dom = addr.split("@")[-1].lower() if "@" in addr else ""
        if addr_dom and addr_dom in locals_:
            return []   # dominio propio -> ya lo cubre MAQ_OWN_DOMAIN_SPOOF
        terms = set(cfg["imp_terms"])
        for d in locals_:
            terms.add(str(d).lower())
        name_l = name.lower()
        hit = next((t for t in terms if t and t in name_l), None)
        if hit:
            return [AppendHeader(headername="X-Maquita-Quarantine",
                                 headertext=("impersonation: nombre '" + name[:50] +
                                             "' (dominio real " + (addr_dom or "?") + ")")[:300])]
        return []
    except Exception:
        return []


async def _inbound_safelinks(st, pool, locals_) -> Continue:
    if not any((r.split("@")[-1] in locals_) for r in st["rcpts"] if "@" in r):
        return Continue()   # sin destinatario local
    manips = []
    # 13/12/2026: un cuerpo grande no se reescribe (se entrega intacto), pero SÍ se analiza;
    # antes se salía aquí y los adjuntos de un entrante de más de 12 MB no se analizaban.
    if not st.get("trunc") and await _inbound_enabled(pool):
        raw = _reconstruct(st["headers"], bytes(st["body"]))
        new_body = inbound_rewriter.rewrite_inbound(raw)
        if new_body:
            manips.extend(cuerpo_trozos.trocear(new_body))   # Safe Links (trozos de 64 KB, 05/11/2026)
    manips.extend(await _inbound_phishing(st, pool))          # Anti-phishing (default off)
    manips.extend(await _inbound_attachments(st, pool))      # Macros en adjuntos (default off)
    manips.extend(await _inbound_safeattach(st, pool))     # Safe Attachments inline + ejecutables -> cuarentena
    manips.extend(await _inbound_impersonation(st, pool, locals_))  # anti-impersonation (display-name)
    return Continue(manipulations=manips) if manips else Continue()


_FALLOS_ANALISIS = os.getenv("MAQ_FALLOS_ANALISIS", "/var/lib/maquita-admin/milter-analisis-fallido.log")


def _anotar_fallo_analisis() -> None:
    """Una línea (epoch) por análisis fallido; vigilar-milter.sh avisa si se acumulan."""
    try:
        with open(_FALLOS_ANALISIS, "a") as f:
            f.write(f"{int(time.time())}\n")
    except Exception as _e:
        log.error("MILTER_ANALISIS_FALLIDO_SIN_CONTADOR no se pudo anotar: %r", _e)


async def on_end_of_message(cmd) -> Continue:
    st = _state.pop(_cid(), None)
    if not st:
        return Continue()
    t_msg = time.monotonic()
    try:
        pool = await _get_pool()
        locals_ = await _local_domains(pool)
        sender = st["from"]
        dom = sender.split("@")[-1] if "@" in sender else ""
        if dom in locals_:
            res = await _outbound_dlp(st, sender)        # SALIENTE: DLP
        else:
            res = await _inbound_safelinks(st, pool, locals_)  # ENTRANTE
        # Duración de cada mensaje en el registro (05/11/2026): antes no se sabía cuánto retenía el DATA.
        tiempo_analisis.anotar_mensaje(sender, "saliente" if dom in locals_ else "entrante", t_msg, bool(st.get("parcial_tiempo")))
        if st.get("cortado"):
            st["scan_partial"] = True   # mayor que el tope de análisis: no se vio completo
        if st.get("scan_partial") or st.get("parcial_tiempo") or st.get("sin_analizar"):
            manips = list(getattr(res, "manipulations", None) or [])
            if st.get("scan_partial"):
                manips.append(AppendHeader(headername="X-Maquita-Scan", headertext="partial"))
            if st.get("parcial_tiempo"):
                manips.append(AppendHeader(headername="X-Maquita-Scan", headertext="parcial-tiempo"))
            if st.get("sin_analizar"):
                manips.append(AppendHeader(headername="X-Maquita-Scan", headertext="sin-analizar=%d" % st["sin_analizar"]))
            return Continue(manipulations=manips)
        return res
    except Exception as exc:
        # D-1: sigue FAIL-OPEN (nunca afecta la entrega), pero nunca en silencio (S7-3):
        # cabecera para que se vea en el correo, ERROR con marca y contador para la alerta.
        log.error("MILTER_ANALISIS_FALLIDO de=%s error=%r", (st.get("from") or "")[:120], exc)
        _anotar_fallo_analisis()
        return Continue(manipulations=[AppendHeader(headername="X-Maquita-Scan", headertext="failed")])


async def on_abort(cmd) -> Continue:
    _state.pop(_cid(), None)
    return Continue()


milter = PurePythonMilter(
    name="maquita_dlp",
    hook_on_mail_from=on_mail_from,
    hook_on_rcpt_to=on_rcpt,
    hook_on_header=on_header,
    hook_on_body_chunk=on_body_chunk,
    hook_on_end_of_message=on_end_of_message,
    hook_on_abort=on_abort,
    can_add_headers=True,
    can_change_body=True,
)

if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.WARNING)
    logging.getLogger("maquita_milter").setLevel(logging.INFO)   # duraciones (05/11/2026)
    _load_env_keys()
    if not _dsn():
        raise RuntimeError(
            "Falta DATABASE_URL — el milter no puede registrar cuarentena ni leer la "
            "configuracion de seguridad; aceptaria correo sin poder protegerlo. Abortando."
        )
    milter.run_server(host="127.0.0.1", port=11335)
