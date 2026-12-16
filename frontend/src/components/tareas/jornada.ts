// Jornada laboral para los plazos de las tareas: de 08:00 a 17:00 (16/12/2026). El servidor también lo exige.
export const MENSAJE_JORNADA = 'El plazo debe estar dentro de la jornada, de 08:00 a 17:00.';

/** Valor de un campo datetime-local («AAAA-MM-DDTHH:MM») fuera de la jornada. */
export function fueraDeJornada(valor: string): boolean {
  const m = /T(\d{2}):(\d{2})/.exec(valor || '');
  if (!m) return false;
  const minutos = Number(m[1]) * 60 + Number(m[2]);
  return minutos < 8 * 60 || minutos > 17 * 60;
}
