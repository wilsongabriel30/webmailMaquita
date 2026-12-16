# -*- coding: utf-8 -*-
"""Canal de avisos PROPIO del chat (17/11/2026): avisos al teléfono con la app cerrada.

Por decisión de la dirección el chat no depende del servidor de correo: los avisos del chat
(«chat_nuevo», «llamada_entrante», «llamada_fin») salen por un ntfy instalado en ESTA máquina
(127.0.0.1:2586; hacia fuera lo publica nginx en `/avisos-chat/`, solo para suscribirse).

Cada teléfono se registra con su sesión del chat (`/api/chat/avisos/registrar`) y recibe un
tema secreto `chat_<32 hex>`. Aquí se guardan los temas y se publica en ellos. El aviso nunca
lleva el texto del mensaje ni fichas de llamada: solo lo justo para despertar a la app.

Configuración (todo opcional; sin ficha de publicación el canal queda inactivo):
    CHAT_AVISOS_NTFY_URL     = http://127.0.0.1:2586            (por omisión)
    CHAT_AVISOS_NTFY_TOKEN   = <ficha>   (o el archivo /etc/ntfy/token-chat)
    CHAT_AVISOS_URL_PUBLICA  = https://<dominio>/avisos-chat    (o el archivo avisos_canal_url.txt
                               junto al servicio; mientras falte, no se entregan temas a la app)
"""
import json
import os
import secrets
import urllib.request

VIGENCIA_DIAS = 45
ARCHIVO_TOKEN = '/etc/ntfy/token-chat'
ARCHIVO_URL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'avisos_canal_url.txt')

_tabla_lista = False


def _leer(ruta):
    try:
        with open(ruta, encoding='utf-8') as f:
            return f.read().strip()
    except Exception:
        return ''


def _token():
    return (os.getenv('CHAT_AVISOS_NTFY_TOKEN') or _leer(ARCHIVO_TOKEN)).strip()


def _ntfy():
    return (os.getenv('CHAT_AVISOS_NTFY_URL') or 'http://127.0.0.1:2586').rstrip('/')


def url_publica():
    """Dirección pública del canal (la que usa el teléfono); vacía si aún no está publicado."""
    return (os.getenv('CHAT_AVISOS_URL_PUBLICA') or _leer(ARCHIVO_URL)).strip().rstrip('/')


def activo():
    """¿Puede este servicio publicar en su propio canal?"""
    return bool(_token())


def _conexion():
    import psycopg2
    return psycopg2.connect(os.environ['DATABASE_URL'])


def _asegurar_tabla(cur):
    global _tabla_lista
    if _tabla_lista:
        return
    cur.execute("""
        CREATE TABLE IF NOT EXISTS chat_avisos_dispositivos (
            id BIGSERIAL PRIMARY KEY,
            usuario_id INTEGER NOT NULL,
            device_id VARCHAR(128) NOT NULL,
            device_name VARCHAR(120),
            plataforma VARCHAR(20),
            tema VARCHAR(64) NOT NULL UNIQUE,
            avisos BOOLEAN NOT NULL DEFAULT TRUE,
            activo BOOLEAN NOT NULL DEFAULT TRUE,
            creado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
            visto_en TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (usuario_id, device_id)
        )""")
    _tabla_lista = True


def registrar(usuario_id, device_id, device_name=None, plataforma=None, avisos=None):
    """Alta o renovación del teléfono. Devuelve su tema (el mismo en cada registro)."""
    with _conexion() as con, con.cursor() as cur:
        _asegurar_tabla(cur)
        cur.execute("""
            INSERT INTO chat_avisos_dispositivos (usuario_id, device_id, device_name, plataforma, tema, avisos)
            VALUES (%s, %s, %s, %s, %s, COALESCE(%s, TRUE))
            ON CONFLICT (usuario_id, device_id) DO UPDATE SET
                device_name = COALESCE(EXCLUDED.device_name, chat_avisos_dispositivos.device_name),
                plataforma = COALESCE(EXCLUDED.plataforma, chat_avisos_dispositivos.plataforma),
                avisos = COALESCE(%s, chat_avisos_dispositivos.avisos),
                activo = TRUE, visto_en = now()
            RETURNING tema, avisos""",
                    (int(usuario_id), device_id, device_name, plataforma,
                     'chat_' + secrets.token_hex(16), avisos, avisos))
        tema, quiere = cur.fetchone()
        return tema, bool(quiere)


def baja(usuario_id, device_id):
    """El teléfono cerró sesión: deja de recibir avisos (el tema no se reutiliza)."""
    with _conexion() as con, con.cursor() as cur:
        _asegurar_tabla(cur)
        cur.execute("""UPDATE chat_avisos_dispositivos SET activo = FALSE, tema = %s
                       WHERE usuario_id = %s AND device_id = %s""",
                    ('baja_' + secrets.token_hex(16), int(usuario_id), device_id))
        return cur.rowcount


def temas_de(usuario_id):
    with _conexion() as con, con.cursor() as cur:
        _asegurar_tabla(cur)
        cur.execute("""SELECT tema FROM chat_avisos_dispositivos
                       WHERE usuario_id = %s AND activo AND avisos
                         AND visto_en > now() - make_interval(days => %s)""",
                    (int(usuario_id), VIGENCIA_DIAS))
        return [f[0] for f in cur.fetchall()]


def _enviar(tema, cuerpo, prioridad):
    cabeceras = {'Authorization': 'Bearer ' + _token(), 'Content-Type': 'text/plain; charset=utf-8'}
    if prioridad:
        cabeceras['Priority'] = prioridad
    req = urllib.request.Request('%s/%s' % (_ntfy(), tema), data=cuerpo, method='POST', headers=cabeceras)
    with urllib.request.urlopen(req, timeout=4) as resp:
        return 200 <= resp.status < 300


def publicar(usuario_id, payload, prioridad=None):
    """Publica el aviso en los teléfonos activos de la persona. Devuelve a cuántos llegó la orden."""
    if not activo():
        return 0
    try:
        temas = temas_de(usuario_id)
    except Exception as e:
        print('[canal-avisos] no se pudieron leer los teléfonos de %s: %s' % (usuario_id, e))
        return 0
    cuerpo = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    n = 0
    for tema in temas:
        try:
            if _enviar(tema, cuerpo, prioridad):
                n += 1
        except Exception as e:
            print('[canal-avisos] no se pudo publicar (%s): %s' % (payload.get('tipo'), e))
    return n
