// Tiempo estimado de una tarea = tamaño de su bloque en la «Agenda de tareas» del calendario (16/12/2026).
export const DURACIONES: [number, string][] = [
  [30, '30 minutos'], [60, '1 hora'], [90, '1 hora y media'], [120, '2 horas'], [180, '3 horas'], [240, 'Medio día (4 horas)'], [480, 'Día completo (8 horas)'],
];

const hora = (d: Date) => d.toLocaleTimeString('es-EC', { hour: '2-digit', minute: '2-digit', timeZone: 'America/Guayaquil' });

/** «Bloque en tu agenda: 10:30–11:30» a partir del plazo, el tiempo estimado y lo planificado. */
export function textoBloque(plazo: string | null, duracion?: number | null, inicioPlan?: string | null): string {
  if (!plazo) return '';
  const min = duracion || 60;
  const ini = inicioPlan ? new Date(inicioPlan) : new Date(new Date(plazo).getTime() - min * 60000);
  const fin = new Date(ini.getTime() + min * 60000);
  const dia = ini.toLocaleDateString('es-EC', { weekday: 'short', day: '2-digit', month: '2-digit', timeZone: 'America/Guayaquil' });
  return `${dia} ${hora(ini)}–${hora(fin)}`;
}
