# -*- coding: utf-8 -*-
"""Mensajes temporales (que se borran solos) — núcleo.

Una conversación puede tener un «temporizador»: cuando está activo, cada mensaje nuevo
nace con una fecha de caducidad y desaparece pasado ese tiempo, sin que nadie tenga que
borrarlo a mano. Es lo que en otras apps llaman «mensajes temporales».

Decisiones de diseño:
  * El temporizador vive en la columna que ya existe, `chat_conversations.disappearing_messages_duration`
    (segundos; NULL o 0 = apagado). No toca el esquema.
  * La caducidad se SELLA en cada mensaje al enviarlo, en su `metadata.expira_en` (ISO UTC).
    Así, encender el temporizador NO borra lo viejo: solo afecta a lo que se envía desde
    entonces, como la gente espera. Y apagarlo no revive lo ya sellado.
  * Al leer, los mensajes ya caducados se ocultan (filtro). Una tarea aparte los borra
    de verdad (contenido y adjuntos), dejando el mínimo rastro para no romper hilos.

Este archivo es solo la lógica; las rutas HTTP van en chat_temporales_rutas.py y la
limpieza periódica en limpiar_temporales.py (responsabilidad única, código modular).
"""
from datetime import datetime, timezone, timedelta

# Opciones ofrecidas en la interfaz (segundos → etiqueta). 0 = desactivado.
# Se aceptan además valores libres hasta el máximo, por si una política pide otro plazo.
OPCIONES = {
    0: 'Desactivado',
    3600: '1 hora',
    86400: '24 horas',
    604800: '7 días',
    7776000: '90 días',
}
MAX_DURACION = 7776000  # 90 días: tope sensato para un chat institucional.


def _ahora_utc():
    return datetime.now(timezone.utc)


def etiqueta(segundos):
    """Texto claro para una duración (para mostrar a la persona, trato de usted implícito)."""
    if not segundos:
        return 'Desactivado'
    if segundos in OPCIONES:
        return OPCIONES[segundos]
    horas = segundos / 3600
    if horas < 24:
        return '%g hora(s)' % horas
    dias = segundos / 86400
    return '%g día(s)' % dias


def normalizar_duracion(crudo):
    """Convierte lo que manda el cliente a un entero de segundos válido, o None si no vale.
    Devuelve 0 para «desactivar»."""
    if crudo is None or crudo == '':
        return None
    try:
        seg = int(float(crudo))
    except (TypeError, ValueError):
        return None
    if seg <= 0:
        return 0
    if seg > MAX_DURACION:
        return None
    return seg


def duracion_conversacion(sesion, conversacion_id):
    """Segundos del temporizador de la conversación (0/None = apagado)."""
    try:
        from sqlalchemy import text
        fila = sesion.execute(text(
            "SELECT disappearing_messages_duration FROM chat_conversations WHERE id = :c"
        ), {'c': int(conversacion_id)}).fetchone()
        return (fila[0] or 0) if fila else 0
    except Exception:
        return 0


def fijar_duracion(sesion, conversacion_id, segundos):
    """Enciende/apaga el temporizador de la conversación. Devuelve True si se guardó."""
    seg = normalizar_duracion(segundos)
    if seg is None:
        return False
    try:
        from sqlalchemy import text
        valor = seg if seg > 0 else None
        sesion.execute(text(
            "UPDATE chat_conversations SET disappearing_messages_duration = :v WHERE id = :c"
        ), {'v': valor, 'c': int(conversacion_id)})
        sesion.commit()
        return True
    except Exception:
        try:
            sesion.rollback()
        except Exception:
            pass
        return False


def marcar_al_enviar(sesion, conversacion_id, mensaje_id, creado_en=None):
    """Si la conversación tiene temporizador, sella la caducidad del mensaje recién creado.
    Nunca lanza: el mensaje ya salió; si esto falla, solo no caducará solo."""
    if not (conversacion_id and mensaje_id):
        return None
    try:
        seg = duracion_conversacion(sesion, conversacion_id)
        if not seg or seg <= 0:
            return None
        base = _ahora_utc()
        if creado_en:
            try:
                if isinstance(creado_en, str):
                    base = datetime.fromisoformat(creado_en.replace('Z', '+00:00'))
                else:
                    base = creado_en
                if base.tzinfo is None:
                    base = base.replace(tzinfo=timezone.utc)
            except Exception:
                base = _ahora_utc()
        expira = base + timedelta(seconds=int(seg))
        from sqlalchemy import text
        sesion.execute(text(
            "UPDATE chat_messages "
            "SET metadata = COALESCE(metadata, '{}'::jsonb) || jsonb_build_object('expira_en', :v) "
            "WHERE id = :id"
        ), {'v': expira.isoformat(), 'id': int(mensaje_id)})
        sesion.commit()
        return expira.isoformat()
    except Exception:
        try:
            sesion.rollback()
        except Exception:
            pass
        return None


def expiraciones(sesion, ids):
    """{id: expira_en_iso} para una página de mensajes, en UNA consulta (como las horas T-49)."""
    ids = [i for i in (ids or []) if i]
    if not ids or sesion is None:
        return {}
    try:
        from sqlalchemy import text
        filas = sesion.execute(text(
            "SELECT id, metadata->>'expira_en' FROM chat_messages "
            "WHERE id = ANY(:ids) AND metadata ? 'expira_en'"
        ), {'ids': ids}).fetchall()
        return {f[0]: f[1] for f in filas if f[1]}
    except Exception:
        return {}


def esta_expirado(expira_iso, ahora=None):
    """True si la caducidad ya pasó."""
    if not expira_iso:
        return False
    try:
        cuando = datetime.fromisoformat(str(expira_iso).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return False
    if cuando.tzinfo is None:
        cuando = cuando.replace(tzinfo=timezone.utc)
    return cuando <= (ahora or _ahora_utc())


def limpiar_expirados(sesion, limite=500):
    """Borra de verdad los mensajes ya caducados: vacía contenido y adjuntos y los marca
    eliminados para todos, dejando solo el tombstone (para no romper hilos ni paginación).
    Devuelve cuántos se limpiaron. Pensada para la tarea periódica."""
    from sqlalchemy import text
    ahora = _ahora_utc().isoformat()
    filas = sesion.execute(text(
        "SELECT id FROM chat_messages "
        "WHERE is_deleted = FALSE AND metadata ? 'expira_en' "
        "AND (metadata->>'expira_en')::timestamptz <= :ahora "
        "ORDER BY id LIMIT :lim"
    ), {'ahora': ahora, 'lim': int(limite)}).fetchall()
    ids = [f[0] for f in filas]
    if not ids:
        return 0
    # Quitar adjuntos (filas de media); el archivo físico lo recoge la tarea aparte.
    sesion.execute(text("DELETE FROM chat_message_media WHERE message_id = ANY(:ids)"), {'ids': ids})
    sesion.execute(text(
        "UPDATE chat_messages "
        "SET is_deleted = TRUE, deleted_for_everyone = TRUE, deleted_at = NOW(), "
        "    content = NULL, "
        "    metadata = COALESCE(metadata, '{}'::jsonb) || jsonb_build_object('temporal_borrado', true) "
        "WHERE id = ANY(:ids)"
    ), {'ids': ids})
    sesion.commit()
    return len(ids)
