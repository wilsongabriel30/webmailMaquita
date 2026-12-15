// Horas de las alertas repetidas («cada hora», «día por medio»…), calculadas en el equipo y enviadas en un solo
// POST al servidor (máximo 200 por tarea). Hora local del equipo: en la Fundación, la de Ecuador.

export type Frecuencia = 'una' | 'hora' | '2horas' | 'dia' | 'diapormedio' | 'semana';

export const FRECUENCIAS: { valor: Frecuencia; nombre: string }[] = [
  { valor: 'una', nombre: 'Una vez' },
  { valor: 'hora', nombre: 'Cada hora' },
  { valor: '2horas', nombre: 'Cada 2 horas' },
  { valor: 'dia', nombre: 'Cada día' },
  { valor: 'diapormedio', nombre: 'Día por medio' },
  { valor: 'semana', nombre: 'Cada semana' },
];

export const MAX_ALERTAS = 200;
const HORA_INICIO = 8;
const HORA_FIN = 17;

function laborable(d: Date): boolean {
  const dia = d.getDay();
  return dia !== 0 && dia !== 6;
}

function enHorario(d: Date): boolean {
  const h = d.getHours() + d.getMinutes() / 60;
  return laborable(d) && h >= HORA_INICIO && h <= HORA_FIN;
}

/** Fechas (en orden) desde `desde` hasta `hasta` inclusive, nunca en el pasado. Corta en MAX_ALERTAS + 1. */
export function expandir(f: Frecuencia, desde: Date, hasta: Date | null, soloLaboral: boolean, ahora = new Date()): Date[] {
  const salida: Date[] = [];
  const fin = f === 'una' ? desde : hasta;
  if (!fin || isNaN(desde.getTime()) || isNaN(fin.getTime())) return salida;
  const paso = { una: 0, hora: 1, '2horas': 2, dia: 24, diapormedio: 48, semana: 168 }[f];
  const porHoras = f === 'hora' || f === '2horas';
  let d = new Date(desde.getTime());
  while (d.getTime() <= fin.getTime() && salida.length <= MAX_ALERTAS) {
    const vale = d.getTime() > ahora.getTime() && (!soloLaboral || f === 'una' || f === 'semana' || (porHoras ? enHorario(d) : laborable(d)));
    if (vale) salida.push(new Date(d.getTime()));
    if (!paso) break;
    d = porHoras ? new Date(d.getTime() + paso * 3600000) : sumarDias(d, paso / 24);
  }
  return salida;
}

function sumarDias(d: Date, n: number): Date {
  const r = new Date(d.getTime());
  r.setDate(r.getDate() + n); // conserva la hora local
  return r;
}

export function fechaHora(d: Date): string {
  return d.toLocaleDateString('es-EC', { weekday: 'short', day: '2-digit', month: '2-digit' }) + ' a las ' +
    d.toLocaleTimeString('es-EC', { hour: '2-digit', minute: '2-digit' });
}
