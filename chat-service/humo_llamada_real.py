# Candado T-57: una llamada REAL entre dos cuentas de prueba, con dos navegadores de verdad.
# No comprueba que la pagina cargue: comprueba que a cada lado le LLEGA el audio del otro.
#
# Uso:  humo-llamada-real [directo|acompanado|servidor|relay|todo]
#   directo   la llamada tal como la hace la gente (capa directa T-25 y, si no, LiveKit)
#   acompanado  igual, pero cada persona tiene ademas el chat abierto en otra ventana (lo normal)
#   servidor  sin la capa directa: obliga a pasar por LiveKit
#   relay     solo por el TURN: lo que le toca a quien esta en su casa con la red cerrada
# Cuentas: HUMO_CUENTA_A y HUMO_CUENTA_B (correos) en el .env; tienen que compartir una conversacion.
import os, sys, time
import jwt, psycopg2
from cuenta_pruebas import token as token_pruebas  # sesión real del correo (12/10/2026)
from humo_navegador import Navegador

RAIZ = '/opt/maquita-webmail/chat-service'
BASE = 'https://mail.example.org'
ESPERA_S = 45          # la capa directa tarda 10 s en rendirse antes de pasar al servidor
AUDIO_MINIMO = 2000    # bytes recibidos para dar el audio por bueno

env = {}
for l in open(RAIZ + '/.env'):
    if '=' in l and not l.strip().startswith('#'):
        k, v = l.strip().split('=', 1); env[k] = v.strip('"\'')

fallas = []
def check(n, ok, d=''):
    print(('[OK    ] ' if ok else '[FALLA ] ') + n + (' - ' + d if d else ''))
    if not ok: fallas.append(n)


def cuentas():
    a, b = env.get('HUMO_CUENTA_A', 'pruebas@example.org'), env.get('HUMO_CUENTA_B', '')
    if not b:
        sys.exit('Falta HUMO_CUENTA_B en el .env: hace falta una segunda cuenta de pruebas.')
    with psycopg2.connect(env['DATABASE_URL']) as con, con.cursor() as cur:
        cur.execute('select email, id, full_name from usuarios where email in (%s, %s) and active', (a, b))
        filas = {f[0]: f for f in cur.fetchall()}
        if a not in filas or b not in filas:
            sys.exit('No existen o no estan activas las dos cuentas: %s, %s' % (a, b))
        cur.execute('''select p.conversation_id from chat_participants p
                       join chat_participants q using (conversation_id)
                       where p.user_id = %s and q.user_id = %s order by 1 limit 1''', (filas[a][1], filas[b][1]))
        conv = cur.fetchone()
    if not conv:
        sys.exit('Las dos cuentas no comparten ninguna conversacion: el chat no las deja llamarse.')
    return filas[a], filas[b], conv[0]


def token(correo):
    # `sid` y `av`: la sesion del chat los exige desde F-03 (sin ellos el socket se rechaza).
    return token_pruebas(correo)


def url_llamada(rol, otro, conv):
    from urllib.parse import urlencode
    return BASE + '/chat/llamada?' + urlencode({'role': rol, 'tipo': 'audio', 'peer_id': otro[1],
                                                 'peer_name': otro[2] or 'Prueba', 'conv': conv})


def mejor(estado):
    """La conexion que mas audio recibio (puede haber una directa cerrada y otra por el servidor)."""
    con = estado['conexiones']
    return max(con, key=lambda c: c['audioRecibido']) if con else None


def escenario(nombre, a, b, conv):
    print('\n== Escenario «%s» ==' % nombre)
    bloquear = ['*llamada-p2p.js*'] if nombre in ('servidor', 'relay') else None
    llama = recibe = None
    otras = []
    try:
        if nombre == 'acompanado':
            for puerto, cuenta in ((9333, a), (9334, b)):
                n = Navegador(puerto, 'chat abierto de ' + cuenta[0]); otras.append(n)
                n.preparar(BASE, token(cuenta[0])); n.abrir(BASE + '/chat/')
            time.sleep(6)
        llama, recibe = Navegador(9331, 'quien llama'), Navegador(9332, 'quien recibe')
        llama.preparar(BASE, token(a[0]), solo_relay=(nombre == 'relay'), bloquear=bloquear)
        recibe.preparar(BASE, token(b[0]), solo_relay=(nombre == 'relay'), bloquear=bloquear)
        llama.abrir(url_llamada('caller', b, conv))
        time.sleep(5)                                   # timbra
        recibe.abrir(url_llamada('callee', a, conv))   # contesta
        el, er, limite = {}, {}, time.time() + ESPERA_S
        while time.time() < limite:
            time.sleep(3)
            el, er = llama.estado(), recibe.estado()
            cl, cr = mejor(el), mejor(er)
            if cl and cr and cl['audioRecibido'] > AUDIO_MINIMO and cr['audioRecibido'] > AUDIO_MINIMO:
                break
        for lado, e, nav in (('quien llama', el, llama), ('quien recibe', er, recibe)):
            c = mejor(e) or {'audioRecibido': 0, 'audioEnviado': 0, 'par': 'sin conexion', 'estado': '-', 'urls': []}
            check('%s . %s OYE al otro' % (nombre, lado), c['audioRecibido'] > AUDIO_MINIMO,
                  'recibido=%d B enviado=%d B estado=%s camino=[%s] pantalla=«%s»'
                  % (c['audioRecibido'], c['audioEnviado'], c['estado'], c['par'], e.get('detalle', '')))
            if nombre == 'relay':
                turns = [u for u in c['urls'] if u.startswith('turns:') and ':443' in u]
                check('relay . a %s se le ofrece TURN por 443' % lado, bool(turns), ', '.join(c['urls']) or 'ninguno')
                check('relay . %s sale de verdad por el TURN' % lado, c['par'].startswith('relay') or '(' in c['par'].split(' -> ')[0], c['par'])
            for err in (e.get('errores') or [])[:3] + nav.consola[:3]:
                print('           aviso del navegador: ' + err)
        try: llama.evaluar('typeof colgar === "function" && colgar()')
        except Exception: pass
        time.sleep(2)
    except Exception as exc:
        check('%s . el candado pudo hacer la llamada' % nombre, False, str(exc)[:200])
    finally:
        for n in [llama, recibe] + otras:
            if n: n.cerrar()


if __name__ == '__main__':
    pedido = sys.argv[1] if len(sys.argv) > 1 else 'todo'
    if pedido not in ('directo', 'acompanado', 'servidor', 'relay', 'todo'):
        sys.exit('Uso: humo-llamada-real [directo|acompanado|servidor|relay|todo]')
    a, b, conv = cuentas()
    print('Llama %s (id %s) a %s (id %s), conversacion %s' % (a[0], a[1], b[0], b[1], conv))
    for nombre in (['directo', 'acompanado', 'servidor', 'relay'] if pedido == 'todo' else [pedido]):
        escenario(nombre, a, b, conv)
    print('\nCandado T-57: %s' % ('TODO OK - 0 fallas' if not fallas else '%d FALLAS -> %s' % (len(fallas), fallas)))
    sys.exit(1 if fallas else 0)
