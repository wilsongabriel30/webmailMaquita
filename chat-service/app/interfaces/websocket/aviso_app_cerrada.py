# -*- coding: utf-8 -*-
"""Punto 1 (13/11/2026): aviso de chat con la app CERRADA.

Cuando llega un mensaje y el destinatario NO tiene conexión viva (su app está cerrada),
el chat le pide al servidor de CORREO que publique un aviso por el MISMO canal de avisos
del correo (ntfy propio, puerto 2587, tema por teléfono + cuenta). El aviso viaja SIN
remitente ni texto, solo: {"tipo": "chat_nuevo", "cuenta": "<correo>", "v": 1}.

El servidor de correo (ruta interna de la PR #491) resuelve los teléfonos de la cuenta,
aplica las MISMAS reglas de baja y el límite por teléfono, y publica. Aquí NO se toca el
servidor de correo ni se conocen los teléfonos.

INACTIVO hasta que exista esa ruta interna y se configure el entorno (.env de VM 133):
    CHAT_AVISO_APP_CERRADA = 1
    CORREO_AVISOS_URL      = http://<correo-interno>/...   (la ruta interna de la PR #491)
    CORREO_AVISOS_SECRETO  = <secreto compartido>
Sin esas tres, estas funciones no hacen nada (quedan listas, sin efecto).

Reglas aplicadas aquí: no al remitente ni en conversación silenciada (ya filtrado por
notificar_mensaje), solo a quien no tiene conexión viva, y un freno por cuenta (uno cada
N segundos) para no inundar. El límite por teléfono y la baja los hace el servidor de correo.
"""
import json
import os
import urllib.request

FRENO_CUENTA_SEG = int(os.getenv('CHAT_AVISO_FRENO_SEG', '45'))


def activo():
    """¿Está configurado y encendido? Mientras no, todo es no-op (listo para la PR #491)."""
    if os.getenv('CHAT_AVISO_APP_CERRADA', '0') != '1':
        return False
    # 17/11/2026: canal propio del chat (ntfy en esta máquina); ya no hace falta el correo.
    if _canal_propio():
        return True
    return bool(os.getenv('CORREO_AVISOS_URL')) and bool(os.getenv('CORREO_AVISOS_SECRETO'))


def _canal_propio():
    try:
        from interfaces.websocket import canal_avisos
        return canal_avisos if canal_avisos.activo() else None
    except Exception:
        return None


def _redis():
    try:
        from interfaces.websocket import estado_presencia as ep
        return ep._redis()
    except Exception:
        return None


def _frenar(cuenta):
    """True si hay que FRENAR (ya se avisó a esta cuenta hace poco)."""
    r = _redis()
    if not r:
        return False
    clave = 'chat:aviso_cerrada:%s' % cuenta.lower()
    try:
        if r.exists(clave):
            return True
        r.set(clave, '1', ttl_segundos=FRENO_CUENTA_SEG)
        return False
    except Exception:
        return False


def _sin_conexion(usuario_ids):
    """Los que NO tienen conexión viva (app cerrada). Sin Redis, no se fuerza el aviso."""
    try:
        from interfaces.websocket import estado_presencia as ep
        r = ep._redis()
        if not r:
            return []
        return [u for u in usuario_ids if not ep._conexion_viva(r, u)]
    except Exception:
        return []


def _correos_de(usuario_ids):
    import psycopg2
    out = {}
    try:
        with psycopg2.connect(os.environ['DATABASE_URL']) as con, con.cursor() as cur:
            cur.execute("SELECT id, email FROM usuarios WHERE id = ANY(%s) AND active = TRUE",
                        (list(usuario_ids),))
            for i, correo in cur.fetchall():
                if correo:
                    out[i] = correo
    except Exception:
        pass
    return out


def _publicar(cuenta, usuario_id=None):
    canal = _canal_propio()
    if canal and usuario_id:
        return canal.publicar(usuario_id, {'tipo': 'chat_nuevo', 'cuenta': cuenta, 'v': 1}) > 0
    url = os.getenv('CORREO_AVISOS_URL')
    if not url:
        return False
    secreto = os.getenv('CORREO_AVISOS_SECRETO')
    cuerpo = json.dumps({'tipo': 'chat_nuevo', 'cuenta': cuenta, 'v': 1}).encode('utf-8')
    req = urllib.request.Request(
        url, data=cuerpo, method='POST',
        headers={'Content-Type': 'application/json', 'X-Secreto-Interno': secreto})
    try:
        with urllib.request.urlopen(req, timeout=4) as resp:
            return 200 <= resp.status < 300
    except Exception as e:
        print('[aviso-cerrada] no se pudo publicar para %s: %s' % (cuenta, e))
        return False


def avisar(destinatarios, conversacion_id=None, remitente_id=None):
    """Aviso (app cerrada) a los destinatarios SIN conexión viva. No-op si está inactivo.

    `destinatarios` ya viene sin el remitente y sin quienes silenciaron la conversación
    (lo filtra notificar_mensaje). Devuelve a cuántas cuentas se pidió publicar."""
    if not activo() or not destinatarios:
        return 0
    try:
        offline = _sin_conexion({int(u) for u in destinatarios if u})
        if not offline:
            return 0
        correos = _correos_de(offline)
        n = 0
        for uid in offline:
            cuenta = correos.get(uid)
            if not cuenta or _frenar(cuenta):
                continue
            if _publicar(cuenta, uid):
                n += 1
        return n
    except Exception as e:
        print('[aviso-cerrada] %s' % e)
        return 0
