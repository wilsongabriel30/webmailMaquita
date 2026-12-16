# -*- coding: utf-8 -*-
"""Mensajes temporales — rutas HTTP (se registran en bp_chat al importar).

  GET  /conversations/<id>/temporales   → estado del temporizador
  POST /conversations/<id>/temporales   → encender/apagar/cambiar (cualquier participante)

Alias en español con /conversaciones/<id>/temporales. La lógica está en chat_temporales.py.
"""
from interfaces.api.chat_base import *  # noqa: F401,F403
from interfaces.api import chat_temporales


def _es_participante(sesion, conversacion_id, usuario_id):
    """True si la persona participa (activa) en la conversación."""
    try:
        from sqlalchemy import text
        fila = sesion.execute(text(
            "SELECT 1 FROM chat_participants "
            "WHERE conversation_id = :c AND user_id = :u AND is_active = TRUE"
        ), {'c': int(conversacion_id), 'u': int(usuario_id)}).fetchone()
        return fila is not None
    except Exception:
        return False


def _sesion():
    ses = g.get('db_session_chat')
    if not ses:
        ses = obtener_gestor().session()
        g.db_session_chat = ses
    return ses


@bp_chat.route('/conversations/<int:conversacion_id>/temporales', methods=['GET'])
@bp_chat.route('/conversaciones/<int:conversacion_id>/temporales', methods=['GET'])
@requiere_autenticacion
def obtener_temporales(conversacion_id):
    """Estado del temporizador de mensajes temporales de la conversación."""
    usuario_id = obtener_usuario_id()
    ses = _sesion()
    if not _es_participante(ses, conversacion_id, usuario_id):
        return jsonify({'success': False, 'exito': False,
                        'mensaje': 'No participa en esta conversación'}), 403
    seg = chat_temporales.duracion_conversacion(ses, conversacion_id) or 0
    return jsonify({
        'success': True,
        'exito': True,
        'activo': seg > 0,
        'duracion': seg,
        'etiqueta': chat_temporales.etiqueta(seg),
        'opciones': [{'duracion': k, 'etiqueta': v}
                     for k, v in sorted(chat_temporales.OPCIONES.items())],
    }), 200


@bp_chat.route('/conversations/<int:conversacion_id>/temporales', methods=['POST'])
@bp_chat.route('/conversaciones/<int:conversacion_id>/temporales', methods=['POST'])
@requiere_autenticacion
def fijar_temporales(conversacion_id):
    """Enciende, apaga o cambia el temporizador. Cuerpo JSON: {"duracion": <segundos>}
    (0 para desactivar). Cualquier participante activo puede cambiarlo."""
    usuario_id = obtener_usuario_id()
    ses = _sesion()
    if not _es_participante(ses, conversacion_id, usuario_id):
        return jsonify({'success': False, 'exito': False,
                        'mensaje': 'No participa en esta conversación'}), 403
    datos = request.get_json(silent=True) or {}
    crudo = datos.get('duracion')
    if crudo is None:
        crudo = datos.get('duration')
    seg = chat_temporales.normalizar_duracion(crudo)
    if seg is None:
        return jsonify({'success': False, 'exito': False,
                        'mensaje': 'Duración no válida'}), 400
    if not chat_temporales.fijar_duracion(ses, conversacion_id, seg):
        return jsonify({'success': False, 'exito': False,
                        'mensaje': 'No se pudo guardar'}), 500
    # Avisar en vivo a la conversación para que todos actualicen el indicador.
    try:
        emitir_a_conversacion(conversacion_id, 'temporales_cambiado', {
            'c': conversacion_id,
            'duracion': seg,
            'etiqueta': chat_temporales.etiqueta(seg),
            'por': usuario_id,
        })
    except Exception:
        pass
    return jsonify({
        'success': True,
        'exito': True,
        'activo': seg > 0,
        'duracion': seg,
        'etiqueta': chat_temporales.etiqueta(seg),
    }), 200
