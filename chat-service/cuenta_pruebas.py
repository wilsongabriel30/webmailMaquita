# -*- coding: utf-8 -*-
"""Token de las pruebas de humo que el chat acepta desde F-03 (T-29, 12/10/2026).

Desde F-03 el chat solo acepta sesiones que el correo reconoce: el token lleva `sid` y `av`,
y el chat pregunta al correo (`/api/auth/sesion-servicio`) si ese `sid` sigue vivo. Las
pruebas fabricaban tokens sin ellos (o con un `sid` inventado y `av` 0), así que el primer
pedido pasaba y el siguiente daba 401: el candado se ponía en rojo sin nada roto.

Ahora el token lleva la generación VIGENTE (`av`, que se pregunta al correo) y un `sid`
nuevo en cada llamada. El chat da por buena la sesión durante su ventana de revalidación
(5 min, CHAT_REVALIDAR_SESION_SEG) y cada prueba dura menos. El `sid` cambia siempre a
propósito: si una prueba se pasara de esa ventana, el chat revocaría ese `sid`, y uno fijo
dejaría las pruebas en rojo durante 24 h. No se crea ninguna sesión en el correo.

    python3 cuenta_pruebas.py token [correo]  -> JWT de la cuenta (pruebas@example.org por omisión)
"""
import json
import secrets
import sys
import time
import urllib.parse
import urllib.request

import jwt

ENV = '/opt/maquita-webmail/chat-service/.env'
CUENTAS = ('pruebas@example.org', 'soporte@example.org')


def _config(clave, defecto=''):
    try:
        for l in open(ENV):
            if l.strip().startswith('#') or '=' not in l:
                continue
            k, v = l.strip().split('=', 1)
            if k == clave:
                return v.strip('"\'')
    except OSError:
        pass
    return defecto


def sid_nuevo():
    return 'candado-' + secrets.token_hex(12)


def av_de(correo, sid):
    """Generación vigente según el correo. Si no responde, 1 (la de una cuenta sin cambios)."""
    base = (_config('CORREO_URL_API') or 'https://mail.example.org').rstrip('/')
    url = base + '/api/auth/sesion-servicio?' + urllib.parse.urlencode({'user': correo, 'sid': sid})
    r = urllib.request.Request(url)
    r.add_header('X-Notif-Secret', _config('NOTIF_SECRET'))
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return int(json.loads(resp.read().decode() or '{}').get('av') or 1)
    except Exception:
        return 1


def token(correo='pruebas@example.org', minutos=15):
    correo = correo.strip().lower()
    if correo not in CUENTAS:
        raise SystemExit('cuenta fuera de las de pruebas: %s' % correo)
    sid = sid_nuevo()
    return jwt.encode({'sub': correo, 'type': 'access', 'sid': sid, 'av': av_de(correo, sid),
                       'exp': int(time.time()) + minutos * 60},
                      _config('CHAT_JWT_SECRET'), algorithm='HS256')


if __name__ == '__main__':
    orden = sys.argv[1] if len(sys.argv) > 1 else 'token'
    if orden == 'token':
        print(token(sys.argv[2] if len(sys.argv) > 2 else 'pruebas@example.org'))
    else:
        raise SystemExit('uso: cuenta_pruebas.py token [correo]')
