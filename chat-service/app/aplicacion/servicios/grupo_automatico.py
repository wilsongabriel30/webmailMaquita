# -*- coding: utf-8 -*-
"""Grupos automáticos (15/12/2026): sus miembros los maneja nómina, no las personas.

Hoy solo «Nacional» (`settings.automatico = 'nacional'`, ver sincronizar_nacional.py). En estos grupos
nadie se sale, ni expulsa ni añade a mano: lo haría el sincronizador de nuevo y la persona perdería su
historial visible (al reingresar solo ve desde su nueva llegada).
"""
from typing import Optional

MENSAJE = 'Los miembros de este grupo se actualizan solos desde nómina; no se pueden cambiar a mano.'


def bloqueo_por_automatico(conversacion_id: int) -> Optional[str]:
    """Mensaje si el grupo es automático; None si no lo es o no se pudo saber."""
    try:
        from sqlalchemy import text
        from infraestructura.base_datos.base import obtener_gestor
        sesion = obtener_gestor().session()
        try:
            v = sesion.execute(text("SELECT settings->>'automatico' FROM chat_conversations WHERE id = :c"),
                               {'c': conversacion_id}).scalar()
        finally:
            sesion.close()
    except Exception:
        return None
    return MENSAJE if v else None
