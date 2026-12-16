# -*- coding: utf-8 -*-
"""Llamadas grupales que nadie contestó: cuentan como «perdidas» (T-109, 12/11/2026).

Al invitar a alguien a una conferencia (al crearla o al sumarlo en marcha) se le da un plazo para entrar.
Si no entró ni la rechazó, se anota una fila en `chat_llamadas` (tipo `conferencia`, estado `sin_respuesta`,
con la persona como destinataria), se le retira el timbre (`call_cancelled` con `room_id`) y se le envían
sus `contadores`. Una llamada rechazada a propósito no se anota: la persona ya la vio.
"""
import os

import psycopg2

PLAZO = int(os.getenv('CHAT_CONFERENCIA_PLAZO_TIMBRE', '45'))   # segundos de timbre antes de darla por perdida


def vigilar(socketio, conf, room_id, caller_id, caller_nombre, ids, plazo=None):
    """Lanza la espera en segundo plano. `conf` es el registro de la sala (se consulta al vencer el plazo)."""
    ids = sorted({int(i) for i in (ids or []) if str(i).isdigit()})
    if not ids:
        return

    def _esperar():
        socketio.sleep(plazo or PLAZO)
        for pid in ids:
            try:
                if str(pid) in conf.get('participants', {}) or str(pid) in conf.get('rechazos', set()):
                    continue
                _anotar(room_id, caller_id, pid, conf.get('conversation_id'))
                socketio.emit('call_cancelled', {'room_id': room_id, 'motivo': 'sin_respuesta'}, room=f'user_{pid}')
                socketio.emit('chat_llamada_perdida', {'de_nombre': caller_nombre, 'etiqueta': 'llamada grupal',
                                                       'conversation_id': conf.get('conversation_id')}, room=f'user_{pid}')
                from interfaces.api.contadores_app import emitir_contadores
                emitir_contadores([pid])
            except Exception as e:
                print(f'[conferencia perdida] {room_id} -> {pid}: {e}')

    socketio.start_background_task(_esperar)


def _anotar(room_id, caller_id, callee_id, conversation_id):
    try:
        conv = int(conversation_id) if conversation_id else None
    except (TypeError, ValueError):
        conv = None
    with psycopg2.connect(os.environ['DATABASE_URL']) as con, con.cursor() as cur:
        cur.execute("""INSERT INTO chat_llamadas (room, tipo, caller_id, callee_id, conversation_id, estado, duracion_segundos)
                       VALUES (%s, 'conferencia', %s, %s, %s, 'sin_respuesta', 0)""",
                    (str(room_id)[:120], int(caller_id), int(callee_id), conv))
