/**
 * adjuntosHandoff.ts — Traspaso de archivos a CUALQUIER redacción (en la página o en ventana
 * aparte), sin perderlos (04/12/2026).
 *
 * Problema que resuelve: un PDF firmado desde el visor (u otros archivos creados en memoria) debe
 * llegar como adjunto a la respuesta/reenvío. Con «redactar en ventana aparte» (app Teams Maquita)
 * la redacción se abre en OTRA ventana (/compose), que no comparte la memoria de la pestaña, así
 * que una cola en memoria no llegaba y el adjunto se perdía (y encima quedaba para la próxima
 * redacción de la página). IndexedDB es del MISMO ORIGEN: lo ven todas las ventanas. Guardamos los
 * File bajo un id de un solo uso (el «handoff») que viaja en ComposeData.adjuntos_handoff; la
 * redacción que se abre los recoge por ese id y los borra.
 *
 * Cada entrega va ATADA a su id (no a «la próxima redacción»): no hay adjuntos fantasma.
 */

const DB_NAME = 'maquita-adjuntos-handoff';
const STORE = 'handoff';
const VENCE_MS = 10 * 60 * 1000; // 10 min: si una redacción no llegó a abrir, se limpia.

export interface EntregaAdjuntos {
  id: string;
  archivos: File[];
  esperados: number;
  origen?: string; // p. ej. 'firmar-responder' | 'firmar-reenviar' | 'reabrir'
  t: number;
}

function abrir(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    let req: IDBOpenDBRequest;
    try {
      req = indexedDB.open(DB_NAME, 1);
    } catch (e) {
      reject(e);
      return;
    }
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE)) db.createObjectStore(STORE, { keyPath: 'id' });
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

function nuevoId(): string {
  return `adj-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

/**
 * Guarda los archivos para una redacción y devuelve su id de handoff, o null si no se pudo
 * (sin IndexedDB, modo privado, etc.) para que quien llama use la vía de respaldo (en la página).
 */
export async function guardarAdjuntosHandoff(archivos: File[], origen?: string): Promise<string | null> {
  if (!archivos.length) return null;
  try {
    const db = await abrir();
    const id = nuevoId();
    const entrega: EntregaAdjuntos = { id, archivos, esperados: archivos.length, origen, t: Date.now() };
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE, 'readwrite');
      const store = tx.objectStore(STORE);
      // Limpieza oportunista de entregas vencidas (redacciones que nunca se abrieron).
      try {
        const cur = store.openCursor();
        cur.onsuccess = () => {
          const c = cur.result;
          if (!c) return;
          const v = c.value as EntregaAdjuntos;
          if (!v || Date.now() - (v.t || 0) > VENCE_MS) c.delete();
          c.continue();
        };
      } catch {
        /* si no se puede recorrer, no pasa nada */
      }
      store.put(entrega);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
      tx.onabort = () => reject(tx.error);
    });
    db.close();
    return id;
  } catch {
    return null;
  }
}

/**
 * Recoge (y borra) los archivos de una entrega por su id. Devuelve también cuántos se esperaban,
 * para que la redacción avise si llegaron menos de los prometidos.
 */
export async function tomarAdjuntosHandoff(id: string): Promise<EntregaAdjuntos | null> {
  if (!id) return null;
  try {
    const db = await abrir();
    const entrega = await new Promise<EntregaAdjuntos | null>((resolve, reject) => {
      const tx = db.transaction(STORE, 'readwrite');
      const store = tx.objectStore(STORE);
      const g = store.get(id);
      g.onsuccess = () => {
        const v = (g.result as EntregaAdjuntos) || null;
        if (v) store.delete(id);
        resolve(v);
      };
      g.onerror = () => reject(g.error);
    });
    db.close();
    return entrega;
  } catch {
    return null;
  }
}
