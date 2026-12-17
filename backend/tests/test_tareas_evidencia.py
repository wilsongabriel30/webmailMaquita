"""Evidencia al completar las tareas con seguimiento (17/12/2026)."""

from __future__ import annotations

import asyncio
import uuid

import pytest

from app.tareas import evidencia
from app.tasks import adjuntos

CORREO = (
    b"From: Ana <ana@example.org>\r\nTo: Jefa <jefa@example.org>\r\n"
    b"Subject: =?utf-8?q?Reporte_de_cumplimiento?=\r\nDate: Wed, 16 Dec 2026 10:00:00 -0500\r\n"
    b"Message-ID: <abc@example.org>\r\n\r\nAdjunto el reporte.\r\n"
)


class _DB:
    def __init__(self, n=0):
        self.n = n

    async def fetchval(self, sql, *a):
        return self.n


def _fila(pide=True, creador="jefa@example.org", asignados=("ana@example.org",)):
    return {
        "id": uuid.uuid4(),
        "pide_evidencia": pide,
        "created_by": creador,
        "asignados": list(asignados),
        "completed": False,
    }


def test_sin_pedir_evidencia_se_completa():
    asyncio.run(evidencia.exigir_si_falta(_DB(0), _fila(pide=False), "ana@example.org"))


def test_pide_evidencia_y_no_hay_no_se_completa():
    with pytest.raises(evidencia.FaltaEvidencia):
        asyncio.run(evidencia.exigir_si_falta(_DB(0), _fila(), "ana@example.org"))


def test_con_evidencia_se_completa():
    asyncio.run(evidencia.exigir_si_falta(_DB(1), _fila(), "ana@example.org"))


def test_quien_asigno_puede_cerrarla_sin_evidencia():
    asyncio.run(evidencia.exigir_si_falta(_DB(0), _fila(), "jefa@example.org"))


def test_si_se_la_asigno_a_si_misma_tambien_pide():
    fila = _fila(creador="ana@example.org", asignados=("ana@example.org",))
    with pytest.raises(evidencia.FaltaEvidencia):
        asyncio.run(evidencia.exigir_si_falta(_DB(0), fila, "ana@example.org"))


def test_falta_evidencia_es_error_de_valor():
    assert issubclass(evidencia.FaltaEvidencia, ValueError)


@pytest.fixture
def dominios(monkeypatch):
    monkeypatch.setattr(
        evidencia,
        "dominios_permitidos",
        lambda: frozenset({"maquita.com.ec", "maquita.org"}),
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://datos.maquita.com.ec/archivos-almacen?carpeta=12",
        "https://maquita.org/x",
    ],
)
def test_enlace_de_la_casa(dominios, url):
    assert evidencia.validar_enlace(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "http://datos.maquita.com.ec/archivos",  # sin https
        "javascript:alert(1)",
        "https://maquita.com.ec.malo.com/x",  # se hace pasar por la casa
        "https://evilmaquita.com.ec/x",
        "https://usuario:clave@datos.maquita.com.ec/x",
        "https://drive.google.com/file/d/1",
        "",
    ],
)
def test_enlace_ajeno_o_raro(dominios, url):
    with pytest.raises(ValueError):
        evidencia.validar_enlace(url)


def test_datos_del_correo():
    d = evidencia.datos_del_correo(CORREO)
    assert d["asunto"] == "Reporte de cumplimiento"
    assert "ana@example.org" in d["de"] and "jefa@example.org" in d["para"]
    assert d["fecha"].startswith("2026-12-16T10:00:00")
    assert d["message_id"] == "<abc@example.org>"


def test_nombre_eml_sin_rutas():
    assert evidencia.nombre_eml("../../etc/passwd").endswith(".eml")
    assert "/" not in evidencia.nombre_eml("a/b\\c")
    assert evidencia.nombre_eml("") == "correo.eml"


def test_archivo_grande_va_al_drive():
    with pytest.raises(adjuntos.Rechazado) as e:
        asyncio.run(
            evidencia.subir_archivo(
                _DB(0),
                uuid.uuid4(),
                "ana@example.org",
                "a.pdf",
                "application/pdf",
                b"x" * (evidencia.MAX_ARCHIVO + 1),
            )
        )
    assert e.value.status == 413 and "Drive" in str(e.value.detalle)


def test_correo_grande_va_al_drive():
    with pytest.raises(adjuntos.Rechazado):
        asyncio.run(
            evidencia.agregar_correo(
                _DB(0),
                uuid.uuid4(),
                "ana@example.org",
                b"x" * (evidencia.MAX_ARCHIVO + 1),
            )
        )


def test_rutas_publicadas():
    from app.tareas import router

    rutas = {r.path for r in router.router.routes}
    for r in (
        "/{tarea_id}/evidencias",
        "/{tarea_id}/evidencias/archivo",
        "/{tarea_id}/evidencias/enlace",
        "/{tarea_id}/evidencias/correo",
        "/{tarea_id}/evidencias/{evidencia_id}/descargar",
        "/{tarea_id}/evidencias/{evidencia_id}",
    ):
        assert r in rutas, r


def test_completar_revisa_la_evidencia():
    import inspect

    from app.tareas import servicio

    fuente = inspect.getsource(servicio.ServicioTareas.completar)
    assert "exigir_si_falta" in fuente
