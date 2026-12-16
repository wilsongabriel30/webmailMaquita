# -*- coding: utf-8 -*-
"""Rutas del nombre para mostrar (13/11/2026). Ver nombre_mostrar.py.

- GET    /api/chat/yo/nombre-mostrar            -> {nombre_mostrar, nombre_oficial}
- PUT    /api/chat/yo/nombre-mostrar  {nombre}  -> fija (o lo quita si viene vacío/null)
  (alias POST). Códigos de error: nombre_invalido | limite_diario | error.
- POST   /api/chat/admin/nombre-mostrar/restablecer  {usuario_id}  -> solo Tecnología (master)
Emite Socket.IO `user_updated {user_id, nombre_mostrar}` a todos para que web y celulares se actualicen.
"""
from flask import jsonify, request

from interfaces.api.chat_base import bp_chat, obtener_usuario_id, requiere_autenticacion
from interfaces.api import nombre_mostrar


def _nombre_oficial(usuario_id):
    try:
        import os
        import psycopg2
        with psycopg2.connect(os.environ['DATABASE_URL']) as con, con.cursor() as cur:
            cur.execute("SELECT COALESCE(NULLIF(TRIM(full_name),''), username, email) "
                        "FROM usuarios WHERE id = %s", (usuario_id,))
            f = cur.fetchone()
        return f[0] if f else None
    except Exception:
        return None


def _avisar(usuario_id, valor):
    try:
        from interfaces.websocket import manejador_websocket as mw
        if mw.socketio:
            mw.socketio.emit('user_updated', {'user_id': int(usuario_id), 'nombre_mostrar': valor})
    except Exception as e:
        print(f'[nombre-mostrar] aviso: {e}')


@bp_chat.route('/yo/nombre-mostrar', methods=['GET'])
@requiere_autenticacion
def obtener_nombre_mostrar():
    uid = obtener_usuario_id()
    return jsonify({'exito': True, 'nombre_mostrar': nombre_mostrar.leer(uid),
                    'nombre_oficial': _nombre_oficial(uid), 'max_largo': 40,
                    'cambios_por_dia': nombre_mostrar.MAX_CAMBIOS_DIA}), 200


@bp_chat.route('/yo/nombre-mostrar', methods=['PUT', 'POST'])
@requiere_autenticacion
def fijar_nombre_mostrar():
    uid = obtener_usuario_id()
    cuerpo = request.get_json(silent=True) or {}
    valor = cuerpo.get('nombre', cuerpo.get('nombre_mostrar', cuerpo.get('display_name')))
    if valor is None or str(valor).strip() == '':
        nombre_mostrar.restablecer(uid, actor=uid)
        _avisar(uid, None)
        return jsonify({'exito': True, 'nombre_mostrar': None,
                        'nombre_oficial': _nombre_oficial(uid)}), 200
    ok, res = nombre_mostrar.fijar(uid, valor, actor=uid)
    if not ok:
        mensajes = {'nombre_invalido': 'Use de 2 a 40 letras (sin correos, enlaces ni emojis)',
                    'limite_diario': 'Alcanzó el máximo de cambios por hoy',
                    'error': 'No se pudo guardar el nombre'}
        return jsonify({'exito': False, 'codigo': res, 'mensaje': mensajes.get(res, res)}), 400
    _avisar(uid, res)
    return jsonify({'exito': True, 'nombre_mostrar': res, 'nombre_oficial': _nombre_oficial(uid)}), 200


@bp_chat.route('/admin/nombre-mostrar/restablecer', methods=['POST'])
@requiere_autenticacion
def restablecer_nombre_mostrar_admin():
    actor = obtener_usuario_id()
    try:
        from interfaces.api.chat_archivar_admin import _es_master
        if not _es_master():
            return jsonify({'exito': False, 'mensaje': 'Solo Tecnología'}), 403
    except Exception:
        return jsonify({'exito': False, 'mensaje': 'Solo Tecnología'}), 403
    cuerpo = request.get_json(silent=True) or {}
    try:
        objetivo = int(cuerpo.get('usuario_id'))
    except (TypeError, ValueError):
        return jsonify({'exito': False, 'mensaje': 'usuario_id inválido'}), 400
    nombre_mostrar.restablecer(objetivo, actor=actor)
    _avisar(objetivo, None)
    return jsonify({'exito': True, 'usuario_id': objetivo, 'nombre_mostrar': None}), 200
