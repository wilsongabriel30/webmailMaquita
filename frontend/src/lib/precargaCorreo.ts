/**
 * Precarga de correos al posar el cursor, para abrirlos al instante en el navegador (12/12/2026).
 *
 * En Teams los correos se abren desde la copia del equipo (35 ms). En el navegador esa copia no existe
 * (la descarga sin conexión corre solo en Teams, T-73), así que se hace lo de Gmail: si el cursor se
 * detiene sobre una fila, se pide ese correo SIN marcarlo leído (`marcar_leido=false`) y queda en la
 * memoria de la pestaña. Al hacer clic se muestra al instante; la petición normal de siempre lo marca
 * leído y trae la versión final (lib/aperturaDesdeCopia.ts).
 *
 * Cuidados (revisión independiente del 12/12/2026):
 *  - Solo memoria (nada en disco). La clave lleva la persona de la sesión y la cuenta activa, y la
 *    memoria se VACÍA al cerrar sesión o cambiar de usuario (store/authStore.ts): en un equipo
 *    compartido nadie debe ver, ni un instante, el correo de quien estuvo antes.
 *  - Máx. 40 correos, 2 min de vida y 300 KB por correo.
 *  - Solo con ratón (en pantallas táctiles no hay «posar»: sería bajar dos veces cada correo), cursor
 *    quieto 120 ms y como mucho 2 a la vez, para no repetir el 429 de las flechas (05/11/2026).
 *  - No precarga en conexiones lentas o con ahorro de datos, ni lo que ya se está abriendo.
 *  - Usa `fetch` directo (como descargaOffline.ts): sin los reintentos de api/client.ts y sin contar
 *    para el aviso de «conexión lenta». Tope de 4 s por precarga.
 *  - Freno: si el servidor la rechaza (429/5xx) o una precarga tarda más de 2,5 s, se suspende 1 min.
 *    15/12/2026: antes eran 400 ms; en pve-mail (Xeon Bronze 1,7 GHz) el 30-46 % de las aperturas pasa de
 *    0,4 s en horario laboral, el freno saltaba sin parar y volvía «Cargando mensaje». 2,5 s solo frena
 *    ante sobrecarga real (PLAN-RENDIMIENTO-CORREO-PVE-MAIL-20261215, sección 12).
 */
import type { MessageFull } from '../types';
import { cuentaActiva } from './cuentaActiva';
import { usuarioSesion } from './sesionActual';

const MAX_EN_MEMORIA = 40;
const MAX_BYTES = 300 * 1024;
const VIDA_MS = 2 * 60 * 1000;
const QUIETO_MS = 120;
const MAX_A_LA_VEZ = 2;
const TOPE_MS = 4000;
const LENTA_MS = 2500;
const DESCANSO_MS = 60 * 1000;

const memoria = new Map<string, { t: number; p: Promise<MessageFull | null> }>();
const abriendo = new Set<string>();
let enCurso = 0;
let suspendidaHasta = 0;

function clave(carpeta: string, uid: number): string {
  const persona = (usuarioSesion() || '').trim().toLowerCase();
  const cuenta = (cuentaActiva() || '').trim().toLowerCase();
  return `${persona}|${cuenta}|${carpeta}:${uid}`;
}

function recortar(): void {
  while (memoria.size > MAX_EN_MEMORIA) {
    const primera = memoria.keys().next().value;
    if (primera === undefined) break;
    memoria.delete(primera);
  }
}

/** Al cerrar sesión o entrar otra persona: no queda ningún correo en memoria. */
export function vaciarPrecarga(): void {
  memoria.clear();
  abriendo.clear();
  suspendidaHasta = 0;
}

function redNoApta(): boolean {
  if (!navigator.onLine) return true;
  const c = (navigator as Navigator & { connection?: { saveData?: boolean; effectiveType?: string } }).connection;
  return !!c && (c.saveData === true || c.effectiveType === 'slow-2g' || c.effectiveType === '2g' || c.effectiveType === '3g');
}

function pesa(m: MessageFull): number {
  return (m.html_body || '').length + (m.text_body || '').length;
}

/** Pide el correo por adelantado (sin marcarlo leído) si no está ya en memoria ni abriéndose. */
export function precargar(carpeta: string, uid: number): void {
  if (!carpeta || !uid || redNoApta() || !usuarioSesion()) return;
  const k = clave(carpeta, uid);
  if (abriendo.has(k)) return;
  const e = memoria.get(k);
  if (e && Date.now() - e.t < VIDA_MS) return;
  if (enCurso >= MAX_A_LA_VEZ || Date.now() < suspendidaHasta) return;
  enCurso++;
  const inicio = Date.now();
  const descansar = () => { suspendidaHasta = Date.now() + DESCANSO_MS; };
  const p: Promise<MessageFull | null> = fetch(
    `/api/mail/message/${encodeURIComponent(carpeta)}/${uid}?marcar_leido=false`,
    { credentials: 'include', signal: AbortSignal.timeout(TOPE_MS) },
  )
    .then(async (r) => {
      if (r.status === 429 || r.status >= 500) descansar();
      if (!r.ok) return null;
      const m = (await r.json()) as MessageFull;
      if (Date.now() - inicio > LENTA_MS) descansar();
      return m && m.uid === uid && pesa(m) <= MAX_BYTES ? m : null;
    })
    .catch(() => { descansar(); return null; })
    .then((m) => { if (!m && memoria.get(k)?.p === p) memoria.delete(k); return m; })
    .finally(() => { enCurso--; });
  memoria.set(k, { t: Date.now(), p });
  recortar();
}

/** La copia precargada (o en camino), si la hay y sigue vigente. */
export function copiaPrecargada(carpeta: string, uid: number): Promise<MessageFull | null> | null {
  const k = clave(carpeta, uid);
  const e = memoria.get(k);
  if (!e) return null;
  if (Date.now() - e.t >= VIDA_MS) { memoria.delete(k); return null; }
  return e.p;
}

/** Marca que ese correo se está abriendo de verdad (la precarga ya no aporta) y devuelve cómo desmarcarlo. */
export function marcarAbriendo(carpeta: string, uid: number): () => void {
  const k = clave(carpeta, uid);
  abriendo.add(k);
  return () => { abriendo.delete(k); };
}

/** Guarda la versión del servidor recién abierta: volver a ese correo es instantáneo. */
export function recordar(carpeta: string, msg: MessageFull): void {
  if (!msg?.uid || !usuarioSesion() || pesa(msg) > MAX_BYTES) return;
  const k = clave(carpeta, msg.uid);
  memoria.delete(k);
  memoria.set(k, { t: Date.now(), p: Promise.resolve(msg) });
  recortar();
}

/** Escucha la lista: cursor de ratón quieto 120 ms sobre una fila precarga ese correo. */
export function instalarPrecarga(contenedor: HTMLElement, carpetaDe: (uid: number) => string): () => void {
  let temporizador: ReturnType<typeof setTimeout> | null = null;
  let uidPendiente = 0;
  const conRaton = () => {
    try { return window.matchMedia('(hover: hover) and (pointer: fine)').matches; } catch { return false; }
  };
  const alPasar = (ev: Event) => {
    if (!conRaton()) return;
    const fila = (ev.target as Element | null)?.closest?.('[data-uid]');
    const uid = fila ? parseInt(fila.getAttribute('data-uid') || '0', 10) || 0 : 0;
    if (!uid || uid === uidPendiente) return;
    if (temporizador) clearTimeout(temporizador);
    uidPendiente = uid;
    temporizador = setTimeout(() => { temporizador = null; precargar(carpetaDe(uid), uid); }, QUIETO_MS);
  };
  const alSalir = () => {
    if (temporizador) clearTimeout(temporizador);
    temporizador = null; uidPendiente = 0;
  };
  contenedor.addEventListener('mouseover', alPasar);
  contenedor.addEventListener('mouseleave', alSalir);
  return () => {
    alSalir();
    contenedor.removeEventListener('mouseover', alPasar);
    contenedor.removeEventListener('mouseleave', alSalir);
  };
}
