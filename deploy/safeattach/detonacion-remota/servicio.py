#!/usr/bin/env python3
"""Servicio de detonación de adjuntos (máquina dedicada).

Recibe un documento de Office del servidor de correo, lo abre dentro de un contenedor efímero
(sin red, sin privilegios, solo lectura) y devuelve lo que el contenedor escribe. Es el mismo
contenedor que usa el correo en local; aquí solo corre en una máquina más rápida y aparte.

  POST /detonar   cabeceras: Authorization: Bearer <clave>, X-Nombre: <nombre codificado en URL>
                  cuerpo: el archivo. Respuesta JSON: {"estado": "ok"|"timeout"|"error", "salida": "..."}
  GET  /salud     (con la misma clave) -> {"estado": "ok"}

No guarda nada: cada archivo vive en un directorio temporal que se borra al terminar.
"""
import hmac
import json
import os
import shutil
import ssl
import subprocess
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

BASE = "/opt/detonacion"
IMAGEN = os.getenv("DETONACION_IMAGEN", "maquita-safeattach-sandbox")
PUERTO = int(os.getenv("DETONACION_PUERTO", "8443"))
TOPE_S = int(os.getenv("DETONACION_TOPE_S", "12"))
MAX_BYTES = int(os.getenv("DETONACION_MAX_BYTES", str(26 * 1024 * 1024)))
A_LA_VEZ = threading.Semaphore(int(os.getenv("DETONACION_A_LA_VEZ", "2")))
EXTENSIONES = (".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".rtf", ".docm", ".xlsm", ".pptm")
CLAVE = open(os.path.join(BASE, "clave")).read().strip().encode()


def detonar(nombre: str, contenido: bytes) -> dict:
    ext = os.path.splitext(nombre)[1].lower()
    if ext not in EXTENSIONES:
        return {"estado": "error", "salida": "extension no admitida"}
    trabajo = tempfile.mkdtemp(prefix="detonate_")
    contenedor = "detonate_" + uuid.uuid4().hex[:16]
    try:
        muestra = os.path.join(trabajo, "muestra" + ext)   # nombre fijo: nada de lo recibido toca la ruta
        with open(muestra, "wb") as f:
            f.write(contenido)
        os.chmod(trabajo, 0o755)
        os.chmod(muestra, 0o644)
        orden = ["docker", "run", "--rm", "--name", contenedor, "--network", "none", "--read-only",
                 "--tmpfs", "/tmp:size=256m,exec", "-e", "HOME=/tmp", "--memory", "512m", "--cpus", "1",
                 "--pids-limit", "128", "--user", "nobody", "--security-opt", "no-new-privileges",
                 "-v", f"{trabajo}:/sample:ro", IMAGEN, "/sample/muestra" + ext]
        with A_LA_VEZ:
            try:
                r = subprocess.run(orden, capture_output=True, text=True, timeout=TOPE_S)
            except subprocess.TimeoutExpired:
                subprocess.run(["docker", "kill", contenedor], capture_output=True, timeout=10)
                return {"estado": "timeout", "salida": ""}
        return {"estado": "ok", "salida": (r.stdout or "").strip()[:4000]}
    except Exception as e:  # nunca se cae por un archivo
        return {"estado": "error", "salida": type(e).__name__}
    finally:
        shutil.rmtree(trabajo, ignore_errors=True)


class Peticion(BaseHTTPRequestHandler):
    server_version = "detonacion"
    sys_version = ""

    def log_message(self, fmt, *args):   # una línea por petición, sin nombres de archivo
        print("%s %s" % (self.client_address[0], fmt % args), flush=True)

    def _responder(self, codigo: int, cuerpo: dict):
        datos = json.dumps(cuerpo).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def _autorizado(self) -> bool:
        dada = self.headers.get("Authorization", "")
        return hmac.compare_digest(dada.encode(), b"Bearer " + CLAVE)

    def do_GET(self):
        if not self._autorizado():
            return self._responder(401, {"estado": "error"})
        if self.path == "/salud":
            return self._responder(200, {"estado": "ok"})
        self._responder(404, {"estado": "error"})

    def do_POST(self):
        if not self._autorizado():
            return self._responder(401, {"estado": "error"})
        if self.path != "/detonar":
            return self._responder(404, {"estado": "error"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = 0
        if n <= 0 or n > MAX_BYTES:
            return self._responder(413, {"estado": "error", "salida": "tamano"})
        contenido = self.rfile.read(n)
        nombre = unquote(self.headers.get("X-Nombre", "muestra"))
        t = time.monotonic()
        res = detonar(nombre, contenido)
        print("detonado bytes=%d estado=%s ms=%d" % (n, res["estado"], (time.monotonic() - t) * 1000), flush=True)
        self._responder(200, res)


def _mantener_caliente():
    """Abre un documento mínimo cada 10 min para que el contenedor y LibreOffice sigan en memoria."""
    muestra = os.path.join(BASE, "calentar.docx")
    while True:
        try:
            if os.path.exists(muestra):
                detonar("calentar.docx", open(muestra, "rb").read())
        except Exception:
            pass
        time.sleep(600)


if __name__ == "__main__":
    threading.Thread(target=_mantener_caliente, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0", PUERTO), Peticion)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(os.path.join(BASE, "cert.pem"), os.path.join(BASE, "llave.pem"))
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    print("detonacion escuchando en %d" % PUERTO, flush=True)
    srv.serve_forever()
