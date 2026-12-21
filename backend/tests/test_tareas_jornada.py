"""Plazos de tareas dentro de la jornada 08:00-17:00, hora de Ecuador (16/12/2026)."""
from datetime import datetime, timezone, timedelta

import pytest

from app.tareas import jornada

EC = timezone(timedelta(hours=-5))


@pytest.mark.parametrize("h,m", [(8, 0), (11, 30), (17, 0)])
def test_dentro_de_la_jornada(h, m):
    jornada.validar_plazo(datetime(2026, 12, 16, h, m, tzinfo=EC))


@pytest.mark.parametrize("h,m", [(6, 30), (7, 59), (17, 1), (20, 0)])
def test_fuera_de_la_jornada(h, m):
    with pytest.raises(ValueError):
        jornada.validar_plazo(datetime(2026, 12, 16, h, m, tzinfo=EC))


def test_utc_se_convierte_a_ecuador():
    # 11:30 UTC = 06:30 en Ecuador: fuera de la jornada (el caso del 16/12/2026).
    with pytest.raises(ValueError):
        jornada.validar_plazo(datetime(2026, 12, 16, 11, 30, tzinfo=timezone.utc))


def test_sin_plazo():
    jornada.validar_plazo(None)
