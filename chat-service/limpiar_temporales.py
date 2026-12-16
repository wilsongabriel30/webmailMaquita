# -*- coding: utf-8 -*-
"""Borra de verdad los mensajes temporales ya caducados (los que al leer ya se ocultan).

Para cada mensaje con metadata.expira_en en el pasado: se quitan sus adjuntos (filas de
media y, si se puede, el archivo físico), se vacía el contenido y se marca eliminado para
todos, dejando solo el tombstone para no romper hilos ni paginación.

Idempotente y acotado por lote. Uso (desde chat-service):
  DATABASE_URL=... venv/bin/python3 limpiar_temporales.py [--lote N] [--dry-run]
Pensado para cron cada 10 min. No usa el framework: psycopg2 directo, barato para cron.
"""
import os
import sys

import psycopg2

LOTE = 500
for i, arg in enumerate(sys.argv):
    if arg == "--lote" and i + 1 < len(sys.argv):
        try:
            LOTE = int(sys.argv[i + 1])
        except ValueError:
            pass
DRY = "--dry-run" in sys.argv

dsn = os.getenv("DATABASE_URL")
if not dsn:
    raise SystemExit("Falta DATABASE_URL")

# Carpeta base de adjuntos del chat (misma que usa el envío multipart).
BASE_UPLOADS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "uploads", "chat")


def _borrar_archivo(ruta_publica):
    """Mejor esfuerzo: borra el archivo físico de un adjunto /uploads/chat/<conv>/<file>."""
    if not ruta_publica:
        return
    try:
        rel = ruta_publica.split("/uploads/chat/", 1)[-1].lstrip("/")
        destino = os.path.join(BASE_UPLOADS, rel)
        if os.path.isfile(destino) and os.path.abspath(destino).startswith(os.path.abspath(BASE_UPLOADS)):
            os.remove(destino)
    except Exception:
        pass


total = 0
with psycopg2.connect(dsn) as con, con.cursor() as cur:
    cur.execute("SELECT to_regclass('public.chat_messages')")
    if cur.fetchone()[0] is None:
        print("nada que limpiar: no existe chat_messages")
        raise SystemExit(0)

    while True:
        cur.execute(
            "SELECT id FROM chat_messages "
            "WHERE is_deleted = FALSE AND metadata ? 'expira_en' "
            "AND (metadata->>'expira_en')::timestamptz <= NOW() "
            "ORDER BY id LIMIT %s",
            (LOTE,),
        )
        ids = [r[0] for r in cur.fetchall()]
        if not ids:
            break

        # Archivos físicos de esos mensajes (mejor esfuerzo, antes de borrar las filas).
        cur.execute("SELECT file_path FROM chat_message_media WHERE message_id = ANY(%s)", (ids,))
        rutas = [r[0] for r in cur.fetchall()]

        if DRY:
            print(f"[dry-run] se limpiarían {len(ids)} mensajes y {len(rutas)} adjuntos")
            total += len(ids)
            if len(ids) < LOTE:
                break
            # En dry-run no se modifica nada: evitar bucle infinito.
            break

        for r in rutas:
            _borrar_archivo(r)
        cur.execute("DELETE FROM chat_message_media WHERE message_id = ANY(%s)", (ids,))
        cur.execute(
            "UPDATE chat_messages "
            "SET is_deleted = TRUE, deleted_for_everyone = TRUE, deleted_at = NOW(), "
            "    content = NULL, "
            "    metadata = COALESCE(metadata, '{}'::jsonb) || jsonb_build_object('temporal_borrado', true) "
            "WHERE id = ANY(%s)",
            (ids,),
        )
        con.commit()
        total += len(ids)
        if len(ids) < LOTE:
            break

print(f"OK — {total} mensajes temporales caducados limpiados.")
