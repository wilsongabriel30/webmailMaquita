"""Duración de cada tramo de un envío desde el webmail (15/11/2026; detalle fino 17/12/2026).

Motivo: el correo interno tardaba y no había forma de saber en qué paso del servidor se iba el
tiempo. Cada envío deja UNA línea en el registro:

    ENVIO_TRAMOS user=... resultado=ok total_ms=... envio_id=.. dest=.. adjuntos=.. kb=..
                 limites=.. dlp_cuerpo=.. ... armado=.. smtp_mime=.. smtp_conexion=.. smtp_auth=..
                 smtp_datos=.. enviados=.. borrador=..

Desde la 1.25.2 el antiguo tramo «smtp_y_enviados» se parte en sus pasos reales (pedido de la app
Teams Maquita, 17/12/2026): armar el mensaje, conectar/STARTTLS, autenticar, entregar los datos
(aquí esperan los milters de Postfix: antispam y DLP), guardar la copia en Enviados y borrar el
borrador. Cada marca además avisa del paso siguiente al estado del envío en segundo plano
(`paso_envio`), para que el navegador y la app digan en qué va.

Solo mide y registra: no cambia el envío y nunca lanza errores.
"""

from __future__ import annotations

import logging
import time

from app.mail.services import paso_envio

log = logging.getLogger(
    "maquita.webmail.envio_tramos"
)  # hijo del registro del webmail: así sale en el diario
AVISO_MS = 3000  # por encima de esto la línea sale como WARNING


class Tramos:
    def __init__(self, usuario: str) -> None:
        self.usuario = usuario
        self.inicio = self.ultimo = time.monotonic()
        self.partes: list[tuple[str, int]] = []
        self.info: dict[str, object] = {}
        paso_envio.anunciar("inicio")

    def datos(self, **valores: object) -> None:
        """Datos del envío para la línea del registro (destinatarios, adjuntos, tamaño…)."""
        try:
            self.info.update({k: v for k, v in valores.items() if v is not None})
        except Exception:  # noqa: BLE001
            pass

    def marca(self, nombre: str) -> None:
        try:
            ahora = time.monotonic()
            self.partes.append((nombre, int((ahora - self.ultimo) * 1000)))
            self.ultimo = ahora
            paso_envio.anunciar(nombre)
        except Exception:  # noqa: BLE001
            pass

    def linea(self, resultado: str = "ok") -> tuple[str, int]:
        total = int((time.monotonic() - self.inicio) * 1000)
        envio_id = paso_envio.envio_actual()
        info = {"envio_id": envio_id, **self.info} if envio_id else dict(self.info)
        datos = " ".join(f"{k}={v}" for k, v in info.items())
        detalle = " ".join(f"{n}={ms}" for n, ms in self.partes)
        return (
            f"ENVIO_TRAMOS user={self.usuario} resultado={resultado} total_ms={total} "
            f"{datos} {detalle}".replace("  ", " ").strip()
        ), total

    def cerrar(self, resultado: str = "ok") -> None:
        try:
            texto, total = self.linea(resultado)
            nivel = log.warning if total > AVISO_MS else log.info
            nivel("%s", texto)
        except Exception:  # noqa: BLE001
            pass
