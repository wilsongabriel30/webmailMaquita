# -*- coding: utf-8 -*-
"""Plazos de edición/eliminación de un mensaje (13/11/2026).

El servidor dice hasta cuándo se puede editar o eliminar «para todos» cada mensaje, para que la app no
ofrezca lo que el servidor va a rechazar. Los plazos son los mismos del dominio
(tipos_chat: editar 30 min, eliminar 60 min).
"""
from datetime import datetime, timedelta, timezone

MIN_EDITAR = 30 * 60      # 30 min
MIN_ELIMINAR = 60 * 60    # 60 min


def _como_dt(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    try:
        d = datetime.fromisoformat(str(v).replace('Z', '+00:00'))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def limites(creado_en):
    """(puede_editar_hasta, puede_eliminar_hasta) en ISO, o (None, None) si no hay fecha."""
    base = _como_dt(creado_en)
    if base is None:
        return None, None
    return ((base + timedelta(seconds=MIN_EDITAR)).isoformat(),
            (base + timedelta(seconds=MIN_ELIMINAR)).isoformat())


def dentro_de_plazo(creado_en, segundos):
    base = _como_dt(creado_en)
    if base is None:
        return False
    return datetime.now(timezone.utc) <= base + timedelta(seconds=segundos)
