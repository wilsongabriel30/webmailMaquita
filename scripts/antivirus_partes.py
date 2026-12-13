"""Antivirus del filtro sin repetir el trabajo ya hecho (13/12/2026).

El filtro pasaba el correo ENTERO por clamd. Como cada correo es distinto, clamd nunca podía
aprovechar que el antispam y el analizador de adjuntos ya habían analizado esos mismos adjuntos:
con 10 MB eran más de 3 s por correo.

Aquí el análisis cubre lo mismo, pero partido:
  1. cada parte grande se envía a clamd por separado, con sus bytes ya decodificados; si otro
     filtro ya la analizó, clamd responde de memoria en centésimas; si no, la analiza entera;
  2. el resto del correo (texto, HTML, partes pequeñas, estructura) se analiza como siempre,
     con esas partes grandes vaciadas.

No se confía en ninguna cabecera: si nadie analizó antes la parte, se analiza ahora.
Ante cualquier duda devuelve None y el filtro hace el análisis del correo entero, como antes.
"""
import copy

PARTE_GRANDE = 256 * 1024     # por debajo no compensa separar
MAX_PARTES = 20               # con más partes grandes, análisis del correo entero


def veredicto(msg, escanear):
    """`escanear(bytes) -> (estado, detalle)` es el análisis de clamd del filtro.

    Devuelve (estado, detalle) o None si no aplica (sin partes grandes o caso raro).
    """
    hojas = [p for p in msg.walk() if not p.is_multipart()]
    grandes = []
    for i, p in enumerate(hojas):
        crudo = p.get_payload()
        if not isinstance(crudo, str) or len(crudo) < PARTE_GRANDE:
            continue
        datos = p.get_payload(decode=True)
        if not datos or len(datos) < PARTE_GRANDE:
            continue
        grandes.append(i)
        if len(grandes) > MAX_PARTES:
            return None
    if not grandes:
        return None

    pendiente = None
    for i in grandes:
        estado, detalle = escanear(hojas[i].get_payload(decode=True))
        if estado == "virus":
            return estado, detalle
        if estado != "limpio" and pendiente is None:
            pendiente = (estado, detalle)

    resto = copy.deepcopy(msg)
    hojas_resto = [p for p in resto.walk() if not p.is_multipart()]
    if len(hojas_resto) != len(hojas):
        return None
    for i in grandes:
        hojas_resto[i].set_payload("")
    estado, detalle = escanear(resto.as_bytes())
    if estado == "virus":
        return estado, detalle
    if estado != "limpio" and pendiente is None:
        pendiente = (estado, detalle)
    return pendiente or ("limpio", None)
