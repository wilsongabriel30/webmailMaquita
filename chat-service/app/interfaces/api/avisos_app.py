# -*- coding: utf-8 -*-
"""Canal de avisos del chat para la app (17/11/2026): alta y baja del teléfono.

- POST /api/chat/avisos/registrar  {device_id, device_name?, platform?, avisos?}
      → {exito, push: {protocolo, servidor, tema, contenido} | null}
  `push` es null mientras el canal no esté publicado hacia fuera (la app vuelve a preguntar).
- POST /api/chat/avisos/baja       {device_id} → {exito}

El canal es el ntfy propio del servidor de chat (`interfaces.websocket.canal_avisos`).
Se registran en bp_chat al importar este módulo.
"""
from interfaces.api.chat_base import *  # noqa: F401,F403
from interfaces.websocket import canal_avisos


def _device_id(datos):
    valor = str((datos or {}).get('device_id') or '').strip()
    return valor if 8 <= len(valor) <= 128 else None


@bp_chat.route('/avisos/registrar', methods=['POST'])
@requiere_autenticacion
def registrar_avisos():
    usuario_id = obtener_usuario_id()
    datos = request.get_json(silent=True) or {}
    device_id = _device_id(datos)
    if not device_id:
        return jsonify({'exito': False, 'error': 'device_id debe tener entre 8 y 128 caracteres'}), 400
    servidor = canal_avisos.url_publica()
    if not (canal_avisos.activo() and servidor):
        return jsonify({'exito': True, 'push': None}), 200
    avisos = datos.get('avisos')
    try:
        tema, quiere = canal_avisos.registrar(
            usuario_id, device_id,
            (str(datos.get('device_name') or '')[:120] or None),
            (str(datos.get('platform') or '')[:20] or None),
            avisos if isinstance(avisos, bool) else None)
    except Exception as e:
        print('[canal-avisos] registro fallido de %s: %s' % (usuario_id, e))
        return jsonify({'exito': False, 'error': 'no se pudo registrar el teléfono'}), 500
    return jsonify({'exito': True, 'avisos': quiere, 'push': {
        'protocolo': 'ntfy', 'servidor': servidor, 'tema': tema, 'contenido': 'ninguno'}}), 200


@bp_chat.route('/avisos/baja', methods=['POST'])
@requiere_autenticacion
def baja_avisos():
    usuario_id = obtener_usuario_id()
    device_id = _device_id(request.get_json(silent=True) or {})
    if not device_id:
        return jsonify({'exito': False, 'error': 'device_id debe tener entre 8 y 128 caracteres'}), 400
    try:
        canal_avisos.baja(usuario_id, device_id)
    except Exception as e:
        print('[canal-avisos] baja fallida de %s: %s' % (usuario_id, e))
        return jsonify({'exito': False, 'error': 'no se pudo dar de baja'}), 500
    return jsonify({'exito': True}), 200
