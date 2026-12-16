# -*- coding: utf-8 -*-
"""Notas de voz: duración y onda (waveform) de un audio del chat.

Cuando alguien manda una nota de voz, la app ya sabe cuánto dura y, si quiere,
la forma de la onda para dibujar las barritas. Eso se guarda para que el receptor
vea la duración sin tener que descargar el audio y pueda pintar la onda al vuelo.

  * La DURACIÓN (segundos enteros) va a la columna propia `chat_message_media.duration`
    a través del campo `duracion` que ya acepta el servicio.
  * La ONDA va dentro de `metadata` del mensaje (jsonb que ya existe), igual que la
    hora original: no toca el esquema de la base, que en producción es lo delicado.

Todo lo que manda el cliente NO es de fiar: se valida y se recorta para que un dato
raro no reviente el envío ni ocupe de más.
"""

# Tope de puntos de la onda: suficiente para pintar barritas, sin inflar la fila.
MAX_PUNTOS_ONDA = 256
# Duración máxima razonable de una nota de voz (30 min); por encima, se ignora.
MAX_DURACION_SEG = 30 * 60


def leer_duracion(datos):
    """Segundos enteros de la nota de voz, o None si no vale."""
    if not isinstance(datos, dict):
        return None
    crudo = (datos.get('duracion') or datos.get('duration')
             or datos.get('audio_duration') or datos.get('duracion_seg'))
    if crudo is None or crudo == '':
        return None
    try:
        # Puede venir en segundos (12) o con decimales (12.4); se redondea hacia arriba
        # mínimo 1, para que una nota de medio segundo no quede en "0 s".
        segundos = float(crudo)
    except (TypeError, ValueError):
        return None
    if segundos <= 0:
        return None
    segundos = int(segundos + 0.999)
    if segundos > MAX_DURACION_SEG:
        return None
    return segundos


def leer_waveform(datos):
    """La onda como lista de enteros 0-100 (amplitudes), recortada. None si no vale.

    Se acepta como lista JSON, o como texto separado por comas (más barato por multipart).
    """
    if not isinstance(datos, dict):
        return None
    crudo = datos.get('waveform') or datos.get('onda') or datos.get('wave')
    if not crudo:
        return None
    valores = crudo
    if isinstance(crudo, str):
        texto = crudo.strip().strip('[]')
        if not texto:
            return None
        valores = [p for p in texto.replace(' ', '').split(',') if p != '']
    if not isinstance(valores, (list, tuple)):
        return None
    puntos = []
    for v in valores[:MAX_PUNTOS_ONDA]:
        try:
            n = int(round(float(v)))
        except (TypeError, ValueError):
            continue
        # Normalizar al rango 0-100 (la app puede mandar 0-1, 0-100 o 0-255).
        if 0 <= n <= 1:
            n = n * 100
        elif n > 100:
            n = min(100, int(n * 100 / 255))
        puntos.append(max(0, min(100, n)))
    return puntos or None


def guardar_onda(sesion, mensaje_id, onda):
    """Anota la onda en el metadata del mensaje ya creado. Nunca lanza: si falla, la
    nota de voz ya se envió y lo único que se pierde es el dibujo de la onda."""
    if not (mensaje_id and onda):
        return False
    try:
        import json
        from sqlalchemy import text
        sesion.execute(text(
            "UPDATE chat_messages "
            "SET metadata = COALESCE(metadata, '{}'::jsonb) || jsonb_build_object('waveform', (:v)::jsonb) "
            "WHERE id = :id"
        ), {'v': json.dumps(onda), 'id': int(mensaje_id)})
        sesion.commit()
        return True
    except Exception:
        return False


def desde_metadata(metadata):
    """La onda guardada, para devolverla al pintar el mensaje."""
    if isinstance(metadata, dict):
        return metadata.get('waveform')
    return None


def marcar_nota_voz(sesion, mensaje_id):
    """Marca el mensaje como nota de voz (metadata.es_nota_voz = true) para distinguirla de un
    audio cualquiera. Nunca lanza: si falla, la nota ya se envió."""
    if not mensaje_id:
        return False
    try:
        from sqlalchemy import text
        sesion.execute(text(
            "UPDATE chat_messages "
            "SET metadata = COALESCE(metadata, '{}'::jsonb) || jsonb_build_object('es_nota_voz', true) "
            "WHERE id = :id"
        ), {'id': int(mensaje_id)})
        sesion.commit()
        return True
    except Exception:
        return False
