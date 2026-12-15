"""Detonación en una máquina aparte, siempre encendida (cliente).

El contenedor de detonación tarda segundos en arrancar en el servidor de correo. Aquí el mismo
contenedor corre en máquinas dedicadas, y el correo solo les envía el documento por HTTPS:

  SAFEATTACH_DETONACION_REMOTA   direcciones separadas por comas, en orden de preferencia
                                 (vacío = no se usa y todo sigue como antes)
  SAFEATTACH_DETONACION_CLAVE    archivo con la clave compartida
  SAFEATTACH_DETONACION_CERT     certificado del servicio (se acepta ese y ningún otro)

Si la primera máquina no responde se prueba la siguiente; si ninguna responde, `detonar()` devuelve
None y quien llama usa el contenedor local. Una máquina que falla se deja de probar un minuto,
para no pagar la espera de conexión en cada adjunto.
"""

import http.client
import json
import os
import ssl
import time
from urllib.parse import urlsplit

SERVIDORES = [
    s.strip()
    for s in os.getenv("SAFEATTACH_DETONACION_REMOTA", "").split(",")
    if s.strip()
]
ARCHIVO_CLAVE = os.getenv("SAFEATTACH_DETONACION_CLAVE", "")
ARCHIVO_CERT = os.getenv("SAFEATTACH_DETONACION_CERT", "")
ESPERA_CONEXION_S = float(os.getenv("SAFEATTACH_DETONACION_CONEXION_S", "2"))
DESCANSO_S = 60.0

ACTIVA = bool(SERVIDORES and ARCHIVO_CLAVE and ARCHIVO_CERT)

_caida_hasta: dict = {}
_contexto = None
_clave = None


def _preparar():
    global _contexto, _clave
    if _contexto is None:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.check_hostname = False  # se fija el certificado, no el nombre
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.load_verify_locations(ARCHIVO_CERT)
        with open(ARCHIVO_CLAVE) as f:
            _clave = f.read().strip()
        _contexto = ctx
    return _contexto, _clave


def _pedir(servidor: str, ext: str, contenido: bytes, tope_s: float):
    """Devuelve (estado, salida) o None si esa máquina no sirvió la petición."""
    ctx, clave = _preparar()
    u = urlsplit(servidor)
    con = http.client.HTTPSConnection(
        u.hostname, u.port or 443, timeout=ESPERA_CONEXION_S, context=ctx
    )
    try:
        con.connect()
        con.sock.settimeout(tope_s + 2)  # el servicio corta solo a los `tope_s`
        con.request(
            "POST",
            "/detonar",
            body=contenido,
            headers={
                "Authorization": "Bearer " + clave,
                "X-Nombre": "muestra" + ext,  # el nombre real no sale del correo
                "Content-Type": "application/octet-stream",
            },
        )
        r = con.getresponse()
        if r.status != 200:
            return None
        d = json.loads(r.read(65536).decode("utf-8", "replace"))
        estado = d.get("estado")
        if estado not in ("ok", "timeout"):
            return None
        return estado, str(d.get("salida") or "")
    finally:
        con.close()


def detonar(nombre: str, contenido: bytes, tope_s: float):
    """(estado, salida, servidor) con estado «ok» o «timeout»; None si ninguna máquina respondió."""
    if not ACTIVA:
        return None
    ext = os.path.splitext(nombre or "")[1].lower()
    ahora = time.monotonic()
    for servidor in SERVIDORES:
        if _caida_hasta.get(servidor, 0) > ahora:
            continue
        try:
            res = _pedir(servidor, ext, contenido, tope_s)
        except Exception:
            res = None
        if res is None:
            _caida_hasta[servidor] = time.monotonic() + DESCANSO_S
            continue
        return res[0], res[1], servidor
    return None
