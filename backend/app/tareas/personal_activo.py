"""A quién se puede asignar una tarea o poner en conocimiento: solo el PERSONAL ACTIVO de nómina (16/12/2026).

Pedido de Wilson: «me debe salir solo el personal activo, no los desvinculados; eso se maneja en nómina». Antes la
lista sumaba todos los buzones activos del correo, y así salían personas que ya se fueron, cuentas genéricas y de
prueba.

El correo de cada trabajador activo es su correo institucional si es de la casa; si en nómina está un correo personal
(p. ej. hotmail), se toma el de su usuario de Raíces enlazado a su ficha. Quien no tiene correo de la casa no puede
recibir tareas en el correo y no aparece.

Las cuentas del dominio de pruebas no salen en la lista, pero el servidor las
acepta escritas a mano, para las pruebas automáticas y de navegador.
"""

from __future__ import annotations

import os
import re

from app.config import get_settings
from app.tareas import directorio

# Trabajadores activos (versión actual) con su correo institucional y el de su usuario de Raíces activo.
SQL = """
SELECT lower(trim(t.email_institucional)) AS inst,
       (SELECT lower(trim(u.email)) FROM usuarios u
         WHERE u.trabajador_id = t.id AND u.active ORDER BY u.last_login DESC NULLS LAST LIMIT 1) AS usu,
       initcap(t.nombres || ' ' || t.apellidos) AS nombre,
       COALESCE(c.nombre, '') AS cargo, COALESCE(d.nombre, '') AS departamento
  FROM trabajadores t
  LEFT JOIN cargos c ON c.id = t.cargo_id
  LEFT JOIN departamentos_empresa d ON d.id = t.departamento_id
 WHERE t.es_version_actual AND lower(COALESCE(t.estado, '')) = 'activo'
 ORDER BY nombre
"""


# Dominio de pruebas, desarrollo y demostraciones (regla del 15/11/2026): sus cuentas no salen en la lista, pero se
# aceptan escritas a mano (candado, pruebas de navegador). Se configura en el servidor: TAREAS_DOMINIO_PRUEBAS en .env
# (si falta, el dominio de pruebas es MAIL_DOMAIN).
def _dominio_pruebas() -> str:
    d = os.environ.get("TAREAS_DOMINIO_PRUEBAS") or get_settings().mail_domain or ""
    return d.strip().lower()


_PRUEBA = (
    re.compile(r"^[a-z0-9._-]+@" + re.escape(_dominio_pruebas()) + "$")
    if _dominio_pruebas()
    else None
)


def resolver(filas: list[dict]) -> list[dict]:
    """De cada fila de nómina deja un solo correo de la casa (institucional o el de Raíces)."""
    salida = []
    for f in filas:
        if "email" in f:  # copia sincronizada (task_personas)
            salida.append(f)
            continue
        for correo in (f.get("inst"), f.get("usu")):
            if correo and directorio.de_la_casa(correo):
                salida.append({**f, "email": correo})
                break
    return salida


def es_de_prueba(correo: str) -> bool:
    return bool(_PRUEBA and _PRUEBA.match((correo or "").strip().lower()))


async def validar(svc, db, user: str, correos) -> None:
    """Rechaza (ValueError → 400) a quien no es personal activo. Quien asigna siempre puede asignarse a sí mismo."""
    correos = {(c or "").strip().lower() for c in (correos or []) if c and "@" in c}
    correos.discard((user or "").lower())
    if not correos:
        return
    activos = {p["email"] for p in await svc.personas(db, "", limite=100000)}
    fuera = sorted(c for c in correos if c not in activos and not es_de_prueba(c))
    if fuera:
        raise ValueError(
            "Solo se puede asignar a personal activo según nómina. No está activo: "
            + ", ".join(fuera)
        )
