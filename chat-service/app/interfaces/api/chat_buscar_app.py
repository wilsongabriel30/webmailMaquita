# -*- coding: utf-8 -*-
"""Lógica de la búsqueda de mensajes para la app móvil (tipo WhatsApp).

Se separa de la ruta HTTP (`chat_buscar.py`) para mantener el código modular: aquí vive la
consulta, el respeto de permisos/`cleared_at` y el formato de la respuesta; allí solo se leen
los parámetros de la petición y se devuelve el JSON.

Este módulo NO registra rutas ni usa el blueprint: es un ayudante importable, por lo que
`controlador_chat.py` no necesita importarlo (lo importa `chat_buscar.py`).

Fechas: ISO 8601 CON huso de Ecuador (-05:00), igual que el resto del chat
(`servicio_chat.py`, `hora_original.py`). Ecuador no tiene horario de verano.
"""
from datetime import datetime, timezone, timedelta

from sqlalchemy import text

# Huso fijo de Ecuador (-05:00), sin horario de verano.
_ECUADOR = timezone(timedelta(hours=-5))

# Topes de paginación pensados para el móvil (pocos datos por viaje, conexiones lentas).
LIMITE_POR_DEFECTO = 20
LIMITE_MAXIMO = 50

# Mínimo de caracteres para buscar (evita barridos con una sola letra).
MINIMO_TEXTO = 2


def iso_ec(valor):
    """Convierte un datetime a ISO 8601 con huso de Ecuador (-05:00).

    Acepta valores con huso (los columnas `timestamptz` del chat lo traen) y sin huso
    (se interpretan como hora local de Ecuador). Devuelve None si no hay fecha.
    """
    if valor is None:
        return None
    try:
        if valor.tzinfo is None:
            valor = valor.replace(tzinfo=_ECUADOR)
        return valor.astimezone(_ECUADOR).isoformat()
    except Exception:
        return None


def normalizar_parametros(q, conversation_id, limit, offset, before_id):
    """Depura y acota los parámetros recibidos de la petición.

    Devuelve un dict con: q, conv_id, limit, offset, before_id (cualquiera puede ser None
    salvo q, limit y offset).
    """
    q = (q or "").strip()

    def _entero(valor):
        try:
            if valor is None or str(valor).strip() == "":
                return None
            return int(valor)
        except (TypeError, ValueError):
            return None

    conv_id = _entero(conversation_id)
    before = _entero(before_id)

    limite = _entero(limit)
    if limite is None or limite <= 0:
        limite = LIMITE_POR_DEFECTO
    limite = min(limite, LIMITE_MAXIMO)

    desplazamiento = _entero(offset)
    if desplazamiento is None or desplazamiento < 0:
        desplazamiento = 0

    return {
        "q": q,
        "conv_id": conv_id,
        "limit": limite,
        "offset": desplazamiento,
        "before_id": before,
    }


def _titulos_de_directas(sesion, usuario_id, conv_ids):
    """Para las conversaciones DIRECTAS, el título es el nombre del OTRO participante.

    Devuelve {conversation_id: nombre_del_otro} en una sola consulta (sin N+1).
    """
    if not conv_ids:
        return {}
    filas = sesion.execute(text(
        "SELECT p.conversation_id, u.full_name "
        "FROM chat_participants p "
        "JOIN usuarios u ON u.id = p.user_id "
        "WHERE p.conversation_id = ANY(:cids) AND p.user_id <> :uid"
    ), {"cids": list(conv_ids), "uid": usuario_id}).fetchall()
    mapa = {}
    for cid, nombre in filas:
        # Si hubiera varios, nos quedamos con el primero no vacío.
        if nombre and cid not in mapa:
            mapa[cid] = nombre
    return mapa


def buscar_mensajes(sesion, usuario_id, q, conversation_id=None,
                    limit=None, offset=None, before_id=None):
    """Busca mensajes por contenido para la app móvil.

    Reglas que SIEMPRE se respetan:
      * solo conversaciones donde la persona es participante ACTIVO;
      * `cleared_at`: no se devuelven mensajes anteriores a cuando vació la conversación;
      * `is_deleted = FALSE`.

    Ámbito: con `conversation_id` busca dentro de esa conversación; sin él, en todas las suyas.
    Paginación: `limit` (tope 50), y `offset` o `before_id` (id del mensaje a partir del cual
    seguir hacia atrás; tiene prioridad sobre `offset`).

    Devuelve un dict listo para `jsonify`.
    """
    p = normalizar_parametros(q, conversation_id, limit, offset, before_id)

    base = {
        "exito": True, "success": True,
        "resultados": [],
        "por_conversacion": [],
        "conteos": {},
        "total": 0,
        "hay_mas": False,
        "q": p["q"],
        "conversation_id": p["conv_id"],
        "limit": p["limit"],
        "offset": p["offset"],
        "before_id": p["before_id"],
        "consultado_en": datetime.now(_ECUADOR).isoformat(timespec="seconds"),
    }

    if len(p["q"]) < MINIMO_TEXTO:
        return base

    params = {
        "uid": usuario_id,
        "q": "%" + p["q"] + "%",
        # Pedimos uno de más para saber si hay página siguiente, sin otra consulta.
        "lim": p["limit"] + 1,
    }

    sql = (
        "SELECT m.id, m.conversation_id, m.content, m.created_at, m.message_type, "
        "       m.sender_id, u.full_name, u.username, u.email, "
        "       c.conversation_type, c.name AS conv_name "
        "FROM chat_messages m "
        "JOIN chat_participants pa ON pa.conversation_id = m.conversation_id "
        "     AND pa.user_id = :uid AND pa.is_active = TRUE "
        "JOIN chat_conversations c ON c.id = m.conversation_id "
        "LEFT JOIN usuarios u ON u.id = m.sender_id "
        "WHERE m.is_deleted = FALSE "
        "  AND m.content ILIKE :q "
        "  AND (pa.cleared_at IS NULL OR m.created_at > pa.cleared_at) "
    )
    if p["conv_id"]:
        sql += "AND m.conversation_id = :cid "
        params["cid"] = p["conv_id"]
    if p["before_id"]:
        sql += "AND m.id < :bid "
        params["bid"] = p["before_id"]

    sql += "ORDER BY m.created_at DESC, m.id DESC "
    sql += "LIMIT :lim "
    # El offset solo tiene sentido cuando NO se pagina por before_id.
    if not p["before_id"] and p["offset"]:
        sql += "OFFSET :off "
        params["off"] = p["offset"]

    filas = sesion.execute(text(sql), params).fetchall()

    hay_mas = len(filas) > p["limit"]
    filas = filas[: p["limit"]]

    # Títulos de las conversaciones directas (nombre del otro), en una sola consulta.
    directas = {f[1] for f in filas if (f[9] or "") == "direct"}
    titulos_directas = _titulos_de_directas(sesion, usuario_id, directas)

    resultados = []
    grupos = {}       # conversation_id -> dict de grupo
    orden_grupos = [] # para conservar el orden de aparición (fecha desc)

    for f in filas:
        (mid, conv, content, creado, tipo, sender_id,
         full_name, username, email, conv_type, conv_name) = f

        if (conv_type or "") == "direct":
            titulo = titulos_directas.get(conv) or "Conversación"
        else:
            titulo = conv_name or "Conversación"

        remitente = full_name or username or email or "Sistema"
        fecha_iso = iso_ec(creado)
        tipo_msg = tipo or "text"

        item = {
            "id": mid,
            "conversation_id": conv,
            # Remitente
            "sender_id": sender_id,
            "remitente_id": sender_id,
            "remitente": remitente,          # compatibilidad (nombre)
            "remitente_nombre": remitente,
            # Contenido
            "content": content,
            "contenido": content,            # compatibilidad
            "fragmento": content,
            # Fecha (-05:00)
            "created_at": fecha_iso,
            "fecha": fecha_iso,              # compatibilidad
            # Tipo
            "message_type": tipo_msg,
            "tipo": tipo_msg,                # compatibilidad
            # Conversación
            "conversation_type": conv_type,
            "name": titulo,
            "titulo": titulo,               # compatibilidad
        }
        resultados.append(item)

        g = grupos.get(conv)
        if g is None:
            g = {
                "conversation_id": conv,
                "conversation_type": conv_type,
                "name": titulo,
                "titulo": titulo,
                "total": 0,
                "mensajes": [],
            }
            grupos[conv] = g
            orden_grupos.append(conv)
        g["total"] += 1
        g["mensajes"].append(item)

    por_conversacion = [grupos[c] for c in orden_grupos]
    conteos = {str(c): grupos[c]["total"] for c in orden_grupos}

    base.update({
        "resultados": resultados,
        "por_conversacion": por_conversacion,
        "conteos": conteos,
        "total": len(resultados),
        "hay_mas": hay_mas,
    })
    # Para seguir paginando con before_id, el id del último mensaje de esta página.
    base["ultimo_id"] = resultados[-1]["id"] if resultados else None
    return base
