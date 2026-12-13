/**
 * Abrir un correo al instante desde la copia del equipo, como el «correo rápido» de Teams (12/12/2026).
 * La copia sale de la memoria de la pestaña (precarga al posar el cursor) o de IndexedDB (Teams).
 *
 * La descarga sin conexión (T-35, descargaOffline.ts) ya guarda cifrados en IndexedDB los correos de los
 * últimos días, pero solo se usaban SIN red. Ahora, al abrir un correo:
 *   1. se pide al servidor de inmediato (marca leído, trae lo último: banderas, acuse, imágenes…);
 *   2. a la vez se lee la copia local; si llega antes que el servidor, se muestra en el acto;
 *   3. cuando llega el servidor, se usa su versión. Si el cuerpo es el mismo, el visor no se recarga
 *      (SafeEmailViewer recibe el mismo `srcDoc`), así que no hay parpadeo.
 * Si el servidor falla por red y hay copia, se queda la copia (como antes). Un 404/401 se propaga.
 */
import { api } from '../api/client';
import type { MessageFull } from '../types';
import { getCachedMessage } from './offlineStore';
import { copiaPrecargada, marcarAbriendo, recordar } from './precargaCorreo';

/** La copia solo sirve si guardó el cuerpo (el resumen de la lista no basta). */
function esCompleta(m: MessageFull | null): m is MessageFull {
  return !!m && (typeof m.html_body === 'string' || typeof m.text_body === 'string')
    && ((m.html_body || '').length > 0 || (m.text_body || '').length > 0);
}

async function leerCopia(carpeta: string, uid: number): Promise<MessageFull | null> {
  // Primero la memoria de la pestaña (precarga al posar el cursor, lib/precargaCorreo.ts).
  const enMemoria = copiaPrecargada(carpeta, uid);
  if (enMemoria) {
    const m = await enMemoria;
    if (esCompleta(m)) return m;
  }
  try {
    const c = (await getCachedMessage(carpeta, uid)) as unknown as MessageFull | null;
    return esCompleta(c) ? c : null;
  } catch {
    return null;   // sin IndexedDB, cifrado no disponible, etc.: se espera al servidor como siempre
  }
}

/**
 * Devuelve el correo del servidor (o la copia si el servidor no responde por red).
 * `alTenerCopia` se llama UNA vez, solo si la copia llega antes que el servidor.
 */
export async function obtenerParaAbrir(
  carpeta: string,
  uid: number,
  alTenerCopia: (copia: MessageFull) => void,
): Promise<MessageFull> {
  let servidorListo = false;
  const desmarcar = marcarAbriendo(carpeta, uid);   // mientras se abre de verdad, no se precarga el mismo correo
  const delServidor = api.get<MessageFull>(`/mail/message/${encodeURIComponent(carpeta)}/${uid}`)
    .finally(() => { servidorListo = true; desmarcar(); });
  const copia = leerCopia(carpeta, uid).then((c) => {
    if (c && !servidorListo) alTenerCopia(c);
    return c;
  }).catch(() => null);   // un fallo al pintar la copia no debe quedar como promesa sin capturar
  try {
    const msg = await delServidor;
    recordar(carpeta, msg);
    return msg;
  } catch (errRed) {
    const texto = String((errRed as Error)?.message || errRed);
    if (/404|not found|no encontrado|401|sesi/i.test(texto)) throw errRed;
    const local = await copia;
    if (!local) throw errRed;
    return local;
  }
}
