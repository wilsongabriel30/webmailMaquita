# -*- coding: utf-8 -*-
"""Novedades del chat para la app Android (Punto 2, 13/11/2026).

Dos rutas pensadas para que la app sepa qué conversaciones tienen mensajes nuevos
SIN cambiar ningún estado, y marque «entregado» solo cuando ella lo decida:

- GET  /api/chat/novedades
      Solo lectura. Devuelve las conversaciones con mensajes sin leer para la
      persona (conversación, último mensaje, quién lo envió, cuándo y el contador).
      NO marca entregado ni leído (a diferencia de abrir la lista de mensajes de una
      conversación, que sí marca entregado).

- POST /api/chat/conversations/<id>/entregado   {ids:[...]}  ó  {hasta_mensaje_id: N}
      Marca como ENTREGADOS a la persona los mensajes ajenos indicados (o todos los
      ajenos hasta un id). Es el paso explícito y separado del de lectura.

Fechas: ISO 8601 CON huso de Ecuador (-05:00), para que la app no tenga que suponerlo.
"""
from datetime import datetime, timezone, timedelta

from sqlalchemy import text

from interfaces.api.chat_base import *  # noqa: F401,F403
from interfaces.api.chat_base import (  # noqa: E402
    bp_chat, obtener_usuario_id, obtener_gestor, requiere_autenticacion,
)

# Ecuador no tiene horario de verano: huso fijo -05:00.
_ECUADOR = timezone(timedelta(hours=-5))


def _iso_ec(valor):
    """datetime (naive, hora local de Ecuador) → ISO 8601 con huso -05:00. None si no hay."""
    if valor is None:
        return None
    try:
        if valor.tzinfo is None:
            valor = valor.replace(tzinfo=_ECUADOR)
        return valor.isoformat()
    except Exception:
        return None


def _sesion_bd():
    db = g.get('db_session_chat')
    if not db:
        db = obtener_gestor().session()
        g.db_session_chat = db
    return db


@bp_chat.route('/novedades', methods=['GET'])
@requiere_autenticacion
def novedades():
    """Conversaciones con mensajes sin leer, SIN marcar nada (solo lectura)."""
    uid = obtener_usuario_id()
    limite = request.args.get('limit', 50, type=int)
    limite = max(1, min(limite, 100))
    db = _sesion_bd()

    filas = db.execute(text("""
        SELECT c.id, c.conversation_type, c.name, c.avatar_path,
               COALESCE(p.unread_count, 0) AS no_leidos,
               lm.id AS lm_id, lm.content, lm.message_type, lm.sender_id, lm.created_at,
               u.full_name, u.username, u.email
        FROM chat_participants p
        JOIN chat_conversations c ON c.id = p.conversation_id AND c.is_active
        LEFT JOIN LATERAL (
            SELECT m.id, m.content, m.message_type, m.sender_id, m.created_at
            FROM chat_messages m
            WHERE m.conversation_id = c.id
              AND NOT m.is_deleted
              AND (p.cleared_at IS NULL OR m.created_at > p.cleared_at)
            ORDER BY m.id DESC
            LIMIT 1
        ) lm ON TRUE
        LEFT JOIN usuarios u ON u.id = lm.sender_id
        WHERE p.user_id = :uid
          AND p.is_active
          AND NOT COALESCE(p.is_archived, FALSE)
          AND COALESCE(p.unread_count, 0) > 0
        ORDER BY lm.created_at DESC NULLS LAST
        LIMIT :limite
    """), {'uid': uid, 'limite': limite}).fetchall()

    conversaciones = []
    total = 0
    for f in filas:
        no_leidos = int(f[4] or 0)
        total += no_leidos
        conversaciones.append({
            'conversation_id': f[0],
            'conversation_type': f[1] or 'direct',
            'name': f[2],
            'avatar': f[3],
            'unread_count': no_leidos,
            'no_leidos': no_leidos,
            'ultimo_mensaje': {
                'id': f[5],
                'content': f[6],
                'contenido': f[6],
                'message_type': f[7] or 'text',
                'tipo': f[7] or 'text',
                'sender_id': f[8],
                'remitente_id': f[8],
                'remitente_nombre': f[10] or f[11] or f[12],
                'created_at': _iso_ec(f[9]),
                'creado_en': _iso_ec(f[9]),
            } if f[5] else None,
        })

    return jsonify({
        'exito': True, 'success': True,
        'conversaciones': conversaciones,
        'conversations': conversaciones,
        'total_conversaciones': len(conversaciones),
        'total_no_leidos': total,
        'consultado_en': datetime.now(_ECUADOR).isoformat(timespec='seconds'),
    }), 200


@bp_chat.route('/conversations/<int:conversacion_id>/entregado', methods=['POST'])
@bp_chat.route('/conversaciones/<int:conversacion_id>/entregado', methods=['POST'])  # Alias español
@requiere_autenticacion
def marcar_entregado(conversacion_id: int):
    """Marca como ENTREGADOS a la persona los mensajes ajenos indicados (paso explícito)."""
    uid = obtener_usuario_id()
    db = _sesion_bd()

    # Participación: solo un participante activo puede marcar.
    es_part = db.execute(text("""
        SELECT 1 FROM chat_participants
        WHERE conversation_id = :c AND user_id = :u AND is_active LIMIT 1
    """), {'c': conversacion_id, 'u': uid}).fetchone()
    if not es_part:
        return jsonify({'exito': False, 'success': False, 'mensaje': 'Sin acceso'}), 403

    datos = request.get_json(silent=True) or {}
    ids = datos.get('ids') or datos.get('mensajes') or []
    hasta = datos.get('hasta_mensaje_id') or datos.get('up_to_id')

    try:
        ids = [int(x) for x in ids if str(x).strip().isdigit()]
    except Exception:
        ids = []

    # Con «hasta_mensaje_id»: todos los ajenos de la conversación hasta ese id.
    if not ids and hasta:
        filas = db.execute(text("""
            SELECT id FROM chat_messages
            WHERE conversation_id = :c AND sender_id <> :u AND NOT is_deleted AND id <= :h
        """), {'c': conversacion_id, 'u': uid, 'h': int(hasta)}).fetchall()
        ids = [f[0] for f in filas]

    if not ids:
        return jsonify({'exito': True, 'success': True, 'entregados': [], 'total': 0}), 200

    from interfaces.api.estado_entrega import registrar_entrega_al_listar
    nuevos = registrar_entrega_al_listar(db, conversacion_id, uid, ids)

    if nuevos:
        try:
            emitir_a_conversacion(conversacion_id, 'msg_status',  # noqa: F405
                                  {'ids': nuevos, 'c': conversacion_id,
                                   'status': 'delivered', 'by': uid})
        except Exception:
            pass

    return jsonify({'exito': True, 'success': True,
                    'entregados': nuevos, 'total': len(nuevos)}), 200
