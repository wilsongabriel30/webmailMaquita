# -*- coding: utf-8 -*-
"""Conferencias grandes del chat (paso 4 del plan del grupo «Nacional», 15/12/2026; rehecho a pedido de Wilson).

En un grupo de solo avisos (p. ej. «Nacional») o con más de LIMITE_TIMBRE invitados, la conferencia del chat (LiveKit)
NO timbra a cada persona: se publica en el grupo un aviso «Conferencia en curso · Unirse» y cada quien entra cuando
lo ve, con el micrófono silenciado. Solo la inicia quien puede escribir en el grupo (administradores o con permiso).
Pueden entrar todos los miembros activos del grupo. La conferencia sigue abierta mientras quede alguien.
"""
import json
import time
import uuid
from typing import Optional

LIMITE_TIMBRE = 40
CONFERENCIAS = {}   # referencia a active_conferences de ws_conferencias (la pone registrar())


def _sesion():
    from infraestructura.base_datos.base import obtener_gestor
    return obtener_gestor().session()


def es_grande(conversacion_id, n_invitados: int) -> bool:
    if n_invitados > LIMITE_TIMBRE:
        return True
    if not conversacion_id:
        return False
    try:
        from sqlalchemy import text
        s = _sesion()
        try:
            return bool(s.execute(text("SELECT coalesce((settings->>'solo_avisos')::boolean, false) "
                                       "FROM chat_conversations WHERE id = :c"), {'c': int(conversacion_id)}).scalar())
        finally:
            s.close()
    except Exception:
        return False


def miembros(conversacion_id) -> set:
    from sqlalchemy import text
    s = _sesion()
    try:
        return {str(r[0]) for r in s.execute(text(
            "SELECT user_id FROM chat_participants WHERE conversation_id = :c AND coalesce(is_active, true)"),
            {'c': int(conversacion_id)})}
    finally:
        s.close()


def _aviso(socketio, conf, room_id, activa: bool, quien: str = ''):
    conv = conf.get('conversation_id')
    if not conv:
        return
    texto = (f"📹 {quien} inició una conferencia del grupo. Entra con «Unirse»." if activa
             else "📹 Terminó la conferencia del grupo.")
    meta = {'conferencia_grupo': {'room_id': room_id, 'room_name': conf.get('room_name'), 'tipo': conf.get('tipo'),
                                  'activa': activa}}
    try:
        from sqlalchemy import text
        s = _sesion()
        try:
            fila = s.execute(text(
                "INSERT INTO chat_messages (public_id, conversation_id, sender_id, content, message_type, metadata, "
                "created_at, updated_at) VALUES (:pid, :c, :u, :t, 'system', (:m)::jsonb, NOW(), NOW()) "
                "RETURNING id, created_at"),
                {'pid': str(uuid.uuid4()), 'c': int(conv), 'u': int(conf['creator']), 't': texto,
                 'm': json.dumps(meta, ensure_ascii=False)}).fetchone()
            s.commit()
        finally:
            s.close()
        socketio.emit('new_message', {'id': fila[0], 'conversation_id': int(conv), 'sender_id': int(conf['creator']),
                                      'content': texto, 'message_type': 'system', 'metadata': meta,
                                      'created_at': fila[1].isoformat()}, room=f"conversation_{conv}")
    except Exception as e:
        print(f'[conferencia grande] no se pudo publicar el aviso: {e}')
    socketio.emit('conference_aviso', dict(meta['conferencia_grupo'], conversation_id=int(conv)),
                  room=f"conversation_{conv}")


def iniciar(socketio, conf, room_id, quien):
    conf['grande'] = True
    conf['invitados'] = set(conf.get('invitados') or set()) | miembros(conf['conversation_id'])
    _aviso(socketio, conf, room_id, True, quien)


def terminar(socketio, conf, room_id):
    _aviso(socketio, conf, room_id, False)


def activa_de(conversacion_id) -> Optional[dict]:
    for rid, c in list(CONFERENCIAS.items()):
        if c.get('grande') and str(c.get('conversation_id')) == str(conversacion_id):
            return {'room_id': rid, 'room_name': c.get('room_name'), 'tipo': c.get('tipo'),
                    'personas': len(c.get('participants') or {}), 'desde': int(c.get('created_at') or time.time())}
    return None
