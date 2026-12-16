# -*- coding: utf-8 -*-
"""Avisos de LLAMADA al celular (app cerrada): «llamada_entrante» y «llamada_fin».

Hoy la invitación a una llamada viaja solo por Socket.IO: llega únicamente si la app está
abierta. En el celular casi siempre está cerrada. Aquí se publica, por el MISMO canal de
avisos que `chat_nuevo`/`correo_nuevo` (contrato CONTRATO-AVISOS-SERVIDOR.md), un aviso de
PRIORIDAD MÁXIMA que despierte el teléfono, y un «fin» para que deje de sonar al instante.

INERTE hasta que exista la ruta interna del correo (`CORREO_AVISOS_URL`, PR #491 en VM 130):
igual que `aviso_app_cerrada`, si no está configurado no hace nada (no rompe la llamada).

Reglas:
  * Nunca lleva el token de LiveKit ni contenido sensible: solo lo justo para timbrar.
  * No se envía si la persona eligió «No molestar». (El bloqueo ya lo corta antes la señal.)
"""
import json
import os
import urllib.request

from interfaces.websocket import estado_presencia as ep
from interfaces.websocket import aviso_app_cerrada as base


def activo():
    """Mismo interruptor que los demás avisos de app cerrada."""
    return base.activo() and os.getenv('CHAT_AVISO_LLAMADA', '1') == '1'


def _no_molestar(usuario_id):
    r = ep._redis()
    if not r:
        return False
    try:
        elegido = r.get(ep.CLAVE_ELECCION % int(usuario_id))
        if isinstance(elegido, bytes):
            elegido = elegido.decode('utf-8')
        return elegido == ep.NO_MOLESTAR
    except Exception:
        return False


def _correo_de(usuario_id):
    return base._correos_de([int(usuario_id)]).get(int(usuario_id))


def _publicar(payload, usuario_id=None):
    # 17/11/2026: canal propio del chat; la llamada entrante sale con prioridad máxima.
    canal = base._canal_propio()
    if canal and usuario_id:
        prioridad = 'max' if payload.get('tipo') == 'llamada_entrante' else 'high'
        return canal.publicar(usuario_id, payload, prioridad) > 0
    url = os.getenv('CORREO_AVISOS_URL')
    secreto = os.getenv('CORREO_AVISOS_SECRETO')
    if not url:
        return False
    cuerpo = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(
        url, data=cuerpo, method='POST',
        headers={'Content-Type': 'application/json', 'X-Secreto-Interno': secreto or ''})
    try:
        with urllib.request.urlopen(req, timeout=4) as resp:
            return 200 <= resp.status < 300
    except Exception as e:
        print('[aviso-llamada] no se pudo publicar: %s' % e)
        return False


def entrante(a_id, llamada_id, sala, modo, de_id, de_nombre, chat_id=None,
             emitida_en=None, vence_en=None):
    """Aviso de prioridad máxima «llamada_entrante» al destinatario (si procede)."""
    if not activo():
        return False
    if _no_molestar(a_id):
        return False
    cuenta = _correo_de(a_id)
    if not cuenta:
        return False
    return _publicar({
        'tipo': 'llamada_entrante',
        'prioridad': 'maxima',
        'cuenta': cuenta,
        'llamada_id': llamada_id,
        'sala': sala,
        'modo': modo,
        'de_id': int(de_id),
        'de_nombre': de_nombre,
        'chat_id': chat_id,
        'emitida_en': emitida_en,
        'vence_en': vence_en,
        'v': 1,
    }, a_id)


def fin(a_id, llamada_id, motivo):
    """Aviso «llamada_fin» para que el teléfono deje de sonar al instante."""
    if not activo():
        return False
    cuenta = _correo_de(a_id)
    if not cuenta:
        return False
    return _publicar({
        'tipo': 'llamada_fin',
        'cuenta': cuenta,
        'llamada_id': llamada_id,
        'motivo': motivo,   # cancelada | contestada_en_otro_dispositivo | rechazada | sin_respuesta
        'v': 1,
    }, a_id)
