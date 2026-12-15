import { cifrar, descifrar, esPaquete } from "./cifradoLocal";
import { cuentaActiva } from "./cuentaActiva";
import { usuarioSesion } from "./sesionActual";

// T-49: lo que se guarda en el equipo va cifrado. Estas dos ayudas envuelven y
// desenvuelven el contenido; el resto del archivo sigue trabajando igual que antes.
async function meterEnSobre<T extends object>(
  registro: T, campos: string[]): Promise<Record<string, unknown>> {
  const contenido: Record<string, unknown> = {};
  const fuera: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(registro)) {
    if (campos.includes(k)) contenido[k] = v; else fuera[k] = v;
  }
  return { ...fuera, sobre: await cifrar(contenido) };
}

async function abrirSobre<T = unknown>(crudo: object | null | undefined): Promise<T | null> {
  if (!crudo) return null;
  const registro = crudo as Record<string, unknown>;
  if (!esPaquete(registro.sobre)) return registro as T;   // guardado antes de cifrar
  const dentro = await descifrar<Record<string, unknown>>(registro.sobre);
  if (!dentro) return null;      // no se pudo abrir: como si no estuviera
  const fuera = { ...registro };
  delete fuera.sobre;
  return { ...fuera, ...dentro } as T;
}

// El contenido de un correo: todo lo que no hace falta para ordenarlo o contarlo.
const CAMPOS_CORREO = ["from", "to", "cc", "bcc", "subject", "html_body",
                       "text_body", "attachments", "references", "in_reply_to",
                       "preview", "snippet"];

// Multicuenta (13/11/2026): cada cuenta guarda sus correos aparte. Antes la clave era solo
// «carpeta:uid»: el correo 683 de una cuenta asignada pisaba (y se confundía con) el 683 de la
// propia, y al fallar la red se abría la copia de la OTRA cuenta (reporte de Logística, 13/11).
function claveDeCuenta(): string {
  const c = (cuentaActiva() || "").trim().toLowerCase();
  return c ? `${c}|` : "";
}
function cuentaDeAhora(): string {
  return (cuentaActiva() || "").trim().toLowerCase();
}
// Lo guardado antes de este arreglo no dice de qué cuenta es: se borra una sola vez por equipo.
const MARCA_LIMPIEZA = "maquita_offline_por_cuenta_v1";
let limpiezaHecha = false;
function limpiarCopiasSinCuenta(db: IDBDatabase): void {
  if (limpiezaHecha) return;
  limpiezaHecha = true;
  try {
    if (localStorage.getItem(MARCA_LIMPIEZA) === "1") return;
    const tx = db.transaction(["messages", "folders"], "readwrite");
    tx.objectStore("messages").clear();
    tx.objectStore("folders").clear();
    tx.oncomplete = () => { try { localStorage.setItem(MARCA_LIMPIEZA, "1"); } catch { /* sin almacenamiento */ } };
  } catch { /* si no se puede limpiar ahora, se reintenta en la próxima carga */ limpiezaHecha = false; }
}

const DB_NAME = "maquita-mail-offline";

export interface OfflineMessage {
  id: string; // folder:uid
  uid: number;
  folder: string;
  message_id: string | null;
  thread_id: string;
  from: string;
  to: string;
  cc?: string;
  subject: string;
  date: string | null;
  size: number;
  flags: string[];
  seen: boolean;
  flagged: boolean;
  snippet: string;
  has_attachments: boolean;
  importance: 'normal' | 'high' | 'low';
  // Full message fields (cached when user opens a message)
  html_body?: string;
  text_body?: string;
  attachments?: Array<{ filename: string; content_type: string; size: number; part_number: string; is_inline: boolean }>;
  references?: string;
  in_reply_to?: string;
  has_remote_images?: boolean;
  blocked_image_count?: number;
  cachedAt: number;
}

export interface OutboxEmail {
  id: string;
  to: string[];
  cc?: string[];
  bcc?: string[];
  subject: string;
  html_body: string;
  text_body: string;
  in_reply_to?: string;
  references?: string;
  attachments?: Array<{ filename: string; content_b64: string; content_type: string }>;
  request_read_receipt?: boolean;
  request_delivery_receipt?: boolean;
  importance?: 'normal' | 'high' | 'low';
  /** Igual que en el envío directo (13/11/2026): remitente elegido, sensibilidad, permiso de
   *  protección de datos y el borrador que el servidor retira cuando el correo sale. */
  from_email?: string;
  sensitivity?: string;
  draft_uid?: number | null;
  dlp_override?: boolean;
  dlp_reason?: string;
  /** Multicuenta: cuenta asignada desde la que se escribió (null = la propia). Se envía
   *  con ESA cuenta aunque la cola se vacíe más tarde desde otra pestaña o cuenta. */
  cuenta?: string | null;
  /** T-73: usuario de la sesión que lo escribió. Solo esa sesión lo envía (ver sesionActual.ts). */
  dueno?: string | null;
  createdAt: number;
  // «retenido»: escrito y guardado, pero aún dentro de la cuenta atrás de «Deshacer».
  // El sincronizador no lo toca hasta que vence; así el correo ya está a salvo en disco
  // sin haberse enviado todavía.
  status: 'retenido' | 'pending' | 'sending' | 'failed';
  /** Instante (ms) a partir del cual un «retenido» puede enviarse. */
  enviarDespuesDe?: number;
  error?: string;
  retries: number;
}

export interface OfflineAction {
  id: string;
  type: "markRead" | "markUnread" | "move" | "delete" | "flag" | "unflag";
  folder: string;
  uid: number;
  data?: Record<string, unknown>;
  /** Multicuenta: cuenta del buzón donde se hizo la acción (null = la propia). */
  cuenta?: string | null;
  createdAt: number;
}

/** Crea los almacenes que falten. Solo puede llamarse durante una subida de versión. */
function crearAlmacenes(db: IDBDatabase): void {
  // Messages store
  if (!db.objectStoreNames.contains("messages")) {
    const msgStore = db.createObjectStore("messages", { keyPath: "id" });
    msgStore.createIndex("folder", "folder");
    msgStore.createIndex("cachedAt", "cachedAt");
  }
  // Actions queue
  if (!db.objectStoreNames.contains("actions")) {
    db.createObjectStore("actions", { keyPath: "id" });
  }
  // Folders cache
  if (!db.objectStoreNames.contains("folders")) {
    db.createObjectStore("folders", { keyPath: "name" });
  }
  // Outbox for offline-composed emails
  if (!db.objectStoreNames.contains("outbox")) {
    const outboxStore = db.createObjectStore("outbox", { keyPath: "id" });
    outboxStore.createIndex("status", "status");
    outboxStore.createIndex("createdAt", "createdAt");
  }
  // Tareas: cache de SOLO LECTURA de la vista «Tareas» (T-118). Clave por vista/lista o meta.
  // La lógica (guardar/leer/tope 500) vive en lib/tareasOffline.ts para no engordar este módulo.
  if (!db.objectStoreNames.contains("tareas")) {
    const tStore = db.createObjectStore("tareas", { keyPath: "clave" });
    tStore.createIndex("cachedAt", "cachedAt");
  }
}

const ALMACENES_BASICOS = ["messages", "actions", "folders", "outbox"];

// 13/11/2026 — La base se abre SIN pedir versión. Pedir una versión mayor obliga a que todas las
// demás ventanas suelten la suya; si alguna tiene la página anterior abierta (en la app de escritorio
// pasa siempre: tiene varias ventanas), la apertura se queda esperando PARA SIEMPRE, y con ella todo
// lo que guarda o lee aquí: el envío esperaba a la cola de salida y los correos no salían (se quedaban
// en Borradores), y el editor no terminaba de cargar. Los almacenes se crean al crear la base; el de
// «tareas» solo existe en las bases creadas desde el 13/11 (quien lo usa ya tolera que falte).
// 23/11/2026 — Subido de 4 s a 10 s y, sobre todo, se maneja `onblocked`: si otra ventana bloquea la
// apertura o la subida de versión NO es un fallo (está por soltar su conexión vía `onversionchange`);
// se da más margen en vez de rendirse. Antes saltaba «La base local no responde» a los 4 s en equipos
// con varias ventanas o disco lento (678 reportes en 14 días en la telemetría).
const ESPERA_BASE_MS = 10000;

// 30/11/2026 — UNA sola conexión por página, reutilizada. Antes cada llamada abría otra y nadie la cerraba
// (los contadores la pedían cada 5 s): decenas de miles de conexiones vivas al día, en la página y en el
// proceso central del navegador, y Teams entero se volvía lento tras días abierto (PEDIDO-20261130).
// Se vuelve a abrir solo si se cierra (otra ventana sube la versión, se borra la base o el navegador la suelta).
let conexion: Promise<IDBDatabase> | null = null;
// Tras 3 fallos seguidos no se insiste en cada llamada: se espera 1, 5 y luego 15 min antes de reintentar.
const ESPERAS_TRAS_FALLOS_MS = [60_000, 300_000, 900_000];
let fallosSeguidos = 0;
let reintentarDesde = 0;

/** Error de «aún en espera tras varios fallos»: quien sondea en segundo plano puede callarlo. */
export function esEsperaBaseLocal(e: unknown): boolean {
  return e instanceof Error && e.name === "BaseLocalEnEspera";
}

export function openDB(): Promise<IDBDatabase> {
  if (conexion) return conexion;
  if (Date.now() < reintentarDesde) {
    const e = new Error("La base local del navegador no responde");
    e.name = "BaseLocalEnEspera";
    return Promise.reject(e);
  }
  const promesa = abrirBase().then((db) => {
    fallosSeguidos = 0;
    reintentarDesde = 0;
    const soltar = () => { if (conexion === promesa) conexion = null; };
    db.onversionchange = () => { try { db.close(); } catch { /* ya cerrada */ } soltar(); };
    db.onclose = soltar;
    return db;
  }).catch((e) => {
    if (conexion === promesa) conexion = null;
    fallosSeguidos += 1;
    if (fallosSeguidos >= 3) {
      reintentarDesde = Date.now() + ESPERAS_TRAS_FALLOS_MS[Math.min(fallosSeguidos - 3, ESPERAS_TRAS_FALLOS_MS.length - 1)];
    }
    throw e;
  });
  conexion = promesa;
  return promesa;
}

function abrirBase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME);
    let resuelta = false;
    function vencer() {
      if (resuelta) return;
      resuelta = true;
      reject(new Error("La base local del navegador no responde"));
    }
    let reloj = setTimeout(vencer, ESPERA_BASE_MS);
    // Otra ventana bloquea la apertura/subida de versión: no es un fallo, está por soltar su conexión
    // (onversionchange la cierra). Reiniciamos la espera para darle tiempo en vez de rendirnos al instante.
    const alBloquear = () => {
      if (resuelta) return;
      clearTimeout(reloj);
      reloj = setTimeout(vencer, ESPERA_BASE_MS);
    };
    request.onblocked = alBloquear;
    request.onupgradeneeded = () => crearAlmacenes(request.result);
    request.onsuccess = () => {
      const db = request.result;
      // Si otra ventana necesita cambiar la base, esta suelta su conexión en vez de bloquearla.
      db.onversionchange = () => { try { db.close(); } catch { /* ya cerrada */ } };
      if (resuelta) { try { db.close(); } catch { /* ya cerrada */ } return; }
      // Otra parte de la página pudo crear la base vacía (se abre sin versión y sin almacenes): en ese
      // caso sí hace falta una subida de versión para crearlos. Si otra ventana la bloquea, vence el
      // reloj y quien llama sigue sin copia local, que es mejor que quedarse esperando.
      if (ALMACENES_BASICOS.some((n) => !db.objectStoreNames.contains(n))) {
        const siguiente = db.version + 1;
        db.close();
        const subida = indexedDB.open(DB_NAME, siguiente);
        subida.onblocked = alBloquear;
        subida.onupgradeneeded = () => crearAlmacenes(subida.result);
        subida.onsuccess = () => {
          const nueva = subida.result;
          nueva.onversionchange = () => { try { nueva.close(); } catch { /* ya cerrada */ } };
          if (resuelta) { try { nueva.close(); } catch { /* ya cerrada */ } return; }
          resuelta = true;
          clearTimeout(reloj);
          resolve(nueva);
        };
        subida.onerror = () => { if (!resuelta) { resuelta = true; clearTimeout(reloj); reject(subida.error); } };
        return;
      }
      resuelta = true;
      clearTimeout(reloj);
      limpiarCopiasSinCuenta(db);
      resolve(db);
    };
    request.onerror = () => {
      if (resuelta) return;
      resuelta = true;
      clearTimeout(reloj);
      reject(request.error);
    };
  });
}

// === MESSAGES ===

export async function cacheMessageList(folder: string, messages: OfflineMessage[]) {
  const db = await openDB();
  // Se prepara TODO antes de abrir la transaccion de escritura: cifrar exige esperar, y
  // una transaccion de IndexedDB no sobrevive a una espera (ver la nota de addToOutbox).
  const preparados: Record<string, unknown>[] = [];
  const lectura = db.transaction("messages", "readonly");
  const store = lectura.objectStore("messages");
  const cuenta = cuentaDeAhora();
  for (const msg of messages) {
    const id = `${claveDeCuenta()}${folder}:${msg.uid}`;
    // Preserve existing full body if we already have it
    const existing = await new Promise<OfflineMessage | undefined>((resolve) => {
      const req = store.get(id);
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(undefined);
    });
    const record: OfflineMessage & { cuenta: string } = {
      ...msg,
      id,
      folder,
      cuenta,
      cachedAt: Date.now(),
    };
    // Keep full body from previous cache
    const anterior = await abrirSobre<OfflineMessage>(existing);
    if (anterior?.html_body && !msg.html_body) {
      record.html_body = anterior.html_body;
      record.text_body = anterior.text_body;
      record.attachments = anterior.attachments;
      record.cc = anterior.cc;
      record.references = anterior.references;
      record.in_reply_to = anterior.in_reply_to;
    }
    preparados.push(await meterEnSobre(record, CAMPOS_CORREO));
  }

  // ahora si: una sola transaccion de escritura, sin esperas por medio
  const escritura = db.transaction("messages", "readwrite");
  const destino = escritura.objectStore("messages");
  for (const p of preparados) destino.put(p);
  await new Promise<void>((ok) => {
    escritura.oncomplete = () => ok();
    escritura.onerror = () => ok();
    escritura.onabort = () => ok();
  });

  const limpieza = db.transaction("messages", "readwrite");
  const store2 = limpieza.objectStore("messages");
  // Limit total cache to 1000 messages
  const countReq = store2.count();
  countReq.onsuccess = () => {
    if (countReq.result > 1000) {
      const idx = store2.index("cachedAt");
      const cursor = idx.openCursor();
      let toDelete = countReq.result - 1000;
      cursor.onsuccess = (e) => {
        const c = (e.target as IDBRequest).result;
        if (c && toDelete > 0) {
          c.delete();
          toDelete--;
          c.continue();
        }
      };
    }
  };
}

export async function cacheFullMessage(folder: string, msg: OfflineMessage) {
  const db = await openDB();
  const tx = db.transaction("messages", "readwrite");
  const store = tx.objectStore("messages");
  const id = `${claveDeCuenta()}${folder}:${msg.uid}`;
  // cifrar primero, guardar despues (ver la nota de addToOutbox)
  const guardable = await meterEnSobre({ ...msg, id, folder, cuenta: cuentaDeAhora(), cachedAt: Date.now() },
                                       CAMPOS_CORREO);
  store.put(guardable);
}

export async function getCachedMessages(folder: string): Promise<OfflineMessage[]> {
  const db = await openDB();
  const tx = db.transaction("messages", "readonly");
  const idx = tx.objectStore("messages").index("folder");
  return new Promise((resolve) => {
    const req = idx.getAll(IDBKeyRange.only(folder));
    req.onsuccess = async () => {
      // Sort by date descending
      const cuenta = cuentaDeAhora();
      const crudos = (req.result || []).filter((c: Record<string, unknown>) => ((c.cuenta as string) || "") === cuenta);
      const msgs = (await Promise.all(crudos.map((c: Record<string, unknown>) => abrirSobre<OfflineMessage>(c))))
        .filter(Boolean) as OfflineMessage[];
      msgs.sort((a: OfflineMessage, b: OfflineMessage) => {
        const da = a.date ? new Date(a.date).getTime() : 0;
        const db = b.date ? new Date(b.date).getTime() : 0;
        return db - da;
      });
      resolve(msgs);
    };
    req.onerror = () => resolve([]);
  });
}

export async function getCachedMessage(folder: string, uid: number): Promise<OfflineMessage | null> {
  const db = await openDB();
  const tx = db.transaction("messages", "readonly");
  const store = tx.objectStore("messages");
  return new Promise((resolve) => {
    const req = store.get(`${claveDeCuenta()}${folder}:${uid}`);
    // T-49: se abre el sobre antes de devolverlo
    req.onsuccess = async () => resolve(await abrirSobre<OfflineMessage>(req.result));
    req.onerror = () => resolve(null);
  });
}

// === FOLDERS ===

export async function cacheFolders(folders: { name: string; unseen: number }[]) {
  const db = await openDB();
  const tx = db.transaction("folders", "readwrite");
  const store = tx.objectStore("folders");
  store.clear();
  for (const f of folders) {
    store.put(f);
  }
}

export async function getCachedFolders(): Promise<{ name: string; unseen: number }[]> {
  const db = await openDB();
  const tx = db.transaction("folders", "readonly");
  return new Promise((resolve) => {
    const req = tx.objectStore("folders").getAll();
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => resolve([]);
  });
}

// === ACTIONS QUEUE ===

export async function queueAction(action: Omit<OfflineAction, "id" | "createdAt">) {
  const db = await openDB();
  const tx = db.transaction("actions", "readwrite");
  tx.objectStore("actions").put({
    cuenta: cuentaActiva(),
    ...action,
    id: crypto.randomUUID(),
    createdAt: Date.now()
  });
}

export async function getPendingActions(): Promise<OfflineAction[]> {
  const db = await openDB();
  const tx = db.transaction("actions", "readonly");
  return new Promise((resolve) => {
    const req = tx.objectStore("actions").getAll();
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => resolve([]);
  });
}

export async function clearActions() {
  const db = await openDB();
  const tx = db.transaction("actions", "readwrite");
  tx.objectStore("actions").clear();
}

export async function removeActions(ids: string[]) {
  if (ids.length === 0) return;
  const db = await openDB();
  const tx = db.transaction("actions", "readwrite");
  const store = tx.objectStore("actions");
  for (const id of ids) store.delete(id);
  return new Promise<void>((resolve) => {
    tx.oncomplete = () => resolve();
    tx.onerror = () => resolve();
  });
}

// === OUTBOX ===

export async function addToOutbox(
  email: Omit<OutboxEmail, "id" | "createdAt" | "status" | "retries">,
  opciones?: { retenidoHasta?: number; id?: string },
): Promise<string> {
  const db = await openDB();
  // `id`: identificador del intento de envío (lib/intentoEnvio.ts); la cola envía con ese mismo.
  const id = opciones?.id || crypto.randomUUID();
  const record: OutboxEmail = {
    cuenta: cuentaActiva(),
    dueno: usuarioSesion(),
    ...email,
    id,
    createdAt: Date.now(),
    // Retenido mientras dura la cuenta atrás de «Deshacer»; pendiente si sale ya.
    status: opciones?.retenidoHasta ? 'retenido' : 'pending',
    enviarDespuesDe: opciones?.retenidoHasta,
    retries: 0,
  };
  // T-49: el contenido del correo va cifrado; fuera quedan solo los datos que hacen
  // falta para manejar la cola (id, fecha, estado, reintentos) sin abrirlo.
  //
  // OJO: el cifrado se hace ANTES de abrir la transacción. Una transacción de IndexedDB
  // se cierra sola en cuanto el hilo queda libre, así que un `await` dentro la invalida y
  // el guardado se pierde EN SILENCIO. Aquí eso significaría perder un correo que la
  // persona acaba de escribir sin conexión.
  const guardable = await meterEnSobre(record, CAMPOS_CORREO);
  await new Promise<void>((ok) => {
    const tx = db.transaction("outbox", "readwrite");
    tx.objectStore("outbox").put(guardable);
    tx.oncomplete = () => ok();
    tx.onerror = () => ok();
    tx.onabort = () => ok();
  });
  return id;
}

export async function getOutboxEmails(): Promise<OutboxEmail[]> {
  const db = await openDB();
  const tx = db.transaction("outbox", "readonly");
  return new Promise((resolve) => {
    const req = tx.objectStore("outbox").getAll();
    req.onsuccess = async () => {
      // T-49: se abre el sobre de cada uno. Si alguno no se pudiera descifrar NO se
      // descarta en silencio: se deja pasar tal cual, porque un correo pendiente vale
      // mas que la pulcritud del formato, y asi al menos se puede reintentar o rescatar.
      const crudos = req.result || [];
      const emails: OutboxEmail[] = [];
      for (const c of crudos) {
        const abierto = await abrirSobre<OutboxEmail>(c);
        if (abierto) { emails.push(abierto); continue; }
        // No se pudo descifrar: se conserva para avisar y poder descartarlo, pero con valores
        // seguros para que ningun listado reviente (p. ej. to.join sobre undefined). Mantiene
        // `sobre`, asi esIlegible() lo sigue reconociendo como ilegible.
        const crudo = c as Partial<OutboxEmail>;
        emails.push({ ...(crudo as OutboxEmail), to: Array.isArray(crudo.to) ? crudo.to : [] });
      }
      emails.sort((a: OutboxEmail, b: OutboxEmail) => a.createdAt - b.createdAt);
      resolve(emails);
    };
    req.onerror = () => resolve([]);
  });
}

export async function updateOutboxStatus(id: string, status: OutboxEmail['status'], error?: string) {
  const db = await openDB();
  const tx = db.transaction("outbox", "readwrite");
  const store = tx.objectStore("outbox");
  return new Promise<void>((resolve) => {
    const req = store.get(id);
    req.onsuccess = () => {
      if (req.result) {
        // se cambian solo los datos de fuera del sobre: el contenido cifrado no se toca
        const updated = { ...req.result, status, error,
                          retries: (req.result.retries || 0) + (status === 'failed' ? 1 : 0) };
        store.put(updated);
      }
      resolve();
    };
    req.onerror = () => resolve();
  });
}

export async function removeFromOutbox(id: string) {
  const db = await openDB();
  const tx = db.transaction("outbox", "readwrite");
  tx.objectStore("outbox").delete(id);
}

export async function getOutboxCount(): Promise<number> {
  const db = await openDB();
  const tx = db.transaction("outbox", "readonly");
  return new Promise((resolve) => {
    const req = tx.objectStore("outbox").count();
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => resolve(0);
  });
}

/** Pasa a «pendiente» los correos retenidos cuya cuenta atrás ya venció.
 *
 *  Es la red de seguridad de quien cierra la pestaña mientras el aviso «Enviando en Ns…» sigue
 *  en pantalla: al volver a abrir el correo, lo que quedó a medias se envía en lugar de
 *  perderse. Devuelve cuántos ha rescatado.
 */
export async function rescatarRetenidos(): Promise<number> {
  const correos = await getOutboxEmails();
  const vencidos = correos.filter(
    (c) => c.status === 'retenido' && (c.enviarDespuesDe || 0) <= Date.now(),
  );
  for (const correo of vencidos) {
    await updateOutboxStatus(correo.id, 'pending');
  }
  return vencidos.length;
}
