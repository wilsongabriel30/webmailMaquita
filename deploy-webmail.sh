#!/bin/bash
# ===========================================================================
# deploy-webmail.sh — Script de deploy seguro para Maquita Webmail
# ===========================================================================
# IMPORTANTE: Este script es la ÚNICA forma autorizada de desplegar el
# frontend del webmail. NUNCA hacer rm -rf /opt/maquita-webmail/www/*
# manualmente, ya que la estructura de directorios es:
#
#   /opt/maquita-webmail/www/webmail/   ← Frontend React (SPA)
#
# Nginx sirve desde root=/opt/maquita-webmail/www con location /webmail/
# por lo que los archivos DEBEN estar en el subdirectorio /webmail/.
#
# Uso:
#   bash deploy-webmail.sh                  → build + deploy + reinicia backend
#   bash deploy-webmail.sh --solo-frontend  → build + deploy SIN tocar el backend
#     (para cambios solo de React/HTML/CSS: el reinicio del backend corta el
#      correo ~30 segundos a los usuarios conectados y no hace falta)
# ===========================================================================

set -euo pipefail

# --- Rutas (NO CAMBIAR sin actualizar nginx) ---
WEBMAIL_DIR="/opt/maquita-webmail"
FRONTEND_DIR="${WEBMAIL_DIR}/frontend"
DIST_DIR="${FRONTEND_DIR}/dist"
WWW_DIR="${WEBMAIL_DIR}/www"
DEPLOY_TARGET="${WWW_DIR}/webmail"  # ← Nginx espera archivos aquí
BACKEND_SERVICE="maquita-webmail"
BACKUP_DIR="${WEBMAIL_DIR}/deploy-backups"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# Un solo despliegue a la vez (15/11/2026): el 13/11 dos sesiones compilaron sobre la misma carpeta.
exec 9>/run/lock/deploy-webmail.lock
if ! flock -n 9; then
    echo -e "${RED}Hay otro despliegue del webmail en curso. No se hace nada.${NC}"
    exit 1
fi

echo -e "${YELLOW}=== Deploy Maquita Webmail ===${NC}"
echo "Fecha: $(date '+%Y-%m-%d %H:%M:%S')"

# --- Paso 1: Build ---
echo -e "\n${YELLOW}[1/5] Building frontend...${NC}"
cd "${FRONTEND_DIR}"
# T-35: cada publicación renueva la caché del service worker (arranque sin red con la portada vigente)
npm run build 2>&1 | tail -5

# Marca local NO versionada (iconos propios, PON-TU-MARCA §4): branding/local/ replica la
# estructura de dist/ y se copia encima tras construir. Así el árbol de git queda limpio.
OVERLAY_MARCA="${WEBMAIL_DIR}/branding/local"
if [ -d "$OVERLAY_MARCA" ] && [ -n "$(ls -A "$OVERLAY_MARCA" 2>/dev/null)" ]; then
  cp -r "$OVERLAY_MARCA"/. "$DIST_DIR"/ && echo "   Marca local aplicada sobre dist/ desde branding/local/"
fi

# Marca y version de cache del service worker.
#
# Se aplican sobre dist/ DESPUES de construir, nunca sobre public/sw.js. Antes se
# hacia sobre el fuente y cada publicacion dejaba el arbol de trabajo sucio: el
# fichero versionado quedaba modificado con la fecha, y esa suciedad se acababa
# colando en un commit o se perdia en un git checkout. Un despliegue no debe
# modificar el codigo fuente. Vite copia public/ a dist/ tal cual, asi que el
# resultado publicado es el mismo.
SW_DIST="${DIST_DIR}/sw.js"
if [ -f "$SW_DIST" ]; then
  NOMBRE_APP="$(sudo -u postgres psql -d maildb -tAc \
    "SELECT value FROM branding_settings WHERE key='app_name'" 2>/dev/null | xargs || true)"
  if [ -n "$NOMBRE_APP" ]; then
    # Prefijo del nombre de cache: minusculas y guiones. NO afecta a los
    # identificadores de IndexedDB del correo ni del chat, que son fijos.
    PREFIJO_CACHE="$(printf '%s' "$NOMBRE_APP" | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9]+/-/g; s/^-|-$//g')"
    sed -i -E "s/^const NOMBRE_APP = \"[^\"]*\";/const NOMBRE_APP = \"${NOMBRE_APP}\";/" "$SW_DIST"
    sed -i -E "s/(const CACHE_NAME = \")[^\"]*(-v)/\1${PREFIJO_CACHE}\2/" "$SW_DIST"
    echo "   Marca inyectada en el service worker: ${NOMBRE_APP} (cache: ${PREFIJO_CACHE}-v…)"
    # El manifest de la PWA decide con qué nombre se instala la app en el celular.
    if [ -f "${DIST_DIR}/manifest.json" ]; then
      NOMBRE_APP="$NOMBRE_APP" python3 - "${DIST_DIR}/manifest.json" <<'PYM'
import json, os, sys
p = sys.argv[1]; m = json.load(open(p, encoding="utf-8"))
m["name"] = m["short_name"] = os.environ["NOMBRE_APP"]
m["description"] = os.environ["NOMBRE_APP"]
json.dump(m, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
PYM
      echo "   Marca inyectada en manifest.json (nombre de la app instalada)"
    fi
    # El titulo de index.html se ve un instante antes de que la interfaz pida la marca.
    NOMBRE_APP="$NOMBRE_APP" python3 - "${DIST_DIR}/index.html" <<'PYT'
import html, os, re, sys
p = sys.argv[1]; s = open(p, encoding="utf-8").read(); n = html.escape(os.environ["NOMBRE_APP"], quote=True)
s = re.sub(r"<title>[^<]*</title>", lambda m: f"<title>{n}</title>", s, count=1)
s = re.sub(r'(<meta name="apple-mobile-web-app-title" content=")[^"]*(")', lambda m: m.group(1) + n + m.group(2), s, count=1)
open(p, "w", encoding="utf-8").write(s)
PYT
    echo "   Marca inyectada en index.html (titulo de la pagina)"
  fi
  sed -i -E "s/(const CACHE_NAME = \"[^\"]*-v)[0-9A-Za-z-]*(\")/\1$(date +%Y%m%d%H%M)\2/" "$SW_DIST"
  echo "   Version de cache renovada en dist/sw.js (el fuente no se toca)"
  # Pentest EH-MAQ-004 (08/10/2026): lo publicado no lleva comentarios internos ni notas de desarrollo.
  # Se minifica con rolldown (ya viene con Vite) DESPUES de los sed de arriba, que buscan las constantes por nombre.
  if (cd "${FRONTEND_DIR}" && npx --no-install rolldown "$SW_DIST" --minify --format esm --file "${DIST_DIR}/sw.min.js" >/dev/null 2>&1) \
     && node --check "${DIST_DIR}/sw.min.js" 2>/dev/null; then
    mv "${DIST_DIR}/sw.min.js" "$SW_DIST"
    echo "   Service worker minificado (sin comentarios internos)"
  else
    rm -f "${DIST_DIR}/sw.min.js"
    echo -e "${RED}ERROR: no se pudo minificar dist/sw.js; no se publica con comentarios internos.${NC}"
    exit 1
  fi
fi

# --- Paso 2: Verificar que el build generó archivos ---
if [ ! -f "${DIST_DIR}/index.html" ]; then
    echo -e "${RED}ERROR: Build falló — no existe ${DIST_DIR}/index.html${NC}"
    exit 1
fi

# Firmas de integridad (SRI). La marca local y el nombre inyectado en manifest.json cambian
# archivos DESPUES de que vite-plugin-sri calculara sus firmas: sin recalcularlas, index.html
# queda con una firma que no coincide y el navegador bloquea ese archivo (reportado por Andes,
# 03/10/2026). Se recalculan y luego se comprueba que todas coinciden.
SRI="${WEBMAIL_DIR}/deploy/tools/integridad-sri.py"
python3 "$SRI" "${DIST_DIR}" --corregir
if ! python3 "$SRI" "${DIST_DIR}"; then
    echo -e "${RED}ERROR: index.html tiene firmas de integridad que no coinciden.${NC}"
    echo -e "${RED}Deploy ABORTADO — produccion queda INTACTA.${NC}"
    exit 1
fi
FILE_COUNT=$(find "${DIST_DIR}" -type f | wc -l)
echo -e "${GREEN}Build OK: ${FILE_COUNT} archivos generados${NC}"

# --- Paso 2.5: GUARDIA de integridad del bundle (anti "X is not defined") ---
# Detecta referencias usadas pero no definidas (tree-shaking roto) ANTES de
# tocar produccion. Esto evito que un bundle roto rompa el correo para todos.
echo -e "\n${YELLOW}[2.5/5] Verificando integridad del bundle...${NC}"
if ! node "${FRONTEND_DIR}/scripts/check-bundle.mjs" "${DIST_DIR}/assets"; then
    echo -e "${RED}ERROR: El bundle contiene referencias indefinidas.${NC}"
    echo -e "${RED}Deploy ABORTADO — produccion queda INTACTA.${NC}"
    exit 1
fi

# --- Paso 3: Backup del deploy actual ---
echo -e "\n${YELLOW}[2/5] Backup del deploy actual...${NC}"
mkdir -p "${BACKUP_DIR}"
TIMESTAMP=$(date '+%Y%m%d-%H%M%S')
if [ -d "${DEPLOY_TARGET}" ]; then
    tar czf "${BACKUP_DIR}/webmail-${TIMESTAMP}.tar.gz" -C "${WWW_DIR}" webmail/
    echo -e "${GREEN}Backup: ${BACKUP_DIR}/webmail-${TIMESTAMP}.tar.gz${NC}"
    # Mantener solo los últimos 5 backups
    ls -t "${BACKUP_DIR}"/webmail-*.tar.gz 2>/dev/null | tail -n +6 | xargs rm -f 2>/dev/null || true
else
    echo "No hay deploy anterior para respaldar"
fi

# --- Paso 4: Deploy (NUNCA tocar www/ raíz, solo www/webmail/) ---
echo -e "\n${YELLOW}[3/5] Desplegando en ${DEPLOY_TARGET}...${NC}"
# Publicación en un solo paso (15/11/2026). La versión nueva se arma completa en una carpeta
# aparte, con los assets con hash de despliegues anteriores (las pestañas abiertas siguen
# pidiendo partes viejas), y se cambia por la publicada con dos «mv». Antes la carpeta publicada
# se borraba y se volvía a copiar (más de 250 MB): durante esos segundos toda página abierta
# recibía 404 al pedir una parte de la interfaz y se recargaba sola, «como si pulsaran F5».
NUEVO="${DEPLOY_TARGET}.nuevo"
VIEJO="${DEPLOY_TARGET}.viejo"
rm -rf "${NUEVO}" "${VIEJO}"
mkdir -p "${NUEVO}"
cp -r "${DIST_DIR}/"* "${NUEVO}/"
if [ -d "${DEPLOY_TARGET}/assets" ]; then
    # Sin pisar los nuevos (hash único = sin colisiones) y conservando la fecha, para la purga
    cp -rnp "${DEPLOY_TARGET}/assets/." "${NUEVO}/assets/" 2>/dev/null || true
    # Purgar assets con más de 14 días (huérfanos de deploys muy viejos)
    find "${NUEVO}/assets" -type f -mtime +14 -delete 2>/dev/null || true
fi
# CRÍTICO: solo se cambia www/webmail/, NUNCA www/ completo
if [ -d "${DEPLOY_TARGET}" ]; then mv "${DEPLOY_TARGET}" "${VIEJO}"; fi
mv "${NUEVO}" "${DEPLOY_TARGET}"
rm -rf "${VIEJO}"
# Recrear symlink de downloads (directorio persistente fuera del deploy)
ln -sf /opt/maquita-webmail/downloads "${DEPLOY_TARGET}/downloads"

# Verificación post-deploy
if [ ! -f "${DEPLOY_TARGET}/index.html" ]; then
    echo -e "${RED}ERROR CRÍTICO: Deploy falló — restaurando backup...${NC}"
    rm -rf "${DEPLOY_TARGET}"
    mkdir -p "${DEPLOY_TARGET}"
    tar xzf "${BACKUP_DIR}/webmail-${TIMESTAMP}.tar.gz" -C "${WWW_DIR}"
    echo -e "${YELLOW}Backup restaurado${NC}"
    exit 1
fi

# Lo publicado debe cuadrar con sus firmas: una firma mala en el script principal deja la
# pagina en blanco con HTTP 200, y eso no lo detecta ninguna comprobacion de estado.
if ! python3 "$SRI" "${DEPLOY_TARGET}"; then
    echo -e "${RED}ERROR CRÍTICO: firmas de integridad descuadradas en lo publicado — restaurando backup...${NC}"
    rm -rf "${DEPLOY_TARGET}"
    mkdir -p "${DEPLOY_TARGET}"
    tar xzf "${BACKUP_DIR}/webmail-${TIMESTAMP}.tar.gz" -C "${WWW_DIR}"
    echo -e "${YELLOW}Backup restaurado${NC}"
    exit 1
fi

DEPLOYED_COUNT=$(find "${DEPLOY_TARGET}" -type f | wc -l)
echo -e "${GREEN}Deploy OK: ${DEPLOYED_COUNT} archivos en ${DEPLOY_TARGET}${NC}"

# --- Paso 5: Restart backend (omitido con --solo-frontend) ---
if [[ "${1:-}" == "--solo-frontend" ]]; then
    echo -e "\n${YELLOW}[4/5] Backend NO reiniciado (--solo-frontend)${NC}"
    if systemctl is-active --quiet "${BACKEND_SERVICE}"; then
        echo -e "${GREEN}Backend sigue activo, sin corte para los usuarios${NC}"
    else
        echo -e "${RED}AVISO: el backend está caído — revisar: journalctl -u ${BACKEND_SERVICE}${NC}"
    fi
else
# 15/12/2026: si existe, el reinicio pasa antes el tráfico de nginx al respaldo y no da 503/500
# («no live upstreams»). Ver /usr/local/sbin/webmail-reinicio-sin-corte.sh.
if [[ -x /usr/local/sbin/webmail-reinicio-sin-corte.sh ]]; then
echo -e "\n${YELLOW}[4/5] Reiniciando backend sin corte (respaldo primero)...${NC}"
if /usr/local/sbin/webmail-reinicio-sin-corte.sh; then
    echo -e "${GREEN}Backend y respaldo reiniciados sin corte${NC}"
else
    echo -e "${RED}ERROR en el reinicio sin corte: ver /var/log/webmail-reinicio-sin-corte.log${NC}"
    exit 1
fi
else
# Durante el reinicio hay respuestas 502/503 esperadas: el vigía de capacidad no las toma por avería.
touch /run/maquita-despliegue 2>/dev/null || true
echo -e "\n${YELLOW}[4/5] Reiniciando backend...${NC}"
systemctl restart "${BACKEND_SERVICE}"
sleep 2

if systemctl is-active --quiet "${BACKEND_SERVICE}"; then
    echo -e "${GREEN}Backend activo${NC}"
else
    echo -e "${RED}ERROR: Backend no arrancó — revisar: journalctl -u ${BACKEND_SERVICE}${NC}"
    exit 1
fi
# La instancia de RESPALDO (:8002) atiende mientras el principal reinicia y se queda con las
# sesiones y los sondeos de correo nuevo que cayeron en ella; si no se reinicia también, sigue
# corriendo el código viejo (10/11/2026: los avisos de subcarpetas no salían por eso). Se
# reinicia solo cuando el principal ya responde, así nunca están los dos caídos a la vez.
RESPALDO_SERVICE="${BACKEND_SERVICE}-respaldo"
if systemctl list-unit-files --no-legend "${RESPALDO_SERVICE}.service" 2>/dev/null | grep -q .; then
    for _i in $(seq 1 15); do
        curl -fsS -o /dev/null --max-time 3 "http://127.0.0.1:${BACKEND_PORT:-8000}/api/health" 2>/dev/null && break
        sleep 2
    done
    if curl -fsS -o /dev/null --max-time 3 "http://127.0.0.1:${BACKEND_PORT:-8000}/api/health" 2>/dev/null; then
        echo -e "${YELLOW}Reiniciando la instancia de respaldo (${RESPALDO_SERVICE}) con el principal ya sano...${NC}"
        systemctl restart "${RESPALDO_SERVICE}" || true
        sleep 3
        if systemctl is-active --quiet "${RESPALDO_SERVICE}"; then
            echo -e "${GREEN}Respaldo activo con el código nuevo${NC}"
        else
            echo -e "${RED}AVISO: el respaldo no arrancó — revisar: journalctl -u ${RESPALDO_SERVICE}${NC}"
        fi
    else
        echo -e "${RED}AVISO: el principal no responde en /api/health; el respaldo NO se reinicia (seguiría atendiendo)${NC}"
    fi
fi
fi
fi  # fin del reinicio clásico (sin webmail-reinicio-sin-corte.sh)

# --- Paso 6: Verificación final ---
echo -e "\n${YELLOW}[5/5] Verificación...${NC}"
# El servidor sale de la configuración, no del código: MAIL_HOST, o mail.<MAIL_DOMAIN>, o el propio equipo
# OJO con «set -euo pipefail»: un grep sin coincidencias (MAIL_HOST no definido, que es lo
# normal) o un curl que falla cortaban el guion AQUI, sin mensaje y con codigo 1, aunque el
# despliegue ya estaba hecho. Quien encadenaba pasos con «&&» se quedaba sin ejecutarlos
# (reportado por Andes, 03/10/2026). Por eso cada lectura lleva «|| true».
MAIL_HOST="$(grep -E '^MAIL_HOST=' "${WEBMAIL_DIR}/backend/.env" 2>/dev/null | cut -d= -f2- | tr -d '"' || true)"
[ -n "$MAIL_HOST" ] || MAIL_HOST="mail.$(grep -E '^MAIL_DOMAIN=' "${WEBMAIL_DIR}/backend/.env" 2>/dev/null | cut -d= -f2- | tr -d '"' || true)"
[ "$MAIL_HOST" != "mail." ] || MAIL_HOST="$(hostname -f 2>/dev/null || hostname)"
# Se prueba el nombre configurado (MAIL_HOST o mail.<dominio>) y el del equipo, también contra el propio
# equipo (--resolve); vale el primero que dé 200 siguiendo redirecciones (/webmail → /webmail/).
# Andes (22/10/2026): con un servidor que no se llama mail.<dominio> la petición caía en el vhost de un
# cliente (nginx sin default_server) y se revertía un despliegue correcto (ajuste 73).
CANDIDATOS=("$MAIL_HOST")
[ "$MAIL_HOST" = "$(hostname -f 2>/dev/null || hostname)" ] || CANDIDATOS+=("$(hostname -f 2>/dev/null || hostname)")
HTTP_CODE=""
REDIRIGE=""
for intento in 1 2 3; do
    for nombre in "${CANDIDATOS[@]}"; do
        HTTP_CODE="$(curl -sk -L -o /dev/null -w '%{http_code}' --max-time 20 "https://${nombre}/webmail/" || true)"
        [ "$HTTP_CODE" = "200" ] && { MAIL_HOST="$nombre"; break 2; }
        HTTP_CODE="$(curl -sk -L -o /dev/null -w '%{http_code}' --max-time 20 --resolve "${nombre}:443:127.0.0.1" "https://${nombre}/webmail/" || true)"
        [ "$HTTP_CODE" = "200" ] && { MAIL_HOST="$nombre"; break 2; }
        [ -n "$REDIRIGE" ] || REDIRIGE="$(curl -sk -o /dev/null -w '%{redirect_url}' --max-time 20 --resolve "${nombre}:443:127.0.0.1" "https://${nombre}/webmail/" || true)"
    done
    sleep 3
done
if [ "$HTTP_CODE" = "200" ]; then
    echo -e "${GREEN}Webmail respondiendo: HTTP ${HTTP_CODE}${NC}"
else
    echo -e "${RED}ALERTA: Webmail respondió HTTP ${HTTP_CODE} — verificar manualmente${NC}"
    echo "Nombres probados: ${CANDIDATOS[*]}"
    if [ -n "$REDIRIGE" ]; then
        echo "Redirige a: ${REDIRIGE}"
        echo "Si es el sitio de un cliente: fije MAIL_HOST en backend/.env y aplique el ajuste 73 (servidor por defecto de nginx)."
    fi
    echo "Backup disponible en: ${BACKUP_DIR}/webmail-${TIMESTAMP}.tar.gz"
    echo "Para restaurar: tar xzf ${BACKUP_DIR}/webmail-${TIMESTAMP}.tar.gz -C ${WWW_DIR}"
    exit 1
fi

# --- Paso 7: EL CANDADO (T-29) — pruebas de humo obligatorias tras desplegar ---
if [ "${SIN_CANDADO:-0}" != "1" ] && [ -x /usr/local/bin/candado ]; then
    echo -e "\n${YELLOW}[candado] pruebas de humo en modo app...${NC}"
    if /usr/local/bin/candado ${CANDADO_ALCANCE:-todo}; then
        echo -e "${GREEN}Candado en verde: el despliegue queda confirmado.${NC}"
    else
        echo -e "${RED}CANDADO EN ROJO tras el despliegue.${NC}"
        echo "Regla T-29: se arregla o se revierte; no se deja pasar."
        echo "Respaldo para revertir: ${BACKUP_DIR}/webmail-${TIMESTAMP}.tar.gz"
        exit 1
    fi
fi

echo -e "\n${GREEN}=== Deploy completado exitosamente ===${NC}"
echo "URL: https://${MAIL_HOST}/webmail/"
