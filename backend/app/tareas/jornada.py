"""Jornada laboral de Maquita para los plazos de las tareas: de 08:00 a 17:00, hora de Ecuador (16/12/2026).

Un plazo fuera de ese horario se rechaza: nadie puede cumplir una tarea a las 06:30 ni a las 20:00.
"""

from datetime import datetime, time, timezone
from typing import Optional
from zoneinfo import ZoneInfo

ZONA = ZoneInfo("America/Guayaquil")
INICIO = time(8, 0)
FIN = time(17, 0)
MENSAJE = "El plazo debe estar dentro de la jornada, de 08:00 a 17:00."


def validar_plazo(plazo: Optional[datetime]) -> None:
    """Lanza ValueError (respuesta 400) si el plazo cae fuera de la jornada."""
    if plazo is None:
        return
    p = plazo if plazo.tzinfo else plazo.replace(tzinfo=timezone.utc)
    hora = p.astimezone(ZONA).time()
    if hora < INICIO or hora > FIN:
        raise ValueError(MENSAJE)
