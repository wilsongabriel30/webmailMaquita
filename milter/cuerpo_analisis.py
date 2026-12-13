"""Cuerpo completo para el análisis y mensaje leído una sola vez (13/12/2026).

Antes el milter guardaba solo los primeros 12 MB del cuerpo (MAX_BODY). Con adjuntos de más de
~8,8 MB el analizador veía el archivo cortado y lo daba por limpio sin avisar, y en el correo
entrante de ese tamaño no se analizaban los adjuntos. Ahora:

- MAX_BODY (12 MB) sigue siendo solo el tope para REESCRIBIR el cuerpo (Safe Links).
- MAX_ANALISIS es el tope de lo que se guarda para ANALIZAR; cubre `message_size_limit` de
  Postfix (50 MB). Si un mensaje lo supera queda marcado `X-Maquita-Scan: partial`.
- El mensaje se interpreta una vez por correo y se reutiliza (antes, dos o tres veces).
"""
from __future__ import annotations

import os
from email import message_from_bytes

MAX_ANALISIS = int(os.getenv("MILTER_MAX_ANALISIS_BYTES", str(56 * 1024 * 1024)))
# Tope por adjunto del analizador (ya existía en el milter como número suelto).
MAX_ADJUNTO = 25_000_000


def guardar_trozo(st: dict, datos: bytes, max_reescribir: int) -> None:
    """Acumula el cuerpo hasta MAX_ANALISIS y marca los dos estados por separado."""
    if len(st["body"]) < MAX_ANALISIS:
        st["body"].extend(datos or b"")
    else:
        st["cortado"] = True          # ni siquiera cabe para analizar: análisis parcial
    if len(st["body"]) >= max_reescribir:
        st["trunc"] = True            # cuerpo grande: no reescribir (entregar intacto)


def mensaje(st: dict):
    """Mensaje interpretado, una sola vez por correo. Solo lectura: no modificarlo."""
    m = st.get("_mensaje")
    if m is None:
        raw = b"\r\n".join(f"{n}: {t}".encode("utf-8", "replace") for n, t in st["headers"]) \
            + b"\r\n\r\n" + bytes(st["body"])
        m = message_from_bytes(raw)
        st["_mensaje"] = m
    return m
