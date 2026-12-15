"""Contadores del webmail en Redis (15/12/2026, PLAN-RENDIMIENTO-CORREO-PVE-MAIL-20261215 fase 2)."""
import asyncio
import json
import time
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from app.mail.routers import priority as prio
from app.mail.routers import stats


class RedisFalso:
    def __init__(self):
        self.d = {}

    async def get(self, k):
        return self.d.get(k)

    async def set(self, k, v, ex=None, nx=False):
        if nx and k in self.d:
            return None
        self.d[k] = v if isinstance(v, (bytes, str)) else str(v)
        return True

    async def delete(self, *ks):
        for k in ks:
            self.d.pop(k, None)

    async def incr(self, k):
        self.d[k] = str(int(self.d.get(k, 0)) + 1)
        return int(self.d[k])


class Resp:
    def __init__(self, lines, result="OK"):
        self.lines, self.result = lines, result


class ImapFalso:
    def __init__(self):
        self.mensajes, self.uidnext = 10, 11

    async def status(self, folder, items):
        return Resp([f"* STATUS {folder} (MESSAGES {self.mensajes} UIDNEXT {self.uidnext} UNSEEN 2)".encode()])

    async def select(self, folder):
        return Resp([])

    async def uid_search(self, *a):
        return Resp([b"1 2 3", b"SEARCH completed."])


def _request(redis, db=None):
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(redis=redis, db_pool=db)))


@pytest.fixture
def entorno(monkeypatch):
    imap = ImapFalso()

    @asynccontextmanager
    async def pool(u, p):
        yield imap

    async def clave(request, u):
        return "x"

    monkeypatch.setattr(stats, "get_pooled_imap", pool)
    monkeypatch.setattr(stats, "get_user_password", clave)
    monkeypatch.setattr(stats, "get_imap_login_user", clave)
    monkeypatch.setattr(prio, "get_imap_login_user", clave)
    import app.core.session as sesion
    import app.mail.clients.imap_pool as ip
    monkeypatch.setattr(sesion, "get_user_password", clave)
    monkeypatch.setattr(ip, "get_pooled_imap", pool)

    async def cuota(imap):
        return {"storage_kb": 2048, "storage_limit_kb": 0, "message_count": 0, "message_limit": 0}

    monkeypatch.setattr(stats, "_get_quota", cuota)
    llamadas = {"top": 0, "lista": 0}

    async def top(imap, limit=5):
        llamadas["top"] += 1
        return [{"email": "a@b.c", "name": "", "count": 3}]

    monkeypatch.setattr(stats, "_get_top_senders", top)
    return imap, llamadas


def test_stats_parte_lenta_no_se_recalcula_al_leer_un_correo(entorno):
    imap, llamadas = entorno
    r = RedisFalso()
    req = _request(r)
    res = asyncio.run(stats.get_mail_stats(req, "u@x"))
    assert res["inbox_total"] == 10 and res["sent_month"] == 3 and res["top_senders"]
    assert llamadas["top"] == 1
    r.d.pop("stats:u@x")  # lo que hace messages.py al abrir un correo
    asyncio.run(stats.get_mail_stats(req, "u@x"))
    assert llamadas["top"] == 1, "la parte lenta no debe recalcularse"


def test_stats_parte_lenta_vieja_se_renueva_en_segundo_plano(entorno):
    imap, llamadas = entorno
    r = RedisFalso()
    r.d["stats_lento:u@x"] = json.dumps({"sent_today": 9, "top_senders": [], "_ts": time.time() - 3600})

    async def correr():
        res = await stats.get_mail_stats(_request(r), "u@x")
        assert res["sent_today"] == 9  # responde con lo guardado, sin esperar
        await asyncio.gather(*list(stats._tareas_lento))
        return res

    asyncio.run(correr())
    assert llamadas["top"] == 1
    assert json.loads(r.d["stats_lento:u@x"])["sent_today"] == 3


class BdFalsa:
    def __init__(self):
        self.ejecuciones = []

    async def fetch(self, *a):
        return []

    async def execute(self, *a):
        self.ejecuciones.append(a)
        return "DELETE 0"


def test_priority_responde_de_cache_si_la_carpeta_no_cambia(entorno, monkeypatch):
    imap, llamadas = entorno
    import app.mail.services.message_service as ms

    async def lista(imap_, folder, page=1, per_page=50, **kw):
        llamadas["lista"] += 1
        return {"messages": [{"uid": 1, "from": "x@externo.com", "subject": "s"}]}

    monkeypatch.setattr(ms, "list_messages", lista)
    r = RedisFalso()
    r.d["prio_ia_caida"] = "1"  # IA apagada: no se intenta clasificar
    req = _request(r, BdFalsa())
    res = asyncio.run(prio.get_priority_inbox(req, "INBOX", 50, "u@x"))
    assert [m["uid"] for m in res["normal"]] == [1]
    asyncio.run(prio.get_priority_inbox(req, "INBOX", 50, "u@x"))
    assert llamadas["lista"] == 1, "segunda consulta sin cambios: desde Redis"
    imap.uidnext = 12  # llega un correo
    asyncio.run(prio.get_priority_inbox(req, "INBOX", 50, "u@x"))
    assert llamadas["lista"] == 2
    r.d["prio_ver:u@x"] = "5"  # reclasificación manual
    asyncio.run(prio.get_priority_inbox(req, "INBOX", 50, "u@x"))
    assert llamadas["lista"] == 3
