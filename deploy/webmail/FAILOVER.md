# Failover del webmail: reiniciar el backend sin cortar el correo

Al reiniciar o recargar el backend, los usuarios no deberían recibir errores 5xx ni
que se les cierre la sesión. Esto se consigue con **dos instancias** del backend y un
**failover** en nginx.

## Componentes
- `webmail` (principal), p. ej. en `127.0.0.1:8000`.
- `webmail-respaldo` (respaldo), p. ej. en `127.0.0.1:8002`.
- nginx con un `upstream` que marca la segunda como `backup`.

Ver el ejemplo completo en `nginx-webmail.ejemplo.conf`.

## Claves del ejemplo
- `proxy_next_upstream ... non_idempotent`: nginx reintenta en el respaldo cuando el
  principal se está recargando. **`non_idempotent` es imprescindible** para que también
  se reintenten los `POST` (si no, nginx solo reintenta peticiones idempotentes).
- `location ^~ /api/mail/send` con `proxy_next_upstream off`, **antes** del bloque
  `/api/` general: el **envío NO se reintenta** entre instancias, para no duplicar un
  correo. Va primero porque en nginx gana el `location` más específico con `^~`.
- `@api_caido`: si ambas instancias están un instante sin responder, se devuelve un
  `503` con un JSON claro en vez de una página de error cruda.

## Recarga sin caída (zero-downtime)
Use una recarga **suave** (señal `HUP`, que recicla los *workers* sin tumbar el
servicio) en lugar de un `restart` duro. Recargue primero el respaldo y luego el
principal; mientras uno recicla, el otro atiende y nginx enruta a quien esté sano.
Reserve `systemctl restart` para cambios que lo exijan (nuevas dependencias de Python
o cambios en la configuración del servidor de aplicaciones).

## Comprobación
Lance peticiones en bucle contra `/` y una `/api/...` mientras reinicia el backend y
verifique **0 respuestas 5xx**. Confirme además que la sesión de un usuario conectado
no se interrumpe.
