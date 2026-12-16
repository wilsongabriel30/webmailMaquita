/**
 * Preferencias de la persona guardadas en su cuenta (11/11/2026, pedido de la dirección).
 *
 * «Lo que una persona personaliza en cualquier parte debe quedarse así»: muchas preferencias vivían solo en
 * el navegador (tema, favoritos, orden de la lista, chinchetas, secciones plegadas, vistas de Tareas y de la
 * Nube, zoom…) y se perdían al cambiar de navegador, de equipo o de dirección del webmail.
 *
 * Mecanismo único: las claves de CLAVES_DE_CUENTA se copian al servidor cada vez que cambian
 * (`PUT /api/settings {vista: {local: {...}}}`) y, al entrar, lo guardado en la cuenta se vuelca al navegador.
 * Si al entrar había diferencias, la página se recarga UNA vez para que todo arranque con los valores de la
 * cuenta. Lo que es propio del equipo (cachés, cifrado, descargas sin conexión, sesión) no se sincroniza.
 */
import { api } from '../api/client';
import { usuarioSesion } from './sesionActual';

export const CLAVES_DE_CUENTA: string[] = [
  'theme',
  'maquita_tema', 'maquita_acento',   // Configuración → Apariencia (13/11/2026)
  // «maquita_escala» (la calcula cada pantalla) no va: solo la escala que la persona ELIGE.
  'maquita_cinta_contraida', 'maquita_buscar_en_todo', 'maquita_adjuntos_en_pestana', 'maquita_escala_elegida',
  'maquita_mi_dia', 'maquita_pinned_msgs', 'maquita_sig_settings', 'maquita_dictado_modo',
  'webmail.carpetasFavoritas.v2', 'webmail.ordenLista',
  'sidebar_secciones_plegadas', 'sidebar.etiquetas.plegado',
  'ortografia-por-mensaje',
  'maquita_acciones_hover',   // Apariencia: iconos de acciones al pasar el mouse (03/12/2026)
  'almacen_modo_vista', 'almacen_vista_dividida',
  'seguimiento.modo', 'tareas.modo', 'tareas-modo-vista',
];

const MARCA_RECARGA = 'maquita_prefs_recargado';
/**
 * De quién son las preferencias que tiene este navegador (16/12/2026). En un equipo prestado o compartido, la persona
 * que entra después veía los colores y el tema de la anterior, y si su cuenta no tenía nada guardado, ¡se los copiaba a
 * su cuenta! Con esta marca, al entrar otra persona se usan SOLO los de su cuenta (o los de fábrica).
 */
const CLAVE_DUENO = 'maquita_prefs_de';

/** ¿Las preferencias de este navegador son de otra persona (o no se sabe de quién)? Se mira ANTES de sincronizar. */
export function preferenciasDeOtraPersona(): boolean {
  const yo = usuarioSesion();
  if (!yo) return false;
  let dueno: string | null = null;
  try { dueno = localStorage.getItem(CLAVE_DUENO); } catch { return false; }
  return dueno !== yo;
}

function anotarDueno() {
  const yo = usuarioSesion();
  if (yo) { try { localStorage.setItem(CLAVE_DUENO, yo); } catch { /* sin almacenamiento */ } }
}
const MAX_VALOR = 20000;
const permitidas = new Set(CLAVES_DE_CUENTA);
let aplicando = false;
let temporizador: number | undefined;
let vigilando = false;

/** Ejecuta cambios en el navegador que NO deben guardarse en la cuenta (p. ej. la limpieza al cerrar sesión). */
export function sinGuardarEnCuenta(cambios: () => void) {
  const antes = aplicando;
  aplicando = true;
  try { cambios(); } finally { aplicando = antes; }
}

/** Lo que este navegador tiene ahora para las claves de la cuenta. */
export function preferenciasLocales(): Record<string, string> {
  const datos: Record<string, string> = {};
  for (const clave of CLAVES_DE_CUENTA) {
    try {
      const v = localStorage.getItem(clave);
      if (v !== null && v.length <= MAX_VALOR) datos[clave] = v;
    } catch { /* almacenamiento bloqueado */ }
  }
  return datos;
}

function guardarEnCuenta() {
  api.put('/settings', { vista: { local: preferenciasLocales() } }).catch(() => { /* queda en este navegador */ });
}

function programarGuardado() {
  window.clearTimeout(temporizador);
  temporizador = window.setTimeout(guardarEnCuenta, 2000);
}

/** Desde ahora, cada cambio de una preferencia de la lista se guarda en la cuenta. */
export function vigilarPreferencias() {
  if (vigilando) return;
  vigilando = true;
  const ponerOriginal = Storage.prototype.setItem;
  const quitarOriginal = Storage.prototype.removeItem;
  Storage.prototype.setItem = function (clave: string, valor: string) {
    ponerOriginal.call(this, clave, valor);
    if (!aplicando && this === window.localStorage && permitidas.has(clave)) programarGuardado();
  };
  Storage.prototype.removeItem = function (clave: string) {
    quitarOriginal.call(this, clave);
    if (!aplicando && this === window.localStorage && permitidas.has(clave)) programarGuardado();
  };
}

/**
 * Vuelca al navegador lo guardado en la cuenta. Devuelve true si cambió algo (hay que recargar).
 * `guardadas` es `vista.local` tal como lo devuelve `GET /api/settings`.
 */
export function aplicarPreferenciasDeCuenta(guardadas: unknown): boolean {
  if (!guardadas || typeof guardadas !== 'object') return false;
  let cambio = false;
  aplicando = true;
  try {
    for (const [clave, valor] of Object.entries(guardadas as Record<string, unknown>)) {
      if (!permitidas.has(clave) || typeof valor !== 'string') continue;
      if (localStorage.getItem(clave) !== valor) { localStorage.setItem(clave, valor); cambio = true; }
    }
  } catch { /* almacenamiento bloqueado */ } finally { aplicando = false; }
  return cambio;
}

/** Al entrar: aplica lo de la cuenta; si no había nada guardado, sube lo de este navegador. */
export function sincronizarAlEntrar(guardadas: unknown, hayRedaccion?: () => boolean, ajenas = preferenciasDeOtraPersona()) {
  vigilarPreferencias();
  const hayGuardadas = !!guardadas && typeof guardadas === 'object' && Object.keys(guardadas as object).length > 0;
  let cambio = false;
  if (ajenas) {
    // Lo que dejó otra persona en este equipo no se sube a esta cuenta: se vuelve a lo de fábrica y luego a lo suyo.
    const suyas = hayGuardadas ? guardadas as Record<string, unknown> : {};
    aplicando = true;
    try {
      for (const clave of CLAVES_DE_CUENTA) {
        if (typeof suyas[clave] !== 'string' && localStorage.getItem(clave) !== null) { localStorage.removeItem(clave); cambio = true; }
      }
    } catch { /* almacenamiento bloqueado */ } finally { aplicando = false; }
    anotarDueno();
  } else {
    anotarDueno();
    if (!hayGuardadas) { if (Object.keys(preferenciasLocales()).length > 0) guardarEnCuenta(); return; }
  }
  if (hayGuardadas && aplicarPreferenciasDeCuenta(guardadas)) cambio = true;
  let yaRecargo = false;
  try { yaRecargo = sessionStorage.getItem(MARCA_RECARGA) === '1'; } catch { yaRecargo = true; }
  // Con un correo en redacción no se recarga (15/11/2026): los valores ya quedaron en el navegador
  // y se verán en la próxima carga; recargar aquí era «como si pulsaran F5» mientras se escribe.
  if (cambio && !yaRecargo && !hayRedaccion?.()) {
    try { sessionStorage.setItem(MARCA_RECARGA, '1'); } catch { return; }
    window.location.reload();   // una sola vez por sesión: todo arranca con lo de la cuenta
  }
}
