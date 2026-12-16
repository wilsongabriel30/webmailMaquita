#!/opt/maquita-webmail/chat-service/venv/bin/python3
# -*- coding: utf-8 -*-
"""
Genera miniaturas livianas (WebP animado) de los GIF del chat, para conexiones lentas
(ADSL rural / satélite). 13/11/2026.
- Por cada GIF de estaticos/gifs/ crea estaticos/gifs/mini/<nombre>.webp
  redimensionado a ancho <= ANCHO_MAX, calidad CALIDAD.
- Aditivo: salta las miniaturas que ya existen. No toca la BD. No requiere recarga.
- Acota memoria/tamaño: limita el nº de fotogramas de GIF muy largos.
Uso: generar_miniaturas_gifs.py [--procs 3] [--ancho 320] [--calidad 78] [--rehacer] [--limite N]
Registro: /var/log/maquita-chat-gifs-miniaturas.log
"""
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime

BASE = '/opt/maquita-webmail/chat-service'
DIR_GIFS = os.path.join(BASE, 'app', 'interfaces', 'web', 'estaticos', 'gifs')
DIR_MINI = os.path.join(DIR_GIFS, 'mini')
LOG = '/var/log/maquita-chat-gifs-miniaturas.log'

ANCHO_MAX = 320
CALIDAD = 78
PROCS = 3
MAX_FRAMES = 60          # GIF más largos se submuestrean a ~este nº de fotogramas
REHACER = '--rehacer' in sys.argv
LIMITE = 0


def _arg(nombre, pordefecto):
    if nombre in sys.argv:
        i = sys.argv.index(nombre)
        if i + 1 < len(sys.argv):
            return int(sys.argv[i + 1])
    return pordefecto


ANCHO_MAX = _arg('--ancho', ANCHO_MAX)
CALIDAD = _arg('--calidad', CALIDAD)
PROCS = _arg('--procs', PROCS)
LIMITE = _arg('--limite', 0)


def log(m):
    linea = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {m}"
    print(linea, flush=True)
    try:
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(linea + '\n')
    except Exception:
        pass


def miniatura(archivo):
    """Crea DIR_MINI/<base>.webp a partir de DIR_GIFS/<archivo>. Devuelve estado."""
    from PIL import Image, ImageSequence
    origen = os.path.join(DIR_GIFS, archivo)
    base = archivo.rsplit('.', 1)[0]
    destino = os.path.join(DIR_MINI, base + '.webp')
    if not REHACER and os.path.exists(destino) and os.path.getsize(destino) > 0:
        return ('ya', archivo)
    tmp = destino + '.tmp'
    try:
        im = Image.open(origen)
        n = getattr(im, 'n_frames', 1)
        paso = max(1, -(-n // MAX_FRAMES))  # techo(n/MAX_FRAMES)
        w, h = im.size
        if w > ANCHO_MAX:
            nw = ANCHO_MAX
            nh = max(1, round(h * ANCHO_MAX / w))
        else:
            nw, nh = w, h
        frames = []
        duraciones = []
        for idx, fr in enumerate(ImageSequence.Iterator(im)):
            if idx % paso != 0:
                continue
            d = fr.info.get('duration', 100) or 100
            f2 = fr.convert('RGBA')
            if (nw, nh) != f2.size:
                f2 = f2.resize((nw, nh), Image.LANCZOS)
            frames.append(f2)
            duraciones.append(d * paso)
        if not frames:
            return ('fallo', f"{archivo}  sin fotogramas")
        os.makedirs(DIR_MINI, exist_ok=True)
        if len(frames) == 1:
            frames[0].save(tmp, format='WEBP', quality=CALIDAD, method=4)
        else:
            frames[0].save(tmp, format='WEBP', save_all=True,
                           append_images=frames[1:], duration=duraciones,
                           loop=0, quality=CALIDAD, method=4)
        os.replace(tmp, destino)
        os.chmod(destino, 0o644)
        return ('ok', archivo)
    except Exception as e:
        try:
            os.path.exists(tmp) and os.remove(tmp)
        except Exception:
            pass
        return ('fallo', f"{archivo}  {type(e).__name__}: {e}")


def main():
    os.makedirs(DIR_MINI, exist_ok=True)
    archivos = sorted(f for f in os.listdir(DIR_GIFS)
                      if f.lower().endswith('.gif') and os.path.isfile(os.path.join(DIR_GIFS, f)))
    if LIMITE:
        archivos = archivos[:LIMITE]
    log(f"GIF a procesar: {len(archivos)} · ancho<={ANCHO_MAX} calidad={CALIDAD} procs={PROCS} max_frames={MAX_FRAMES}")
    ok = ya = fallo = 0
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=PROCS) as ex:
        futs = [ex.submit(miniatura, a) for a in archivos]
        for n, fut in enumerate(as_completed(futs), 1):
            estado, info = fut.result()
            if estado == 'ok': ok += 1
            elif estado == 'ya': ya += 1
            else:
                fallo += 1
                log(f"FALLO: {info}")
            if n % 1000 == 0:
                log(f"{n}/{len(archivos)} · ok={ok} ya={ya} fallo={fallo} · {n/(time.time()-t0):.1f}/s")
    log(f"FIN: ok={ok} ya={ya} fallo={fallo} · {time.time()-t0:.0f}s")
    try:
        import subprocess
        tam = subprocess.check_output(['du', '-sh', DIR_MINI]).split()[0].decode()
        log(f"Tamaño de mini/: {tam}")
    except Exception:
        pass


if __name__ == '__main__':
    main()
