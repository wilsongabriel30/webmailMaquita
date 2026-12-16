# -*- coding: utf-8 -*-
"""Rastro de los accesos de administradores a conversaciones ajenas.

Cada vez que un master lista las conversaciones o lee los mensajes de una desde el panel de
administración, queda una fila en `chat_auditoria_admin` (quién, qué, cuándo, desde dónde).
La tabla solo admite altas: un disparador rechaza modificar o borrar filas.
Si el rastro no se puede guardar, el acceso no se concede.
"""
import logging
import os

logger = logging.getLogger(__name__)
_tabla_lista = False


def _asegurar_tabla(cur):
    global _tabla_lista
    if _tabla_lista:
        return
    cur.execute("""
        CREATE TABLE IF NOT EXISTS chat_auditoria_admin (
            id BIGSERIAL PRIMARY KEY,
            admin_id INTEGER NOT NULL,
            accion VARCHAR(40) NOT NULL,
            conversacion_id INTEGER,
            es_participante BOOLEAN,
            detalle VARCHAR(200),
            ip VARCHAR(64),
            agente VARCHAR(200),
            fecha TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
    cur.execute("""
        CREATE OR REPLACE FUNCTION chat_auditoria_admin_solo_altas() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'chat_auditoria_admin solo admite altas';
        END $$ LANGUAGE plpgsql""")
    cur.execute("DROP TRIGGER IF EXISTS chat_auditoria_admin_inmutable ON chat_auditoria_admin")
    cur.execute("""
        CREATE TRIGGER chat_auditoria_admin_inmutable
        BEFORE UPDATE OR DELETE ON chat_auditoria_admin
        FOR EACH ROW EXECUTE FUNCTION chat_auditoria_admin_solo_altas()""")
    _tabla_lista = True


def registrar(admin_id, accion, conversacion_id=None, detalle=None, ip=None, agente=None):
    """Guarda el acceso. Devuelve True si quedó registrado."""
    try:
        import psycopg2
        con = psycopg2.connect(os.environ['DATABASE_URL'])
        try:
            con.autocommit = True
            cur = con.cursor()
            _asegurar_tabla(cur)
            participa = None
            if conversacion_id is not None:
                cur.execute(
                    "SELECT EXISTS (SELECT 1 FROM chat_participants "
                    "WHERE conversation_id = %s AND user_id = %s)",
                    (conversacion_id, admin_id))
                participa = bool(cur.fetchone()[0])
            cur.execute(
                "INSERT INTO chat_auditoria_admin "
                "(admin_id, accion, conversacion_id, es_participante, detalle, ip, agente) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (admin_id, accion, conversacion_id, participa,
                 (detalle or None) and str(detalle)[:200],
                 (ip or None) and str(ip)[:64], (agente or None) and str(agente)[:200]))
        finally:
            con.close()
        logger.warning("ACCESO_ADMIN_CHAT admin=%s accion=%s conversacion=%s", admin_id, accion, conversacion_id)
        return True
    except Exception as e:  # sin rastro no hay acceso: quien llama debe negar
        logger.error("ACCESO_ADMIN_CHAT_SIN_RASTRO admin=%s accion=%s: %s", admin_id, accion, type(e).__name__)
        return False
