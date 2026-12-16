#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Grupo «Nacional» del chat (15/12/2026, pedido de Wilson).

Todo el personal entra solo: usuario activo con ficha vigente en estado «Activo» o «Consultor Externo».
- Alta o reingreso: participante activo con joined_at = cleared_at = ahora (solo ve desde su llegada).
- Baja (desvinculado o usuario desactivado): is_active = false, left_at = ahora (sus mensajes se quedan).
- El grupo es de solo avisos (escriben sus administradores y quien tenga puede_escribir).
Se ejecuta cada 10 min (chat-nacional.timer). Uso: venv/bin/python sincronizar_nacional.py [--simular]
"""
import os
import sys
from sqlalchemy import create_engine, text

ENV = '/opt/maquita-webmail/chat-service/.env'
ESTADOS = ('Activo', 'Consultor Externo')
CREADOR = 14  # Wilson Arguello: administrador inicial del grupo

ELEGIBLES = """
    SELECT u.id FROM usuarios u
    JOIN trabajadores t ON t.id = u.trabajador_id AND t.es_version_actual
    WHERE u.active AND t.estado IN :estados
"""


def url_bd():
    for linea in open(ENV, encoding='utf-8'):
        if linea.startswith('DATABASE_URL='):
            return linea.split('=', 1)[1].strip().strip('"\'')
    raise SystemExit('Sin DATABASE_URL en ' + ENV)


def main(simular=False):
    from sqlalchemy import bindparam
    motor = create_engine(url_bd(), pool_pre_ping=True)
    with motor.begin() as con:
        fila = con.execute(text("SELECT id FROM chat_conversations WHERE settings->>'automatico' = 'nacional' "
                                "ORDER BY id LIMIT 1")).fetchone()
        if fila:
            cid = fila[0]
        else:
            cid = con.execute(text(
                "INSERT INTO chat_conversations (conversation_type, name, description, is_active, settings, created_by, created_at, updated_at) "
                "VALUES ('group', 'Nacional', :d, true, CAST(:s AS jsonb), :u, now(), now()) RETURNING id"),
                {'d': 'Todo el personal de Maquita. Entradas y salidas automáticas desde nómina. '
                      'Grupo de avisos: escriben sus administradores.',
                 's': '{"automatico": "nacional", "solo_avisos": true}', 'u': CREADOR}).scalar()
            con.execute(text("INSERT INTO chat_participants (conversation_id, user_id, role, is_active, joined_at, cleared_at) "
                             "VALUES (:c, :u, 'admin', true, now(), now())"), {'c': cid, 'u': CREADOR})
            print(f'Grupo Nacional creado: conversación {cid}')
        q_eleg = text(ELEGIBLES).bindparams(bindparam('estados', expanding=True))
        elegibles = {r[0] for r in con.execute(q_eleg, {'estados': list(ESTADOS)})}
        actuales = {r[0]: r[1] for r in con.execute(text(
            "SELECT user_id, coalesce(is_active, true) FROM chat_participants WHERE conversation_id = :c"), {'c': cid})}
        altas = sorted(elegibles - set(actuales))
        reingresos = sorted(u for u in elegibles if actuales.get(u) is False)
        bajas = sorted(u for u, activo in actuales.items() if activo and u not in elegibles)
        print(f'Nacional {cid}: elegibles {len(elegibles)}, altas {len(altas)}, reingresos {len(reingresos)}, bajas {len(bajas)}')
        if simular:
            print('  (simulación: sin cambios)', 'altas', altas[:10], 'bajas', bajas[:10])
            raise SystemExit(0)
        for u in altas:
            con.execute(text("INSERT INTO chat_participants (conversation_id, user_id, role, is_active, joined_at, cleared_at, unread_count) "
                             "VALUES (:c, :u, 'member', true, now(), now(), 0)"), {'c': cid, 'u': u})
        for u in reingresos:
            con.execute(text("UPDATE chat_participants SET is_active = true, left_at = NULL, joined_at = now(), "
                             "cleared_at = now(), unread_count = 0 WHERE conversation_id = :c AND user_id = :u"), {'c': cid, 'u': u})
        for u in bajas:
            con.execute(text("UPDATE chat_participants SET is_active = false, left_at = now() "
                             "WHERE conversation_id = :c AND user_id = :u"), {'c': cid, 'u': u})


if __name__ == '__main__':
    main('--simular' in sys.argv)
