# -*- coding: utf-8 -*-
"""Estado de un INTENTO de llamada, en Redis (para que el REST funcione sin socket).

Cuando el teléfono despierta por el aviso de «llamada entrante», todavía no tiene el socket
conectado: necesita consultar por REST si la llamada sigue sonando y poder aceptar/rechazar.
La señalización en vivo vive en memoria del proceso (`ws_llamadas._SONANDO/_CERRADA`), pero
eso no le sirve a una petición REST que puede caer en ese mismo proceso más tarde. Por eso
cada intento se guarda también en Redis, con vida corta.

Un intento se identifica con un `llamada_id` ÚNICO por intento (no por par de personas):
`ll_<menor>_<mayor>_<ms>`. Así dos llamadas seguidas entre las mismas personas no se pisan.

Reutiliza el mismo Redis del chat (vía estado_presencia) y el marcador de «en llamada»
(`CLAVE_LLAMADA`) para saber si alguien está ocupado.
"""
import json
import time

from interfaces.websocket import estado_presencia as ep

CLAVE = 'chat:llamada:%s'            # estado del intento
CLAVE_INTENTOS = 'chat:llamada_intentos:%s'   # límite por minuto por llamante
VIDA_SONANDO = 60                    # un intento suena ~45-60 s
VIDA_CERRADA = 120                   # se recuerda el desenlace un ratito (idempotencia REST)
LIMITE_POR_MINUTO = 10              # intentos de llamada por minuto por usuario

ESTADOS = ('sonando', 'contestada', 'cancelada', 'rechazada', 'vencida')


def _r():
    return ep._redis()


def nuevo_id(de_id, a_id):
    """Identificador único del intento (incluye el milisegundo)."""
    a, b = sorted((int(de_id), int(a_id)))
    return 'll_%d_%d_%d' % (a, b, int(time.time() * 1000))


def guardar(llamada_id, datos, vida=VIDA_SONANDO):
    r = _r()
    if not r or not llamada_id:
        return False
    try:
        r.set(CLAVE % llamada_id, json.dumps(datos), ttl_segundos=int(vida))
        return True
    except Exception:
        return False


def obtener(llamada_id):
    r = _r()
    if not r or not llamada_id:
        return None
    try:
        crudo = r.get(CLAVE % llamada_id)
        if not crudo:
            return None
        if isinstance(crudo, bytes):
            crudo = crudo.decode('utf-8')
        return json.loads(crudo)
    except Exception:
        return None


def crear_intento(llamada_id, de_id, de_nombre, a_id, sala, modo, chat_id=None, vence_en=None):
    """Registra un intento que empieza a sonar."""
    datos = {
        'llamada_id': llamada_id,
        'estado': 'sonando',
        'de_id': int(de_id),
        'de_nombre': de_nombre,
        'a_id': int(a_id),
        'sala': sala,
        'modo': modo,
        'chat_id': chat_id,
        'emitida_en': time.time(),
        'vence_en': vence_en,
    }
    guardar(llamada_id, datos, VIDA_SONANDO)
    return datos


def marcar(llamada_id, estado, extra=None):
    """Cambia el estado del intento (idempotente). Devuelve el estado o None si no existe."""
    datos = obtener(llamada_id)
    if datos is None:
        return None
    datos['estado'] = estado
    if extra:
        datos.update(extra)
    guardar(llamada_id, datos, VIDA_CERRADA)
    return datos


def esta_ocupado(usuario_id):
    """True si la persona ya está en una llamada o reunión (marcador global del servidor)."""
    r = _r()
    if not r:
        return False
    try:
        return bool(r.exists(ep.CLAVE_LLAMADA % int(usuario_id)))
    except Exception:
        return False


def supera_limite(usuario_id):
    """True si el usuario ya pasó el tope de intentos por minuto (anti-abuso, L-02)."""
    r = _r()
    if not r:
        return False
    clave = CLAVE_INTENTOS % int(usuario_id)
    try:
        n = r.incr(clave)
        if n == 1:
            r.expire(clave, 60)
        return n > LIMITE_POR_MINUTO
    except Exception:
        return False


# --- Puntero "intento activo por par de personas" --------------------------------
# El cliente web/escritorio no manda llamada_id; con esto, aceptar/rechazar/colgar
# encuentran el intento vigente entre esas dos personas.
CLAVE_ACTUAL = "chat:llamada_actual:%s"


def _par(a, b):
    x, y = sorted((int(a), int(b)))
    return "%d_%d" % (x, y)


def fijar_actual(de_id, a_id, llamada_id):
    r = _r()
    if not r:
        return
    try:
        r.set(CLAVE_ACTUAL % _par(de_id, a_id), llamada_id, ttl_segundos=VIDA_SONANDO)
    except Exception:
        pass


def actual_de_par(a_id, b_id):
    r = _r()
    if not r:
        return None
    try:
        v = r.get(CLAVE_ACTUAL % _par(a_id, b_id))
        if isinstance(v, bytes):
            v = v.decode("utf-8")
        return v or None
    except Exception:
        return None
