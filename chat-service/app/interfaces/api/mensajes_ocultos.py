# -*- coding: utf-8 -*-
"""«Eliminar para mí» real (13/11/2026).

Oculta un mensaje SOLO para quien lo elimina, en todos sus equipos, sea propio o ajeno, sin afectar a
los demás. Se guarda en una tabla mensaje↔usuario; el listado de mensajes lo respeta (filtro en
chat_mensajes_obtener). «Para todos» sigue siendo cosa del autor y con plazo (lo maneja la ruta de
eliminar). El esquema de chat_messages NO se toca: `is_deleted` seguiría siendo global.
"""
import os
import psycopg2

_tabla_lista = False


def _conexion():
    return psycopg2.connect(os.environ['DATABASE_URL'])


def asegurar_tabla():
    global _tabla_lista
    if _tabla_lista:
        return
    try:
        with _conexion() as con, con.cursor() as cur:
            cur.execute("""CREATE TABLE IF NOT EXISTS chat_mensajes_ocultos (
                               usuario_id INTEGER NOT NULL,
                               message_id INTEGER NOT NULL,
                               oculto_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                               PRIMARY KEY (usuario_id, message_id))""")
            cur.execute("CREATE INDEX IF NOT EXISTS ix_chat_mensajes_ocultos_msg "
                        "ON chat_mensajes_ocultos (message_id)")
        _tabla_lista = True
    except Exception as e:
        print(f'[ocultos] no se pudo asegurar la tabla: {e}')


def ocultar_para_usuario(db_session, usuario_id, mensaje_id):
    """Oculta el mensaje para esta persona. Devuelve (ok, codigo, conversation_id).
    Exige que la persona participe en la conversación del mensaje."""
    from sqlalchemy import text
    fila = db_session.execute(text(
        "SELECT m.conversation_id FROM chat_messages m "
        "JOIN chat_participants p ON p.conversation_id = m.conversation_id "
        "   AND p.user_id = :u AND p.is_active = TRUE "
        "WHERE m.id = :mid"
    ), {'u': usuario_id, 'mid': mensaje_id}).fetchone()
    if not fila:
        return False, 'no_participa', None
    conv_id = fila[0]
    db_session.execute(text(
        "INSERT INTO chat_mensajes_ocultos (usuario_id, message_id) VALUES (:u, :mid) "
        "ON CONFLICT (usuario_id, message_id) DO NOTHING"
    ), {'u': usuario_id, 'mid': mensaje_id})
    db_session.commit()
    return True, None, conv_id


def ocultos_de(db_session, usuario_id, ids):
    """Conjunto de message_id ocultos para esta persona, de los ids dados."""
    if not ids:
        return set()
    try:
        from sqlalchemy import text
        filas = db_session.execute(text(
            "SELECT message_id FROM chat_mensajes_ocultos "
            "WHERE usuario_id = :u AND message_id = ANY(:ids)"
        ), {'u': usuario_id, 'ids': list(ids)}).fetchall()
        return {f[0] for f in filas}
    except Exception:
        return set()
