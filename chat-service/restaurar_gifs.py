#!/opt/maquita-webmail/chat-service/venv/bin/python3
# -*- coding: utf-8 -*-
"""
Restaurador de los GIF que faltan en disco (13/11/2026).
Los 16.344 archivos descargados en la precarga del 28/08 se perdieron en un deploy
(git solo rastreaba 50). Cada fila de `chat_gifs` guarda `origen_url`, asi que se
vuelven a bajar UNA vez a su nombre exacto (`archivo`) en estaticos/gifs/.
- Aditivo: solo descarga lo que NO existe en disco. No toca la BD. No requiere recarga.
- Atomico: baja a .tmp y renombra. Reintentos y tiempo limite. Registra fallos.
Uso: restaurar_gifs.py [--hilos 10] [--dry-run]
"""
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

BASE = '/opt/maquita-webmail/chat-service'
DIR_GIFS = os.path.join(BASE, 'app', 'interfaces', 'web', 'estaticos', 'gifs')
LOG = '/var/log/maquita-chat-gifs-restaurar.log'
TAM_MAX = 40 * 1024 * 1024
HILOS = 10
DRY = '--dry-run' in sys.argv
for i, a in enumerate(sys.argv):
    if a == '--hilos' and i + 1 < len(sys.argv):
        HILOS = int(sys.argv[i + 1])

UA = 'Mozilla/5.0 (X11; Linux x86_64) Maquita-Chat/1.0'


def log(m):
    linea = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {m}"
    print(linea, flush=True)
    try:
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(linea + '\n')
    except Exception:
        pass


def env_db():
    for linea in open(os.path.join(BASE, '.env'), encoding='utf-8'):
        linea = linea.strip()
        if linea and not linea.startswith('#') and '=' in linea:
            k, v = linea.split('=', 1)
            os.environ.setdefault(k.strip(), v.strip())
    return os.environ['DATABASE_URL']


def bajar(archivo, url):
    destino = os.path.join(DIR_GIFS, archivo)
    if os.path.exists(destino) and os.path.getsize(destino) > 0:
        return ('ya', archivo)
    tmp = destino + '.tmp'
    for intento in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                datos = r.read(TAM_MAX + 1)
            if not datos:
                raise ValueError('vacio')
            if len(datos) > TAM_MAX:
                return ('grande', archivo)
            with open(tmp, 'wb') as f:
                f.write(datos)
            os.replace(tmp, destino)
            os.chmod(destino, 0o644)
            return ('ok', archivo)
        except Exception as e:
            ultimo = e
            time.sleep(1.5 * (intento + 1))
    try:
        os.path.exists(tmp) and os.remove(tmp)
    except Exception:
        pass
    return ('fallo', f"{archivo}  {url}  {ultimo}")


def main():
    import psycopg2
    db = env_db()
    os.makedirs(DIR_GIFS, exist_ok=True)
    con = psycopg2.connect(db)
    cur = con.cursor()
    cur.execute("select archivo, origen_url from chat_gifs where activo and origen_url is not null order by id;")
    filas = cur.fetchall()
    cur.close(); con.close()
    existentes = set(os.listdir(DIR_GIFS))
    pend = [(a, u) for (a, u) in filas if a not in existentes]
    log(f"Catalogo activo: {len(filas)} · en disco: {len(existentes)} · a descargar: {len(pend)} · hilos: {HILOS}")
    if DRY:
        log("DRY-RUN: no se descarga nada."); return
    ok = ya = grande = fallo = 0
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=HILOS) as ex:
        futs = [ex.submit(bajar, a, u) for (a, u) in pend]
        for n, fut in enumerate(as_completed(futs), 1):
            estado, info = fut.result()
            if estado == 'ok': ok += 1
            elif estado == 'ya': ya += 1
            elif estado == 'grande': grande += 1
            else:
                fallo += 1
                log(f"FALLO: {info}")
            if n % 500 == 0:
                log(f"{n}/{len(pend)} · ok={ok} grande={grande} fallo={fallo} · {n/(time.time()-t0):.1f}/s")
    log(f"FIN: ok={ok} ya={ya} grande={grande} fallo={fallo} · {time.time()-t0:.0f}s")


if __name__ == '__main__':
    main()
