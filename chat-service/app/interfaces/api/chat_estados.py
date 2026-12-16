# -*- coding: utf-8 -*-
"""Estados / Historias del chat (estilo «estados» de WhatsApp) — 13/11/2026.

Una persona publica un estado (texto, o imagen/audio/vídeo) que dura 24 horas y
que ven sus CONTACTOS (el personal activo con quien comparte una conversación
directa). Se puede saber quién vio cada estado propio.

Rutas (prefijo /api/chat, todas con @requiere_autenticacion):
- POST   /estados             Publicar un estado (JSON, o multipart si lleva media).
- GET    /estados             Estados vigentes de mis contactos, agrupados por autor,
                              con «visto» (si yo ya lo vi).
- GET    /estados/mios        Mis estados vigentes + quién los vio y a qué hora.
- POST   /estados/<id>/visto  Marcar un estado como visto por mí.
- DELETE /estados/<id>        Ocultar un estado propio (no se borra físicamente).

Fechas: SIEMPRE ISO 8601 con huso de Ecuador (-05:00). Un estado dura 24 horas.
Los textos visibles van redactados de USTED.

Modelo de datos (lo crea asegurar_tablas()):
- chat_estados(id, user_id, tipo, contenido, media_url, media_tipo,
               created_at, expires_at, activo)
- chat_estados_vistas(estado_id, user_id, visto_en, PK(estado_id, user_id))

Autor: Wilson Arguello
Correo: soporte@example.org
"""
import os
import time
from datetime import datetime, timezone, timedelta

from sqlalchemy import text

from interfaces.api.chat_base import *  # noqa: F401,F403
from interfaces.api.chat_base import (  # noqa: E402
    bp_chat, obtener_usuario_id, obtener_gestor, requiere_autenticacion,
    obtener_foto_usuario_con_fallback,
)

# Ecuador no tiene horario de verano: huso fijo -05:00.
_ECUADOR = timezone(timedelta(hours=-5))

# Horas que dura un estado antes de expirar.
_HORAS_VIGENCIA = 24

# Extensiones permitidas para la media de un estado, por tipo.
_EXT_IMAGEN = ('jpg', 'jpeg', 'png', 'webp', 'bmp', 'gif')
_EXT_VIDEO = ('mp4', 'mov', 'avi', 'mkv', 'webm')
_EXT_AUDIO = ('mp3', 'ogg', 'wav', 'aac', 'm4a', 'opus')


# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #
def _iso_ec(valor):
    """datetime → ISO 8601 con huso de Ecuador (-05:00). None si no hay valor."""
    if valor is None:
        return None
    try:
        if valor.tzinfo is None:
            valor = valor.replace(tzinfo=_ECUADOR)
        return valor.astimezone(_ECUADOR).isoformat()
    except Exception:
        return None


def _sesion_bd():
    """Reutiliza la sesión SQLAlchemy de la request (o crea una)."""
    db = g.get('db_session_chat')  # noqa: F405
    if not db:
        db = obtener_gestor().session()
        g.db_session_chat = db  # noqa: F405
    return db


def asegurar_tablas(db_o_session=None):
    """Crea (idempotente) las tablas e índices de estados.

    Acepta una sesión SQLAlchemy; si no se pasa ninguna, abre una propia con el
    gestor. Es seguro llamarla en el arranque del servicio.
    """
    db = db_o_session or obtener_gestor().session()
    sentencias = [
        """CREATE TABLE IF NOT EXISTS chat_estados (
               id          BIGSERIAL PRIMARY KEY,
               user_id     INTEGER NOT NULL,
               tipo        TEXT NOT NULL DEFAULT 'texto',
               contenido   TEXT,
               media_url   TEXT,
               media_tipo  TEXT,
               created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
               expires_at  TIMESTAMPTZ NOT NULL,
               activo      BOOLEAN NOT NULL DEFAULT TRUE
           )""",
        "CREATE INDEX IF NOT EXISTS idx_chat_estados_user ON chat_estados(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_chat_estados_expires ON chat_estados(expires_at)",
        """CREATE INDEX IF NOT EXISTS idx_chat_estados_vigentes
               ON chat_estados(user_id, expires_at) WHERE activo""",
        """CREATE TABLE IF NOT EXISTS chat_estados_vistas (
               estado_id  BIGINT NOT NULL REFERENCES chat_estados(id) ON DELETE CASCADE,
               user_id    INTEGER NOT NULL,
               visto_en   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
               PRIMARY KEY (estado_id, user_id)
           )""",
        """CREATE INDEX IF NOT EXISTS idx_chat_estados_vistas_estado
               ON chat_estados_vistas(estado_id)""",
    ]
    try:
        for sql in sentencias:
            db.execute(text(sql))
        db.commit()
    except Exception as e:
        try:
            db.rollback()
        except Exception:
            pass
        print(f"[estados] asegurar_tablas: {e}")
        raise


def _ids_contactos(db, uid):
    """IDs del personal ACTIVO con quien el usuario comparte una conversación
    directa, excluyendo a quien él bloqueó y a quien lo bloqueó a él."""
    filas = db.execute(text("""
        SELECT DISTINCT p2.user_id
        FROM chat_participants p1
        JOIN chat_conversations c
          ON c.id = p1.conversation_id
         AND c.conversation_type = 'direct'
         AND c.is_active
        JOIN chat_participants p2
          ON p2.conversation_id = c.id
         AND p2.user_id <> p1.user_id
         AND p2.is_active
        JOIN usuarios u ON u.id = p2.user_id AND u.active
        WHERE p1.user_id = :uid
          AND p1.is_active
          AND NOT EXISTS (
                SELECT 1 FROM chat_blocked_users b
                WHERE (b.blocker_id = :uid AND b.blocked_id = p2.user_id)
                   OR (b.blocker_id = p2.user_id AND b.blocked_id = :uid)
          )
    """), {'uid': uid}).fetchall()
    return [f[0] for f in filas]


def _media_tipo_desde_extension(filename, mime, tipo_pedido):
    """Determina el tipo de media (image/video/audio/document) para un estado."""
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
    mime = (mime or '').lower()
    pedido = (tipo_pedido or '').lower()
    if pedido in ('audio', 'voice') or mime.startswith('audio/') or ext in _EXT_AUDIO:
        return 'audio'
    if pedido in ('image', 'imagen', 'foto') or mime.startswith('image/') or ext in _EXT_IMAGEN:
        return 'image'
    if pedido == 'video' or mime.startswith('video/') or ext in _EXT_VIDEO:
        return 'video'
    return 'document'


def _guardar_media(uid, archivo, tipo_pedido):
    """Guarda la media del estado en static/uploads/estados/<user>/ y
    devuelve (url_publica, media_tipo). Mismo esquema que los adjuntos del chat."""
    from werkzeug.utils import secure_filename
    base = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
        'static', 'uploads', 'estados', str(uid)
    )
    os.makedirs(base, exist_ok=True)
    nombre = secure_filename(archivo.filename) or 'estado'
    nombre = f"{int(time.time())}_{nombre}"
    ruta = os.path.join(base, nombre)
    archivo.save(ruta)
    media_tipo = _media_tipo_desde_extension(nombre, archivo.content_type, tipo_pedido)
    url_publica = f'/uploads/estados/{uid}/{nombre}'
    return url_publica, media_tipo


def _foto(profile_picture):
    try:
        return obtener_foto_usuario_con_fallback(profile_picture, None)
    except Exception:
        return profile_picture


# --------------------------------------------------------------------------- #
# Rutas
# --------------------------------------------------------------------------- #
@bp_chat.route('/estados', methods=['POST'])
@requiere_autenticacion
def publicar_estado():
    """Publica un estado de la persona. JSON (solo texto) o multipart (con media)."""
    uid = obtener_usuario_id()
    db = _sesion_bd()

    archivo = request.files.get('archivo') or request.files.get('media') or request.files.get('file')  # noqa: F405
    if archivo is not None and not getattr(archivo, 'filename', ''):
        archivo = None

    if archivo is not None:
        datos = request.form  # noqa: F405
    else:
        datos = request.get_json(silent=True) or request.form or {}  # noqa: F405

    contenido = (datos.get('contenido') or datos.get('texto') or datos.get('content') or '').strip()
    tipo_pedido = (datos.get('tipo') or datos.get('type') or '').strip().lower()

    media_url = None
    media_tipo = None
    if archivo is not None:
        try:
            media_url, media_tipo = _guardar_media(uid, archivo, tipo_pedido)
        except Exception as e:
            print(f"[estados] guardar media: {e}")
            return jsonify({'exito': False, 'success': False,  # noqa: F405
                            'mensaje': 'No se pudo guardar el archivo.'}), 400
        tipo = media_tipo
    else:
        tipo = 'texto'

    if not media_url and not contenido:
        return jsonify({'exito': False, 'success': False,  # noqa: F405
                        'mensaje': 'Debe escribir un texto o adjuntar un archivo.'}), 400

    ahora = datetime.now(_ECUADOR)
    expira = ahora + timedelta(hours=_HORAS_VIGENCIA)

    fila = db.execute(text("""
        INSERT INTO chat_estados (user_id, tipo, contenido, media_url, media_tipo, created_at, expires_at, activo)
        VALUES (:uid, :tipo, :contenido, :media_url, :media_tipo, :created_at, :expires_at, TRUE)
        RETURNING id
    """), {
        'uid': uid, 'tipo': tipo, 'contenido': contenido or None,
        'media_url': media_url, 'media_tipo': media_tipo,
        'created_at': ahora, 'expires_at': expira,
    }).fetchone()
    db.commit()

    return jsonify({
        'exito': True, 'success': True,
        'mensaje': 'Su estado se publicó correctamente.',
        'estado': {
            'id': fila[0],
            'tipo': tipo,
            'contenido': contenido or None,
            'media_url': media_url,
            'media_tipo': media_tipo,
            'created_at': _iso_ec(ahora),
            'creado_en': _iso_ec(ahora),
            'expires_at': _iso_ec(expira),
            'expira_en': _iso_ec(expira),
        },
    }), 200


@bp_chat.route('/estados', methods=['GET'])
@requiere_autenticacion
def listar_estados():
    """Estados vigentes de mis contactos, agrupados por autor, con «visto»."""
    uid = obtener_usuario_id()
    db = _sesion_bd()

    contactos = _ids_contactos(db, uid)
    if not contactos:
        return jsonify({
            'exito': True, 'success': True,
            'autores': [], 'authors': [],
            'total_autores': 0,
            'consultado_en': datetime.now(_ECUADOR).isoformat(timespec='seconds'),
        }), 200

    filas = db.execute(text("""
        SELECT e.id, e.user_id, e.tipo, e.contenido, e.media_url, e.media_tipo,
               e.created_at, e.expires_at,
               u.full_name, u.username, u.profile_picture,
               (v.user_id IS NOT NULL) AS visto
        FROM chat_estados e
        JOIN usuarios u ON u.id = e.user_id
        LEFT JOIN chat_estados_vistas v ON v.estado_id = e.id AND v.user_id = :uid
        WHERE e.activo
          AND e.expires_at > NOW()
          AND e.user_id = ANY(:contactos)
        ORDER BY e.user_id, e.created_at ASC
    """), {'uid': uid, 'contactos': contactos}).fetchall()

    autores = {}
    orden = []
    for f in filas:
        autor_id = f[1]
        if autor_id not in autores:
            autores[autor_id] = {
                'user_id': autor_id,
                'nombre': f[8] or f[9],
                'username': f[9],
                'foto': _foto(f[10]),
                'estados': [],
                'total': 0,
                'no_vistos': 0,
            }
            orden.append(autor_id)
        visto = bool(f[11])
        autores[autor_id]['estados'].append({
            'id': f[0],
            'tipo': f[2],
            'contenido': f[3],
            'media_url': f[4],
            'media_tipo': f[5],
            'created_at': _iso_ec(f[6]),
            'creado_en': _iso_ec(f[6]),
            'expires_at': _iso_ec(f[7]),
            'expira_en': _iso_ec(f[7]),
            'visto': visto,
            'seen': visto,
        })
        autores[autor_id]['total'] += 1
        if not visto:
            autores[autor_id]['no_vistos'] += 1

    lista = [autores[a] for a in orden]
    # Primero los autores con estados sin ver (como en WhatsApp).
    lista.sort(key=lambda x: (x['no_vistos'] == 0, x['nombre'] or ''))

    return jsonify({
        'exito': True, 'success': True,
        'autores': lista, 'authors': lista,
        'total_autores': len(lista),
        'consultado_en': datetime.now(_ECUADOR).isoformat(timespec='seconds'),
    }), 200


@bp_chat.route('/estados/mios', methods=['GET'])
@requiere_autenticacion
def mis_estados():
    """Mis estados vigentes + quién los vio y a qué hora."""
    uid = obtener_usuario_id()
    db = _sesion_bd()

    filas = db.execute(text("""
        SELECT id, tipo, contenido, media_url, media_tipo, created_at, expires_at
        FROM chat_estados
        WHERE user_id = :uid AND activo AND expires_at > NOW()
        ORDER BY created_at DESC
    """), {'uid': uid}).fetchall()

    estados = []
    ids = []
    for f in filas:
        ids.append(f[0])
        estados.append({
            'id': f[0], 'tipo': f[1], 'contenido': f[2],
            'media_url': f[3], 'media_tipo': f[4],
            'created_at': _iso_ec(f[5]), 'creado_en': _iso_ec(f[5]),
            'expires_at': _iso_ec(f[6]), 'expira_en': _iso_ec(f[6]),
            'vistas': [], 'views': [], 'total_vistas': 0,
        })

    if ids:
        por_estado = {e['id']: e for e in estados}
        vistas = db.execute(text("""
            SELECT v.estado_id, v.user_id, v.visto_en,
                   u.full_name, u.username, u.profile_picture
            FROM chat_estados_vistas v
            JOIN usuarios u ON u.id = v.user_id
            WHERE v.estado_id = ANY(:ids)
            ORDER BY v.visto_en DESC
        """), {'ids': ids}).fetchall()
        for v in vistas:
            e = por_estado.get(v[0])
            if not e:
                continue
            registro = {
                'user_id': v[1],
                'nombre': v[3] or v[4],
                'username': v[4],
                'foto': _foto(v[5]),
                'visto_en': _iso_ec(v[2]),
                'seen_at': _iso_ec(v[2]),
            }
            e['vistas'].append(registro)
            e['views'].append(registro)
            e['total_vistas'] += 1

    return jsonify({
        'exito': True, 'success': True,
        'estados': estados, 'statuses': estados,
        'total': len(estados),
        'consultado_en': datetime.now(_ECUADOR).isoformat(timespec='seconds'),
    }), 200


@bp_chat.route('/estados/<int:estado_id>/visto', methods=['POST'])
@requiere_autenticacion
def marcar_estado_visto(estado_id: int):
    """Marca un estado como visto por la persona (no se registra al propio autor)."""
    uid = obtener_usuario_id()
    db = _sesion_bd()

    estado = db.execute(text("""
        SELECT user_id FROM chat_estados
        WHERE id = :id AND activo AND expires_at > NOW()
    """), {'id': estado_id}).fetchone()
    if not estado:
        return jsonify({'exito': False, 'success': False,
                        'mensaje': 'El estado ya no está disponible.'}), 404

    # El autor no se cuenta como «vista» de su propio estado.
    if estado[0] != uid:
        db.execute(text("""
            INSERT INTO chat_estados_vistas (estado_id, user_id, visto_en)
            VALUES (:id, :uid, :visto_en)
            ON CONFLICT (estado_id, user_id) DO NOTHING
        """), {'id': estado_id, 'uid': uid, 'visto_en': datetime.now(_ECUADOR)})
        db.commit()

    return jsonify({'exito': True, 'success': True,
                    'mensaje': 'Marcado como visto.'}), 200


@bp_chat.route('/estados/<int:estado_id>', methods=['DELETE'])
@requiere_autenticacion
def eliminar_estado(estado_id: int):
    """Oculta un estado propio (activo = FALSE); no se borra físicamente."""
    uid = obtener_usuario_id()
    db = _sesion_bd()

    fila = db.execute(text("""
        UPDATE chat_estados SET activo = FALSE
        WHERE id = :id AND user_id = :uid AND activo
        RETURNING id
    """), {'id': estado_id, 'uid': uid}).fetchone()
    db.commit()

    if not fila:
        return jsonify({'exito': False, 'success': False,
                        'mensaje': 'No se encontró su estado o ya estaba retirado.'}), 404

    return jsonify({'exito': True, 'success': True,
                    'mensaje': 'Su estado se retiró correctamente.'}), 200
