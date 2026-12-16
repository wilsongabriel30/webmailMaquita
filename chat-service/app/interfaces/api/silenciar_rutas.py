# -*- coding: utf-8 -*-
"""Silenciar una conversación por persona (13/11/2026).

Cada quien puede silenciar una conversación por 8 horas, 1 semana o para siempre. Se guarda en
`chat_participants.is_muted` / `muted_until` (columnas ya existentes). Los avisos (socket y push al
celular) ya respetan el silencio en `notificaciones_globales._contexto_conversacion`, que además
trata como NO silenciado un `muted_until` ya vencido: así el silencio temporal se vence solo, sin
tarea de limpieza. «Siempre» = `muted_until` NULL.

Rutas (sobre bp_chat, registradas al importar en controlador_chat.py):
- PUT/POST /api/chat/conversations/<id>/silenciar   body {"duracion": "8h"|"1semana"|"siempre"}
- DELETE   /api/chat/conversations/<id>/silenciar    -> quita el silencio
  (+ alias español /conversaciones/<id>/silenciar)
Respuesta: {exito, silenciado, silenciado_hasta}. Emite Socket.IO `conversacion_silenciada` a la
sala `user_<id>` para que todos los equipos de la persona se actualicen.
"""
import os
from datetime import datetime, timedelta, timezone

import psycopg2
from flask import jsonify, request

from interfaces.api.chat_base import bp_chat, obtener_usuario_id, requiere_autenticacion

# duración admitida -> delta (None = para siempre)
OPCIONES = {'8h': timedelta(hours=8), '1semana': timedelta(days=7), 'siempre': None}
_ALIAS = {'8horas': '8h', '8': '8h', '1s': '1semana', 'semana': '1semana', '7d': '1semana',
          '1week': '1semana', 'permanente': 'siempre', 'always': 'siempre', 'si': 'siempre'}


def _conexion():
    return psycopg2.connect(os.environ['DATABASE_URL'])


def _participa(cur, conv_id, user_id):
    cur.execute("SELECT 1 FROM chat_participants WHERE conversation_id=%s AND user_id=%s AND is_active=TRUE",
                (conv_id, user_id))
    return cur.fetchone() is not None


def _avisar(user_id, conv_id, silenciado, hasta):
    try:
        from interfaces.websocket import manejador_websocket as mw
        if mw.socketio:
            mw.socketio.emit('conversacion_silenciada',
                             {'conversation_id': conv_id, 'silenciado': silenciado,
                              'silenciado_hasta': hasta.isoformat() if hasta else None},
                             room=f'user_{int(user_id)}')
    except Exception as e:
        print(f'[silenciar] aviso: {e}')


@bp_chat.route('/conversations/<int:conversacion_id>/silenciar', methods=['PUT', 'POST'])
@bp_chat.route('/conversaciones/<int:conversacion_id>/silenciar', methods=['PUT', 'POST'])
@requiere_autenticacion
def silenciar_conversacion(conversacion_id):
    user_id = obtener_usuario_id()
    cuerpo = request.get_json(silent=True) or {}
    dur = str(cuerpo.get('duracion') or cuerpo.get('duration') or '').strip().lower()
    dur = _ALIAS.get(dur, dur)
    if dur not in OPCIONES:
        return jsonify({'exito': False, 'mensaje': 'duracion debe ser 8h, 1semana o siempre'}), 400
    delta = OPCIONES[dur]
    hasta = (datetime.now(timezone.utc) + delta) if delta else None
    try:
        with _conexion() as con, con.cursor() as cur:
            if not _participa(cur, conversacion_id, user_id):
                return jsonify({'exito': False, 'mensaje': 'No participa en esta conversación'}), 403
            cur.execute("UPDATE chat_participants SET is_muted=TRUE, muted_until=%s "
                        "WHERE conversation_id=%s AND user_id=%s", (hasta, conversacion_id, user_id))
    except Exception as e:
        print(f'[silenciar] fijar {conversacion_id}/{user_id}: {e}')
        return jsonify({'exito': False, 'mensaje': 'No se pudo silenciar'}), 500
    _avisar(user_id, conversacion_id, True, hasta)
    return jsonify({'exito': True, 'silenciado': True,
                    'silenciado_hasta': hasta.isoformat() if hasta else None}), 200


@bp_chat.route('/conversations/<int:conversacion_id>/silenciar', methods=['DELETE'])
@bp_chat.route('/conversaciones/<int:conversacion_id>/silenciar', methods=['DELETE'])
@requiere_autenticacion
def quitar_silencio(conversacion_id):
    user_id = obtener_usuario_id()
    try:
        with _conexion() as con, con.cursor() as cur:
            if not _participa(cur, conversacion_id, user_id):
                return jsonify({'exito': False, 'mensaje': 'No participa en esta conversación'}), 403
            cur.execute("UPDATE chat_participants SET is_muted=FALSE, muted_until=NULL "
                        "WHERE conversation_id=%s AND user_id=%s", (conversacion_id, user_id))
    except Exception as e:
        print(f'[silenciar] quitar {conversacion_id}/{user_id}: {e}')
        return jsonify({'exito': False, 'mensaje': 'No se pudo quitar el silencio'}), 500
    _avisar(user_id, conversacion_id, False, None)
    return jsonify({'exito': True, 'silenciado': False, 'silenciado_hasta': None}), 200
