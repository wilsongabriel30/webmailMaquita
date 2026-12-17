"""Tramos finos del envío y paso en curso del envío en segundo plano (17/12/2026)."""

from __future__ import annotations

import asyncio
import json

import pytest

from app.mail.clients import smtp_client
from app.mail.services import paso_envio
from app.mail.services.tramos_envio import Tramos


class RedisFalso:
    def __init__(self) -> None:
        self.datos: dict[str, str] = {}

    async def set(self, clave, valor, ex=None, nx=False):
        if nx and clave in self.datos:
            return False
        self.datos[clave] = valor
        return True

    async def get(self, clave):
        return self.datos.get(clave)


async def _esperar_tareas() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


def test_linea_incluye_datos_y_pasos_sin_envio_en_segundo_plano():
    tr = Tramos("ana@ejemplo.org")
    tr.datos(dest=3, adjuntos=1, kb=120)
    tr.marca("smtp_conexion")
    tr.marca("smtp_datos")
    texto, total = tr.linea()
    assert texto.startswith("ENVIO_TRAMOS user=ana@ejemplo.org resultado=ok")
    assert "dest=3 adjuntos=1 kb=120" in texto
    assert "smtp_conexion=" in texto and "smtp_datos=" in texto
    assert "envio_id" not in texto
    assert total >= 0


def test_anunciar_sin_contexto_no_hace_nada():
    paso_envio.anunciar("smtp_auth")  # sin envío en curso ni bucle: no debe fallar


@pytest.mark.asyncio
async def test_paso_en_curso_se_guarda_aparte_y_lleva_envio_id():
    redis = RedisFalso()
    token = paso_envio.fijar(redis, "envio:ana:abc12345", "abc12345")
    try:
        tr = Tramos("ana@ejemplo.org")
        tr.marca("smtp_auth")
        await _esperar_tareas()
        paso = await paso_envio.leer(redis, "envio:ana:abc12345")
        assert paso["paso"] == "entregando"
        assert paso["paso_texto"] == "Entregando el correo al servidor"
        assert "envio_id=abc12345" in tr.linea()[0]
        # El estado final del envío está en otra clave: el paso nunca lo pisa.
        assert "envio:ana:abc12345" not in redis.datos
    finally:
        paso_envio.soltar(token)
    assert paso_envio.envio_actual() is None


class SMTPFalso:
    llamadas: list[str] = []

    def __init__(self, **kw) -> None:
        self.kw = kw
        assert "username" not in kw  # connect() no debe autenticar por su cuenta

    async def connect(self):
        SMTPFalso.llamadas.append("connect")

    async def login(self, usuario, clave):
        SMTPFalso.llamadas.append(f"login:{usuario}")

    async def send_message(
        self, msg, recipients=None, rcpt_options=None, mail_options=None
    ):
        SMTPFalso.llamadas.append(f"send:{','.join(recipients)}")

    async def quit(self):
        SMTPFalso.llamadas.append("quit")

    def close(self):
        SMTPFalso.llamadas.append("close")


@pytest.mark.asyncio
async def test_send_email_marca_cada_paso_smtp(monkeypatch):
    SMTPFalso.llamadas = []
    monkeypatch.setattr(smtp_client.aiosmtplib, "SMTP", SMTPFalso)
    tr = Tramos("ana@ejemplo.org")
    correo = smtp_client.OutgoingEmail(
        from_addr="ana@ejemplo.org",
        to=["luis@ejemplo.org"],
        subject="ZZ PRUEBA",
        text_body="hola",
    )
    res = await smtp_client.send_email(correo, "clave", tramos=tr)
    assert SMTPFalso.llamadas == [
        "connect",
        "login:ana@ejemplo.org",
        "send:luis@ejemplo.org",
        "quit",
    ]
    assert [n for n, _ in tr.partes] == [
        "smtp_mime",
        "smtp_conexion",
        "smtp_auth",
        "smtp_datos",
    ]
    assert res["status"] == "sent" and res["raw_message"]


@pytest.mark.asyncio
async def test_send_email_cierra_la_conexion_si_falla_la_entrega(monkeypatch):
    class SMTPQueFalla(SMTPFalso):
        async def send_message(self, *a, **k):
            raise RuntimeError("550 rechazado")

    SMTPFalso.llamadas = []
    monkeypatch.setattr(smtp_client.aiosmtplib, "SMTP", SMTPQueFalla)
    correo = smtp_client.OutgoingEmail(
        from_addr="ana@ejemplo.org",
        to=["luis@ejemplo.org"],
        subject="ZZ PRUEBA",
        text_body="hola",
    )
    with pytest.raises(RuntimeError):
        await smtp_client.send_email(correo, "clave")
    assert SMTPFalso.llamadas[-1] == "quit"


def test_todo_tramo_conocido_tiene_texto():
    for marca, (codigo, texto) in paso_envio.SIGUIENTE.items():
        assert codigo and texto and json.dumps(texto)
