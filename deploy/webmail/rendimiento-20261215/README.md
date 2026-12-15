# Rendimiento del correo en pve-mail (T440) — ajustes del 15/12/2026

Ajustes de servidor que acompañan a los cambios de código de este commit. Plan completo y mediciones:
`/home/Documentacion/06-PLANES/PLAN-RENDIMIENTO-CORREO-PVE-MAIL-20261215.md` (servidor de documentación).

## Qué hay aquí y dónde va
| Archivo | Destino en el servidor | Para qué |
|---|---|---|
| `98-indice-carpetas-rapido.conf` | `/etc/dovecot/conf.d/` | `mailbox_list_index_very_dirty_syncs = yes`: Dovecot confía en el índice de carpetas (−69 % de lecturas al contar). Aplicar con `doveadm reload`. Si se restauran archivos a mano en un Maildir: `doveadm force-resync -u <usuario> "*"`. |
| `webmail-reinicio-sin-corte.sh` | `/usr/local/sbin/` (0755) | Reinicio del backend sin errores: pasa el tráfico a la instancia de respaldo, reinicia la principal, lo devuelve y reinicia el respaldo. Lo usa `deploy-webmail.sh`. Registro: `/var/log/webmail-reinicio-sin-corte.log`. |
| `nginx-webmail-upstream/normal.conf`, `respaldo.conf` | `/etc/nginx/webmail-upstream/` | Servidores del `upstream webmail_api`. `activo.conf` es un **enlace** a `normal.conf` (lo cambia el script): `ln -sfn /etc/nginx/webmail-upstream/normal.conf /etc/nginx/webmail-upstream/activo.conf`. En el sitio: `upstream webmail_api { include /etc/nginx/webmail-upstream/activo.conf; keepalive 32; }`. |
| `medir-tiempos-webmail.py` | (herramienta) | Tiempos del webmail por día y función desde el registro de nginx: `python3 medir-tiempos-webmail.py /var/log/nginx/access.log`. |
| `medir-status-dovecot.py` | (herramienta) | Cuánto tarda Dovecot en dar los contadores de todas las carpetas de los usuarios conectados. |

## Ajustes del host (no son archivos)
- ZFS en pve-mail: `zfs set primarycache=metadata tank-data/vm-930-disk-1` (el correo ya guarda en su propia memoria los
  mensajes; ZFS guarda los índices). Vuelta atrás: `zfs inherit primarycache tank-data/vm-930-disk-1`.
- Swap de la VM vaciada (`swapoff -a && swapon -a`). Lectura del pool: de 17 a 5 ms.

## Resultado medido
- `/api/mail/priority` mediana 1,03 → 0,07 s; `/api/mail/stats` 0,53 → 0,09 s (contadores en Redis).
- Reinicio del backend: de ~25 s con 41 respuestas 503 a 0 errores.
