# -*- coding: utf-8 -*-
"""Idempotencia del envío REST de mensajes de chat (app Android, 13/11/2026).

El identificador de cliente (`client_id`) es el MISMO concepto que el campo `t` del
evento `send` del canal en vivo: un texto único por mensaje (hasta 64 caracteres)
que permite repetir un envío sin crear otro. La deduplicación durable la hace el
servicio/repositorio por la columna `chat_messages.client_id`
(`ServicioChat.enviar_mensaje` ya la usa y `buscar_por_client_id` la consulta), así
que sobrevive a reinicios y vale para TODAS las instancias. Aquí solo se lee el
identificador del cuerpo y se arma la respuesta de «duplicado» para el envío con
adjuntos, que comprueba antes de guardar los ficheros.

Claves aceptadas en el cuerpo (JSON o multipart): client_id, cliente_id, t, clientId.
"""


def leer_client_id(datos):
    """Identificador de cliente del cuerpo (hasta 64 caracteres) o None."""
    if not isinstance(datos, dict):
        return None
    crudo = (datos.get('client_id') or datos.get('cliente_id')
             or datos.get('t') or datos.get('clientId'))
    if not crudo:
        return None
    cid = str(crudo).strip()
    return cid[:64] if cid else None


def buscar_existente(repo_mensaje, client_id):
    """Mensaje ya guardado con ese identificador, o None (idempotencia durable por columna)."""
    if not (repo_mensaje and client_id):
        return None
    try:
        return repo_mensaje.buscar_por_client_id(client_id)
    except Exception:
        return None


def respuesta_duplicado(mensaje, usuario_id):
    """Respuesta REST de un envío repetido (mismo client_id), sin crear otro."""
    try:
        from aplicacion.servicios.servicio_chat import MensajeDTO
        dto = MensajeDTO.desde_entidad(mensaje).__dict__
    except Exception:
        dto = {}
    return {
        'exito': True, 'success': True,
        'mensaje': 'Mensaje ya enviado (idempotente)', 'duplicado': True,
        'message': {
            'id': dto.get('id') or getattr(mensaje, 'id', None),
            'content': dto.get('contenido'),
            'message_type': dto.get('tipo', 'text'),
            'sender_id': dto.get('remitente_id') or usuario_id,
            'created_at': dto.get('creado_en'),
            'escrito_en': dto.get('escrito_en'),
            'is_own_message': True,
        },
        'datos': {'mensaje': dto},
    }
