// Alertas de quien asignó una tarea (T-34, 27/11/2026): app/tareas/alertas.py, router_alertas.py y alertas_auto.py.
import { api } from '../../api/client';

export interface Alerta {
  id: string;
  programada_para: string;
  texto: string;
  manual: boolean;
  automatica: boolean;
  estado: 'programada' | 'enviando' | 'enviada' | 'cancelada';
  enviada_en: string | null;
  destinatarios: number;
  motivo: string;
  creada_por: string;
}

const B = '/tareas';

export const alertasApi = {
  listar: (id: string) => api.get<Alerta[]>(`${B}/${id}/alertas`),
  programar: (id: string, fechas: string[], texto = '') => api.post<Alerta[]>(`${B}/${id}/alertas`, { fechas, texto }),
  ahora: (id: string, texto = '') => api.post<{ destinatarios: number }>(`${B}/${id}/alertas/ahora`, { texto }),
  cancelar: (id: string, alertaId: string) => api.del<void>(`${B}/${id}/alertas/${alertaId}`),
  quitarAutomaticas: (id: string) => api.post<Alerta[]>(`${B}/${id}/alertas/quitar-automaticas`),
};

/** El servidor guarda motivos cortos; aquí, en palabras para la persona. */
export function motivoLegible(m: string): string {
  const t: Record<string, string> = {
    cancelada: 'La canceló quien asignó la tarea',
    'tarea completada': 'No se envió: la tarea ya estaba completada',
    'tarea completada o eliminada': 'No se envió: la tarea ya estaba completada',
    'agrupada con otra alerta de la misma hora': 'Se unió a otra alerta de la misma hora',
    'quien asignó programó sus propias alertas': 'Se quitó porque se programaron alertas propias',
    'quitadas por quien asignó': 'Las quitó quien asignó la tarea',
    'plazo cambiado': 'Se recalculó al cambiar el plazo',
  };
  return t[m] || m;
}
