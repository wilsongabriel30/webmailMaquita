"""Búsqueda directa de los correos de una conversación (12/12/2026).

El hilo de un correo se armaba listando los últimos 500 correos de la carpeta y 200 de Enviados
(con orden de toda la carpeta, cabeceras y adjuntos de cada uno) y filtrando en Python: 1,4-2,1 s
por clic en buzones grandes, con «Cargando mensaje…» a la vista.

El `thread_id` es el Message-ID raíz (ver `_compute_thread_id`), así que todo correo del hilo lo
lleva en Message-ID, References o In-Reply-To. Se busca eso en el servidor (decenas de ms) y luego
se filtra con la MISMA regla de siempre, para no cambiar qué correos forman la conversación.
Además encuentra respuestas más antiguas que esos 500/200.
"""

import asyncio

from app.mail.clients.imap_client import (
    _decode_lines,
    _quote_folder,
    fetch_message_headers,
)
from app.mail.parsers.mime_parser import parse_headers
from app.mail.services.message_service import _summary_from_normalized

# Tope de candidatos por carpeta: una conversación real no llega a tanto; evita sorpresas.
_MAX_CANDIDATOS = 500
# Tope de tiempo de la búsqueda (medido: 40 ms en una carpeta, 0,2-0,4 s en Virtual.Todo). Si Dovecot
# no la resuelve con el índice y se pone a leer el buzón, no se espera: el correo se ve sin su hilo.
_TOPE_S = 8


class HiloLento(Exception):
    """La búsqueda del hilo no terminó a tiempo; la conexión IMAP queda a mitad de una orden."""


def aplica(thread_id: str) -> bool:
    """Solo si el thread_id es un Message-ID. Los hilos por asunto (hash) siguen el camino antiguo."""
    if not thread_id or "@" not in thread_id or len(thread_id) > 900:
        return False
    return not any(c in thread_id for c in '"\\\r\n')


async def resumenes_del_hilo(imap, folder: str, thread_id: str) -> list[dict] | None:
    """Resúmenes (como list_messages) de los correos de `folder` que forman el hilo.

    Devuelve None si la carpeta no se puede abrir (p. ej. no existe).
    """
    sel = await imap.select(_quote_folder(folder))
    if sel.result != "OK":
        return None
    q = '"%s"' % thread_id
    try:
        resp = await asyncio.wait_for(
            imap.uid_search(
                "OR",
                "OR",
                "HEADER",
                "Message-ID",
                q,
                "HEADER",
                "References",
                q,
                "HEADER",
                "In-Reply-To",
                q,
            ),
            _TOPE_S,
        )
    except (asyncio.TimeoutError, TimeoutError) as e:
        raise HiloLento(folder) from e
    if resp.result != "OK":
        return None
    uids: list[int] = []
    for linea in _decode_lines(resp.lines):
        linea = linea.strip()
        if linea and not linea.endswith("completed."):
            uids.extend(int(x) for x in linea.split() if x.isdigit())
    if not uids:
        return []
    uids = sorted(set(uids), reverse=True)[:_MAX_CANDIDATOS]
    resumenes = []
    for raw in await fetch_message_headers(imap, uids):
        n = parse_headers(
            raw["raw_headers"], uid=raw["uid"], flags=raw["flags"], size=raw["size"]
        )
        r = _summary_from_normalized(n, folder)
        if r.get("thread_id") == thread_id:
            resumenes.append(r)
    return resumenes
