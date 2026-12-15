// Alertas de una tarea (27/11/2026): quien asignó (o quien creó una tarea propia) las envía al momento o las programa,
// también repetidas. Les llegan a todos los asignados por correo, a la campanita y al teléfono; las envía el servidor
// aunque su equipo esté apagado. Si no se programa ninguna, el servidor pone automáticas según el plazo.
import { useCallback, useEffect, useMemo, useState } from 'react';
import { alertasApi, motivoLegible, type Alerta } from './apiAlertas';
import { FRECUENCIAS, MAX_ALERTAS, expandir, fechaHora, type Frecuencia } from './repeticionAlertas';
import type { Tarea } from './tipos';

interface Props { tarea: Tarea; yo: string }
const btn: React.CSSProperties = { padding: '5px 10px', borderRadius: 4, border: '1px solid #c8c6c4', background: '#fff', cursor: 'pointer', fontSize: 12 };
const primario: React.CSSProperties = { ...btn, background: '#0078d4', color: '#fff', border: 'none', fontWeight: 600 };
const lbl: React.CSSProperties = { fontSize: 12, fontWeight: 600, color: '#605e5c', margin: '12px 0 4px', display: 'block' };
const inp: React.CSSProperties = { width: '100%', border: '1px solid #c8c6c4', borderRadius: 4, padding: '5px 8px', fontSize: 12, boxSizing: 'border-box' };
const VISIBLES = 3;

function local(d: Date): string {
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}
function proximaHora(): Date {
  const d = new Date(); d.setMinutes(0, 0, 0); d.setHours(d.getHours() + 1); return d;
}

export function AlertasTarea({ tarea, yo }: Props) {
  const mio = yo.toLowerCase();
  const propia = tarea.asignados.length === 1 && tarea.asignados[0].toLowerCase() === (tarea.asignado_por || '').toLowerCase();
  const puede = !!mio && [tarea.asignado_por, tarea.creada_por].some(c => (c || '').toLowerCase() === mio) && tarea.estado !== 'completada';
  const [alertas, setAlertas] = useState<Alerta[]>([]);
  const [texto, setTexto] = useState('');
  const [programando, setProgramando] = useState(false);
  const [frecuencia, setFrecuencia] = useState<Frecuencia>('una');
  const [desde, setDesde] = useState(local(proximaHora()));
  const [hasta, setHasta] = useState(tarea.plazo ? local(new Date(tarea.plazo)) : '');
  const [laboral, setLaboral] = useState(true);
  const [verTodas, setVerTodas] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const [aviso, setAviso] = useState('');
  const [error, setError] = useState('');

  const cargar = useCallback(() => { alertasApi.listar(tarea.id).then(setAlertas).catch(() => setAlertas([])); }, [tarea.id]);
  useEffect(cargar, [cargar, tarea.estado, tarea.plazo]);

  const programadas = alertas.filter(a => a.estado === 'programada' || a.estado === 'enviando');
  const enviadas = alertas.filter(a => a.estado === 'enviada').reverse();
  const canceladas = alertas.filter(a => a.estado === 'cancelada');
  const hayAutomaticas = programadas.some(a => a.automatica);

  const fechas = useMemo(() => {
    const ya = new Set(programadas.map(a => new Date(a.programada_para).getTime()));
    return expandir(frecuencia, new Date(desde), hasta ? new Date(hasta) : null, laboral).filter(d => !ya.has(d.getTime()));
  }, [frecuencia, desde, hasta, laboral, programadas]);
  const libres = MAX_ALERTAS - programadas.length;

  const hacer = async (fn: () => Promise<string | void>) => {
    setOcupado(true); setError(''); setAviso('');
    try { const m = await fn(); if (m) setAviso(m); cargar(); }
    catch (e) { setError(e instanceof Error && e.message ? e.message : 'No se pudo'); }
    finally { setOcupado(false); }
  };
  const enviarAhora = () => {
    if (!confirm(propia ? '¿Enviarse la alerta ahora?' : '¿Enviar la alerta ahora a todas las personas asignadas?')) return;
    hacer(async () => { const r = await alertasApi.ahora(tarea.id, texto.trim()); setTexto(''); return `Alerta enviada a ${r.destinatarios} ${r.destinatarios === 1 ? 'persona' : 'personas'}`; });
  };
  const programar = () => hacer(async () => {
    await alertasApi.programar(tarea.id, fechas.map(d => d.toISOString()), texto.trim());
    setProgramando(false); setTexto('');
    return fechas.length === 1 ? 'Alerta programada' : `${fechas.length} alertas programadas`;
  });
  const cancelarTodas = () => {
    if (!confirm(`¿Cancelar las ${programadas.length} alertas programadas?`)) return;
    hacer(async () => { for (const a of programadas) await alertasApi.cancelar(tarea.id, a.id).catch(() => undefined); return 'Alertas canceladas'; });
  };

  const fila = (a: Alerta, extra?: React.ReactNode) => (
    <div key={a.id} style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, padding: '3px 0', color: a.estado === 'cancelada' ? '#a19f9d' : '#323130' }}>
      <span style={{ flex: 1 }}>{extra}</span>
      {a.automatica && <span style={{ background: '#eff6fc', color: '#005a9e', borderRadius: 8, padding: '0 6px', fontSize: 11 }}>Automática</span>}
    </div>
  );

  if (!puede && !alertas.length) return null;
  return (
    <div>
      <label style={lbl}>Alertas{propia ? '' : ' a los asignados'}</label>
      {puede && (
        <div style={{ fontSize: 12, color: '#605e5c', marginBottom: 6 }}>
          {propia ? 'Le llegarán a usted por correo y al teléfono.' : 'Les llegan a todas las personas asignadas por correo y al teléfono.'} Las envía el servidor (con hasta 5 minutos de margen), aunque su equipo esté apagado. Si no programa ninguna, el sistema avisa solo: una semana antes, tres días antes y el día del plazo, según cuánto falte.
        </div>
      )}
      {puede && <>
        <textarea value={texto} onChange={e => setTexto(e.target.value)} rows={2} maxLength={1000} style={{ ...inp, resize: 'vertical' }}
          placeholder="Mensaje de la alerta (opcional). Si lo deja vacío: «Recordatorio: la tarea vence el …»" />
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 6 }}>
          <button disabled={ocupado} style={primario} onClick={enviarAhora}>Enviar alerta ahora</button>
          <button disabled={ocupado} style={btn} onClick={() => setProgramando(v => !v)}>Programar alertas…</button>
          {hayAutomaticas && <button disabled={ocupado} style={btn}
            onClick={() => confirm('¿Quitar las alertas automáticas de esta tarea? No se volverán a poner.') && hacer(async () => { await alertasApi.quitarAutomaticas(tarea.id); return 'Alertas automáticas quitadas'; })}>Quitar automáticas</button>}
        </div>
      </>}
      {programando && (
        <div style={{ background: '#faf9f8', borderRadius: 6, padding: '2px 10px 10px', marginTop: 8 }}>
          <label style={lbl}>Repetir</label>
          <select value={frecuencia} onChange={e => setFrecuencia(e.target.value as Frecuencia)} style={inp}>
            {FRECUENCIAS.map(f => <option key={f.valor} value={f.valor}>{f.nombre}</option>)}
          </select>
          <label style={lbl}>{frecuencia === 'una' ? 'Fecha y hora' : 'Desde'}</label>
          <input type="datetime-local" value={desde} onChange={e => setDesde(e.target.value)} style={inp} />
          {frecuencia !== 'una' && <>
            <label style={lbl}>Hasta{tarea.plazo ? ' (por omisión, el plazo de la tarea)' : ''}</label>
            <input type="datetime-local" value={hasta} onChange={e => setHasta(e.target.value)} style={inp} />
            {frecuencia !== 'semana' && <label style={{ display: 'flex', gap: 6, alignItems: 'center', fontSize: 12, marginTop: 8 }}>
              <input type="checkbox" checked={laboral} onChange={e => setLaboral(e.target.checked)} />Solo en horario laboral (lunes a viernes, 08:00 a 17:00)
            </label>}
          </>}
          <div style={{ fontSize: 12, marginTop: 8, color: fechas.length > libres ? '#a4262c' : '#323130' }}>
            {!fechas.length ? (frecuencia !== 'una' && !hasta ? 'Indique hasta cuándo.' : 'No hay horas futuras en ese periodo.')
              : fechas.length > libres ? `Son demasiadas alertas (${fechas.length}). Acorte el periodo o elija una frecuencia menor.`
              : fechas.length === 1 ? `Se programará una alerta el ${fechaHora(fechas[0])}.`
              : `Se programarán ${fechas.length} alertas: la primera el ${fechaHora(fechas[0])} y la última el ${fechaHora(fechas[fechas.length - 1])}.`}
          </div>
          <button disabled={ocupado || !fechas.length || fechas.length > libres} style={{ ...primario, marginTop: 8 }} onClick={programar}>Programar</button>
        </div>
      )}
      {aviso && <div style={{ color: '#107c10', fontSize: 12, marginTop: 6 }}>{aviso}</div>}
      {error && <div style={{ color: '#a4262c', fontSize: 12, marginTop: 6 }}>{error}</div>}

      {programadas.length > 0 && <div style={{ marginTop: 8 }}>
        <div style={{ fontSize: 12, fontWeight: 600 }}>Programadas ({programadas.length})</div>
        {(verTodas ? programadas : programadas.slice(0, VISIBLES)).map(a => fila(a, <>
          {fechaHora(new Date(a.programada_para))}
          {puede && a.estado === 'programada' && <button aria-label="Cancelar" title="Cancelar esta alerta" disabled={ocupado} style={{ ...btn, border: 'none', padding: '0 6px', marginLeft: 4 }}
            onClick={() => hacer(async () => { await alertasApi.cancelar(tarea.id, a.id); return 'Alerta cancelada'; })}>×</button>}
        </>))}
        {programadas.length > VISIBLES && !verTodas && <button style={{ ...btn, border: 'none', color: '#0078d4', padding: 0 }} onClick={() => setVerTodas(true)}>
          y {programadas.length - VISIBLES} más hasta el {fechaHora(new Date(programadas[programadas.length - 1].programada_para))} · Ver todas</button>}
        {puede && programadas.length > 1 && <div><button disabled={ocupado} style={{ ...btn, marginTop: 4, color: '#a4262c' }} onClick={cancelarTodas}>Cancelar todas las programadas</button></div>}
      </div>}
      {enviadas.length > 0 && <div style={{ marginTop: 8 }}>
        <div style={{ fontSize: 12, fontWeight: 600 }}>Enviadas</div>
        {enviadas.slice(0, 5).map(a => fila(a, <>Enviada el {fechaHora(new Date(a.enviada_en || a.programada_para))} a {a.destinatarios} {a.destinatarios === 1 ? 'persona' : 'personas'} · {a.manual ? 'al momento' : 'programada'}</>))}
      </div>}
      {canceladas.length > 0 && <div style={{ marginTop: 8 }}>
        <div style={{ fontSize: 12, fontWeight: 600, color: '#605e5c' }}>Canceladas</div>
        {canceladas.slice(-5).map(a => fila(a, <>Para el {fechaHora(new Date(a.programada_para))} · {motivoLegible(a.motivo)}</>))}
      </div>}
    </div>
  );
}
