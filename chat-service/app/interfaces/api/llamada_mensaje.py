# -*- coding: utf-8 -*-
"""Mensaje de llamada en el hilo de la conversación (13/11/2026).

Al terminar una llamada se registra en `chat_llamadas` (historial) y, además, se deja un mensaje en la
conversación para que se pinte como tarjeta. Como el CHECK de `chat_messages.message_type` NO admite
'call', se usa un mensaje de SISTEMA ('system') con los datos en `metadata.call`; al leer, la app lo
recibe como `type:"call"` con `modo`, `resultado`, `duracion_s`, `de_id`, `para_id`. El texto queda de
respaldo para clientes viejos y alimenta el «último mensaje» de la conversación.
"""
import json
import uuid

_MODO = {'audio': 'audio', 'video': 'video', 'conferencia': 'conferencia'}
_RESULTADO = {'completada': 'contestada', 'sin_respuesta': 'sin_respuesta',
              'rechazada': 'rechazada', 'cancelada': 'cancelada'}


def _texto(modo, resultado, duracion_s):
    icono = '📹' if modo == 'video' else '📞'
    if resultado == 'contestada':
        mm, ss = divmod(int(duracion_s or 0), 60)
        return f'{icono} Llamada · {mm:02d}:{ss:02d}'
    etqs = {'sin_respuesta': 'Sin respuesta', 'rechazada': 'Rechazada', 'cancelada': 'Cancelada'}
    return f'{icono} Llamada · {etqs.get(resultado, resultado)}'


def registrar_en_hilo(sesion, conversation_id, de_id, para_id, tipo, estado, duracion_s, llamada_id=None):
    """Inserta el mensaje de llamada (tipo 'system' + metadata.call). Devuelve el id o None.
    Nunca lanza: si falla, el historial ya quedó registrado y el chat sigue funcionando."""
    if not (sesion is not None and conversation_id and de_id):
        return None
    try:
        from sqlalchemy import text
        modo = _MODO.get(tipo, 'audio')
        resultado = _RESULTADO.get(estado, estado)
        meta = {'call': True, 'modo': modo, 'resultado': resultado,
                'duracion_s': int(duracion_s or 0), 'de_id': int(de_id),
                'para_id': int(para_id) if para_id else None}
        if llamada_id:
            meta['llamada_id'] = llamada_id
        fila = sesion.execute(text(
            "INSERT INTO chat_messages (public_id, conversation_id, sender_id, content, message_type, "
            "metadata, created_at, updated_at) "
            "VALUES (:pid, :conv, :sender, :content, 'system', (:meta)::jsonb, NOW(), NOW()) RETURNING id"
        ), {'pid': str(uuid.uuid4()), 'conv': int(conversation_id), 'sender': int(de_id),
            'content': _texto(modo, resultado, duracion_s),
            'meta': json.dumps(meta, ensure_ascii=False)}).fetchone()
        sesion.commit()
        return fila[0] if fila else None
    except Exception as e:
        try:
            sesion.rollback()
        except Exception:
            pass
        print(f'[llamada-mensaje] no se pudo registrar en el hilo: {e}')
        return None
