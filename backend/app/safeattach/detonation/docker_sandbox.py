"""Detonación dinámica AISLADA en contenedor Docker.

NUNCA ejecuta el archivo en el host: lo corre dentro de un contenedor
efímero sin red, sin privilegios, con límites de CPU/memoria y timeout.
Best-effort: si docker o la imagen no están, se omite sin romper el envío.
Se habilita con SAFEATTACH_DETONATE=1 una vez construida la imagen
(ver deploy/safeattach/README.md).
"""

import os
import shutil
import subprocess
import tempfile
import uuid

from app.safeattach.analyzers.base import Analyzer
from app.safeattach.detonation import detonacion_remota
from app.safeattach.verdict import MALICIOUS, SUSPICIOUS, Finding

IMAGE = os.getenv("SAFEATTACH_SANDBOX_IMAGE", "maquita-safeattach-sandbox")
ENABLED = os.getenv("SAFEATTACH_DETONATE", "0") == "1"
TIMEOUT = int(os.getenv("SAFEATTACH_DETONATE_TIMEOUT", "90"))
# 13/12/2026: quien llama puede preferir que agotar el tiempo NO cuente como sospechoso (el milter
# lo marca «sin analizar» y conserva el veredicto de los demás motores).
TIMEOUT_SOSPECHOSO = os.getenv("SAFEATTACH_DETONATE_TIMEOUT_SOSPECHOSO", "1") == "1"
# 13/12/2026: extensiones que /detonate.py (dentro de la imagen) analiza de verdad. Con cualquier
# otra el contenedor arrancaba (unos 2 s) y respondía «clean» sin mirar el archivo.
# SI SE AMPLÍA /detonate.py A OTROS TIPOS, AMPLIAR TAMBIÉN ESTA LISTA.
EXT_DETONABLES = (
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".rtf",
    ".docm",
    ".xlsm",
    ".pptm",
)


class DockerSandbox(Analyzer):
    name = "detonation"

    def applies(self, filename, mime):
        return ENABLED and os.path.splitext(filename or "")[1].lower() in EXT_DETONABLES

    def analyze(self, path, content, report):
        if not ENABLED:
            report.engines["detonation"] = "deshabilitado"
            return
        # 13/12/2026: primero las máquinas de detonación siempre encendidas; si ninguna
        # responde, el contenedor local de siempre.
        remoto = detonacion_remota.detonar(report.filename, content, TIMEOUT)
        if remoto is not None:
            report.engines["detonation_lugar"] = "remoto"
            if remoto[0] == "timeout":
                self._agotado(report)
            else:
                self._anotar(report, remoto[1])
            return
        if not shutil.which("docker"):
            report.engines["detonation"] = "docker no disponible"
            return
        work = tempfile.mkdtemp(prefix="detonate_")
        nombre = "detonate_" + uuid.uuid4().hex[:16]
        try:
            base = os.path.basename(report.filename) or "sample"
            sample = os.path.join(work, base)
            with open(sample, "wb") as f:
                f.write(content)
            cmd = [
                "docker",
                "run",
                "--rm",
                "--name",
                nombre,
                "--network",
                "none",
                "--read-only",
                "--tmpfs",
                "/tmp:size=256m,exec",
                "-e",
                "HOME=/tmp",
                "--memory",
                "512m",
                "--cpus",
                "1",
                "--pids-limit",
                "128",
                "--user",
                "nobody",
                "--security-opt",
                "no-new-privileges",
                "-v",
                f"{work}:/sample:ro",
                IMAGE,
                "/sample/" + base,
            ]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT)
            self._anotar(report, (r.stdout or "").strip())
        except subprocess.TimeoutExpired:
            try:  # el contenedor no debe seguir gastando CPU cuando ya nadie espera su respuesta
                subprocess.run(
                    ["docker", "kill", nombre], capture_output=True, timeout=10
                )
            except Exception:
                pass
            self._agotado(report)
        except FileNotFoundError:
            report.engines["detonation"] = "docker no disponible"
        finally:
            shutil.rmtree(work, ignore_errors=True)

    @staticmethod
    def _anotar(report, out):
        """Lleva al informe lo que escribió el contenedor (local o remoto)."""
        report.engines["detonation"] = out[:1000] or "sin observaciones"
        low = out.lower()
        if "malicious" in low or "malware" in low:
            report.findings.append(
                Finding("detonation", MALICIOUS, "comportamiento malicioso en sandbox")
            )
        elif "suspicious" in low:
            report.findings.append(
                Finding(
                    "detonation", SUSPICIOUS, "comportamiento sospechoso en sandbox"
                )
            )

    @staticmethod
    def _agotado(report):
        report.engines["detonation"] = "timeout"
        if TIMEOUT_SOSPECHOSO:
            report.findings.append(
                Finding(
                    "detonation", SUSPICIOUS, "el análisis dinámico excedió el tiempo"
                )
            )
