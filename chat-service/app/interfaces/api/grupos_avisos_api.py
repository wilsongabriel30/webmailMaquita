# -*- coding: utf-8 -*-
"""
Grupos de solo avisos (paso 3 del plan del grupo «Nacional», 15/12/2026).
=========================================================================
Se suma a `grupos_api.py` (mismo blueprint, se importa al final de ese módulo):

    GET /api/chat/conversations/<id>/escritura               → ¿puedo escribir aquí? (para bloquear el cuadro de escribir)
    PUT /api/chat/conversations/<id>/grupo/solo-avisos         {activo: bool}  → solo master/master_admin
    PUT /api/chat/conversations/<id>/miembros/<uid>/escribir   {puede: bool}   → administradores del grupo o master

Reglas (decisión de Wilson): cualquiera crea grupos normales y nombra administradores; convertir un grupo en «solo
avisos» lo hace solo la administración (master). En un grupo de solo avisos escriben los administradores y las personas
a las que se dé permiso. La base de datos lo garantiza con el disparador `trg_chat_solo_avisos`.
Cada cambio queda en `chat_auditoria_grupos` (quién, qué, cuándo).
"""
import json

import psycopg2.extras
from flask import jsonify, request

from interfaces.api.grupos_api import NOTAS_DESC, _conexion, _emitir, _es_admin, _es_miembro, _uid, bp_grupos


def _es_master(cur, uid):
    cur.execute("SELECT role FROM usuarios WHERE id=%s", (uid,))
    f = cur.fetchone()
    return bool(f and str(f[0]) in ('master', 'master_admin'))


def _ajustes(cur, conv_id):
    cur.execute("SELECT COALESCE(settings, '{}'::jsonb) FROM chat_conversations WHERE id=%s AND conversation_type='group'",
                (conv_id,))
    f = cur.fetchone()
    return (f[0] or {}) if f else None


def _auditar(cur, conv_id, uid, accion, detalle):
    cur.execute("""CREATE TABLE IF NOT EXISTS chat_auditoria_grupos (
                       id bigserial PRIMARY KEY, conversation_id int NOT NULL, usuario_id int NOT NULL,
                       accion text NOT NULL, detalle jsonb, creado_en timestamptz NOT NULL DEFAULT now())""")
    cur.execute("INSERT INTO chat_auditoria_grupos (conversation_id, usuario_id, accion, detalle) VALUES (%s,%s,%s,%s)",
                (conv_id, uid, accion, json.dumps(detalle)))


def extras_detalle(cur, conv_id, uid, miembros):
    """Campos extra para GET /grupo: estado de solo avisos y quién puede escribir."""
    aj = _ajustes(cur, conv_id) or {}
    cur.execute("SELECT user_id FROM chat_participants WHERE conversation_id=%s AND is_active AND puede_escribir IS TRUE",
                (conv_id,))
    con_permiso = {r[0] for r in cur.fetchall()}
    for m in miembros:
        m['puede_escribir'] = bool(m.get('es_admin') or m['id'] in con_permiso)
    return {'solo_avisos': bool(aj.get('solo_avisos')), 'automatico': aj.get('automatico') or None,
            'soy_master': _es_master(cur, uid)}


@bp_grupos.route('/<int:conv_id>/escritura', methods=['GET'])
def escritura(conv_id):
    uid = _uid()
    if not uid:
        return jsonify({'success': False, 'error': 'No autenticado'}), 401
    with _conexion() as con, con.cursor() as cur:
        cur.execute("""SELECT COALESCE((c.settings->>'solo_avisos')::boolean, false), c.settings->>'automatico',
                              COALESCE(p.role = 'admin' OR p.puede_escribir IS TRUE, false), c.created_by = %s,
                              p.user_id IS NOT NULL
                         FROM chat_conversations c
                         LEFT JOIN chat_participants p ON p.conversation_id = c.id AND p.user_id = %s AND p.is_active
                        WHERE c.id = %s""", (uid, uid, conv_id))
        f = cur.fetchone()
    if not f:
        return jsonify({'success': False, 'error': 'Conversación no encontrada'}), 404
    solo, auto, permiso, creador, miembro = f
    conferencia = None
    if miembro:   # conferencia grande en curso en este grupo (aviso «Unirse»)
        try:
            from interfaces.websocket.conferencia_grande import activa_de
            conferencia = activa_de(conv_id)
        except Exception:
            conferencia = None
    return jsonify({'success': True, 'solo_avisos': bool(solo), 'automatico': auto,
                    'puedo_escribir': (not solo) or bool(permiso) or bool(creador), 'conferencia': conferencia})


@bp_grupos.route('/<int:conv_id>/grupo/solo-avisos', methods=['PUT'])
def cambiar_solo_avisos(conv_id):
    uid = _uid()
    if not uid:
        return jsonify({'success': False, 'error': 'No autenticado'}), 401
    activo = bool((request.get_json(silent=True) or {}).get('activo'))
    with _conexion() as con, con.cursor() as cur:
        if not _es_master(cur, uid):
            return jsonify({'success': False, 'error': 'Solo la administración del sistema convierte un grupo en «solo avisos»'}), 403
        aj = _ajustes(cur, conv_id)
        if aj is None:
            return jsonify({'success': False, 'error': 'Grupo no encontrado'}), 404
        cur.execute("SELECT description FROM chat_conversations WHERE id=%s", (conv_id,))
        if (cur.fetchone() or [''])[0] == NOTAS_DESC:
            return jsonify({'success': False, 'error': 'No aplica a «Mis notas»'}), 400
        if aj.get('automatico') and not activo:
            return jsonify({'success': False, 'error': 'Un grupo automático sigue siendo de solo avisos'}), 400
        cur.execute("""UPDATE chat_conversations SET settings = COALESCE(settings,'{}'::jsonb) || %s::jsonb, updated_at = NOW()
                        WHERE id=%s""", (json.dumps({'solo_avisos': activo}), conv_id))
        _auditar(cur, conv_id, uid, 'solo_avisos', {'activo': activo})
    _emitir(conv_id, 'conversation_updated', {'conversation_id': conv_id, 'solo_avisos': activo, 'by': uid})
    return jsonify({'success': True, 'solo_avisos': activo})


@bp_grupos.route('/<int:conv_id>/miembros/<int:miembro_id>/escribir', methods=['PUT'])
def cambiar_escribir(conv_id, miembro_id):
    uid = _uid()
    if not uid:
        return jsonify({'success': False, 'error': 'No autenticado'}), 401
    puede = bool((request.get_json(silent=True) or {}).get('puede'))
    with _conexion() as con, con.cursor() as cur:
        if not (_es_admin(cur, conv_id, uid) or _es_master(cur, uid)):
            return jsonify({'success': False, 'error': 'Solo un administrador del grupo da permiso para escribir'}), 403
        if not _es_miembro(cur, conv_id, miembro_id):
            return jsonify({'success': False, 'error': 'Esa persona no es miembro del grupo'}), 404
        cur.execute("UPDATE chat_participants SET puede_escribir=%s WHERE conversation_id=%s AND user_id=%s AND is_active",
                    (True if puede else None, conv_id, miembro_id))
        _auditar(cur, conv_id, uid, 'puede_escribir', {'miembro': miembro_id, 'puede': puede})
    _emitir(conv_id, 'conversation_updated', {'conversation_id': conv_id, 'miembro_id': miembro_id,
                                              'puede_escribir': puede, 'by': uid})
    return jsonify({'success': True, 'miembro_id': miembro_id, 'puede_escribir': puede})
