"""Invitación única al guardar un evento (21/12/2026): /invite no repite lo que acaba de salir."""

import asyncio

from app.calendar import invitaciones_unicas as iu


class _RedisFalso:
    def __init__(self):
        self.datos, self.vigencias = {}, {}

    async def set(self, clave, valor, ex=None):
        self.datos[clave], self.vigencias[clave] = valor, ex

    async def get(self, clave):
        return self.datos.get(clave)


class _RedisCaido:
    async def set(self, *a, **k):
        raise ConnectionError("sin redis")

    async def get(self, *a, **k):
        raise ConnectionError("sin redis")


def _con(cliente, monkeypatch):
    monkeypatch.setattr(iu, "_cliente", cliente)


def test_anota_y_reconoce_sin_importar_mayusculas(monkeypatch):
    falso = _RedisFalso()
    _con(falso, monkeypatch)
    asyncio.run(iu.anotar("uid-1", "Persona@Ejemplo.com", "<m1@ejemplo.com>"))
    assert (
        asyncio.run(iu.reciente("uid-1", "persona@ejemplo.com ")) == "<m1@ejemplo.com>"
    )
    assert list(falso.vigencias.values()) == [iu.VIGENCIA_SEGUNDOS]


def test_otro_evento_u_otra_persona_no_cuenta(monkeypatch):
    _con(_RedisFalso(), monkeypatch)
    asyncio.run(iu.anotar("uid-1", "a@ejemplo.com", "<m1@ejemplo.com>"))
    assert asyncio.run(iu.reciente("uid-2", "a@ejemplo.com")) is None
    assert asyncio.run(iu.reciente("uid-1", "b@ejemplo.com")) is None


def test_si_redis_falla_se_envia_como_antes(monkeypatch):
    _con(_RedisCaido(), monkeypatch)
    asyncio.run(iu.anotar("uid-1", "a@ejemplo.com", "<m1@ejemplo.com>"))  # no lanza
    assert asyncio.run(iu.reciente("uid-1", "a@ejemplo.com")) is None
