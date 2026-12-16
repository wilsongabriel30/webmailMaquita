# -*- coding: utf-8 -*-
"""Grupos de solo avisos (15/12/2026): quién puede escribir.

En un grupo con `settings.solo_avisos = true` solo escriben sus administradores y las personas con
`chat_participants.puede_escribir = true`. Esta comprobación da el mensaje claro a la persona; la base
de datos tiene además el disparador `trg_chat_solo_avisos`, que rechaza cualquier envío sin permiso
aunque llegue por otra vía.
"""
from typing import Optional

MENSAJE_SIN_PERMISO = 'En este grupo solo pueden escribir sus administradores.'


def motivo_sin_permiso(conversacion_id: int, usuario_id: int) -> Optional[str]:
    """Devuelve el mensaje para la persona si NO puede escribir; None si puede (o si no se pudo saber:
    en ese caso decide el disparador de la base de datos)."""
    try:
        from sqlalchemy import text
        from infraestructura.base_datos.base import obtener_gestor
        sesion = obtener_gestor().session()
        try:
            fila = sesion.execute(text(
                "SELECT coalesce((c.settings->>'solo_avisos')::boolean, false), "
                "       coalesce(p.role = 'admin' OR p.puede_escribir IS TRUE, false) "
                "FROM chat_conversations c "
                "LEFT JOIN chat_participants p ON p.conversation_id = c.id AND p.user_id = :u "
                "     AND coalesce(p.is_active, true) "
                "WHERE c.id = :c"), {'c': conversacion_id, 'u': usuario_id}).fetchone()
        finally:
            sesion.close()
    except Exception:
        return None
    if fila and fila[0] and not fila[1]:
        return MENSAJE_SIN_PERMISO
    return None
