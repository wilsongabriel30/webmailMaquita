"""Traductor propio: proxy autenticado a LibreTranslate (CT 192), SIN guardar el contenido.

POST /api/traducir
  Entrada: {"texto": "...", "destino": "en", "origen": "auto"}
       o   {"html":  "...", "destino": "en", "origen": "auto"}
  Salida:  {"texto": "...", "origen_detectado": "es"}
       o   {"html":  "...", "origen_detectado": "es"}

El contenido del correo NUNCA se guarda ni se registra: solo se mide quién, cuándo (lo pone el log),
idiomas y tamaño. Todo detrás de la sesión del webmail; el servicio vive en la red interna y solo lo
alcanza el backend (ver TRADUCTOR_URL en organizacion.env). El HTML se traduce respetando las etiquetas
(format=html de LibreTranslate), para no romper el formato ni la firma.
"""

import logging
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, model_validator

from app import organizacion
from app.auth.dependencies import get_current_user

log = logging.getLogger("traductor")

router = APIRouter(prefix="/api", tags=["traductor"])

IDIOMAS = {"es", "en", "fr", "de", "it", "pt"}
MAX_CARACTERES = 20000


def _url() -> str:
    return organizacion.valor("TRADUCTOR_URL", "http://192.0.2.10:5000").rstrip("/")


class PeticionTraducir(BaseModel):
    texto: Optional[str] = None
    html: Optional[str] = None
    destino: str
    origen: str = "auto"

    @model_validator(mode="after")
    def _uno_u_otro(self):
        if (self.texto is None) == (self.html is None):
            raise ValueError("Envía 'texto' o 'html' (uno de los dos, no ambos).")
        return self


async def _limite(request: Request, username: str) -> None:
    """Límite por usuario (Redis), sin guardar nada del texto: 60/min y 600/hora."""
    redis = request.app.state.redis
    min_key = f"traducir_rl:min:{username}"
    n = await redis.incr(min_key)
    if n == 1:
        await redis.expire(min_key, 60)
    if n > 60:
        raise HTTPException(
            status_code=429,
            detail="Demasiadas traducciones por minuto. Espera un momento.",
        )
    hour_key = f"traducir_rl:hour:{username}"
    h = await redis.incr(hour_key)
    if h == 1:
        await redis.expire(hour_key, 3600)
    if h > 600:
        raise HTTPException(
            status_code=429,
            detail="Has alcanzado el límite de traducciones por hora.",
        )


@router.post("/traducir")
async def traducir(
    request: Request,
    body: PeticionTraducir,
    username: str = Depends(get_current_user),
):
    destino = (body.destino or "").strip().lower()
    origen = (body.origen or "auto").strip().lower()
    if destino not in IDIOMAS:
        raise HTTPException(status_code=400, detail="Idioma de destino no disponible.")
    if origen != "auto" and origen not in IDIOMAS:
        raise HTTPException(status_code=400, detail="Idioma de origen no disponible.")

    es_html = body.html is not None
    clave = "html" if es_html else "texto"
    contenido = (body.html if es_html else body.texto) or ""

    if not contenido.strip():
        # Nada que traducir: se devuelve igual, sin llamar al servicio.
        return {
            clave: contenido,
            "origen_detectado": "" if origen == "auto" else origen,
        }
    if len(contenido) > MAX_CARACTERES:
        raise HTTPException(
            status_code=413,
            detail=f"El texto supera el máximo de {MAX_CARACTERES} caracteres.",
        )

    await _limite(request, username)

    payload = {
        "q": contenido,
        "source": origen,
        "target": destino,
        "format": "html" if es_html else "text",
    }
    try:
        async with httpx.AsyncClient(timeout=30) as cliente:
            r = await cliente.post(f"{_url()}/translate", json=payload)
    except Exception as e:  # noqa: BLE001
        log.error("traductor sin servicio user=%s: %r", username, e)
        raise HTTPException(
            status_code=503,
            detail="El traductor no está disponible ahora. Inténtalo más tarde.",
        )

    if r.status_code != 200:
        log.warning("traductor error user=%s codigo=%s", username, r.status_code)
        raise HTTPException(status_code=502, detail="El traductor devolvió un error.")

    data = r.json()
    traducido = data.get("translatedText", "")
    detectado = ""
    det = data.get("detectedLanguage")
    if isinstance(det, dict):
        detectado = det.get("language") or ""
    if not detectado and origen != "auto":
        detectado = origen

    # Registro SIN contenido: quién, idiomas y tamaño (la fecha la pone el propio log).
    log.info(
        "traducir user=%s origen=%s destino=%s html=%s chars=%d",
        username,
        detectado or origen,
        destino,
        es_html,
        len(contenido),
    )

    return {clave: traducido, "origen_detectado": detectado}
