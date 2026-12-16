# -*- coding: utf-8 -*-
"""Nombre para mostrar que elige cada persona (13/11/2026).

Cada quien puede elegir cómo aparece (p. ej. «Viviana Jines») y todos la ven así en el celular, la web
y Teams Maquita. El nombre OFICIAL del directorio se conserva siempre: el nombre para mostrar se suma
(`nombre` + `nombre_mostrar`), nunca lo reemplaza en la ficha. Se guarda en el chat (no se toca `nomina`)
y queda registro de cada cambio (quién, cuándo, valor anterior). Tecnología puede restablecerlo.

Validación: 2 a 40 caracteres, letras (con tildes/ñ), espacios, punto, apóstrofo y guion; sin correos,
enlaces ni emojis. Límite: 3 cambios por día y por persona.
"""
import os
import re

import psycopg2

_tabla_lista = False
MAX_CAMBIOS_DIA = 3
_PERMITIDO = re.compile(r"^[A-Za-zÁÉÍÓÚáéíóúÑñÜü .'\-]{2,40}$")
_LETRA = re.compile(r"[A-Za-zÁÉÍÓÚáéíóúÑñÜü]")


def _conexion():
    return psycopg2.connect(os.environ['DATABASE_URL'])


def asegurar_tabla():
    global _tabla_lista
    if _tabla_lista:
        return
    try:
        with _conexion() as con, con.cursor() as cur:
            cur.execute("""CREATE TABLE IF NOT EXISTS chat_nombre_mostrar (
                               usuario_id INTEGER PRIMARY KEY,
                               nombre TEXT NOT NULL,
                               actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW())""")
            cur.execute("""CREATE TABLE IF NOT EXISTS chat_nombre_mostrar_log (
                               id BIGSERIAL PRIMARY KEY,
                               usuario_id INTEGER NOT NULL,
                               anterior TEXT,
                               nuevo TEXT,
                               actor INTEGER,
                               momento TIMESTAMPTZ NOT NULL DEFAULT NOW())""")
            cur.execute("CREATE INDEX IF NOT EXISTS ix_chat_nombre_mostrar_log_usuario "
                        "ON chat_nombre_mostrar_log (usuario_id, momento DESC)")
        _tabla_lista = True
    except Exception as e:
        print(f'[nombre-mostrar] no se pudo asegurar la tabla: {e}')


def validar(nombre):
    """Devuelve el nombre limpio o None si no es válido."""
    s = re.sub(r'\s+', ' ', (nombre or '').strip())
    if not (2 <= len(s) <= 40):
        return None
    if '@' in s or 'http' in s.lower():
        return None
    if not _PERMITIDO.match(s):
        return None
    if len(_LETRA.findall(s)) < 2:
        return None
    return s


def leer(usuario_id):
    try:
        with _conexion() as con, con.cursor() as cur:
            asegurar_tabla()
            cur.execute("SELECT nombre FROM chat_nombre_mostrar WHERE usuario_id = %s", (usuario_id,))
            f = cur.fetchone()
        return f[0] if f else None
    except Exception as e:
        print(f'[nombre-mostrar] leer {usuario_id}: {e}')
        return None


def resolver(db_session, ids):
    """{usuario_id: nombre_mostrar} de los ids que tengan uno. Usa la sesión del chat (SQLAlchemy)."""
    if not ids or db_session is None:
        return {}
    try:
        from sqlalchemy import text
        filas = db_session.execute(text(
            "SELECT usuario_id, nombre FROM chat_nombre_mostrar WHERE usuario_id = ANY(:ids)"
        ), {'ids': list(ids)}).fetchall()
        return {f[0]: f[1] for f in filas if f[1]}
    except Exception:
        return {}


def ids_por_nombre(db_session, texto_busqueda, limite=20):
    """ids cuyo nombre_mostrar contiene el texto (para que la búsqueda encuentre por ese nombre)."""
    t = re.sub(r'\s+', ' ', (texto_busqueda or '').strip())
    if len(t) < 2 or db_session is None:
        return []
    try:
        from sqlalchemy import text
        filas = db_session.execute(text(
            "SELECT usuario_id FROM chat_nombre_mostrar WHERE nombre ILIKE :q LIMIT :lim"
        ), {'q': f'%{t}%', 'lim': limite}).fetchall()
        return [f[0] for f in filas]
    except Exception:
        return []


def _cambios_hoy(cur, usuario_id):
    cur.execute("SELECT COUNT(*) FROM chat_nombre_mostrar_log "
                "WHERE usuario_id = %s AND momento::date = CURRENT_DATE", (usuario_id,))
    return cur.fetchone()[0]


def fijar(usuario_id, nombre, actor=None):
    """Fija el nombre para mostrar. Devuelve (ok, codigo_o_nombre).
    codigos: nombre_invalido | limite_diario | error."""
    limpio = validar(nombre)
    if not limpio:
        return False, 'nombre_invalido'
    try:
        with _conexion() as con, con.cursor() as cur:
            asegurar_tabla()
            cur.execute("SELECT nombre FROM chat_nombre_mostrar WHERE usuario_id = %s", (usuario_id,))
            fila = cur.fetchone()
            anterior = fila[0] if fila else None
            if anterior == limpio:
                return True, limpio  # sin cambios, no gasta cupo
            if _cambios_hoy(cur, usuario_id) >= MAX_CAMBIOS_DIA:
                return False, 'limite_diario'
            cur.execute("""INSERT INTO chat_nombre_mostrar (usuario_id, nombre, actualizado_en)
                           VALUES (%s, %s, NOW())
                           ON CONFLICT (usuario_id) DO UPDATE SET nombre = EXCLUDED.nombre, actualizado_en = NOW()""",
                        (usuario_id, limpio))
            cur.execute("INSERT INTO chat_nombre_mostrar_log (usuario_id, anterior, nuevo, actor) VALUES (%s,%s,%s,%s)",
                        (usuario_id, anterior, limpio, actor or usuario_id))
        return True, limpio
    except Exception as e:
        print(f'[nombre-mostrar] fijar {usuario_id}: {e}')
        return False, 'error'


def restablecer(usuario_id, actor=None):
    """Quita el nombre para mostrar (vuelve al oficial). Lo usa la persona o Tecnología."""
    try:
        with _conexion() as con, con.cursor() as cur:
            asegurar_tabla()
            cur.execute("SELECT nombre FROM chat_nombre_mostrar WHERE usuario_id = %s", (usuario_id,))
            fila = cur.fetchone()
            if not fila:
                return True
            cur.execute("DELETE FROM chat_nombre_mostrar WHERE usuario_id = %s", (usuario_id,))
            cur.execute("INSERT INTO chat_nombre_mostrar_log (usuario_id, anterior, nuevo, actor) VALUES (%s,%s,NULL,%s)",
                        (usuario_id, fila[0], actor or usuario_id))
        return True
    except Exception as e:
        print(f'[nombre-mostrar] restablecer {usuario_id}: {e}')
        return False
