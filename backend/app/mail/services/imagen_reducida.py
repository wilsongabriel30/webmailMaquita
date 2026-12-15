"""Versión reducida de una imagen adjunta para la vista previa (14/12/2026).

Una foto o captura grande se enviaba entera al visor (varios MB); por VPN o
conexiones lentas tardaba mucho en aparecer. El visor pide ahora una versión
ajustada al ancho de la pantalla; el original solo viaja al descargar.
Si algo falla, se devuelve None y quien llama entrega el original.
"""

import io

from PIL import Image, ImageOps

# Formatos que se reducen. GIF (animación) y SVG (vectorial) se entregan tal cual.
TIPOS_REDUCIBLES = {"image/jpeg", "image/png", "image/webp", "image/bmp", "image/tiff"}
ANCHO_MIN, ANCHO_MAX = 400, 2400
# Por debajo de este peso no vale la pena: se entrega el original.
PESO_MINIMO = 200 * 1024
# Tope de píxeles para no gastar memoria con imágenes desmesuradas.
PIXELES_MAX = 60_000_000


def reducir(datos: bytes, content_type: str, ancho: int) -> tuple[bytes, str] | None:
    """Devuelve (bytes, tipo) de la imagen reducida, o None si conviene el original."""
    if content_type not in TIPOS_REDUCIBLES or len(datos) < PESO_MINIMO:
        return None
    ancho = max(ANCHO_MIN, min(ANCHO_MAX, ancho))
    try:
        with Image.open(io.BytesIO(datos)) as img:
            if img.width * img.height > PIXELES_MAX:
                return None
            if getattr(img, "n_frames", 1) > 1:
                return None
            img = ImageOps.exif_transpose(img)
            if img.width > ancho:
                img.thumbnail((ancho, ancho * 4), Image.LANCZOS)
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert(
                    "RGBA"
                    if "A" in img.getbands() or "transparency" in img.info
                    else "RGB"
                )
            salida = io.BytesIO()
            img.save(salida, "WEBP", quality=82, method=4)
    except Exception:
        return None
    reducida = salida.getvalue()
    # Si no se ahorra al menos un tercio, mejor el original.
    if len(reducida) > len(datos) * 2 // 3:
        return None
    return reducida, "image/webp"
