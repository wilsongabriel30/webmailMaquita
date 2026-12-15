"""Push atado a la sesión (15/12/2026): sin sesión viva no hay notificación en ese equipo."""
import asyncio

from app.push import service


class BdFalsa:
    def __init__(self, filas):
        self.filas, self.borradas = filas, []

    async def fetch(self, q, u):
        return [f for f in self.filas if f["username"] == u]

    async def execute(self, q, ep):
        self.borradas.append(ep)


class RedisFalso:
    def __init__(self, vivas, falla=False):
        self.vivas, self.falla = vivas, falla

    async def exists(self, k):
        if self.falla:
            raise ConnectionError("redis caído")
        return 1 if k in self.vivas else 0


def _fila(ep, sid):
    return {"username": "ana@x", "endpoint": ep, "p256dh": "p", "auth": "a", "sid": sid}


def _correr(monkeypatch, filas, redis):
    enviados = []
    monkeypatch.setattr(service, "habilitado", lambda: True)
    monkeypatch.setattr(service, "_enviar_sync", lambda sub, payload: enviados.append(sub["endpoint"]))
    monkeypatch.setattr(service, "_redis", redis)
    bd = BdFalsa(filas)
    n = asyncio.run(service.enviar_a_usuario(bd, "ana@x", "t", "c"))
    return n, enviados, bd.borradas


def test_solo_se_envia_a_sesiones_vivas_y_se_borran_las_cerradas(monkeypatch):
    filas = [_fila("e-propio", "s1"), _fila("e-prestado", "s2"), _fila("e-viejo", None)]
    n, enviados, borradas = _correr(monkeypatch, filas, RedisFalso({"sess:ana@x:s1"}))
    assert enviados == ["e-propio"] and n == 1
    assert sorted(borradas) == ["e-prestado", "e-viejo"]


def test_si_redis_no_responde_no_se_envia_ni_se_borra(monkeypatch):
    n, enviados, borradas = _correr(monkeypatch, [_fila("e1", "s1")], RedisFalso(set(), falla=True))
    assert n == 0 and enviados == [] and borradas == []
