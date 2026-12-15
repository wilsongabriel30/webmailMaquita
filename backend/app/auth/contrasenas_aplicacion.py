"""Contraseñas de aplicación (D-5): una por cliente externo, revocables, sin tocar la principal.

El segundo factor protege el webmail y la app, pero IMAP, SMTP y ActiveSync directos solo tienen
la contraseña. Con esto, cada cliente (Outlook, Thunderbird, el celular) recibe su propia
contraseña generada aquí; se revoca desde Ajustes o al cambiar la contraseña principal, y con la
política `contrasenas_aplicacion_obligatorias` activa la principal deja de valer fuera del
servidor (Dovecot solo la acepta desde 127.0.0.1/::1, es decir, desde el webmail).

La verificación la hace Dovecot en cada login con `verificar_contrasena_aplicacion()` (bcrypt en
pgcrypto), ver `migrations/2026-09-07-contrasenas-aplicacion.sql`. Aquí solo se generan, listan
y revocan. La contraseña se muestra UNA vez; en la base queda solo el hash y su prefijo.
"""

import json
import logging
import re
import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app import organizacion
from app.auth.dependencies import get_current_user
from app.core.session import get_user_password

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/settings/contrasenas-aplicacion", tags=["contrasenas-aplicacion"]
)

# Sin 0/o/1/l/i: se teclea a mano en un teléfono. 16 símbolos de 31 ≈ 79 bits.
ALFABETO = "abcdefghjkmnpqrstuvwxyz23456789"
MAXIMO_POR_USUARIO = 10
POLITICA = "contrasenas_aplicacion_obligatorias"


class Nueva(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=80)
    contrasena_actual: str = Field(..., min_length=1)


def generar() -> str:
    """Cuatro grupos de cuatro, con guiones para leerla; se acepta con o sin ellos."""
    grupos = ["".join(secrets.choice(ALFABETO) for _ in range(4)) for _ in range(4)]
    return "-".join(grupos)


def limpiar(clave: str) -> str:
    return clave.replace("-", "").replace(" ", "")


def _fila(r) -> dict:
    d = dict(r)
    for k in ("creada", "ultimo_uso"):
        if isinstance(d.get(k), datetime):
            d[k] = d[k].isoformat()
    return d


async def politica_obligatoria(db) -> bool:
    try:
        v = await db.fetchval(
            "SELECT valor FROM auth_politica WHERE clave = $1", POLITICA
        )
    except Exception:
        return False
    return (v or "").lower() == "true"


async def revocar_todas(db, username: str, motivo: str) -> int:
    """Al cambiar la contraseña principal (o por un administrador) caen todas las de aplicación."""
    r = await db.execute(
        "UPDATE contrasenas_aplicacion SET revocada = NOW(), motivo_revocacion = $2 "
        "WHERE username = $1 AND revocada IS NULL",
        username,
        motivo[:80],
    )
    n = int(r.split()[-1]) if r else 0
    if n:
        logger.info(
            "app_passwords_revoked | user=%s | motivo=%s | n=%d", username, motivo, n
        )
    return n


@router.get("")
async def listar(request: Request, username: str = Depends(get_current_user)):
    db = request.app.state.db_pool
    filas = await db.fetch(
        "SELECT id, nombre, prefijo, creada, ultimo_uso, ultimo_ip FROM contrasenas_aplicacion "
        "WHERE username = $1 AND revocada IS NULL ORDER BY creada",
        username,
    )
    return {
        "contrasenas": [_fila(r) for r in filas],
        "obligatorias": await politica_obligatoria(db),
        "maximo": MAXIMO_POR_USUARIO,
    }


@router.post("", status_code=201)
async def crear(
    body: Nueva, request: Request, username: str = Depends(get_current_user)
):
    from app.auth.password import verify_imap

    await get_user_password(request, username)  # sesión viva
    # La contraseña principal se pide aquí a propósito: una cookie robada no debe poder
    # fabricarse una llave permanente para IMAP.
    if not verify_imap(username, body.contrasena_actual):
        raise HTTPException(status_code=401, detail="Contraseña actual incorrecta")
    db = request.app.state.db_pool
    n = await db.fetchval(
        "SELECT COUNT(*) FROM contrasenas_aplicacion WHERE username = $1 AND revocada IS NULL",
        username,
    )
    if n >= MAXIMO_POR_USUARIO:
        raise HTTPException(
            status_code=400,
            detail=f"Máximo {MAXIMO_POR_USUARIO} contraseñas de aplicación; revoca alguna",
        )
    clave = generar()
    try:
        fila = await db.fetchrow(
            "INSERT INTO contrasenas_aplicacion (username, nombre, hash, prefijo) "
            "VALUES ($1, $2, crypt($3, gen_salt('bf', 10)), $4) RETURNING id, nombre, prefijo, creada",
            username,
            body.nombre.strip(),
            limpiar(clave),
            clave[:4],
        )
    except (
        Exception
    ) as exc:  # pgcrypto ausente o tabla sin migrar: no se guarda nada a medias
        logger.error(
            "app_password_create_failed | user=%s | %s", username, type(exc).__name__
        )
        raise HTTPException(
            status_code=500,
            detail="No se pudo crear la contraseña de aplicación (revisar pgcrypto y la migración)",
        )
    logger.info(
        "app_password_created | user=%s | id=%s | nombre=%s",
        username,
        fila["id"],
        body.nombre.strip(),
    )
    return {
        **_fila(fila),
        "contrasena": clave,
        "obligatorias": await politica_obligatoria(db),
    }


@router.delete("/{clave_id}")
async def revocar(
    clave_id: int, request: Request, username: str = Depends(get_current_user)
):
    db = request.app.state.db_pool
    r = await db.execute(
        "UPDATE contrasenas_aplicacion SET revocada = NOW(), motivo_revocacion = 'usuario' "
        "WHERE id = $1 AND username = $2 AND revocada IS NULL",
        clave_id,
        username,
    )
    if r == "UPDATE 0":
        raise HTTPException(
            status_code=404, detail="Contraseña de aplicación no encontrada"
        )
    logger.info("app_password_revoked | user=%s | id=%s", username, clave_id)
    return {"status": "revocada"}


# ---------------------------------------------------------------------------
# Contrasena de aplicacion POR EQUIPO para la app Teams Maquita (03/12/2026).
# Usa la sesion vigente (sin contrasena actual), solo para la app (User-Agent
# MaquitaTeams/). Crea o ROTA la del mismo equipo. Sirve para IMAP/SMTP, NO para
# el webmail/panel. Pedido: TEAMS-MAQUITA-WINDOWS/PEDIDO-20261203-...
# ---------------------------------------------------------------------------
UA_TEAMS = "MaquitaTeams/"
RE_EQUIPO = re.compile(r"^[A-Za-z0-9-]{1,40}$")
LIMITE_DISPOSITIVO_HORA = 10
# 15/12/2026: el servidor real va en /etc/maquita-mail/organizacion.env (TEAMS_IMAP_HOST, TEAMS_SMTP_HOST).
IMAP_HOST = organizacion.valor("TEAMS_IMAP_HOST", "mail.example.org")
IMAP_PUERTO = 993
SMTP_HOST = organizacion.valor("TEAMS_SMTP_HOST", "mail.example.org")
SMTP_PUERTO = 587


class NuevaDispositivo(BaseModel):
    equipo: str = Field(..., min_length=1, max_length=40)
    app: str = Field("teams-windows", max_length=40)


def _ip_cliente(request: Request):
    return (
        request.headers.get("x-real-ip")
        or (request.headers.get("x-forwarded-for", "").split(",")[0].strip() or None)
        or (request.client.host if request.client else None)
    )


@router.post("/dispositivo", status_code=201)
async def crear_dispositivo(
    body: NuevaDispositivo, request: Request, username: str = Depends(get_current_user)
):
    # Solo la app Teams: una cookie en un navegador no puede fabricar una llave IMAP.
    if UA_TEAMS not in request.headers.get("user-agent", ""):
        raise HTTPException(
            status_code=403, detail="Solo disponible desde la app Teams Maquita"
        )
    equipo = (body.equipo or "").strip()
    if not RE_EQUIPO.match(equipo):
        raise HTTPException(
            status_code=400,
            detail="Nombre de equipo inválido (solo letras, números y guion, máx. 40)",
        )
    await get_user_password(request, username)  # sesion viva
    db = request.app.state.db_pool

    # Buzon activo y no bloqueado por seguridad.
    activo = await db.fetchval(
        "SELECT active FROM mailbox WHERE username = $1", username
    )
    if not activo:
        raise HTTPException(status_code=403, detail="El buzón está desactivado")
    try:
        contenida = await db.fetchrow(
            "SELECT 1 FROM outbound_anomaly_events e "
            "WHERE e.username = $1 AND e.action = 'locked' "
            "AND e.created_at > now() - interval '30 days' "
            "AND e.atendido IS NULL",
            username,
        )
    except Exception:
        contenida = None
    if contenida:
        raise HTTPException(
            status_code=403, detail="El buzón está bloqueado por seguridad"
        )

    # Limite por hora (si redis falla, no bloquear la operacion legitima).
    try:
        redis = request.app.state.redis
        rk = "appdev:%s:%s" % (username, time.strftime("%Y%m%d%H"))
        usos = await redis.incr(rk)
        if usos == 1:
            await redis.expire(rk, 3600)
        if usos > LIMITE_DISPOSITIVO_HORA:
            raise HTTPException(
                status_code=429,
                detail="Demasiadas solicitudes; intente más tarde",
            )
    except HTTPException:
        raise
    except Exception:
        pass

    # Rotacion: revocar la anterior del MISMO equipo.
    nombre = "Teams Maquita – %s" % equipo
    rot = await db.execute(
        "UPDATE contrasenas_aplicacion SET revocada = NOW(), "
        "motivo_revocacion = 'rotacion-dispositivo' "
        "WHERE username = $1 AND nombre = $2 AND revocada IS NULL",
        username,
        nombre,
    )
    rotada = rot != "UPDATE 0"

    n = await db.fetchval(
        "SELECT COUNT(*) FROM contrasenas_aplicacion WHERE username = $1 AND revocada IS NULL",
        username,
    )
    if n >= MAXIMO_POR_USUARIO:
        raise HTTPException(
            status_code=400,
            detail="Máximo %d contraseñas de aplicación; revoca alguna"
            % MAXIMO_POR_USUARIO,
        )

    clave = generar()
    try:
        fila = await db.fetchrow(
            "INSERT INTO contrasenas_aplicacion (username, nombre, hash, prefijo) "
            "VALUES ($1, $2, crypt($3, gen_salt('bf', 10)), $4) "
            "RETURNING id, nombre, prefijo, creada",
            username,
            nombre,
            limpiar(clave),
            clave[:4],
        )
    except Exception as exc:
        logger.error(
            "app_password_device_failed | user=%s | %s", username, type(exc).__name__
        )
        raise HTTPException(
            status_code=500, detail="No se pudo crear la contraseña de aplicación"
        )

    # Auditoria (NUNCA la clave).
    try:
        await db.execute(
            "INSERT INTO audit_log (admin_user, action, target, details, ip_address) "
            "VALUES ($1, $2, $3, $4::jsonb, $5::inet)",
            username,
            "app_password_device",
            equipo[:255],
            json.dumps(
                {
                    "equipo": equipo,
                    "app": body.app,
                    "accion": "rotacion" if rotada else "alta",
                    "id": fila["id"],
                },
                ensure_ascii=False,
            ),
            _ip_cliente(request),
        )
    except Exception as exc:
        logger.error(
            "app_password_device_audit_failed | user=%s | %s",
            username,
            type(exc).__name__,
        )

    logger.info(
        "app_password_device | user=%s | equipo=%s | id=%s | %s",
        username,
        equipo,
        fila["id"],
        "rotacion" if rotada else "alta",
    )
    return {
        "id": fila["id"],
        "usuario": username,
        "clave": clave,
        "imap": {"host": IMAP_HOST, "puerto": IMAP_PUERTO},
        "smtp": {"host": SMTP_HOST, "puerto": SMTP_PUERTO},
    }
