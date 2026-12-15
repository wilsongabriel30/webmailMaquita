#!/bin/bash
# webmail-reinicio-sin-corte.sh — 15/12/2026. Reinicia el backend del webmail sin que nginx se quede
# sin instancias («no live upstreams»). Antes nginx descubría el reinicio por los errores; esos errores
# marcaban caídas a las DOS instancias y durante ~25 s había 503/500.
# Ahora: 1) nginx pasa el tráfico al respaldo (:8002) con una recarga ordenada; 2) se espera a que
# terminen las peticiones en curso; 3) se reinicia el principal (:8000); 4) vuelve el tráfico al
# principal; 5) se reinicia el respaldo, que ya no atiende a nadie.
# Upstream en /etc/nginx/webmail-upstream/ (activo.conf es un enlace a normal.conf o respaldo.conf).
# Doc: /home/Documentacion/06-PLANES/PLAN-RENDIMIENTO-CORREO-PVE-MAIL-20261215.md (sección 11).
set -uo pipefail
D=/etc/nginx/webmail-upstream
LOG=/var/log/webmail-reinicio-sin-corte.log
ESPERA_DRENADO=${ESPERA_DRENADO:-15}
exec 9>/run/webmail-reinicio-sin-corte.lock
flock -n 9 || { echo "Ya hay un reinicio en curso"; exit 1; }
log(){ echo "$(date '+%F %T') $*" | tee -a "$LOG"; }
salud(){ curl -fsS -o /dev/null --max-time 3 "http://127.0.0.1:$1/api/health" 2>/dev/null; }
esperar_salud(){ for _ in $(seq 1 90); do salud "$1" && return 0; sleep 1; done; return 1; }
usar(){
  ln -sfn "$D/$1.conf" "$D/activo.conf"
  if nginx -t -q 2>>"$LOG"; then systemctl reload nginx; log "nginx: tráfico según $1.conf"; return 0; fi
  log "ERROR: nginx -t falló con $1.conf"; ln -sfn "$D/normal.conf" "$D/activo.conf"; return 1
}
fin(){ rm -f /run/maquita-despliegue; }
trap fin EXIT
touch /run/maquita-despliegue   # el vigía de capacidad no toma el reinicio por avería

log "=== inicio reinicio sin corte ==="
if ! salud 8002; then
  log "Respaldo :8002 no responde: lo reinicio primero (el principal sigue atendiendo)"
  systemctl restart maquita-webmail-respaldo
  esperar_salud 8002 || { log "ERROR: el respaldo no arrancó; NO reinicio el principal"; exit 1; }
fi
usar respaldo || exit 1
log "Esperando ${ESPERA_DRENADO} s a que terminen las peticiones en curso del principal"
sleep "$ESPERA_DRENADO"
systemctl restart maquita-webmail
if ! esperar_salud 8000; then
  log "ERROR: el principal no responde tras reiniciar; el tráfico SIGUE en el respaldo"
  exit 1
fi
for _ in 1 2 3; do salud 8000 || true; done
usar normal || exit 1
sleep "$ESPERA_DRENADO"
systemctl restart maquita-webmail-respaldo
esperar_salud 8002 && log "Respaldo listo" || log "AVISO: el respaldo no responde (el principal atiende normalmente)"
log "=== fin reinicio sin corte ==="
