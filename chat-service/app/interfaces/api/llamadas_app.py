# -*- coding: utf-8 -*-
"""Llamadas desde la app: consultar estado y aceptar/rechazar por REST (sin esperar al socket).

Cuando el teléfono despierta por el aviso de «llamada entrante» aún no tiene el socket
conectado. Con estas rutas puede: ver si la llamada sigue sonando y contestar o rechazar
desde la propia notificación. Son idempotentes (volver a pulsar no hace daño).

La señalización en vivo sigue en `ws_llamadas` (socket); aquí se reutiliza el estado en
Redis (`llamada_estado`) y se emiten los mismos eventos al llamante para que todo cuadre.
Se registran en bp_chat al importar este módulo.
"""
import time
from interfaces.api.chat_base import *  # noqa: F401,F403
from interfaces.websocket import llamada_estado
from interfaces.websocket import estado_presencia


def _socketio():
    try:
        from interfaces.websocket import manejador_websocket as _ws
        return _ws.socketio
    except Exception:
        return None


@bp_chat.route('/llamadas/estado', methods=['GET'])
@requiere_autenticacion
def estado_llamada():
    """Estado de un intento de llamada (para el teléfono recién despertado por el aviso)."""
    usuario_id = obtener_usuario_id()
    llamada_id = (request.args.get('llamada_id') or '').strip()
    if not llamada_id:
        return jsonify({'exito': False, 'error': 'falta llamada_id'}), 400
    datos = llamada_estado.obtener(llamada_id)
    if not datos:
        # No existe o ya caducó del todo: para el cliente, vencida.
        return jsonify({'exito': True, 'estado': 'vencida', 'llamada_id': llamada_id}), 200
    # Solo los dos implicados pueden consultarla.
    if int(usuario_id) not in (int(datos.get('de_id', 0)), int(datos.get('a_id', 0))):
        return jsonify({'exito': False, 'error': 'no autorizado'}), 403
    return jsonify({
        'exito': True,
        'llamada_id': llamada_id,
        'estado': datos.get('estado'),
        'sala': datos.get('sala'),
        'modo': datos.get('modo'),
        'de_id': datos.get('de_id'),
        'de_nombre': datos.get('de_nombre'),
        'chat_id': datos.get('chat_id'),
        'vence_en': datos.get('vence_en'),
    }), 200


def _solo_destinatario(datos, usuario_id):
    """El que acepta/rechaza debe ser el destinatario (a_id) de la llamada."""
    return datos and int(datos.get('a_id', 0)) == int(usuario_id)


@bp_chat.route('/llamadas/<llamada_id>/aceptar', methods=['POST'])
@requiere_autenticacion
def aceptar_llamada(llamada_id):
    """Acepta la llamada desde la notificación (equivale a call_accepted). Idempotente."""
    usuario_id = obtener_usuario_id()
    datos = llamada_estado.obtener(llamada_id)
    if not datos:
        return jsonify({'exito': False, 'error': 'llamada no vigente', 'estado': 'vencida'}), 409
    if not _solo_destinatario(datos, usuario_id):
        return jsonify({'exito': False, 'error': 'no autorizado'}), 403
    de_id = int(datos['de_id'])
    # Idempotencia: si ya estaba contestada, devolver OK con los datos de la sala.
    if datos.get('estado') == 'contestada':
        return jsonify({'exito': True, 'estado': 'contestada', 'sala': datos.get('sala'),
                        'modo': datos.get('modo')}), 200
    if datos.get('estado') in ('cancelada', 'rechazada', 'vencida'):
        return jsonify({'exito': False, 'estado': datos.get('estado'),
                        'error': 'la llamada ya terminó'}), 409
    llamada_estado.marcar(llamada_id, 'contestada', {'contestada_por': usuario_id, 'contestada_en': time.time()})
    try:
        from flask import request as _pet
        _agente = (_pet.headers.get('User-Agent') or '')[:120]
        print(f"[WebRTC] call_accepted: usuario {usuario_id} contesta a {de_id} desde la app (aviso de llamada; {_agente})", flush=True)
    except Exception:
        pass
    # Marcar a ambos «en llamada» (para ocupado) y avisar al llamante por socket.
    estado_presencia.marcar_en_llamada(de_id, True)
    estado_presencia.marcar_en_llamada(usuario_id, True)
    sio = _socketio()
    if sio:
        try:
            sio.emit('call_accepted', {'accepted_by': usuario_id, 'llamada_id': llamada_id},
                     room=f'user_{de_id}')
            # Callar las OTRAS sesiones del propio destinatario (web/escritorio) y su teléfono.
            sio.emit('call_cancelled', {'from': de_id, 'caller_id': de_id,
                                        'motivo': 'contestada_en_otro_dispositivo',
                                        'llamada_id': llamada_id}, room=f'user_{usuario_id}')
        except Exception:
            pass
    # Aviso «fin» al propio destinatario (sus otros equipos dejan de sonar aunque estén cerrados).
    try:
        from interfaces.websocket import avisos_llamada
        avisos_llamada.fin(usuario_id, llamada_id, 'contestada_en_otro_dispositivo')
    except Exception:
        pass
    return jsonify({'exito': True, 'estado': 'contestada', 'sala': datos.get('sala'),
                    'modo': datos.get('modo')}), 200


@bp_chat.route('/llamadas/<llamada_id>/rechazar', methods=['POST'])
@requiere_autenticacion
def rechazar_llamada(llamada_id):
    """Rechaza la llamada desde la notificación (equivale a call_reject). Idempotente."""
    usuario_id = obtener_usuario_id()
    datos = llamada_estado.obtener(llamada_id)
    if not datos:
        return jsonify({'exito': True, 'estado': 'vencida'}), 200
    if not _solo_destinatario(datos, usuario_id):
        return jsonify({'exito': False, 'error': 'no autorizado'}), 403
    de_id = int(datos['de_id'])
    if datos.get('estado') in ('rechazada', 'cancelada', 'vencida'):
        return jsonify({'exito': True, 'estado': datos.get('estado')}), 200
    if datos.get('estado') == 'contestada':
        return jsonify({'exito': False, 'estado': 'contestada',
                        'error': 'ya fue contestada'}), 409
    llamada_estado.marcar(llamada_id, 'rechazada', {'rechazada_por': usuario_id})
    sio = _socketio()
    if sio:
        try:
            sio.emit('call_rejected', {'rejected_by': usuario_id, 'llamada_id': llamada_id},
                     room=f'user_{de_id}')
            sio.emit('call_cancelled', {'from': de_id, 'caller_id': de_id, 'motivo': 'rechazada',
                                        'llamada_id': llamada_id}, room=f'user_{usuario_id}')
        except Exception:
            pass
    try:
        from interfaces.websocket import avisos_llamada
        avisos_llamada.fin(usuario_id, llamada_id, 'rechazada')
    except Exception:
        pass
    return jsonify({'exito': True, 'estado': 'rechazada'}), 200
