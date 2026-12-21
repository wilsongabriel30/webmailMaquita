"""Una sola invitación por persona al guardar un evento (21/12/2026).

Al crear o editar un evento con asistentes, el servicio ya envía la invitación a cada uno
(`_auto_invite_attendees`). El webmail, justo después, pide además `/invite` (`send_invitations`)
para mostrar si se entregó. Cada persona recibía dos correos.

Aquí se anota, por evento (uid) y asistente, la invitación recién enviada con su Message-ID.
`send_invitations` no repite el envío si la anotación es reciente y devuelve ese Message-ID, así el
aviso de entrega del webmail sigue funcionando. Los clientes que no llaman a `/invite` (Raíces, app)
no cambian. La marca se comparte entre procesos y con la instancia de respaldo (Redis). Si Redis
falla, todo sigue como antes: se envía.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

VIGENCIA_SEGUNDOS = 300
_PREFIJO = "cal:invitacion-enviada:"
_cliente = None


def _redis():
    global _cliente
    if _cliente is None:
        from app.config import get_settings
        from app.escala.redis_conexion import crear_cliente, leer_config

        _cliente = crear_cliente(leer_config(get_settings()), max_connections=20)
    return _cliente


def _clave(uid: str, email: str) -> str:
    return f"{_PREFIJO}{uid}:{(email or "").strip().lower()}"


async def anotar(uid: str, email: str, message_id: str) -> None:
    try:
        await _redis().set(_clave(uid, email), message_id or "-", ex=VIGENCIA_SEGUNDOS)
    except Exception as e:  # nunca impide el envío
        logger.warning("invitaciones_unicas: no se pudo anotar %s: %s", email, e)


async def reciente(uid: str, email: str) -> str | None:
    """Message-ID de la invitación enviada hace poco a esa persona para ese evento, o None."""
    try:
        return await _redis().get(_clave(uid, email))
    except Exception as e:
        logger.warning("invitaciones_unicas: no se pudo consultar %s: %s", email, e)
        return None
