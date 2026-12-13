# Detonación en una máquina aparte

El contenedor de detonación tarda segundos en arrancar en el servidor de correo. Con este servicio
el mismo contenedor corre en una o más máquinas dedicadas y el correo les envía el documento por
HTTPS. Si ninguna responde, el correo usa su contenedor local, como siempre.

## En cada máquina de detonación

1. Debian con `docker.io`, `nftables` y `python3`.
2. Cargar la imagen `maquita-safeattach-sandbox` (`docker save` en el correo, `docker load` aquí).
3. `/opt/detonacion/`: `servicio.py`, una `clave` (`openssl rand -hex 32`, permisos 600), y
   `cert.pem` + `llave.pem` (certificado propio; el correo acepta ese y ningún otro).
   `calentar.docx` es opcional: un documento mínimo que se abre cada 10 minutos.
4. `detonacion.service` en systemd y `nftables.conf` (poner la dirección del servidor de correo y
   la red de administración).

La máquina no guarda nada: cada archivo vive en un directorio temporal que se borra al terminar.

## En el servidor de correo

Copiar `clave` y `cert.pem`, y dar al milter estas variables (un `drop-in` de systemd):

    SAFEATTACH_DETONACION_REMOTA=https://<máquina 1>:8443,https://<máquina 2>:8443
    SAFEATTACH_DETONACION_CLAVE=/ruta/clave
    SAFEATTACH_DETONACION_CERT=/ruta/cert.pem

Sin la primera variable no cambia nada. Para volver atrás: quitarlas y reiniciar el milter.
