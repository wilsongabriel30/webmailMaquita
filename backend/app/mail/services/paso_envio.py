"""Paso en curso de un envío en segundo plano (17/12/2026).

Pedido de la app Teams Maquita: que el estado de `/api/mail/send-segundo-plano/<id>` diga en qué
paso va el envío y no solo «enviando». El envío lo hace `compose.send`, que marca sus tramos con
`Tramos.marca(nombre)`; cada marca llama a `anunciar(nombre)`, que guarda en Redis el paso que
EMPIEZA a continuación, en una clave aparte (`<clave del envío>:paso`). Así nunca pisa el estado
final («enviado»/«error») que escribe `envio_segundo_plano._enviar`.

Solo actúa dentro de un envío en segundo plano (el contexto lo fija `envio_segundo_plano`); en el
envío directo (`/api/mail/send`) no hace nada. Nunca lanza errores ni frena el envío: la escritura
en Redis va en una tarea aparte.
"""

from __future__ import annotations

import asyncio
import contextvars
import json
import time

VIGENCIA_S = 24 * 3600

# (redis, clave del envío, envio_id) del envío en segundo plano en curso, o None.
_contexto: contextvars.ContextVar[tuple | None] = contextvars.ContextVar(
    "paso_envio", default=None
)
_tareas: set[asyncio.Task] = set()

# Marca que se acaba de cerrar → (código del paso que empieza, texto para la persona).
SIGUIENTE: dict[str, tuple[str, str]] = {
    "inicio": ("revisando", "Revisando el correo"),
    "limites": ("revisando", "Revisando el correo"),
    "dlp_cuerpo": ("revisando", "Revisando el correo"),
    "cumplimiento": ("buzon", "Abriendo tu buzón"),
    "buzon": ("preparando", "Preparando el mensaje"),
    "remitente": ("preparando", "Preparando el mensaje"),
    "adjuntos": ("preparando", "Preparando el mensaje"),
    "firma": ("revisando_adjuntos", "Revisando los adjuntos"),
    "dlp_adjuntos": ("revisando_adjuntos", "Revisando los adjuntos"),
    "antimalware": ("preparando", "Preparando el mensaje"),
    "armado": ("preparando", "Preparando el mensaje"),
    "smtp_mime": ("conectando", "Conectando con el servidor de correo"),
    "smtp_conexion": ("conectando", "Conectando con el servidor de correo"),
    "smtp_auth": ("entregando", "Entregando el correo al servidor"),
    "smtp_datos": ("enviados", "Guardando la copia en Enviados"),
    "enviados": ("terminando", "Terminando"),
    "borrador": ("terminando", "Terminando"),
}


def clave_paso(clave_envio: str) -> str:
    return f"{clave_envio}:paso"


def fijar(redis, clave_envio: str, envio_id: str) -> contextvars.Token:
    """Lo llama `envio_segundo_plano._enviar` antes de enviar (el contexto es de esa tarea)."""
    return _contexto.set((redis, clave_envio, envio_id))


def soltar(token: contextvars.Token) -> None:
    try:
        _contexto.reset(token)
    except Exception:  # noqa: BLE001
        pass


def envio_actual() -> str | None:
    ctx = _contexto.get()
    return ctx[2] if ctx else None


async def _guardar(redis, clave: str, valor: str) -> None:
    try:
        await redis.set(clave, valor, ex=VIGENCIA_S)
    except Exception:  # noqa: BLE001
        pass


def anunciar(marca: str) -> None:
    """Guarda el paso que empieza tras `marca`. Sin envío en segundo plano en curso, no hace nada."""
    try:
        ctx = _contexto.get()
        siguiente = SIGUIENTE.get(marca)
        if not ctx or not siguiente:
            return
        redis, clave_envio, _ = ctx
        valor = json.dumps(
            {
                "paso": siguiente[0],
                "paso_texto": siguiente[1],
                "paso_desde": time.time(),
            },
            ensure_ascii=False,
        )
        tarea = asyncio.get_running_loop().create_task(
            _guardar(redis, clave_paso(clave_envio), valor)
        )
        _tareas.add(tarea)
        tarea.add_done_callback(_tareas.discard)
    except Exception:  # noqa: BLE001
        pass


async def leer(redis, clave_envio: str) -> dict:
    """Paso en curso guardado para un envío ({} si no hay)."""
    try:
        crudo = await redis.get(clave_paso(clave_envio))
        if not crudo:
            return {}
        datos = json.loads(crudo)
        return datos if isinstance(datos, dict) else {}
    except Exception:  # noqa: BLE001
        return {}
