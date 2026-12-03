import { api } from '../api/client';

/** Convierte la clave pública VAPID (base64url) a Uint8Array para pushManager. */
function base64UrlToUint8Array(base64: string): Uint8Array {
  const padding = '='.repeat((4 - (base64.length % 4)) % 4);
  const b64 = (base64 + padding).replace(/-/g, '+').replace(/_/g, '/');
  const raw = atob(b64);
  const buf = new ArrayBuffer(raw.length);
  const arr = new Uint8Array(buf);
  for (let i = 0; i < raw.length; i++) arr[i] = raw.charCodeAt(i);
  return arr;
}

/**
 * Activa las notificaciones web push del correo (#17). Idempotente y silencioso:
 * si el navegador no soporta push, el permiso está denegado, o el servidor no tiene
 * VAPID, no hace nada. Nunca rompe la app.
 */
export async function activarPush(): Promise<void> {
  try {
    if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) return;
    if (Notification.permission === 'denied') return;

    const info = await api.get<{ key: string; enabled: boolean }>('/push/vapid-public-key').catch(() => null);
    if (!info || !info.enabled || !info.key) return;

    const reg = await navigator.serviceWorker.ready;
    let sub = await reg.pushManager.getSubscription();
    if (!sub) {
      if (Notification.permission === 'default') {
        const p = await Notification.requestPermission();
        if (p !== 'granted') return;
      }
      if (Notification.permission !== 'granted') return;
      sub = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: base64UrlToUint8Array(info.key) as BufferSource,
      });
    }
    const j = sub.toJSON() as { endpoint?: string; keys?: { p256dh?: string; auth?: string } };
    if (j.endpoint && j.keys && j.keys.p256dh && j.keys.auth) {
      await api.post('/push/subscribe', {
        endpoint: j.endpoint,
        keys: { p256dh: j.keys.p256dh, auth: j.keys.auth },
      });
    }
  } catch {
    /* push es opcional: jamás romper la app */
  }
}

/**
 * Desactiva el push de ESTE equipo al cerrar sesion: quita la suscripcion del servidor y del
 * navegador para que no sigan llegando notificaciones de este usuario (clave en equipos
 * compartidos: no dejar notificaciones ajenas). Silencioso; nunca rompe el cierre de sesion.
 */
export async function desactivarPush(): Promise<void> {
  try {
    if (!('serviceWorker' in navigator)) return;
    const reg = await navigator.serviceWorker.getRegistration();
    const sub = reg ? await reg.pushManager.getSubscription() : null;
    if (!sub) return;
    const endpoint = sub.endpoint;
    // Borrar en el servidor ANTES de cerrar la sesion (necesita la sesion viva).
    try { await api.post('/push/unsubscribe', { endpoint }); } catch { /* da igual */ }
    try { await sub.unsubscribe(); } catch { /* da igual */ }
  } catch {
    /* push es opcional: nunca romper el cierre de sesion */
  }
}
