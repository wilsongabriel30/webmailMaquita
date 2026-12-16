# -*- coding: utf-8 -*-
"""La sesión CENTRAL del correo dentro del chat (F-03, tercera revisión ASVS).

El chat tiene su propia cookie (`chat_session`) y su propio Redis: no puede mirar el
estado del correo. Por eso la regla de sesión se aplica con tres piezas:

1. El vale de entrada trae `sid` y `av` (generación) del correo; quedan en la sesión.
2. El correo EMPUJA cada revocación a `POST /api/chat/sesion/revocar` (secreto compartido
   `X-Notif-Secret`, con límite de peticiones). Aquí se anota en Redis (o en memoria si
   no hay Redis) y se desconectan los Socket.IO afectados.
3. Cada petición compara la generación anotada; y cada `REVALIDAR_SEG` la sesión vuelve a
   preguntar al correo (`GET /api/auth/sesion-servicio`). Si el correo no responde,
   FALLO CERRADO: el chat ya depende del correo para todo lo demás.

Riesgo residual (DECISIONES.md D-4): entre la revocación central y la revalidación (máx.
REVALIDAR_SEG) el chat depende del empuje; si el empuje falla, el correo lo registra con
ERROR y marca REVOCACION_CHAT_FALLIDA, nunca en silencio.
"""
import hmac
import os
import sys
import threading
import time

from flask import Blueprint, jsonify, request, session

bp_sesion = Blueprint("sesion_central", __name__, url_prefix="/api/chat/sesion")

REVALIDAR_SEG = int(os.getenv("CHAT_REVALIDAR_SESION_SEG", "300"))
TTL_REVOCACION = 86400
LIMITE_REVOCAR_POR_MIN = int(os.getenv("CHAT_REVOCAR_LIMITE_MIN", "60"))

# 17/11/2026 (decisión de la dirección: el chat no debe caer cuando cae el correo).
# Si el correo NO RESPONDE (caído o sin red), una sesión que el correo ya había dado por buena
# sigue valiendo durante este margen, contado desde su última comprobación correcta. Si el correo
# responde «no válida», o llega una revocación, la sesión se cierra como siempre. 0 = sin margen.
GRACIA_SIN_CORREO_SEG = int(os.getenv("CHAT_GRACIA_SIN_CORREO_SEG", "43200"))
REINTENTO_SIN_CORREO_SEG = int(os.getenv("CHAT_REINTENTO_SIN_CORREO_SEG", "30"))
CAIDO = "caido"
_correo_caido_hasta = 0.0
_ultimo_aviso_caido = 0.0

# Quién resuelve correo -> id de usuario. Lo fija app_chat al registrar el blueprint.
resolver_uid = None

_memoria = {}
_contador = {}
_lock = threading.Lock()


def _correo_url() -> str:
    return (os.getenv("CORREO_URL_API") or os.getenv("CORREO_URL_CALENDARIO") or "").rstrip("/")


# ----------------------------------------------------------------- almacén (Redis o memoria)
def _redis():
    try:
        from modulos.chat.infraestructura.cache.cliente_redis import obtener_cliente_redis

        r = obtener_cliente_redis()
        return r if r.disponible else None
    except Exception:
        return None


def _poner(clave: str, valor, ttl: int) -> None:
    r = _redis()
    if r is not None:
        try:
            r.set(clave, str(valor), ttl_segundos=ttl)
            return
        except Exception:
            pass
    with _lock:
        _memoria[clave] = (str(valor), time.time() + ttl)


def _leer(clave: str):
    r = _redis()
    if r is not None:
        try:
            v = r.get(clave)
            if v is not None:
                return v.decode() if isinstance(v, bytes) else v
        except Exception:
            pass
    with _lock:
        v = _memoria.get(clave)
        if not v:
            return None
        if v[1] < time.time():
            _memoria.pop(clave, None)
            return None
        return v[0]


# ----------------------------------------------------------------- revocación
TODAS = "todas"          # marca antigua: se sigue entendiendo al leerla
CORTE = "corte:"         # «todo lo abierto hasta este momento»


def registrar_revocacion(uid: int, sid: str, av=None, ahora=None) -> None:
    """Anota lo que el correo revocó: un sid concreto, o al usuario entero.

    Con `sid = "*"` y sin `av` se cierra TODO lo que esa persona tenga abierto **en este
    momento**, y puede volver a entrar en el acto. Antes la marca duraba 24 horas y tumbaba
    también las sesiones nuevas: cerrar sesión en todas partes dejaba a la persona fuera del
    chat todo el día.
    """
    if sid == "*":
        if av in (None, "", 0, "0"):
            _poner(f"chat:revocado:{uid}", CORTE + str(int(ahora or time.time())), TTL_REVOCACION)
        else:
            _poner(f"chat:revocado:{uid}", int(av), TTL_REVOCACION)
    else:
        _poner(f"chat:revocado_sid:{sid}", "1", TTL_REVOCACION)


def sesion_revocada(uid, sid, av, nacida=None) -> bool:
    """`nacida`: momento en que se abrió esta sesión, para no tumbar las posteriores al corte."""
    if sid and _leer(f"chat:revocado_sid:{sid}"):
        return True
    v = _leer(f"chat:revocado:{uid}")
    if v is None:
        return False
    v = str(v)
    if v == TODAS:
        return True
    if v.startswith(CORTE):
        try:
            corte = float(v[len(CORTE):])
        except ValueError:
            return True
        if nacida is None:
            return True                  # sin saber cuándo nació, se rechaza (fallo cerrado)
        return float(nacida) <= corte    # nacida antes del corte: fuera; después: sigue
    try:
        return int(av or 0) < int(v)
    except (TypeError, ValueError):
        return True


def _anotar_correo_caido():
    """Durante unos segundos no se vuelve a preguntar: así el chat no se frena esperando al correo."""
    global _correo_caido_hasta
    _correo_caido_hasta = time.time() + REINTENTO_SIN_CORREO_SEG
    return CAIDO


def _revalidar_con_correo(correo: str, sid: str):
    """True/False según el correo; CAIDO si el correo no responde; None si no se pudo saber."""
    base = _correo_url()
    if not base or not sid or not correo:
        return None
    if time.time() < _correo_caido_hasta:
        return CAIDO
    try:
        import requests as _rq

        r = _rq.get(
            f"{base}/api/auth/sesion-servicio",
            params={"user": correo, "sid": sid},
            headers={"X-Notif-Secret": os.getenv("NOTIF_SECRET", "")},
            timeout=4,
        )
    except Exception:
        return _anotar_correo_caido()
    if r.status_code >= 500:
        return _anotar_correo_caido()
    if r.status_code != 200:
        return None
    try:
        return bool((r.json() or {}).get("valida"))
    except Exception:
        return None


def _en_gracia(validado_hasta) -> bool:
    """¿Sigue dentro del margen una sesión cuya última comprobación correcta venció en `validado_hasta`?"""
    try:
        ultima_buena = float(validado_hasta or 0) - REVALIDAR_SEG
    except (TypeError, ValueError):
        return False
    if GRACIA_SIN_CORREO_SEG <= 0 or ultima_buena <= 0:
        return False
    return time.time() - ultima_buena <= GRACIA_SIN_CORREO_SEG


def sesion_central_valida() -> bool:
    """La regla única, vista desde el chat. Deja la sesión limpia cuando no vale."""
    uid = session.get("usuario_id")
    sid = session.get("sid")
    av = session.get("av")
    origen = (session.get("origen") or "correo").strip().lower()
    if not uid:
        return False
    if origen != "correo":
        # Sesión abierta por otro sistema de confianza (Raíces, N-24). No hay sesión del
        # correo a la que preguntar: vale mientras no se revoque y no pase su tope absoluto.
        if not sid:
            return False
        if time.time() > float(session.get("expira") or 0):
            return False
        return not sesion_revocada(uid, sid, int(av or 0), session.get("nacida"))
    if not sid or av is None:
        # Sesión anterior al modelo sid/av: hay que volver a entrar por el correo.
        return False
    if sesion_revocada(uid, sid, av, session.get("nacida")):
        return False
    if time.time() > float(session.get("validado_hasta") or 0):
        ok = _revalidar_con_correo(session.get("usuario_correo", ""), sid)
        if ok == CAIDO:
            if _en_gracia(session.get("validado_hasta")):
                global _ultimo_aviso_caido
                if time.time() - _ultimo_aviso_caido > 300:
                    _ultimo_aviso_caido = time.time()
                    print("[chat] CORREO_NO_RESPONDE: las sesiones ya validadas siguen dentro del margen "
                          "(%s s)" % GRACIA_SIN_CORREO_SEG, file=sys.stderr)
                return True
            ok = None
        if ok is None:
            print(
                "[chat] SESION_NO_REVALIDABLE usuario=%s sid=%s: el correo no responde; "
                "fallo cerrado" % (uid, sid[:8]),
                file=sys.stderr,
            )
            return False
        if not ok:
            registrar_revocacion(uid, sid, av)
            return False
        session["validado_hasta"] = time.time() + REVALIDAR_SEG
    return True


def desconectar_sockets(uid: int, sid: str) -> int:
    """Cierra los Socket.IO del usuario (todos, o los de una sesión del correo)."""
    try:
        from interfaces.websocket import manejador_websocket as mw
    except Exception:
        return 0
    n = 0
    for ssid in list(mw.usuarios_conectados.get(uid, set())):
        if sid != "*" and mw.sesion_de_socket.get(ssid) != sid:
            continue
        try:
            mw.socketio.server.disconnect(ssid, namespace="/")
            n += 1
        except Exception as e:
            print(f"[chat] no se pudo desconectar {ssid}: {e}", file=sys.stderr)
    return n


# ----------------------------------------------------------------- endpoint que llama el correo
def _permitido(ip: str) -> bool:
    ventana = int(time.time() // 60)
    clave = f"{ip}:{ventana}"
    with _lock:
        n = _contador.get(clave, 0) + 1
        _contador[clave] = n
        if len(_contador) > 1000:
            for k in [k for k in _contador if not k.endswith(f":{ventana}")]:
                _contador.pop(k, None)
    return n <= LIMITE_REVOCAR_POR_MIN


@bp_sesion.route("/revocar", methods=["POST"])
def revocar():
    secreto = os.getenv("NOTIF_SECRET", "")
    recibido = request.headers.get("X-Notif-Secret", "")
    if not secreto or not hmac.compare_digest(secreto, recibido):
        return jsonify({"success": False, "error": "No autorizado"}), 403
    ip = request.headers.get("X-Real-IP", request.remote_addr or "?")
    if not _permitido(ip):
        return jsonify({"success": False, "error": "Demasiadas peticiones"}), 429
    d = request.get_json(silent=True) or {}
    correo = (d.get("user") or "").strip().lower()
    sid = str(d.get("sid") or "*")
    # `av` ausente no es lo mismo que `av = 0`: ausente con sid "*" significa «todas».
    av = d.get("av")
    if av not in (None, ""):
        try:
            av = int(av)
        except (TypeError, ValueError):
            av = None
    if not correo:
        return jsonify({"success": False, "error": "Falta user"}), 400
    uid = resolver_uid(correo) if resolver_uid else None
    if not uid:
        return jsonify({"success": True, "usuario": False, "desconectados": 0})
    registrar_revocacion(uid, sid, av)
    n = desconectar_sockets(uid, sid)
    print(f"[chat] REVOCACION usuario={uid} sid={sid[:8]} av={av} desconectados={n}", file=sys.stderr)
    return jsonify({"success": True, "usuario": True, "desconectados": n})
