// Resumen de «Asignadas por mí» (16/12/2026): por persona, cuántas tareas hizo ella, cuántas hizo otra
// persona (normalmente quien asignó, cuando no pudo) y cuántas faltan. Últimos 30 días.
import { useEffect, useState } from 'react';
import { api } from '../../api/client';
import { nombreDe } from './tipos';
import { useNombres } from './useNombres';

interface Fila { persona: string; por_persona: number; por_otros: number; pendientes: number; pasos_persona: number; pasos_otros: number }

export function ResumenCumplimiento({ recarga }: { recarga: number }) {
  useNombres();
  const [filas, setFilas] = useState<Fila[]>([]);
  useEffect(() => {
    api.get<Fila[]>('/tareas/cumplimiento?dias=30').then(setFilas).catch(() => setFilas([]));
  }, [recarga]);
  if (!filas.length) return null;
  return (
    <div style={{ margin: '8px 24px 0', padding: '8px 12px', background: '#f3f2f1', borderRadius: 4, fontSize: 12, color: '#323130' }}>
      <div style={{ fontWeight: 600, marginBottom: 4 }}>Quién hizo las tareas (últimos 30 días)</div>
      {filas.map(f => (
        <div key={f.persona} style={{ padding: '2px 0' }}>
          <b>{nombreDe(f.persona)}</b>: {f.por_persona} hecha{f.por_persona === 1 ? '' : 's'} por {nombreDe(f.persona).split(' ')[0]}
          {' · '}<span style={{ color: f.por_otros ? '#a4262c' : undefined }}>{f.por_otros} hecha{f.por_otros === 1 ? '' : 's'} por quien asignó u otra persona</span>
          {' · '}{f.pendientes} pendiente{f.pendientes === 1 ? '' : 's'}
          <span style={{ color: '#605e5c' }}> · subtareas: {f.pasos_persona} por {nombreDe(f.persona).split(' ')[0]}, {f.pasos_otros} por otra persona</span>
        </div>
      ))}
    </div>
  );
}
