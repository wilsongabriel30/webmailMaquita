import asyncio
import logging
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel

from app.auth.bootstrap import debe_cambiar_clave
from app.auth.cookies import dominio_cookie, poner_cookies_sesion, quitar_cookies_sesion
from app.auth.dependencies import get_current_user
from app.auth.dovecot_auth_service import authenticate
from app.auth.jwt import create_access_token, create_refresh_token, hash_refresh_token
from app.auth.segundo_factor import debe_activar_2fa
from app.auth.sesion_app import dias_refresh, parametros_sesion
from app.auth.sesion_dispositivo import preparar_dispositivo
from app.auth.sesiones import (
    KINDS_PRORROGABLES,
    av_actual,
    cerrar_equipo,
    cerrar_otras,
    cerrar_sid,
    crear_sesion,
    listar_sesiones,
    prorrogar,
    revocar_todo,
    sesion_valida,
    ttl_access_de,
)
from app.auth.totp import is_totp_enabled, validate_totp_code
from app.config import get_settings
from app.core.session import encrypt_password
from app.portales.resolucion import dominio_del_portal


def _sanitize_username(username: str) -> str:
    """Sanitize username: strip control chars, validate email format."""
    username = re.sub(r"[\r\n\x00-\x08\x0b\x0c\x0e-\x1f\x7f\x85  ]", "", username)
    username = username.strip().lower()
    if not re.match(r"^[a-zA-Z0-9._%+-]+(@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})?$", username):
        raise HTTPException(status_code=422, detail="Nombre de usuario inválido")
    return username


async def _relleno_antitiming(start_time: float) -> None:
    """Iguala a 2 s la duración de toda respuesta de acceso que NO abre sesión.

    Sin esto, el tiempo de respuesta delataría qué cuentas existen. Desde el 12/12/2026 el
    ingreso correcto que abre sesión responde de inmediato (decisión de Wilson): ese tiempo no
    revela nada que la propia respuesta no diga ya. Se mantiene en los fallos y en el vale de
    segundo factor, que debe tardar lo mismo con contraseña correcta o incorrecta (M-01).
    """
    elapsed = asyncio.get_event_loop().time() - start_time
    if elapsed < 2.0:
        await asyncio.sleep(2.0 - elapsed)


async def _check_login_rate_limit(request: Request, username: str, redis):
    """Rate limit login attempts by IP and username."""
    ip = request.client.host if request.client else "unknown"

    # Per-IP: max 20 attempts in 5 minutes
    ip_key = f"login_rl:ip:{ip}"
    ip_count = await redis.incr(ip_key)
    if ip_count == 1:
        await redis.expire(ip_key, 300)
    if ip_count > 20:
        raise HTTPException(
            status_code=429,
            detail="Demasiados intentos desde esta IP. Intente en 5 minutos.",
        )

    # Per-user: max 10 attempts in 15 minutes
    user_key = f"login_rl:user:{username}"
    user_count = await redis.incr(user_key)
    if user_count == 1:
        await redis.expire(user_key, 900)
    if user_count > 10:
        raise HTTPException(
            status_code=429,
            detail="Cuenta bloqueada temporalmente por múltiples intentos fallidos. Intente en 15 minutos.",
        )


async def _clear_login_rate_limit(request: Request, username: str, redis):
    """Clear rate limit counters on successful login."""
    ip = request.client.host if request.client else "unknown"
    await redis.delete(f"login_rl:ip:{ip}")
    await redis.delete(f"login_rl:user:{username}")


router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str
    totp_code: str | None = (
        None  # M-01: el código va a /login/2fa; aquí solo por compatibilidad (T-80)
    )


class UserInfo(BaseModel):
    username: str
    is_admin: bool = False


@router.post("/login")
async def login(body: LoginRequest, request: Request, response: Response):
    start_time = asyncio.get_event_loop().time()
    settings = get_settings()

    # Normalize and sanitize
    username = _sanitize_username(body.username)
    # Portal de empresa: quien entra por mail.<empresa> escribe solo su nombre de
    # usuario y se le completa con SU dominio, no con el de la casa.
    dominio_portal = await dominio_del_portal(request.app.state.db_pool, request)
    if "@" not in username:
        username = f"{username}@{dominio_portal or settings.mail_domain}"

    # Rate limiting
    redis = request.app.state.redis
    await _check_login_rate_limit(request, username, redis)

    if dominio_portal and not username.endswith(f"@{dominio_portal}"):
        # Cuenta de otra empresa: se responde exactamente igual que a una contraseña
        # equivocada, y tardando lo mismo, para no revelar qué cuentas existen.
        # Quien necesite entrar con una cuenta de otro dominio puede hacerlo por el
        # portal padre.
        await _relleno_antitiming(start_time)
        raise HTTPException(status_code=401, detail="Credenciales incorrectas")

    ok = await authenticate(
        username, body.password, settings.imap_host, settings.imap_port
    )

    if not ok:
        await _relleno_antitiming(start_time)

    if not ok and await is_totp_enabled(request.app.state.db_pool, username):
        # Contraseña incorrecta en una cuenta con 2FA: misma respuesta que si fuera
        # correcta (vale ficticio, no canjeable). Ver M-01 más abajo.
        return await _emitir_vale_2fa(redis, username, None)

    if not ok:
        # Si la cuenta fue CONTENIDA por seguridad (deteccion de envio masivo),
        # explicar el motivo en vez del generico "Credenciales incorrectas".
        try:
            _db = request.app.state.db_pool
            contenida = await _db.fetchrow(
                "SELECT 1 FROM mailbox m WHERE m.username=$1 AND m.active=false "
                "AND EXISTS (SELECT 1 FROM outbound_anomaly_events e "
                "WHERE e.username=$1 AND e.action='locked' "
                "AND e.created_at > now() - interval '30 days')",
                username,
            )
        except Exception:
            contenida = None
        if contenida:
            raise HTTPException(
                status_code=403,
                detail="Tu cuenta fue bloqueada por seguridad: se detecto un envio masivo inusual "
                "(posible acceso no autorizado). Por favor cambia tu contrasena y activa la "
                "verificacion en dos pasos (2FA). Contacta a soporte de Tecnologia para reactivarla.",
            )
        raise HTTPException(status_code=401, detail="Credenciales incorrectas")

    # Segundo factor (M-01): la respuesta del primer paso tiene SIEMPRE la misma forma
    # para una cuenta con 2FA, acierte o no la contraseña: un vale opaco de un solo uso
    # (60 s). Solo el vale real, canjeado en /login/2fa con el código, abre sesión. Sin
    # él no hay forma de saber si la contraseña era correcta.
    db = request.app.state.db_pool
    if await is_totp_enabled(db, username):
        # Teléfono de confianza (app propia, código ya pasado una vez): entra sin segundo paso.
        from app.auth import dispositivos_confianza

        if not await dispositivos_confianza.confiado(db, request, username):
            # T-80 (05/11/2026): compatibilidad con Teams Maquita hasta la 0.7.4, que manda el
            # código junto a la contraseña en vez de canjear el vale en /login/2fa (quedaba en
            # bucle). Solo abre sesión si contraseña Y código son correctos; en cualquier otro
            # caso la respuesta es el vale de siempre, así que no revela nada nuevo (M-01).
            codigo = (body.totp_code or "").strip()
            if not (ok and codigo and await validate_totp_code(db, username, codigo)):
                # El vale tarda lo mismo con contraseña correcta que incorrecta (M-01).
                await _relleno_antitiming(start_time)
                return await _emitir_vale_2fa(
                    redis, username, body.password if ok else None
                )
            await dispositivos_confianza.recordar(db, request, response, username)

    # Clear rate limit on success
    await _clear_login_rate_limit(request, username, redis)
    # Detección de login riesgoso (en segundo plano, no bloquea la respuesta)
    try:
        import asyncio as _asyncio

        from app.risky_login import detection as _rl

        _rip = (
            request.headers.get("x-real-ip")
            or (request.headers.get("x-forwarded-for", "").split(",")[0].strip())
            or (request.client.host if request.client else "")
        )
        _rua = request.headers.get("user-agent", "")
        _asyncio.create_task(_rl.analyze(db, redis, username, _rip, _rua))
    except Exception:
        pass

    # Sesión propia (sid) con la generación vigente (av). La contraseña IMAP queda
    # cifrada en Redis, por sesión: cerrar esta no toca las demás. (F-01)
    _params = parametros_sesion(request)
    _disp = _dispositivo(request, response, _params.get("kind", "normal"))
    sesion = await crear_sesion(
        db, redis, request, username, body.password, disp=_disp, **_params
    )
    poner_cookies_sesion(response, request, sesion)
    await _avisar_ingreso(db, redis, request, username, _disp)

    return {
        "message": "Login successful",
        "username": username,
        "must_change_password": await debe_cambiar_clave(db, redis, username),
        "must_setup_2fa": await debe_activar_2fa(db, redis, username),
    }


# Dos minutos para abrir la app del teléfono y copiar el código (antes 60 s: con el reloj
# justo, abrir la app y escribir ya agotaba el vale; caso contabilidad@ 19/10/2026).
VALE_2FA_SEG = 120
# Códigos equivocados que admite un mismo vale antes de obligar a repetir la contraseña.
# Antes el primer fallo consumía el vale y la pantalla seguía reintentando con él: todos
# los códigos siguientes daban «incorrecto» aunque fueran válidos.
INTENTOS_POR_VALE = 5
AVISO_VALE_AGOTADO = (
    "El tiempo para el código se agotó o se superaron los intentos: "
    "vuelve a escribir tu contraseña."
)
AVISO_CODIGO_INCORRECTO = "Código incorrecto. Revisa que la hora del teléfono sea automática e inténtalo de nuevo."


async def _emitir_vale_2fa(redis, username: str, password: str | None) -> dict:
    """Vale del segundo paso. Con contraseña válida se guarda (cifrada) VALE_2FA_SEG s en
    Redis; sin ella se devuelve uno ficticio con la misma forma."""
    import json
    import secrets

    vale = secrets.token_urlsafe(32)
    if password is not None:
        await redis.set(
            f"login_ticket:{vale}",
            json.dumps({"u": username, "p": encrypt_password(password)}),
            ex=VALE_2FA_SEG,
        )
    return {
        "requires_2fa": True,
        "segundo_paso": True,
        "ticket": vale,
        "username": username,
    }


class Login2FARequest(BaseModel):
    ticket: str
    totp_code: str


@router.post("/login/2fa")
async def login_2fa(body: Login2FARequest, request: Request, response: Response):
    """Segundo paso del login (M-01): canjea el vale + código TOTP por una sesión.

    El vale admite INTENTOS_POR_VALE códigos equivocados mientras no venza; se borra al
    acertar, al agotar los intentos o al vencer. Un vale inexistente, vencido o agotado
    recibe AVISO_VALE_AGOTADO (la pantalla vuelve a pedir la contraseña); un código
    equivocado con vale vigente, AVISO_CODIGO_INCORRECTO. El vale es un secreto aleatorio
    de 32 bytes: distinguir ambos casos no permite enumerar nada. El límite por usuario e
    IP (_check_login_rate_limit) sigue aplicándose en cada intento.
    """
    import json

    start_time = asyncio.get_event_loop().time()
    redis = request.app.state.redis
    db = request.app.state.db_pool
    vale = (body.ticket or "").strip()[:128]
    clave_vale = f"login_ticket:{vale}"
    clave_intentos = f"login_ticket_tries:{vale}"
    datos = None
    if vale:
        crudo = await redis.get(clave_vale)
        if crudo:
            try:
                datos = json.loads(crudo)
            except Exception:
                datos = None
        if datos:
            intentos = await redis.incr(clave_intentos)
            if intentos == 1:
                # Mismo vencimiento que el vale (al menos 1 s por si ya está a punto de vencer).
                ttl = await redis.ttl(clave_vale)
                await redis.expire(clave_intentos, max(int(ttl or 0), 1))
            if intentos > INTENTOS_POR_VALE:
                await redis.delete(clave_vale, clave_intentos)
                datos = None
    username = (datos or {}).get("u", "")
    if username:
        await _check_login_rate_limit(request, username, redis)
    ok = bool(datos) and await validate_totp_code(
        db, username, (body.totp_code or "").strip()
    )

    elapsed = asyncio.get_event_loop().time() - start_time
    if elapsed < 1.5:
        await asyncio.sleep(1.5 - elapsed)
    if not ok:
        raise HTTPException(
            status_code=401,
            detail=AVISO_CODIGO_INCORRECTO if datos else AVISO_VALE_AGOTADO,
        )

    from app.core.session import decrypt_password

    # Vale canjeado: no sirve dos veces.
    await redis.delete(clave_vale, clave_intentos)
    await _clear_login_rate_limit(request, username, redis)
    _params = parametros_sesion(request)
    _disp = _dispositivo(request, response, _params.get("kind", "normal"))
    sesion = await crear_sesion(
        db,
        redis,
        request,
        username,
        decrypt_password(datos["p"]),
        disp=_disp,
        **_params,
    )
    poner_cookies_sesion(response, request, sesion)
    await _avisar_ingreso(db, redis, request, username, _disp)
    # Desde la app, este teléfono queda de confianza: no vuelve a pedir el código.
    from app.auth import dispositivos_confianza

    await dispositivos_confianza.recordar(db, request, response, username)
    return {
        "message": "Login successful",
        "username": username,
        "must_change_password": await debe_cambiar_clave(db, redis, username),
        "must_setup_2fa": await debe_activar_2fa(db, redis, username),
    }


VENTANA_RENOVACION_PARALELA_S = 20


async def _renovada_en_paralelo(db, token_hash: str) -> bool:
    """¿Este token se acaba de rotar y su sesión tiene ya un sucesor vigente?

    Solo es cierto durante unos segundos tras la rotación y solo si en la MISMA sesión hay un
    token nuevo sin revocar: una sesión cerrada, revocada o vencida no tiene sucesor vigente,
    así que un token robado y reutilizado más tarde sigue recibiendo «expired».
    """
    import asyncio

    sid = await db.fetchval(
        "SELECT sid FROM refresh_tokens WHERE token_hash = $1 AND is_revoked = true",
        token_hash,
    )
    if not sid:
        return False
    # La otra petición revoca el token viejo y, un instante después, guarda el nuevo: si se
    # mira justo en medio todavía no hay sucesor. Se reintenta brevemente antes de rendirse.
    for intento in range(4):
        if await db.fetchval(
            """SELECT 1 FROM refresh_tokens
                WHERE sid = $1 AND is_revoked = false AND expires_at > NOW()
                  AND created_at > NOW() - make_interval(secs => $2)""",
            sid,
            VENTANA_RENOVACION_PARALELA_S,
        ):
            return True
        if intento < 3:
            await asyncio.sleep(0.15)
    return False


@router.post("/refresh")
async def refresh(request: Request, response: Response):
    raw_token = request.cookies.get("refresh_token")
    if not raw_token:
        return {"refreshed": False, "reason": "no_token"}

    token_hash = hash_refresh_token(raw_token)
    db = request.app.state.db_pool
    redis = request.app.state.redis
    ahora = datetime.now(timezone.utc)

    row = await db.fetchrow(
        """SELECT id, username, expires_at, sid, session_kind, absolute_expires_at, auth_version
           FROM refresh_tokens
           WHERE token_hash = $1 AND is_revoked = false AND expires_at > NOW()""",
        token_hash,
    )
    # F-01/F-04: además del vencimiento propio, el refresh exige la generación vigente,
    # su sesión viva y que no haya pasado el vencimiento ABSOLUTO de la sesión.
    if row is not None:
        username = row["username"]
        sid = row["sid"]
        abs_exp = row["absolute_expires_at"]
        motivo = None
        if not sid or abs_exp is None:
            motivo = "sesion_anterior"
        elif abs_exp <= ahora:
            motivo = "vencimiento_absoluto"
        elif int(row["auth_version"]) != await av_actual(db, redis, username):
            motivo = "revocada"
        elif not await redis.exists(f"sess:{username}:{sid}"):
            motivo = "cerrada"
        if motivo:
            # Sin este registro no se podía saber por qué a alguien «se le cerró la sesión
            # mientras escribía» (13/11/2026): la renovación rechazaba sin dejar rastro.
            logging.getLogger("sesiones").warning(
                "renovacion rechazada: usuario=%s sid=%s motivo=%s clase=%s",
                username,
                sid,
                motivo,
                row["session_kind"] or "normal",
            )
            await db.execute(
                "UPDATE refresh_tokens SET is_revoked = true WHERE id = $1", row["id"]
            )
            row = None
    elif await _renovada_en_paralelo(db, token_hash):
        # Dos pestañas o dispositivos renovaron a la vez con el mismo token: la otra petición ya
        # lo rotó y dejó cookies nuevas. Esta NO debe borrarlas: antes respondía «expired» y
        # ordenaba borrar las cookies, y si esa respuesta llegaba la última, la persona quedaba
        # fuera del correo «sin hacer nada» (05/10/2026). No se emite ningún token aquí.
        return {"refreshed": True, "reason": "renovada_en_paralelo"}
    if row is None:
        quitar_cookies_sesion(response, request)
        return {"refreshed": False, "reason": "expired"}

    # Revoke old token (rotation)
    await db.execute(
        "UPDATE refresh_tokens SET is_revoked = true WHERE id = $1", row["id"]
    )

    kind = row["session_kind"] or "normal"
    av = int(row["auth_version"])

    # La sesión (sid) es la misma; solo se renuevan el access y el refresh.
    if kind in KINDS_PRORROGABLES:
        await prorrogar(redis, username, sid, abs_exp, kind)
    access = create_access_token(username, sid=sid, av=av, kind=kind, abs_exp=abs_exp)
    new_refresh_raw, new_refresh_hash = create_refresh_token()
    # Nunca más allá del vencimiento absoluto: una impersonación de una hora muere a la
    # hora, se renueve lo que se renueve (F-04).
    expires_at = min(ahora + timedelta(days=dias_refresh(kind)), abs_exp)

    await db.execute(
        """INSERT INTO refresh_tokens
             (username, token_hash, expires_at, user_agent, ip_address,
              sid, session_kind, absolute_expires_at, auth_version)
           VALUES ($1, $2, $3, $4, $5::inet, $6, $7, $8, $9)""",
        username,
        new_refresh_hash,
        expires_at,
        request.headers.get("user-agent", "")[:500],
        request.client.host if request.client else "0.0.0.0",
        sid,
        kind,
        abs_exp,
        av,
    )

    poner_cookies_sesion(
        response,
        request,
        {
            "access": access,
            "refresh_raw": new_refresh_raw,
            "refresh_expires_at": expires_at,
            "access_ttl": ttl_access_de(kind, abs_exp),
            "abs_exp": abs_exp,
        },
    )

    return {"message": "Token refreshed", "username": username}


@router.post("/logout")
async def logout(
    request: Request, response: Response, username: str = Depends(get_current_user)
):
    """Cierra ESTA sesión (su sid): las demás del usuario siguen."""
    await cerrar_sid(
        request.app.state.db_pool,
        request.app.state.redis,
        username,
        request.state.sid,
        "logout",
    )
    quitar_cookies_sesion(response, request)
    return {"message": "Logged out"}


@router.post("/logout-all")
async def logout_all(
    request: Request, response: Response, username: str = Depends(get_current_user)
):
    """Cierra TODAS las sesiones del usuario (sube la generación): ningún token viejo
    vuelve a valer, ni por refresh ni por re-login."""
    await revocar_todo(
        request.app.state.db_pool,
        request.app.state.redis,
        username,
        "cerrar_todas",
    )
    # Quitar las suscripciones push de TODOS los equipos del usuario (no dejar notificaciones vivas).
    try:
        from app.push import service as _push_service

        await _push_service.borrar_de_usuario(request.app.state.db_pool, username)
    except Exception:
        pass
    quitar_cookies_sesion(response, request)
    return {"message": "Todas las sesiones cerradas"}


@router.get("/sesiones")
async def sesiones_propias(request: Request, username: str = Depends(get_current_user)):
    """[L-01] Sesiones abiertas de la cuenta (webmail, app, chat): dispositivo, IP, fecha,
    tipo; la actual marcada."""
    return {
        "sesiones": await listar_sesiones(
            request.app.state.redis, username, getattr(request.state, "sid", None)
        )
    }


@router.delete("/sesiones/{sid}")
async def cerrar_sesion_propia(
    sid: str,
    request: Request,
    response: Response,
    username: str = Depends(get_current_user),
):
    """[L-01] Cierra UNA sesión propia por su sid (otro dispositivo, o esta misma)."""
    redis = request.app.state.redis
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", sid) or not await redis.sismember(
        f"sids:{username}", sid
    ):
        raise HTTPException(status_code=404, detail="Sesión no encontrada")
    await cerrar_sid(
        request.app.state.db_pool, redis, username, sid, "cerrada_por_usuario"
    )
    actual = sid == getattr(request.state, "sid", None)
    if actual:
        quitar_cookies_sesion(response, request)
    return {"message": "Sesión cerrada", "actual": actual}


@router.post("/sesiones/otras")
async def cerrar_otras_sesiones(
    request: Request, username: str = Depends(get_current_user)
):
    """[L-01] Cierra todas las sesiones de la cuenta MENOS la actual."""
    n = await cerrar_otras(
        request.app.state.db_pool,
        request.app.state.redis,
        username,
        getattr(request.state, "sid", None),
    )
    return {"message": "Sesiones cerradas", "cerradas": n}


@router.post("/sesiones/equipo/{equipo_id}")
async def cerrar_equipo_sesiones(
    equipo_id: str,
    request: Request,
    response: Response,
    username: str = Depends(get_current_user),
):
    """[L-02] Cierra todas las sesiones de la cuenta en un mismo equipo."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,80}", equipo_id):
        raise HTTPException(status_code=400, detail="Equipo no válido")
    r = await cerrar_equipo(
        request.app.state.db_pool,
        request.app.state.redis,
        username,
        equipo_id,
        getattr(request.state, "sid", None),
    )
    if r.get("incluye_actual"):
        quitar_cookies_sesion(response, request)
    return {"message": "Sesiones del equipo cerradas", **r}


_aviso_tablas_listas = False


def _dispositivo(request, response, kind: str) -> dict:
    """Datos del equipo para la sesión. Identificar el equipo es un extra: si falla, se entra igual."""
    try:
        return preparar_dispositivo(request, response, kind)
    except Exception:
        return {}


async def _avisar_ingreso(db, redis, request, username: str, disp: dict) -> None:
    """Aviso de ingreso desde un equipo nuevo (correo + push). En segundo plano y a prueba
    de fallos: nunca retrasa ni rompe el login. Si el equipo ya es conocido, no avisa.
    """
    global _aviso_tablas_listas
    try:
        from app.auth import aviso_sesion_nueva as _av
        from app.auth.sesion_dispositivo import ip_de

        if not _aviso_tablas_listas:
            await _av.asegurar_tablas(db)
            _aviso_tablas_listas = True
        _av.programar_aviso_ingreso_nuevo(
            db,
            redis,
            username,
            equipo_id=(disp or {}).get("equipo_id", ""),
            nombre_equipo=(disp or {}).get("equipo_nombre", ""),
            ip=ip_de(request),
        )
    except Exception:
        pass


@router.get("/sesiones/aviso-nuevo-dispositivo")
async def aviso_nuevo_dispositivo_estado(
    request: Request, username: str = Depends(get_current_user)
):
    """¿Está activado el aviso de ingreso desde un dispositivo nuevo? (por omisión, sí)."""
    try:
        from app.auth.aviso_sesion_nueva import aviso_activado

        activado = await aviso_activado(request.app.state.db_pool, username)
    except Exception:
        activado = True
    return {"activado": bool(activado)}


class _AvisoPref(BaseModel):
    activado: bool


@router.post("/sesiones/aviso-nuevo-dispositivo")
async def aviso_nuevo_dispositivo_fijar(
    body: _AvisoPref, request: Request, username: str = Depends(get_current_user)
):
    """Enciende o apaga el aviso de ingreso desde un dispositivo nuevo."""
    from app.auth.aviso_sesion_nueva import asegurar_tablas, fijar_preferencia

    db = request.app.state.db_pool
    await asegurar_tablas(db)
    await fijar_preferencia(db, username, body.activado)
    return {"activado": body.activado}


@router.get("/me")
async def me(request: Request):
    """Return current user info. Never returns 401 - returns {user: null} instead."""
    token = request.cookies.get("access_token")
    if not token:
        return {"user": None}

    from app.auth.jwt import decode_access_token

    payload = decode_access_token(token)
    if payload is None:
        return {"user": None}

    valida = await sesion_valida(
        request.app.state.db_pool, request.app.state.redis, payload
    )
    if valida is None:
        return {"user": None}
    username, _sid = valida

    db = request.app.state.db_pool
    row = await db.fetchrow(
        "SELECT superadmin FROM admin WHERE username = $1 AND active = true", username
    )
    return {
        "user": {
            "username": username,
            "is_admin": row is not None,
            "must_change_password": await debe_cambiar_clave(
                db, request.app.state.redis, username
            ),
        }
    }


@router.get("/verify")
async def verify(request: Request, response: Response):
    """Validate JWT cookie and return 200 with X-Remote-User header.
    Used by Nginx auth_request for CalDAV proxy."""
    username = await get_current_user(request)
    response.headers["X-Remote-User"] = username
    return {"status": "ok", "username": username}


# ── Admin impersonation (master user) ──


class ImpersonateRequest(BaseModel):
    username: str
    admin_token: str


@router.post("/impersonate")
async def impersonate(body: ImpersonateRequest, request: Request, response: Response):
    """Allow admin panel to log in as any user using Dovecot master user.
    Requires a valid admin JWT from the admin panel as admin_token."""
    import jwt as pyjwt

    settings = get_settings()

    # Rate limit impersonate: max 5 attempts per 15 min per IP
    redis_imp = request.app.state.redis
    ip_imp = request.client.host if request.client else "unknown"
    imp_key = f"impersonate_rl:ip:{ip_imp}"
    imp_count = await redis_imp.incr(imp_key)
    if imp_count == 1:
        await redis_imp.expire(imp_key, 900)
    if imp_count > 5:
        raise HTTPException(429, "Demasiados intentos de impersonacion")

    # Vale de impersonación con ámbito (A-17): lo emite el panel para UN buzón, dura 5 min,
    # solo superadmin con sesión abierta con TOTP, y se consume una sola vez.
    try:
        payload = pyjwt.decode(
            body.admin_token, settings.admin_jwt_secret, algorithms=["HS256"]
        )
    except Exception:
        raise HTTPException(403, "Token de administrador inválido")
    if payload.get("purpose") != "impersonate":
        raise HTTPException(403, "El token no es un vale de impersonación")
    if payload.get("role") != "superadmin":
        raise HTTPException(403, "Solo un superadmin puede impersonar")
    from app.auth.politica_impersonacion import exige_totp_para_impersonar

    if (
        await exige_totp_para_impersonar(request.app.state.db_pool, settings)
        and payload.get("totp") is not True
    ):
        raise HTTPException(403, "Impersonar exige sesión con segundo factor (TOTP)")
    admin_user = payload.get("username", "unknown")

    # Normalize target username
    username = body.username.strip().lower()
    if "@" not in username:
        username = f"{username}@{settings.mail_domain}"
    objetivo = str(payload.get("target", "")).strip().lower()
    if "@" not in objetivo:
        objetivo = f"{objetivo}@{settings.mail_domain}"
    if objetivo != username:
        raise HTTPException(403, "El vale no corresponde a este buzón")

    # Nunca contra un superadministrador del correo.
    db_chk = request.app.state.db_pool
    if await db_chk.fetchval(
        "SELECT 1 FROM admin WHERE username = $1 AND superadmin = true", username
    ):
        raise HTTPException(403, "No se puede impersonar a un superadministrador")

    # Un solo uso: el jti queda quemado hasta que el vale venza.
    jti = str(payload.get("jti") or "")
    if not jti or not await redis_imp.set(
        f"imp_usado:{jti}", admin_user, ex=600, nx=True
    ):
        raise HTTPException(403, "Vale de impersonación ya usado o inválido")

    # Authenticate via Dovecot master user
    master_password = settings.master_password  # Securizado Fase 3
    ok = await authenticate(
        f"{username}*admin", master_password, settings.imap_host, settings.imap_port
    )
    if not ok:
        raise HTTPException(400, f"No se pudo acceder al buzon de {username}")

    # Sesión de impersonación: vence de forma ABSOLUTA a la hora (F-04), sin keep-alive,
    # y con la contraseña maestra cifrada solo para este sid.
    sesion = await crear_sesion(
        request.app.state.db_pool,
        request.app.state.redis,
        request,
        username,
        master_password,
        kind="impersonation",
        abs_exp=datetime.now(timezone.utc) + timedelta(hours=1),
        master="admin",
        user_agent=f"Admin-Impersonate:{admin_user}",
    )
    poner_cookies_sesion(response, request, sesion)

    return {"message": "Impersonation successful", "username": username}
