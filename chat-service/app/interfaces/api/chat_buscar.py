# -*- coding: utf-8 -*-
"""Búsqueda de mensajes (ruta HTTP).

Extraído de controlador_chat.py el 28/08/2026. La ruta se registra en `bp_chat` al importar
este módulo (lo hace controlador_chat.py, que sigue siendo el punto de entrada).

Mejorado el 13/11/2026 para la app móvil (tipo WhatsApp): más campos por resultado, fechas en
ISO 8601 con huso de Ecuador (-05:00), paginación (`limit`/`offset`/`before_id`), ámbito por
conversación y agrupación por conversación. La lógica vive en el módulo `chat_buscar_app.py`
(código modular); aquí solo se leen los parámetros y se devuelve el JSON. Se mantiene la
compatibilidad con la respuesta anterior (no se quitó ningún campo).
"""
from interfaces.api.chat_base import *  # noqa: F401,F403  (bp_chat, request, jsonify, g, autenticación…)

from interfaces.api.chat_buscar_app import buscar_mensajes as _buscar_mensajes

# =============================================================================
# BUSQUEDA DE MENSAJES (dentro de una conversacion o en TODAS) — rapida por SQL
# =============================================================================


@bp_chat.route("/buscar-mensajes", methods=["GET"])
@requiere_autenticacion
def buscar_mensajes():
    """Busca mensajes por contenido.

    Parámetros (query string):
      - q                (texto a buscar; mínimo 2 caracteres)
      - conversation_id  (opcional: buscar solo dentro de esa conversación)
      - limit            (opcional: tope 50; por defecto 20)
      - offset           (opcional: desplazamiento para paginar)
      - before_id        (opcional: id del mensaje desde el cual seguir hacia atrás;
                          tiene prioridad sobre offset)

    Respeta siempre: participación activa, `cleared_at` y `is_deleted = FALSE`.
    """
    usuario_id = obtener_usuario_id()

    ses = g.get("db_session_chat")
    if not ses:
        ses = obtener_gestor().session()
        g.db_session_chat = ses

    respuesta = _buscar_mensajes(
        ses,
        usuario_id,
        q=request.args.get("q"),
        conversation_id=request.args.get("conversation_id"),
        limit=request.args.get("limit"),
        offset=request.args.get("offset"),
        before_id=request.args.get("before_id"),
    )
    return jsonify(respuesta), 200
