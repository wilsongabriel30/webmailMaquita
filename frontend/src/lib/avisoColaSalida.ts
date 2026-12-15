/**
 * Aviso al cerrar/recargar la pestaña si quedan correos SIN ENVIAR en la bandeja de salida
 * (incidente 08/12/2026: un correo que no completó el envío quedaba en cola, invisible, y la
 * persona creía que había salido). Mantiene un conteo en memoria —actualizado por el evento
 * «outbox-cambio»— porque beforeunload tiene que decidir de forma síncrona.
 */
import { getOutboxEmails } from './offlineStore';
import { esDeLaSesion } from './sesionActual';

let pendientes = 0;

async function recomputar(): Promise<void> {
  try {
    const todos = await getOutboxEmails();
    pendientes = (todos || []).filter(
      (e) => esDeLaSesion(e) && (e.status === 'pending' || e.status === 'sending' || e.status === 'retenido'),
    ).length;
  } catch {
    /* si no se puede leer la cola, no se bloquea el cierre: ante la duda, no estorbar */
  }
}

/** Correos propios aún sin enviar, según el último recuento. */
export function correosSinEnviar(): number {
  return pendientes;
}

if (typeof window !== 'undefined') {
  void recomputar();
  window.addEventListener('outbox-cambio', () => {
    void recomputar();
  });
  window.addEventListener('online', () => {
    void recomputar();
  });
  window.addEventListener('beforeunload', (e) => {
    if (pendientes > 0) {
      // El navegador muestra su propio texto de confirmación; basta con fijar returnValue.
      e.preventDefault();
      e.returnValue = '';
    }
  });
}
