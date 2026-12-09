#!/bin/bash
# ============================================================
# Instalador — Fundación Maquita Webmail (instalación NATIVA)
# Debian 12/13 o Ubuntu 22.04+ · Ejecutar como root.
# Deja un servidor de correo + webmail FUNCIONAL de extremo a extremo:
# PostgreSQL, Redis, Postfix, Dovecot, nginx, backend y frontend.
# Variables opcionales no interactivas:  DOMAIN=... MAIL_HOST=... bash instalar.sh
#   ORG_CORREOS_AVISOS="ti@dominio"  a quién avisa el sistema (por defecto postmaster@DOMAIN)
# ============================================================

set -e

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; NC='\033[0m'
APP_DIR=/opt/maquita-webmail
CFG="${APP_DIR}/deploy/webmail/configs"

# Si algo falla, indica el paso en vez de abortar en silencio
trap 'echo -e "\n${RED}✗ La instalación se detuvo (línea ${LINENO}). Revisa el último paso [N/18] mostrado arriba y el error inmediatamente anterior. Si no se mostró ningún paso, se detuvo antes de empezar (dominio o confirmación): no se ha instalado nada.${NC}"' ERR

echo -e "${GREEN}"
echo "╔══════════════════════════════════════════════════╗"
echo "║    Fundación Maquita Webmail — Instalador        ║"
echo "╚══════════════════════════════════════════════════╝"
echo -e "${NC}"

if [ "$EUID" -ne 0 ]; then
    echo -e "${RED}Error: Ejecutar como root (sudo bash instalar.sh)${NC}"; exit 1
fi

# --- Dominio (interactivo o por variable de entorno) ---
DOMINIO_DADO="${DOMAIN:+1}"
if [ -z "$DOMAIN" ]; then
    [ -t 0 ] || { echo -e "${RED}Sin terminal y sin DOMAIN. Ejecuta: DOMAIN=tu-dominio bash deploy/webmail/instalar.sh${NC}"; exit 1; }
    read -p "Tu dominio de correo (ej: miempresa.com): " DOMAIN
fi
MAIL_HOST=${MAIL_HOST:-mail.${DOMAIN}}
echo -e "${YELLOW}Dominio: ${DOMAIN}  ·  Servidor: ${MAIL_HOST}${NC}"
# Se confirma solo cuando el dominio se tecleó aquí y hay terminal. Si vino por
# variable (DOMAIN=…) o no hay TTY (ssh sin -t, CI), no hay nada que confirmar.
if [ -z "$ASSUME_YES" ] && [ -z "$DOMINIO_DADO" ] && [ -t 0 ]; then
    read -p "¿Correcto? (s/n): " CONFIRM
    [ "$CONFIRM" != "s" ] && { echo "Cancelado antes de empezar: no se ha instalado nada."; exit 0; }
fi

# --- 1. Paquetes base ---
echo -e "\n${GREEN}[1/18] Instalando paquetes base...${NC}"
# Postfix abre un asistente de debconf (tipo de configuración y nombre del sistema) que para la
# instalación en seco; lo que se elija da igual porque main.cf se reescribe más abajo. Preseed.
export DEBIAN_FRONTEND=noninteractive
echo "postfix postfix/main_mailer_type select Internet Site" | debconf-set-selections
echo "postfix postfix/mailname string ${MAIL_HOST}" | debconf-set-selections
apt update && apt install -y \
    curl wget git sudo ufw openssl cron \
    python3 python3-venv python3-pip \
    postgresql postgresql-contrib \
    redis-server \
    nginx certbot python3-certbot-nginx \
    fail2ban \
    postfix postfix-pgsql \
    dovecot-core dovecot-imapd dovecot-pop3d dovecot-lmtpd dovecot-pgsql \
    dovecot-sieve dovecot-managesieved dovecot-flatcurve \
    ssl-cert rspamd \
    clamav clamav-daemon clamav-freshclam

# Las imágenes de nube de Debian no traen cron, y varias tareas del correo viven en /etc/cron.d
# (detector de envío masivo, vigilancia de integraciones, colecciones de Radicale, uso de disco).
# Sin el servicio activo nadie las ejecuta y no hay ningún error que lo delate.
systemctl enable --now cron 2>/dev/null || true

# --- 2. Node.js 20 ---
echo -e "\n${GREEN}[2/18] Instalando Node.js 20...${NC}"
if ! command -v node &>/dev/null; then
    curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
    apt install -y nodejs
fi
echo "Node $(node -v), NPM $(npm -v)"

# --- 3. PostgreSQL: usuario + base de datos ---
echo -e "\n${GREEN}[3/18] Configurando PostgreSQL...${NC}"
# Asegurar PostgreSQL arrancado (en algunos entornos no se auto-arranca tras apt)
systemctl enable --now postgresql 2>/dev/null || service postgresql start 2>/dev/null || true
for _i in $(seq 1 15); do pg_isready -q 2>/dev/null && break; sleep 1; done
DB_PASS=$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 20)
sudo -u postgres psql -c "CREATE USER mailserver WITH PASSWORD '${DB_PASS}';" 2>/dev/null \
    || sudo -u postgres psql -c "ALTER USER mailserver WITH PASSWORD '${DB_PASS}';"
sudo -u postgres psql -c "CREATE DATABASE maildb OWNER mailserver;" 2>/dev/null || true
sudo -u postgres psql -d maildb -c "GRANT ALL ON SCHEMA public TO mailserver;" 2>/dev/null || true

# --- 4. Redis / Valkey ---
# En Debian 13 (trixie), redis-server arrastra Valkey (fork de Redis) que toma el
# puerto 6379 y usa /etc/valkey/valkey.conf. Detectamos cuál está presente.
echo -e "\n${GREEN}[4/18] Configurando Redis/Valkey...${NC}"
REDIS_PASS=$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 20)
if systemctl list-unit-files | grep -q '^valkey-server'; then
    RCONF=/etc/valkey/valkey.conf; RSVC=valkey-server
else
    RCONF=/etc/redis/redis.conf;   RSVC=redis-server
fi
sed -i "s/^# *requirepass .*/requirepass ${REDIS_PASS}/; s/^requirepass .*/requirepass ${REDIS_PASS}/" "$RCONF"
systemctl restart "$RSVC"
echo "  Servicio de caché activo: ${RSVC}"

# --- 5. Usuario vmail (uid/gid 5000, igual que Dovecot) ---
echo -e "\n${GREEN}[5/18] Creando usuario vmail (uid 5000)...${NC}"
groupadd -g 5000 vmail 2>/dev/null || true
useradd -u 5000 -g vmail -d /var/vmail -s /usr/sbin/nologin -m vmail 2>/dev/null || true
mkdir -p /var/vmail && chown -R vmail:vmail /var/vmail

# --- 6. Código de la aplicación ---
echo -e "\n${GREEN}[6/18] Obteniendo Maquita Webmail...${NC}"
if [ ! -d "${APP_DIR}/backend" ]; then
    git clone https://github.com/wilsongabriel30/webmailMaquita.git "${APP_DIR}"
fi
CFG="${APP_DIR}/deploy/webmail/configs"

# --- 7. Esquema de la base de datos (todas las tablas de la app) ---
echo -e "\n${GREEN}[7/18] Aplicando esquema de la base de datos...${NC}"
# D-5: contraseñas de aplicación verificadas con bcrypt en SQL (la extensión exige superusuario)
sudo -u postgres psql -d maildb -c "CREATE EXTENSION IF NOT EXISTS pgcrypto;" >/dev/null 2>&1 || true
for f in "${APP_DIR}"/migrations/*.sql; do
    echo "  → $(basename "$f")"
    # ON_ERROR_STOP=0: el esquema usa IF NOT EXISTS; tolera re-ejecución sin abortar
    PGPASSWORD="${DB_PASS}" psql -v ON_ERROR_STOP=0 -h localhost -U mailserver -d maildb -f "$f" >/dev/null 2>&1
done

# --- 7b. Seeds de features (DLP, SafeAttach, milters) ---
for f in "${APP_DIR}"/deploy/seeds/*.sql; do
    [ -e "$f" ] || continue
    echo "  → seed $(basename "$f")"
    PGPASSWORD="${DB_PASS}" psql -v ON_ERROR_STOP=0 -h localhost -U mailserver -d maildb -f "$f" >/dev/null 2>&1
done

# --- 7c. Guardián pre-commit (secretos, datos personales, volcados) ---
# Una instalación sin el hook nace desprotegida: cualquier commit posterior podría
# publicar un .env, un volcado o un directorio de personas. No es opcional.
if [ -f "${APP_DIR}/deploy/hooks/instalar.sh" ]; then
    echo -e "\n${GREEN}[7c] Instalando el Guardián pre-commit...${NC}"
    (cd "${APP_DIR}" && bash deploy/hooks/instalar.sh) || echo "  AVISO: no se pudo instalar el Guardián; instálalo a mano (deploy/hooks/instalar.sh)"
fi

# --- 8. Backend (.env + entorno virtual) ---
echo -e "\n${GREEN}[8/18] Configurando backend...${NC}"
cd "${APP_DIR}/backend"
python3 -m venv venv
source venv/bin/activate
pip install --quiet -r requirements.txt
SECRET=$(python3 -c "import secrets; print(secrets.token_hex(32))")
# Clave propia de la sesión Flask del almacén (R-01: obligatoria, sin valor por defecto).
ALMACEN_CLAVE_SESION=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
ADMIN_SECRET=$(python3 -c "import secrets; print(secrets.token_hex(32))")
MASTER_PASS=$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 20)
# Llave DEDICADA de cifrado de credenciales (H-02): formato Fernet, distinta de SECRET_KEY
CRED_KEY=$(python3 -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())")
# VAPID para Web Push del correo (#17): claves UNICAS por instalacion.
VAPID_PUB=$(python - <<'PYVAPID'
import base64
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
# INSTANCIA de la curva (ec.SECP256R1()), no la clase: evita el TypeError de #18
# con py-vapid 1.9.1 + cryptography 46. py_vapid solo se usa para FIRMAR (from_file),
# que si funciona; aqui generamos la clave sin depender de su generate_keys().
priv = ec.generate_private_key(ec.SECP256R1())
pub = priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
pem = priv.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
open('vapid_private.pem', 'wb').write(pem)
print(base64.urlsafe_b64encode(pub).rstrip(b'=').decode())
PYVAPID
)
chmod 600 vapid_private.pem
cat > .env << ENVEOF
DATABASE_URL=postgresql://mailserver:${DB_PASS}@localhost:5432/maildb
REDIS_URL=redis://:${REDIS_PASS}@localhost:6379/0
SECRET_KEY=${SECRET}
ADMIN_JWT_SECRET=${ADMIN_SECRET}
CREDENTIAL_ENCRYPTION_KEY=${CRED_KEY}
MASTER_PASSWORD=${MASTER_PASS}
IMAP_HOST=127.0.0.1
IMAP_PORT=143
SMTP_HOST=127.0.0.1
SMTP_PORT=587
SIEVE_HOST=127.0.0.1
SIEVE_PORT=4190
MAIL_DOMAIN=${DOMAIN}
# Nombre del servidor: lo leen los instaladores que vienen después (sitios, aplicaciones).
MAIL_HOST=${MAIL_HOST}
VAPID_PUBLIC_KEY=${VAPID_PUB}
VAPID_PRIVATE_KEY_PATH=${APP_DIR}/backend/vapid_private.pem
VAPID_SUB=mailto:admin@${DOMAIN}
COOKIE_DOMAIN=.${DOMAIN}
CORS_ORIGINS=https://${MAIL_HOST},https://${DOMAIN},https://webmail.${DOMAIN},https://correo.${DOMAIN}
RADICALE_URL=http://127.0.0.1:5232
TRUSTED_NETWORKS=10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,127.0.0.0/8
MAX_ATTACHMENT_MB=${MAX_ATTACHMENT_MB:-25}
ENVEOF
# Lleva la clave de la base y los secretos: solo root y el webmail (www-data) lo leen.
chown root:www-data .env && chmod 640 .env

# --- 9. Frontend (compilar) ---
echo -e "\n${GREEN}[9/18] Compilando frontend...${NC}"
cd "${APP_DIR}/frontend"
printf 'VITE_MAX_ATTACHMENT_MB=%s\n' "${MAX_ATTACHMENT_MB:-25}" > .env.production
npm ci --quiet && npx vite build
[ -f public/sw.js ] && cp public/sw.js dist/sw.js || true
# Deploy del SPA: copia EXPLICITA dist -> www/webmail (no symlink: deploy-webmail.sh
# retiene assets viejos para no romper pestañas abiertas). Recompilar luego = deploy-webmail.sh
rm -rf "${APP_DIR}/www/webmail"; mkdir -p "${APP_DIR}/www/webmail"
cp -r "${APP_DIR}/frontend/dist/." "${APP_DIR}/www/webmail/"
mkdir -p "${APP_DIR}/downloads"; ln -sfn "${APP_DIR}/downloads" "${APP_DIR}/www/webmail/downloads"

# --- 10. Dovecot (buzones virtuales SQL + usuario maestro 'admin') ---
echo -e "\n${GREEN}[10/18] Configurando Dovecot...${NC}"
[ -f /etc/dovecot/dovecot.conf ] && cp /etc/dovecot/dovecot.conf "/etc/dovecot/dovecot.conf.bak.$(date +%Y%m%d%H%M%S)"
sed "s|__DB_PASS__|${DB_PASS}|g" "${CFG}/dovecot.conf" > /etc/dovecot/dovecot.conf
# Asegurar certificado snakeoil para que Dovecot arranque con TLS
[ -e /etc/dovecot/private/dovecot.pem ] || ln -sf /etc/ssl/certs/ssl-cert-snakeoil.pem /etc/dovecot/private/dovecot.pem
[ -e /etc/dovecot/private/dovecot.key ] || ln -sf /etc/ssl/private/ssl-cert-snakeoil.key /etc/dovecot/private/dovecot.key
# Usuario maestro 'admin' con la MASTER_PASSWORD del backend
MASTER_HASH=$(doveadm pw -s SHA512-CRYPT -p "${MASTER_PASS}")
echo "admin:${MASTER_HASH}" > /etc/dovecot/master-users
# El proceso auth de Dovecot 2.4 corre como usuario 'dovecot' (no root): debe poder
# leer el archivo. root:root 600 daria "internal auth failure" al abrir buzones.
chown root:dovecot /etc/dovecot/master-users
chmod 640 /etc/dovecot/master-users
# Filtros Sieve globales: cuarentena del milter (antes del filtro personal) y correo no
# deseado a «Junk» (después). No se pisan si ya existen (pueden tener reglas propias).
install -d -o vmail -g vmail -m 755 /var/vmail/sieve
[ -f /var/vmail/sieve/before.sieve ] || install -o vmail -g vmail -m 644 "${APP_DIR}/deploy/dovecot/instalacion-before.sieve" /var/vmail/sieve/before.sieve
[ -f /var/vmail/sieve/after.sieve ]  || install -o vmail -g vmail -m 644 "${APP_DIR}/deploy/dovecot/global-after.sieve" /var/vmail/sieve/after.sieve
for s in before after; do sudo -u vmail sievec "/var/vmail/sieve/${s}.sieve" || echo -e "  ${RED}AVISO: ${s}.sieve no compila${NC}"; done
# Búsqueda de texto completo (fts-flatcurve) y su mantenimiento nocturno
bash "${APP_DIR}/deploy/dovecot/busqueda/instalar.sh" || echo -e "  ${RED}AVISO: no se instaló la búsqueda de texto completo${NC}"
# Texto de los adjuntos en el índice (PDF, Office, comprimidos con tope…), sin indexar papelera ni no deseado
bash "${APP_DIR}/deploy/dovecot/fts/instalar.sh" || echo -e "  ${RED}AVISO: el índice de búsqueda no incluirá el texto de los adjuntos${NC}"
# Cuotas de buzón (columna quota de mailbox) y aprendizaje del antispam al mover correos a/desde Junk
bash "${APP_DIR}/deploy/dovecot/instalar-cuotas-antispam.sh" "${APP_DIR}" || echo -e "  ${RED}AVISO: cuotas/aprendizaje antispam sin instalar (ver deploy/dovecot)${NC}"
# Avisos al usuario cuando su buzón cruza el 85 % y el 95 % de la cuota
# Datos de la organización (dominios, direcciones, a quién avisar): sin ellos los avisos no llegan.
bash "${APP_DIR}/deploy/webmail/configs/crear-organizacion-env.sh" "${DOMAIN}" "${MAIL_HOST}" "${ORG_CORREOS_AVISOS:-postmaster@${DOMAIN}}" \
  || echo -e "  ${RED}AVISO: falta /etc/maquita-mail/organizacion.env (ver deploy/webmail/configs/organizacion.env.ejemplo)${NC}"
bash "${APP_DIR}/deploy/dovecot/avisos-cuota/instalar.sh" || echo -e "  ${RED}AVISO: avisos de cuota sin instalar${NC}"
doveconf -n >/dev/null && echo "  Dovecot: sintaxis OK"
# Postfix crea /var/spool/postfix/private (sockets auth/lmtp) que Dovecot necesita
systemctl start postfix 2>/dev/null || service postfix start 2>/dev/null || true
systemctl restart dovecot

# --- 11. Postfix (SMTP + entrega LMTP a Dovecot) ---
echo -e "\n${GREEN}[11/18] Configurando Postfix...${NC}"
mkdir -p /etc/postfix/pgsql
for m in "${CFG}"/postfix-pgsql/*.cf; do
    sed "s|__DB_PASS__|${DB_PASS}|g" "$m" > "/etc/postfix/pgsql/$(basename "$m")"
done
chmod 640 /etc/postfix/pgsql/*.cf; chgrp postfix /etc/postfix/pgsql/*.cf
postconf -e \
  "myhostname = ${MAIL_HOST}" \
  "mydomain = ${DOMAIN}" \
  "myorigin = \$mydomain" \
  "virtual_mailbox_base = /var/vmail" \
  "virtual_uid_maps = static:5000" \
  "virtual_gid_maps = static:5000" \
  "virtual_minimum_uid = 5000" \
  "virtual_mailbox_domains = pgsql:/etc/postfix/pgsql/pgsql-virtual-domains.cf" \
  "virtual_mailbox_maps = pgsql:/etc/postfix/pgsql/pgsql-virtual-mailbox.cf" \
  "virtual_alias_maps = pgsql:/etc/postfix/pgsql/pgsql-virtual-aliases.cf" \
  "alias_maps = hash:/etc/aliases" \
  "virtual_transport = lmtp:unix:private/dovecot-lmtp" \
  "smtpd_sasl_type = dovecot" \
  "smtpd_sasl_path = private/auth" \
  "smtpd_sasl_auth_enable = yes" \
  "smtpd_sender_login_maps = pgsql:/etc/postfix/pgsql/pgsql-sender-login-maps.cf"
# Enrutamiento por dominio (MX de respaldo y reenvío a otro servidor, Dominios → Enrutamiento en el
# panel). Lo mismo que el ajuste 68 en un servidor ya instalado.
postconf -e \
  "relay_domains = pgsql:/etc/postfix/pgsql/pgsql-enrutamiento-dominios.cf" \
  "relay_recipient_maps = pgsql:/etc/postfix/pgsql/pgsql-enrutamiento-destinatarios.cf" \
  "transport_maps = pgsql:/etc/postfix/pgsql/pgsql-enrutamiento-transporte.cf" \
  "smtp_tls_policy_maps = pgsql:/etc/postfix/pgsql/pgsql-enrutamiento-tls.cf"
# Servicio submission (587) con SASL
if ! grep -qE "^submission[[:space:]]+inet" /etc/postfix/master.cf; then
cat >> /etc/postfix/master.cf <<'EOF'
submission inet n       -       y       -       -       smtpd
  -o syslog_name=postfix/submission
  -o smtpd_tls_security_level=may
  -o smtpd_sasl_auth_enable=yes
  -o smtpd_client_restrictions=permit_sasl_authenticated,reject
  -o smtpd_recipient_restrictions=permit_sasl_authenticated,reject
EOF
fi
# Servicio smtps (465, TLS implícito): lo esperan los móviles y la autoconfiguración
if ! grep -qE "^smtps[[:space:]]+inet" /etc/postfix/master.cf; then
cat >> /etc/postfix/master.cf <<'EOF'
smtps     inet n       -       y       -       -       smtpd
  -o syslog_name=postfix/smtps
  -o smtpd_tls_wrappermode=yes
  -o smtpd_sasl_auth_enable=yes
  -o smtpd_client_restrictions=permit_sasl_authenticated,reject
  -o smtpd_recipient_restrictions=permit_sasl_authenticated,reject
EOF
fi
# Envíos autenticados con la fecha del servidor, no la del equipo de quien envía
bash "${APP_DIR}/deploy/postfix/aplicar-fecha-servidor.sh" >/dev/null
# Las cabeceras internas (filtro, antispam) no salen hacia otros servidores.
install -m644 "${APP_DIR}/deploy/postfix/cabeceras-internas-salida.regexp" /etc/postfix/cabeceras-internas-salida.regexp
postconf -e "smtp_header_checks = regexp:/etc/postfix/cabeceras-internas-salida.regexp"
postfix check && echo "  Postfix: configuración OK"
# rspamd como milter (procesa y FIRMA el correo) + generación de la clave DKIM
postconf -e \
  "smtpd_milters = inet:localhost:11332, inet:localhost:11335" \
  "non_smtpd_milters = inet:localhost:11332" \
  "milter_protocol = 6" \
  "milter_default_action = accept"
mkdir -p /var/lib/rspamd/dkim
rspamadm dkim_keygen -d "${DOMAIN}" -s mail -b 2048 \
  -k "/var/lib/rspamd/dkim/${DOMAIN}.mail.key" > "/tmp/dkim-${DOMAIN}.txt" 2>/dev/null || true
chown _rspamd:_rspamd "/var/lib/rspamd/dkim/${DOMAIN}.mail.key" 2>/dev/null || true
cat > /etc/rspamd/local.d/dkim_signing.conf <<DKIMC
enabled = true;
selector = "mail";
allow_username_mismatch = true;
path = "/var/lib/rspamd/dkim/\$domain.mail.key";
DKIMC
# Antivirus: rspamd escanea adjuntos/correo con ClamAV (clamd); el backend usa clamdscan
cp "${CFG}/rspamd-antivirus.conf" /etc/rspamd/local.d/antivirus.conf
# Proteccion de salida: helpers de contencion/limite + sudoers acotado + ratelimit
install -m755 "${APP_DIR}/deploy/tools/maquita-contener" /usr/local/sbin/maquita-contener
install -m755 "${APP_DIR}/deploy/tools/maquita-outbound" /usr/local/sbin/maquita-outbound
install -m755 "${APP_DIR}/deploy/tools/maquita-mailadm" /usr/local/sbin/maquita-mailadm
install -m440 "${APP_DIR}/deploy/webmail/configs/sudoers-maquita-outbound" /etc/sudoers.d/maquita-outbound
# [S7-1] Envoltorio único con validación propia; sudoers sin comodines (correo y panel)
bash "${APP_DIR}/deploy/sudoers/instalar.sh"  # maquita-sudo y sus validadores (/usr/local/lib/maquita-sudo)
install -m440 "${APP_DIR}/deploy/sudoers/maquita-webmail" /etc/sudoers.d/maquita-webmail
install -m440 "${APP_DIR}/deploy/sudoers/maquita-admin" /etc/sudoers.d/maquita-admin
rm -f /etc/sudoers.d/webmail-doveadm
visudo -c >/dev/null || { echo -e "  ${RED}ERROR: sudoers invalido${NC}"; exit 1; }
cp "${CFG}/rspamd-ratelimit.conf" /etc/rspamd/local.d/ratelimit.conf
# El Bayes no decide solo (peso 4,0 < umbral 6). Sin esto, un clasificador sesgado manda legítimos a no deseado.
[ -f /etc/rspamd/local.d/statistics_group.conf ] || cp "${CFG}/rspamd-statistics-group.conf" /etc/rspamd/local.d/statistics_group.conf
# Vigilante de falsos positivos: devuelve a la bandeja lo que vino de remitentes conocidos y avisa a TI.
install -m755 "${APP_DIR}/deploy/tools/vigilante-falsos-positivos.sh" /usr/local/sbin/vigilante-falsos-positivos
install -m644 "${CFG}/cron-vigilante-falsos-positivos" /etc/cron.d/vigilante-falsos-positivos
# Anti-suplantación (MAQ_DISPNAME_SPOOF y compañía). Los dominios propios y los términos protegidos
# vienen de MAPAS que se generan desde la base del panel, no de una lista fija en el .lua: una
# instalación que no los tenga manda a no deseado el correo legítimo de la casa (reportado 08/10/2026).
install -m644 "${APP_DIR}/deploy/rspamd/maquita-antispoof.lua" /etc/rspamd/rspamd.local.lua
# Marca «[FRAUDE PROBABLE]» en el asunto (puntaje sin publicidad >= 15); el webmail muestra el aviso rojo.
mkdir -p /etc/rspamd/lua.local.d
install -m644 "${APP_DIR}/deploy/rspamd/maq_fraude_probable.lua" /etc/rspamd/lua.local.d/maq_fraude_probable.lua
[ -f /etc/rspamd/local.d/maps/redes_internas.map ] || { mkdir -p /etc/rspamd/local.d/maps; echo "# Redes públicas propias (una por línea): su correo no recibe [FRAUDE PROBABLE]" > /etc/rspamd/local.d/maps/redes_internas.map; }
mkdir -p /etc/rspamd/local.d/maps
install -m755 "${APP_DIR}/deploy/rspamd/sync-rspamd-maps.sh" /usr/local/sbin/sync-rspamd-maps.sh
install -m644 "${APP_DIR}/deploy/rspamd/cron-sync-rspamd-maps" /etc/cron.d/sync-rspamd-maps
APP_DIR="${APP_DIR}" /usr/local/sbin/sync-rspamd-maps.sh || echo -e "  ${RED}AVISO: no se generaron los mapas de rspamd (revisar DATABASE_URL)${NC}"
# Lista gris: los remitentes con DMARC alineado y DKIM válido no esperan (códigos de verificación).
if ! grep -q "MAQ_REMITENTE_AUTENTICADO" /etc/rspamd/local.d/composites.conf 2>/dev/null; then
  cat "${APP_DIR}/deploy/rspamd/composites-maquita.conf" >> /etc/rspamd/local.d/composites.conf
fi
if ! grep -q "MAQ_REMITENTE_AUTENTICADO" /etc/rspamd/local.d/greylist.conf 2>/dev/null; then
  cat "${APP_DIR}/deploy/rspamd/greylist-autenticados.conf" >> /etc/rspamd/local.d/greylist.conf
fi
# Clasificador bayesiano: sin Redis no aprende («Marcar como spam» falla en silencio).
# Se configura solo para este módulo (base propia) para no activar greylisting ni otros.
if [ ! -f /etc/rspamd/local.d/classifier-bayes.conf ]; then
  ( umask 027; cat > /etc/rspamd/local.d/classifier-bayes.conf <<BAYES
backend = "redis";
servers = "127.0.0.1:6379";
database = "3";
password = "${REDIS_PASS}";
BAYES
  )
  chown root:_rspamd /etc/rspamd/local.d/classifier-bayes.conf 2>/dev/null || true
fi
mkdir -p /etc/rspamd/maps.d
cp "${CFG}/rspamd-ratelimit-whitelist.map" /etc/rspamd/maps.d/ratelimit_whitelist.map
# Protección de salida completa: Redis para el límite de envío (sin él rspamd desactiva el
# módulo en silencio), contención y detector de envío masivo. Idempotente; es el mismo guion
# que se usa en una instalación existente.
APP_DIR="${APP_DIR}" bash "${APP_DIR}/deploy/tools/instalar-proteccion-salida.sh" || echo -e "  ${RED}AVISO: la protección de salida no quedó completa${NC}"
# ClamAV ocupa ~1,5 GB y al recargar firmas duplicaba la memoria: sin recarga concurrente y, si el sistema lo
# mata por memoria, vuelve solo (el correo no debe quedarse sin antivirus).
grep -q "^ConcurrentDatabaseReload" /etc/clamav/clamd.conf 2>/dev/null || echo "ConcurrentDatabaseReload no" >> /etc/clamav/clamd.conf
mkdir -p /etc/systemd/system/clamav-daemon.service.d
printf '[Unit]\nStartLimitIntervalSec=0\n[Service]\nRestart=on-failure\nRestartSec=30\n' > /etc/systemd/system/clamav-daemon.service.d/reinicio.conf
# Sin swap, cualquier pico (instalaciones de sitios, compilaciones) hace que el sistema mate procesos.
if ! swapon --show=NAME --noheadings | grep -q . && [ ! -e /swapfile ]; then
    fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap -q /swapfile && swapon /swapfile && echo "/swapfile none swap sw 0 0" >> /etc/fstab
    echo "vm.swappiness=10" > /etc/sysctl.d/90-swap.conf && sysctl -q -p /etc/sysctl.d/90-swap.conf
fi
systemctl daemon-reload
systemctl enable --now clamav-freshclam clamav-daemon 2>/dev/null || true
echo "  ClamAV (antivirus de adjuntos) habilitado (las firmas se descargan en 2.º plano)"
systemctl restart rspamd 2>/dev/null || true
# Observabilidad: alerta de 0 accesos externos (IMAP/POP)
install -m755 "${APP_DIR}/deploy/tools/check-external-logins.sh" /usr/local/bin/check-external-logins.sh
install -m644 "${APP_DIR}/deploy/webmail/configs/cron-check-external-logins" /etc/cron.d/check-external-logins
systemctl restart postfix
echo "  DKIM generado (registro DNS en /tmp/dkim-${DOMAIN}.txt)"

# --- 12. Servicios (systemd + nginx) ---
echo -e "\n${GREEN}[12/18] Configurando servicios web...${NC}"
cp "${APP_DIR}/deploy/webmail/systemd/maquita-webmail.service" /etc/systemd/system/
systemctl daemon-reload && systemctl enable maquita-webmail
cp "${APP_DIR}/deploy/webmail/systemd/maquita-milter.service" /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now maquita-milter
# fail2ban con la configuración versionada (backend systemd: obligatorio en Debian 13)
install -m644 "${APP_DIR}/deploy/webmail/configs/fail2ban-jail.local" /etc/fail2ban/jail.local
systemctl enable --now fail2ban 2>/dev/null || true
NGINX_CONF="/etc/nginx/sites-available/${MAIL_HOST}"
cp "${APP_DIR}/deploy/webmail/nginx/webmail.conf" "${NGINX_CONF}"
# Limite de tamano de adjuntos coordinado (nginx snippet + postfix + perms mail.log)
bash "${APP_DIR}/deploy/tools/aplicar-limites-tamano.sh" "${MAX_ATTACHMENT_MB:-25}" || true
sed -i "s/mail\.tudominio\.com/${MAIL_HOST}/g; s/tudominio\.com/${DOMAIN}/g" "${NGINX_CONF}"
# El certificado de Let's Encrypt aun NO existe (certbot es un paso posterior).
# Arrancar con el certificado snakeoil para que nginx valide y sirva desde ya;
# 'certbot --nginx' reemplazara estas rutas por el certificado real.
sed -i "s|/etc/letsencrypt/live/${MAIL_HOST}/fullchain.pem|/etc/ssl/certs/ssl-cert-snakeoil.pem|; s|/etc/letsencrypt/live/${MAIL_HOST}/privkey.pem|/etc/ssl/private/ssl-cert-snakeoil.key|" "${NGINX_CONF}"
ln -sf "${NGINX_CONF}" /etc/nginx/sites-enabled/
rm -f /etc/nginx/sites-enabled/default   # evita conflicto con el server_name por defecto
# Instaladores de las apps propias (APK): carpeta de publicación y su ruta en nginx (descargas-app.conf).
install -d -m 755 "${APP_DIR}/descargas-app"
install -m644 "${APP_DIR}/deploy/webmail/nginx/descargas-app.conf" /etc/nginx/snippets/descargas-app.conf
# Perfil TLS que incluyen los server{} HTTPS (webmail.conf y autodiscover-dominios.conf)
install -m644 "${APP_DIR}/deploy/webmail/nginx/tls-intermedio.conf" /etc/nginx/snippets/tls-intermedio.conf
# Filtro por país del 443 en nginx (webmail.conf y autodiscover lo incluyen). Sin filtro por país en el
# cortafuegos la lista deja pasar a todos; al activarlo (deploy/hardening/nftables) se llena sola.
install -m644 "${APP_DIR}/deploy/webmail/nginx/filtro-pais.conf" /etc/nginx/conf.d/maquita-filtro-pais.conf
install -m644 "${APP_DIR}/deploy/webmail/nginx/filtro-pais-servidor.conf" /etc/nginx/snippets/filtro-pais.conf
install -m755 "${APP_DIR}/deploy/tools/geo-nginx-rebuild.sh" "${APP_DIR}/deploy/tools/geo-nginx-lista.py" /usr/local/sbin/
/usr/local/sbin/geo-nginx-rebuild.sh || true
printf '%s\n' '*/10 * * * * root /usr/local/sbin/geo-nginx-rebuild.sh >/dev/null 2>&1' > /etc/cron.d/geo-nginx-rebuild
# Referrer-Policy por ruta (webmail.conf usa $politica_referer): no-referrer en enlaces públicos del Almacén
install -m644 "${APP_DIR}/deploy/hardening/seguridad-correo-web/politica-referer.conf" /etc/nginx/conf.d/maquita-politica-referer.conf
# Autodiscover/autoconfig de CUALQUIER dominio: puerto 80 (respaldo mientras el certificado no cubra el
# dominio) y 443 con el certificado del correo; sin Let's Encrypt todavía, con el snakeoil como el vhost principal.
sed "s/mail\.tudominio\.com/${MAIL_HOST}/g; s/tudominio\.com/${DOMAIN}/g" "${APP_DIR}/deploy/webmail/nginx/autodiscover-dominios.conf" \
    > /etc/nginx/sites-available/autodiscover-dominios
[ -e "/etc/letsencrypt/live/${MAIL_HOST}/fullchain.pem" ] || sed -i "s|/etc/letsencrypt/live/${MAIL_HOST}/fullchain.pem|/etc/ssl/certs/ssl-cert-snakeoil.pem|; s|/etc/letsencrypt/live/${MAIL_HOST}/privkey.pem|/etc/ssl/private/ssl-cert-snakeoil.key|" /etc/nginx/sites-available/autodiscover-dominios
bash "${APP_DIR}/deploy/tools/nginx-http2-compatible.sh" /etc/nginx/sites-available/autodiscover-dominios
ln -sf /etc/nginx/sites-available/autodiscover-dominios /etc/nginx/sites-enabled/
# XML de autoconfiguración de Thunderbird/Evolution (lo sirve autodiscover-dominios para todos los dominios).
mkdir -p /var/www/autoconfig/mail
sed -e "s/__DOMINIO__/${DOMAIN}/g" -e "s/__MAIL_HOST__/${MAIL_HOST}/g" \
    "${APP_DIR}/deploy/webmail/autoconfig/config-v1.1.xml.plantilla" > /var/www/autoconfig/mail/config-v1.1.xml
chmod 644 /var/www/autoconfig/mail/config-v1.1.xml
mkdir -p /var/log/webmail /var/www/certbot
chown www-data:www-data /var/log/webmail
# MTA-STS: política de TLS obligatorio en tránsito (sube la nota de entregabilidad)
STS_ID=$(date +%Y%m%d%H%M%S)
mkdir -p /var/www/mta-sts/.well-known
cat > /var/www/mta-sts/.well-known/mta-sts.txt <<MTASTS
version: STSv1
mode: enforce
mx: ${MAIL_HOST}
max_age: 604800
MTASTS
cat > "/etc/nginx/sites-available/mta-sts.${DOMAIN}" <<MTANGINX
server {
    listen 80;
    server_name mta-sts.${DOMAIN};
    location /.well-known/acme-challenge/ { root /var/www/certbot; }
    location / { return 301 https://\$host\$request_uri; }
}
server {
    listen 443 ssl;
    include snippets/maquita-ip-real.con[f];
    server_name mta-sts.${DOMAIN};
    ssl_certificate     /etc/ssl/certs/ssl-cert-snakeoil.pem;
    ssl_certificate_key /etc/ssl/private/ssl-cert-snakeoil.key;
    location = /.well-known/mta-sts.txt {
        default_type text/plain;
        alias /var/www/mta-sts/.well-known/mta-sts.txt;
    }
    location / { return 404; }
}
MTANGINX
ln -sf "/etc/nginx/sites-available/mta-sts.${DOMAIN}" /etc/nginx/sites-enabled/
echo "  MTA-STS preparado (política servida en mta-sts.${DOMAIN})"
# Radicale: backend CalDAV/CardDAV del calendario y los contactos (puerto 5232)
mkdir -p /etc/radicale /var/lib/radicale/collections
cp "${CFG}/radicale.config" /etc/radicale/config
# El dueño debe ser el usuario del servicio (radicale.service de referencia: www-data); si el
# servicio corre con otro usuario, Radicale responde 500 al escribir su caché.
chown -R www-data:www-data /var/lib/radicale
cp "${APP_DIR}/deploy/webmail/configs/radicale.service" /etc/systemd/system/radicale.service
systemctl daemon-reload && systemctl enable --now radicale 2>/dev/null
echo "  Radicale (calendario/contactos) configurado en :5232"

# --- 13. Buzón de demostración (dominio FALSO + clave genérica para el 1er ingreso) ---
echo -e "\n${GREEN}[13/18] Creando buzón de demostración...${NC}"
# Clave inicial ALEATORIA de un solo uso (H-01): se imprime una vez al final y el webmail
# obliga a cambiarla en el primer ingreso. Ya no existe una clave conocida en el código.
# CLAVE_INICIAL: la que elige quien instala (asistente de primer arranque de la plantilla); si no, una al azar.
CLAVE_GENERICA="${CLAVE_INICIAL:-Mq-$(openssl rand -base64 18 | tr -dc 'A-Za-z0-9' | head -c 10)-7!}"
DEMO_DOM="ejemplo.local"
DEMO_HASH=$(doveadm pw -s SHA512-CRYPT -p "${CLAVE_GENERICA}")
sudo -u postgres psql -d maildb >/dev/null <<SQL
-- Dominio real (para que crees tus buzones cuando configures el DNS)
INSERT INTO domain(domain,description) VALUES('${DOMAIN}','dominio principal')
  ON CONFLICT (domain) DO NOTHING;
-- Dominio FALSO para el buzón de prueba: permite entrar al webmail SIN tener DNS configurado
INSERT INTO domain(domain,description) VALUES('${DEMO_DOM}','dominio de prueba')
  ON CONFLICT (domain) DO NOTHING;
INSERT INTO mailbox(username,password,name,maildir,local_part,domain,active)
  VALUES('demo@${DEMO_DOM}','${DEMO_HASH}','Demostración','${DEMO_DOM}/demo/','demo','${DEMO_DOM}',true)
  ON CONFLICT (username) DO UPDATE SET password=EXCLUDED.password;
-- El buzón demo queda como administrador para poder entrar al panel /admin del webmail
INSERT INTO admin(username,superadmin,active) VALUES('demo@${DEMO_DOM}',true,true)
  ON CONFLICT (username) DO UPDATE SET superadmin=true, active=true;
-- H-01: cambio de contraseña obligatorio en el primer ingreso
INSERT INTO auth_estado(username, must_change_password) VALUES('demo@${DEMO_DOM}', true)
  ON CONFLICT (username) DO UPDATE SET must_change_password=true;
SQL

# --- 14. Panel de administración avanzado (adminMaquita, puerto 8443) ---
echo -e "\n${GREEN}[14/18] Instalando panel de administración avanzado...${NC}"
# Backend del panel (puerto 8001)
cd "${APP_DIR}/admin-panel/backend"
# Canal panel -> Almacén (loopback, secreto propio): vincular buzones a personas del directorio y
# fijar la cuota del Drive al crear el buzón. El mismo valor va en almacen/.env y en el .env del panel.
SECRETO_PANEL=$(openssl rand -hex 24)
grep -q '^ALMACEN_SECRETO_PANEL=' "${APP_DIR}/almacen/.env" 2>/dev/null || echo "ALMACEN_SECRETO_PANEL=${SECRETO_PANEL}" >> "${APP_DIR}/almacen/.env"
python3 -m venv venv
./venv/bin/pip install --quiet -r requirements.txt
# JWT_SECRET del panel = ADMIN_JWT_SECRET del webmail (si difieren, impersonate da 403)
cat > .env <<ENVADMIN
DB_HOST=localhost
DB_PORT=5432
DB_NAME=maildb
DB_USER=mailserver
DB_PASS=${DB_PASS}
JWT_SECRET=${ADMIN_SECRET}
ADMIN_JWT_SECRET=${ADMIN_SECRET}
RSPAMD_URL=http://localhost:11334
MASTER_PASSWORD=${MASTER_PASS}
# Valores PRESTADOS del correo para los subprocesos que lanza el panel (AIR, agentes,
# copiloto). Solo los necesarios; si cambian en backend/.env hay que cambiarlos aquí.
WEBMAIL_SECRET_KEY=${SECRET}
WEBMAIL_ADMIN_JWT_SECRET=${ADMIN_SECRET}
WEBMAIL_MASTER_PASSWORD=${MASTER_PASS}
WEBMAIL_CREDENTIAL_ENCRYPTION_KEY=${CRED_KEY}
WEBMAIL_DATABASE_URL=postgresql://mailserver:${DB_PASS}@localhost:5432/maildb
WEBMAIL_REDIS_URL=redis://:${REDIS_PASS}@localhost:6379/0
WEBMAIL_IMAP_HOST=127.0.0.1
WEBMAIL_IMAP_PORT=143
ALMACEN_URL=http://127.0.0.1:8788
ALMACEN_SECRETO_PANEL=${SECRETO_PANEL}
ENVADMIN
chmod 600 .env
# Frontend del panel
cd "${APP_DIR}/admin-panel/frontend"
npm ci --quiet && npx vite build
# Servicio systemd
cp "${APP_DIR}/admin-panel/deploy/maquita-admin.service" /etc/systemd/system/
systemctl daemon-reload && systemctl enable maquita-admin && systemctl restart maquita-admin
# Órdenes de consola del panel: vale de entrada (maquita-panel) y de soporte (maquita-panel-dominio).
bash "${APP_DIR}/deploy/panel/instalar.sh"

# Recolector de los tableros de seguridad (Seguridad → Tableros): temporizador cada 5 minutos.
bash "${APP_DIR}/deploy/seguridad/instalar.sh" || echo "  AVISO: no se pudo activar el recolector de los tableros (deploy/seguridad/instalar.sh)"
# nginx :8443 (auth básica + snakeoil hasta certbot)
ADMIN_NGINX="/etc/nginx/sites-available/${MAIL_HOST}-admin"
sed "s/__MAIL_HOST__/${MAIL_HOST}/g" "${APP_DIR}/admin-panel/deploy/nginx-admin.conf" > "${ADMIN_NGINX}"
ln -sf "${ADMIN_NGINX}" /etc/nginx/sites-enabled/
# Credencial de acceso (auth básica de nginx, usuario 'admin') — misma clave genérica
printf "admin:%s\n" "$(openssl passwd -apr1 "${CLAVE_GENERICA}")" > /etc/nginx/.htpasswd_admin
chmod 640 /etc/nginx/.htpasswd_admin; chgrp www-data /etc/nginx/.htpasswd_admin
# Primer usuario del panel (tabla admin_users, hash bcrypt) — misma clave genérica
sleep 3
ADMIN_BHASH=$(./venv/bin/python -c "import bcrypt,sys; print(bcrypt.hashpw(sys.argv[1].encode(), bcrypt.gensalt()).decode())" "${CLAVE_GENERICA}" 2>/dev/null) || \
  ADMIN_BHASH=$("${APP_DIR}/admin-panel/backend/venv/bin/python" -c "import bcrypt,sys; print(bcrypt.hashpw(sys.argv[1].encode(), bcrypt.gensalt()).decode())" "${CLAVE_GENERICA}")
PGPASSWORD="${DB_PASS}" psql -v ON_ERROR_STOP=0 -h localhost -U mailserver -d maildb >/dev/null 2>&1 <<SQLADMIN
INSERT INTO admin_users(username,password_hash,display_name,role,active)
  VALUES('admin','${ADMIN_BHASH}','Administrador','superadmin',true)
  ON CONFLICT (username) DO UPDATE SET password_hash=EXCLUDED.password_hash, active=true;
SQLADMIN
echo "  Panel de administración: https://${MAIL_HOST}:8443"

# --- 15. Iniciar + verificar ---
# --- 15. Almacen (Drive): servicio de archivos + BD + nginx ---
echo -e "\n${GREEN}[15/18] Instalando el Almacen (Drive)...${NC}"
sudo -u postgres psql -c "CREATE DATABASE almacen OWNER mailserver;" 2>/dev/null || true
python3 -m venv "${APP_DIR}/almacen/venv"
"${APP_DIR}/almacen/venv/bin/pip" install -q --upgrade pip >/dev/null 2>&1 || true
"${APP_DIR}/almacen/venv/bin/pip" install -q -r "${APP_DIR}/almacen/requirements.txt"
mkdir -p /var/lib/maquita-almacen
cat > "${APP_DIR}/almacen/.env" <<AENV
WEBMAIL_SECRET_KEY=${SECRET}
ALMACEN_CLAVE_SESION=${ALMACEN_CLAVE_SESION}
ALMACEN_DB_HOST=127.0.0.1
ALMACEN_DB_NAME=almacen
ALMACEN_DB_USER=mailserver
ALMACEN_DB_PASSWORD=${DB_PASS}
ALMACEN_MODO_DIRECTORIO=local
ALMACEN_RAIZ_DATOS=/var/lib/maquita-almacen
ALMACEN_URL_PUBLICA=https://${MAIL_HOST}
REDIS_URL=redis://127.0.0.1:6379/0
AENV
chmod 600 "${APP_DIR}/almacen/.env"  # secretos del Almacén: solo root (el servicio corre como root)
mkdir -p /etc/nginx/snippets/maquita-apps
cp "${APP_DIR}/almacen/deploy/nginx-almacen.conf" /etc/nginx/snippets/maquita-apps/almacen.conf
cp "${APP_DIR}/almacen/deploy/maquita-almacen.service" /etc/systemd/system/
# QA: assets estaticos del Drive referenciados vs. servidos (caza fallos tipo #1/#6/#10)
python3 "${APP_DIR}/almacen/deploy/verificar_assets.py" \
  || { echo -e "  ${RED}ERROR: faltan assets estaticos del Drive (ver detalle arriba).${NC}"; exit 1; }
systemctl daemon-reload && systemctl enable --now maquita-almacen
# QA: valida que las PERILLAS de config del Drive lean de verdad config_kv (caza el #13).
for _i in $(seq 1 15); do curl -sf http://127.0.0.1:8788/healthz >/dev/null 2>&1 && break; sleep 1; done
"${APP_DIR}/almacen/venv/bin/python" "${APP_DIR}/almacen/deploy/verificar_perillas.py" \
  || { echo -e "  ${RED}ERROR: una perilla de configuracion del Drive no lee config_kv (ver arriba).${NC}"; exit 1; }
echo "  Almacen (Drive): https://${MAIL_HOST}/archivos-almacen"

# --- 16. Tableros/BI (Aplicacion del Drive) ---
echo -e "\n${GREEN}[16/18] Instalando Tableros/BI...${NC}"
# NumPy 2.x (Python 3.13 en Debian 13) exige CPU x86-64-v2. En Proxmox/KVM con CPU
# por defecto (kvm64), maquita-bi entra en bucle de arranque. Aviso temprano:
BI_CPU_OK=1
if ! grep -q sse4_2 /proc/cpuinfo; then
  BI_CPU_OK=0
  echo -e "  ${YELLOW}AVISO: esta CPU no expone x86-64-v2 (sse4_2). Tableros/BI usa NumPy 2.x"
  echo -e "  y NO arrancara: se instala pero queda DESHABILITADO (el correo no depende de el)."
  echo -e "  En Proxmox: qm set <vmid> --cpu host (o x86-64-v2-AES), reinicia la VM y luego"
  echo -e "  systemctl enable --now maquita-bi${NC}"
fi
BI_DIR="${APP_DIR}/almacen/aplicaciones/bi"
python3 -m venv "${BI_DIR}/venv"
"${BI_DIR}/venv/bin/pip" install -q --upgrade pip >/dev/null 2>&1 || true
"${BI_DIR}/venv/bin/pip" install -q -r "${BI_DIR}/requirements.txt"
cat > "${BI_DIR}/.env" <<BIENV
WEBMAIL_SECRET_KEY=${SECRET}
REDIS_URL=redis://127.0.0.1:6379/0
ALMACEN_INTERNAL_URL=http://127.0.0.1:8788
BIENV
mkdir -p /etc/nginx/snippets/maquita-apps
cp "${BI_DIR}/deploy/nginx-bi.conf" /etc/nginx/snippets/maquita-apps/bi.conf
cp "${BI_DIR}/deploy/maquita-bi.service" /etc/systemd/system/
systemctl daemon-reload
if [ "$BI_CPU_OK" = 1 ]; then
  systemctl enable --now maquita-bi
  echo "  Tableros/BI: https://${MAIL_HOST}/tableros/"
else
  systemctl disable --now maquita-bi >/dev/null 2>&1 || true
  echo "  Tableros/BI: instalado pero deshabilitado (CPU sin x86-64-v2)."
fi

# --- 17. Editor de PDF (Aplicacion del Drive) ---
echo -e "\n${GREEN}[17/18] Instalando el Editor de PDF (puede tardar: dependencias pesadas)...${NC}"
PDFED_DIR="${APP_DIR}/almacen/aplicaciones/pdf_editor"
# libs de sistema para OpenCV/PyMuPDF
apt-get install -y --no-install-recommends libglib2.0-0 libgl1 tesseract-ocr >/dev/null 2>&1 || true
sudo -u postgres psql -c "CREATE DATABASE herramientas OWNER mailserver;" 2>/dev/null || true
python3 -m venv "${PDFED_DIR}/venv"
"${PDFED_DIR}/venv/bin/pip" install -q --upgrade pip >/dev/null 2>&1 || true
"${PDFED_DIR}/venv/bin/pip" install -q -r "${PDFED_DIR}/requirements.txt"
mkdir -p /var/lib/maquita-pdf-editor/uploads /var/lib/maquita-pdf-editor/logs
cat > "${PDFED_DIR}/.env" <<PDFENV
WEBMAIL_SECRET_KEY=${SECRET}
HERRAMIENTAS_DATABASE_URI=postgresql://mailserver:${DB_PASS}@127.0.0.1:5432/herramientas
REDIS_URL=redis://127.0.0.1:6379/0
ALMACEN_INTERNAL_URL=http://127.0.0.1:8788
PDF_UPLOADS_DIR=/var/lib/maquita-pdf-editor/uploads
PDF_LOGS_DIR=/var/lib/maquita-pdf-editor/logs
PDFENV
# crear las tablas del editor una vez (evita la race de varios workers)
"${PDFED_DIR}/venv/bin/python" "${PDFED_DIR}/crear_tablas.py" 2>/dev/null || true
# Validar que el editor RENDERIZA (base.html autonomo + estaticos), no solo que arranca:
"${PDFED_DIR}/venv/bin/python" "${PDFED_DIR}/interfaces/web/verificar_render.py" \
  || { echo -e "  ${RED}ERROR: el Editor de PDF no renderiza (falta base.html o estaticos)${NC}"; exit 1; }
mkdir -p /etc/nginx/snippets/maquita-apps
cp "${PDFED_DIR}/deploy/nginx-pdf-editor.conf" /etc/nginx/snippets/maquita-apps/pdf-editor.conf
cp "${PDFED_DIR}/deploy/maquita-pdf-editor.service" /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now maquita-pdf-editor
echo "  Editor de PDF: https://${MAIL_HOST}/herramientas/editor-pdf/"

# Ayudante de identidad (Personalización → «Aplicar en todo»): nombre, logo, íconos, Drive y sitios.
bash "${APP_DIR}/deploy/identidad/instalar.sh" || echo -e "${YELLOW}No se instaló el ayudante de identidad (opcional).${NC}"

# Seguridad traída de producción: remitentes con metacaracteres de shell, ClamAV semanal, cuarentena diferida
bash "${APP_DIR}/deploy/hardening/seguridad-correo-web/aplicar.sh" --sin-recargar || echo -e "${YELLOW}No se aplicó la seguridad del correo y la web (ver arriba).${NC}"

echo -e "\n${GREEN}[18/18] Iniciando y verificando...${NC}"
systemctl restart maquita-webmail
# Todo vhost cuyo certificado de Let's Encrypt aún no existe arranca con el provisional.
bash "${APP_DIR}/deploy/webmail/nginx/certificado-provisional.sh" --todos || true
# Si la configuración no valida, nginx sigue con la anterior (solo puerto 80) y nada lo delata:
# se detiene aquí con el error de nginx a la vista.
if ! nginx -t; then
    echo -e "${RED}✗ nginx no valida la configuración (error arriba): el webmail y el panel no abrirían por HTTPS.${NC}"
    exit 1
fi
systemctl reload nginx 2>/dev/null || systemctl enable --now nginx
# Proxy de confianza y lista blanca de fail2ban (FAIL2BAN_IGNORAR, PROXY_CONFIABLE en organizacion.env): jail.local
# se acaba de reescribir y su «ignoreip» no lleva las IP propias; zz-maquita-ignorar.local las añade y le gana.
APP_DIR="${APP_DIR}" bash "${APP_DIR}/deploy/hardening/proxy/instalar.sh" || echo -e "  ${RED}AVISO: no se aplicó el proxy de confianza (deploy/hardening/proxy/instalar.sh, docs/PROXY-CONFIABLE.md)${NC}"
sleep 3
# El backend tarda en levantar más que un sleep corto: se reintenta en vez de mentir con
# «sin respuesta», que hacía pensar en una instalación rota cuando estaba bien (aviso de Andes).
HEALTH="sin respuesta"
for _intento in $(seq 1 20); do
    _r=$(curl -s -m 3 http://127.0.0.1:8000/api/health 2>/dev/null || true)
    if [ -n "$_r" ]; then HEALTH="$_r"; break; fi
    sleep 3
done
AUTH_DEMO=$(doveadm auth test "demo@${DEMO_DOM}" "${CLAVE_GENERICA}" 2>&1 | grep -c "auth succeeded" || true)
AUTH_MASTER=$(doveadm auth test "demo@${DEMO_DOM}*admin" "${MASTER_PASS}" 2>&1 | grep -c "auth succeeded" || true)

echo ""
echo -e "${GREEN}╔══════════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║         ¡Instalación completada!                 ║${NC}"
echo -e "${GREEN}╚══════════════════════════════════════════════════╝${NC}"
echo ""
echo -e "${YELLOW}VERIFICACIÓN:${NC}"
echo "  Backend /api/health : ${HEALTH}"
echo "  Login buzón demo    : $([ "$AUTH_DEMO" = "1" ] && echo OK || echo FALLO)"
echo "  Login usuario maestro: $([ "$AUTH_MASTER" = "1" ] && echo OK || echo FALLO)"
echo "  Radicale (calendario) : $(curl -s -o /dev/null -w \"%{http_code}\" --max-time 4 http://127.0.0.1:5232/ 2>/dev/null) (000=no responde)"
echo ""
echo -e "${RED}==============================================================${NC}"
echo -e "${RED}  CLAVE DE PRIMER INGRESO (para TODOS los accesos):  ${CLAVE_GENERICA}${NC}"
echo -e "${RED}  >>> CÁMBIALA APENAS ENTRES. Es genérica y conocida. <<<${NC}"
echo -e "${RED}==============================================================${NC}"
echo ""
echo -e "${YELLOW}1) WEBMAIL  (puedes entrar YA, sin necesidad de DNS):${NC}"
echo "     URL:      https://${MAIL_HOST}/webmail/"
echo "     Usuario:  demo@${DEMO_DOM}"
echo "     Clave:    ${CLAVE_GENERICA}      (recuerda cambiarla en Ajustes)"
echo "     Este buzón es ADMINISTRADOR: dentro del webmail tienes el panel /admin"
echo "     (dominios, buzones, alias, auditoría, anti-spam, eDiscovery...)."
echo ""
echo -e "${YELLOW}2) PANEL DE ADMINISTRACIÓN AVANZADO:${NC}"
echo "     URL:      https://${MAIL_HOST}:8443"
echo "     Usuario:  admin"
echo "     Clave:    ${CLAVE_GENERICA}      (sirve para el aviso del navegador y para el panel)"
echo "     (autoresponder, firmas masivas, buzones compartidos, rspamd, firewall)"
echo "     Cámbiala dentro del panel; la del navegador, en /etc/nginx/.htpasswd_admin"
echo ""
echo "  Cuando configures tu dominio real, crea tus buzones desde el panel."
echo "  Hacer admin a otro:  INSERT INTO admin(username,superadmin,active) VALUES('correo@${DOMAIN}',true,true);"
echo ""
echo -e "${YELLOW}CREDENCIALES DE SISTEMA (guárdalas en lugar seguro):${NC}"
echo "  DB password:      ${DB_PASS}"
echo "  Redis password:   ${REDIS_PASS}"
echo "  Master password:  ${MASTER_PASS}"
echo ""
echo -e "${YELLOW}PASOS FINALES — DNS (imprescindible para enviar y recibir correo):${NC}"
echo "  Crea estos registros donde administras tu dominio (tu proveedor de DNS):"
echo ""
echo "  1) A      ${MAIL_HOST}              -> <IP PÚBLICA DE ESTE SERVIDOR>"
echo "  2) MX     ${DOMAIN}                 -> ${MAIL_HOST}   (prioridad 10)"
echo "  3) TXT    ${DOMAIN}                 -> v=spf1 mx ~all        (SPF: autoriza a tu servidor a enviar)"
echo "  4) TXT    _dmarc.${DOMAIN}          -> v=DMARC1; p=quarantine; rua=mailto:postmaster@${DOMAIN}"
echo "  5) TXT    mail._domainkey.${DOMAIN}  -> (DKIM, ya generado; ver abajo)"
echo "  6) PTR (DNS inverso):  <IP> -> ${MAIL_HOST}"
echo "        Lo configura el PROVEEDOR de tu servidor/VPS, no aquí. SIN PTR, Gmail/Outlook"
echo "        rechazan tu correo. Pídeselo a tu proveedor (Hetzner, OVH, DigitalOcean, etc.)."
echo ""
echo "  >> Registro DKIM a publicar (copia el contenido entre comillas en el valor del TXT):"
sed "s/^/     /" "/tmp/dkim-${DOMAIN}.txt" 2>/dev/null || echo "     (no se generó; revisa rspamd)"
echo ""
echo ""
echo "  RECOMENDADO (para 10/10 — MTA-STS ya quedó montado en el servidor):"
echo "    7) A      mta-sts.${DOMAIN}            -> <IP PÚBLICA DE ESTE SERVIDOR>"
echo "    8) TXT    _mta-sts.${DOMAIN}           -> v=STSv1; id=${STS_ID}"
echo "    9) TXT    _smtp._tls.${DOMAIN}         -> v=TLSRPTv1; rua=mailto:postmaster@${DOMAIN}"
echo "       Después de publicar el A:  certbot --nginx -d mta-sts.${DOMAIN}"
echo "       Más (DANE, BIMI, listas negras, 10/10):  docs/ENTREGABILIDAD.md"
echo ""
echo "  Explicación paso a paso de cada registro (para principiantes):  docs/CONFIGURAR-DNS.md"
echo ""
echo -e "${YELLOW}DESPUÉS DEL DNS:${NC}"
echo "  • Certificado TLS + autoconfig:  bash deploy/webmail/tls/emitir-certificado.sh ${DOMAIN}"
echo "       (cubre el dominio pelado, mail/imap/smtp/pop3 y autoconfig/autodiscover que apunten aqui;"
echo "        evita el cert equivocado al autoconfigurar. Ver docs/CERTIFICADO-Y-AUTOCONFIG.md)"
echo "  • Webmail:                   https://${MAIL_HOST}/webmail/   (usuario demo@${DEMO_DOM}; es un dominio de prueba que no recibe correo de fuera: los buzones reales de ${DOMAIN} se crean en el panel)"
echo "  • Panel de administración:   https://${MAIL_HOST}:8443"
  echo "  • Respaldos cifrados:        configura deploy/webmail/backup/ (ver docs/BACKUP-RESTAURACION.md)"
echo ""

# --- Cron: cache de almacenamiento por dominio del dashboard (quota Dovecot, no camina disco) ---
printf '17 * * * * root /opt/maquita-webmail/deploy/tools/calc-storage.sh >/dev/null 2>&1\n' > /etc/cron.d/maquita-storage
# Sondas horarias de integraciones con clave compartida (lección de N-15)
install -m644 "${APP_DIR}/deploy/hardening/cron-vigilar-integraciones" /etc/cron.d/maquita-integraciones
# Imágenes de las firmas (app.mail.firmas): las escribe el correo (www-data) y el panel (maquita-admin)
install -d -o www-data -g "$(getent group maquita-admin >/dev/null && echo maquita-admin || echo www-data)" -m 2775 /var/lib/maquita-webmail/firmas
# Colecciones base de Radicale para cada buzón (Z-Push las necesita desde el primer sync)
install -m644 "${APP_DIR}/deploy/hardening/cron-radicale-colecciones" /etc/cron.d/maquita-radicale
chmod +x /opt/maquita-webmail/deploy/tools/calc-storage.sh 2>/dev/null || true
bash /opt/maquita-webmail/deploy/tools/calc-storage.sh >/dev/null 2>&1 || true
# Vigilantes del correo (entrega a buzones, servicios y webmail, milter, intrusión, cola/disco/certificado).
# Al final, para que el guardián no «repare» servicios que la instalación para y arranca a propósito.
APP_DIR="${APP_DIR}" bash "${APP_DIR}/deploy/vigilantes/instalar.sh" || echo -e "  ${RED}AVISO: no se instalaron los vigilantes (deploy/vigilantes/instalar.sh)${NC}"
