# -*- coding: utf-8 -*-
"""Sumar a alguien a una conferencia que ya está en marcha (12/11/2026).

Evento Socket.IO `conference_add`: {room_id, participants: [{id, nombre}], tipo: 'audio'|'video'}.
Lo puede pedir cualquiera que ya esté invitado a esa sala. A la persona nueva se la añade a los invitados
(sin eso el servidor no la deja entrar) y se le avisa igual que en una llamada grupal: `conference_incoming`
para la web y `notificacion` de tipo llamada para la app de escritorio.
Respuesta a quien lo pidió: `conference_add_result` {ok, invitados: [ids], motivo}.
"""
import logging
from urllib.parse import quote

from flask import session
from flask_socketio import emit

logger = logging.getLogger(__name__)
MAXIMO_POR_PEDIDO = 10


def registrar(socketio, conferencias):
    @socketio.on('conference_add')
    def manejar_conference_add(data):
        usuario_id = session.get('usuario_id')
        usuario_nombre = session.get('usuario_nombre', 'Usuario')
        if not usuario_id:
            return
        data = data or {}
        room_id = data.get('room_id')
        conf = conferencias.get(room_id)
        if not conf:
            emit('conference_add_result', {'ok': False, 'motivo': 'sin_sala'})
            return
        if str(usuario_id) not in conf.get('invitados', set()):
            logger.warning(f"[Conference] agregar denegado: {usuario_id} no está en {room_id}")
            emit('conference_add_result', {'ok': False, 'motivo': 'no_autorizado'})
            return
        dentro = set(conf.get('participants', {}).keys())
        nuevos = []
        for p in (data.get('participants') or [])[:MAXIMO_POR_PEDIDO]:
            pid = str((p or {}).get('id', ''))
            if pid.isdigit() and pid != str(usuario_id) and pid not in dentro and int(pid) not in nuevos:
                nuevos.append(int(pid))
        if not nuevos:
            emit('conference_add_result', {'ok': False, 'motivo': 'nadie_que_agregar'})
            return
        conf.setdefault('invitados', set()).update(str(i) for i in nuevos)
        tipo = 'video' if data.get('tipo') == 'video' else 'audio'
        avisar(socketio, room_id, conf, usuario_id, usuario_nombre, tipo, nuevos)
        try:   # T-109: si no entra ni rechaza en el plazo, le cuenta como llamada perdida
            from interfaces.websocket import ws_conferencia_perdidas
            ws_conferencia_perdidas.vigilar(socketio, conf, room_id, usuario_id, usuario_nombre, nuevos)
        except Exception as _e:
            print(f"[conferencia perdida] no se pudo vigilar: {_e}")
        logger.info(f"[Conference] {usuario_nombre} ({usuario_id}) sumó a {nuevos} en {room_id}")
        emit('conference_add_result', {'ok': True, 'invitados': nuevos})


def avisar(socketio, room_id, conf, usuario_id, usuario_nombre, tipo, ids):
    """Timbre para las personas nuevas: mismo formato que la invitación inicial de una llamada grupal."""
    room_name = conf.get('room_name') or 'Llamada grupal'
    conversation_id = conf.get('conversation_id')
    try:
        from interfaces.websocket.notificaciones_globales import avatar_usuario, emitir, URL_BASE
        avatar = avatar_usuario(usuario_id)
    except Exception:
        avatar, emitir, URL_BASE = None, None, 'https://mail.example.org'
    ya = [{'id': int(u), 'name': n} for u, n in conf.get('participants', {}).items() if str(u).isdigit()]
    for pid in ids:
        socketio.emit('conference_incoming', {
            'room_id': room_id, 'room_name': room_name, 'conversation_id': conversation_id,
            'caller_id': usuario_id, 'caller_name': usuario_nombre, 'avatar': avatar,
            'tipo': tipo, 'participants': ya, 'en_curso': True,
        }, room=f"user_{pid}")
    if not emitir:
        return
    try:
        base = (f"{URL_BASE}/chat/conferencia?role=guest&room={quote(str(room_id))}"
                f"&name={quote(str(room_name))}&conv={conversation_id or ''}")
        emitir(ids, 'llamada', f"{room_name}: " + ('videollamada grupal' if tipo == 'video' else 'llamada grupal'),
               f"{usuario_nombre} te suma a una llamada en curso · toca para unirte",
               base + ('&video=1' if tipo == 'video' else ''),
               {'origen': 'llamadas', 'avatar': avatar, 'url_video': base + '&video=1', 'url_voz': base,
                'llamada_id': str(room_id),
                'llamada': {'grupal': True, 'en_curso': True, 'tipo': tipo, 'room_id': room_id, 'room_name': room_name,
                            'conversacion_id': conversation_id, 'caller_id': usuario_id, 'caller_name': usuario_nombre}})
    except Exception as e:
        print(f"[notificaciones] sumar a llamada grupal: {e}")
