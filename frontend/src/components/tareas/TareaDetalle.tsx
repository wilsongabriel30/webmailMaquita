// Panel de detalle: estado, aceptar/rechazar, subtareas (task_steps), comentarios con @menciones, correo enlazado,
// cadena, recurrencia, escalamiento y evidencia al completar (17/12/2026). Quien asignó puede editar plazo/prioridad/asignados y eliminar.
import { useEffect, useRef, useState } from 'react';
import { tareasApi } from './api';
import { EvidenciaTarea, type EvidenciaTareaRef } from './EvidenciaTarea';
import { SelectorPersonas } from './SelectorPersonas';
import { Semaforo } from './TarjetaTarea';
import { Dato, IcoCalendario, IcoClip, IcoRepetir } from './IconosSeguimiento';
import type { Comentario, Tarea } from './tipos';
import { useNombres } from './useNombres';
import { MENSAJE_JORNADA, fueraDeJornada } from './jornada';
import { DURACIONES, textoBloque } from './duracion';
import { ESTADO_NOMBRE, PRIORIDAD_NOMBRE, RECURRENCIAS, fechaCorta, nombreDe } from './tipos';
import { StepsList } from '../tasks/components/StepsList';
import { AdjuntosTarea } from '../tasks/components/AdjuntosTarea';
import { sanitizeHtml } from '../../lib/sanitize';
import { AlertasTarea } from './AlertasTarea';

interface Props { tarea: Tarea; yo: string; onCerrar: () => void; onCambio: (t: Tarea | null) => void }
const btn: React.CSSProperties = { padding: '6px 12px', borderRadius: 4, border: '1px solid #c8c6c4', background: '#fff', cursor: 'pointer', fontSize: 13 };
const primario: React.CSSProperties = { ...btn, background: '#0078d4', color: '#fff', border: 'none', fontWeight: 600 };
const lbl: React.CSSProperties = { fontSize: 12, fontWeight: 600, color: '#605e5c', margin: '12px 0 4px', display: 'block' };
const inp: React.CSSProperties = { width: '100%', border: '1px solid #c8c6c4', borderRadius: 4, padding: '6px 8px', fontSize: 13, boxSizing: 'border-box' };

/** Plazo para el campo «datetime-local»: la hora local del equipo. Al abrir se mostraba un instante en hora UTC. */
function plazoLocal(iso?: string | null): string {
  if (!iso) return '';
  const d = new Date(iso);
  return isNaN(d.getTime()) ? '' : new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

export function TareaDetalle({ tarea, yo, onCerrar, onCambio }: Props) {
  useNombres();
  const mio = yo.toLowerCase();
  const soyAsignado = !!mio && tarea.asignados.some(a => a.toLowerCase() === mio);
  const soyAsignador = !!mio && (tarea.asignado_por || '').toLowerCase() === mio;
  const [comentarios, setComentarios] = useState<Comentario[]>([]);
  const [texto, setTexto] = useState('');
  const [motivo, setMotivo] = useState('');
  const [rechazando, setRechazando] = useState(false);
  const [editando, setEditando] = useState(false);
  const [asignados, setAsignados] = useState<string[]>(tarea.asignados);
  const [conocimiento, setConocimiento] = useState<string[]>(tarea.conocimiento || []);
  const [duracion, setDuracion] = useState<number>(tarea.duracion_min || 60);
  const [plazo, setPlazo] = useState(plazoLocal(tarea.plazo));
  const [prioridad, setPrioridad] = useState(tarea.prioridad);
  const [recurrencia, setRecurrencia] = useState(tarea.recurrencia || '');
  const [escalarA, setEscalarA] = useState<string[]>(tarea.escalar_a ? [tarea.escalar_a] : []);
  const [pideEvidencia, setPideEvidencia] = useState(!!tarea.pide_evidencia);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  // Al completar sin evidencia: se pregunta si quiere adjuntarla (o se exige, si la tarea la pide).
  const [preguntaEvidencia, setPreguntaEvidencia] = useState(false);
  const evidencia = useRef<EvidenciaTareaRef>(null);

  useEffect(() => { tareasApi.comentarios(tarea.id).then(setComentarios).catch(() => setComentarios([])); }, [tarea.id, tarea.comentarios]);
  useEffect(() => { setAsignados(tarea.asignados); setPrioridad(tarea.prioridad); setRecurrencia(tarea.recurrencia || ''); setEscalarA(tarea.escalar_a ? [tarea.escalar_a] : []); setPlazo(plazoLocal(tarea.plazo)); setPideEvidencia(!!tarea.pide_evidencia); setPreguntaEvidencia(false); }, [tarea]);

  const ejecutar = async (fn: () => Promise<Tarea | void>) => {
    setOcupado(true); setError('');
    try { const t = await fn(); if (t) onCambio(t); window.dispatchEvent(new CustomEvent('refresh-tareas')); }
    catch (e) { setError(e instanceof Error && e.message ? e.message : 'No se pudo'); }
    finally { setOcupado(false); }
  };
  const comentar = () => ejecutar(async () => { await tareasApi.comentar(tarea.id, texto); setTexto(''); setComentarios(await tareasApi.comentarios(tarea.id)); });
  const guardarEdicion = () => ejecutar(async () => {
    if (plazo && fueraDeJornada(plazo)) throw new Error(MENSAJE_JORNADA);
    const t = await tareasApi.editar(tarea.id, { asignados, conocimiento, duracion_min: duracion, plazo: plazo ? new Date(plazo).toISOString() : null, quitar_plazo: !plazo, prioridad,
      recurrencia: recurrencia || null, quitar_recurrencia: !recurrencia, escalar_a: escalarA[0] || '', pide_evidencia: pideEvidencia });
    setEditando(false); return t;
  });
  // Borrar es para siempre (con historial y comentarios): si solo estorba, mejor quitarla del tablero (se archiva).
  const eliminar = () => { if (!confirm(tarea.estado === 'completada'
    ? '¿Eliminarla para siempre, con su historial y comentarios? Para que solo deje de verse, usa «Quitar del tablero»: se archiva sin borrarse.'
    : '¿Eliminar esta tarea para todos? Se borra con su historial y comentarios, y no se puede deshacer.')) return; ejecutar(async () => { await tareasApi.eliminar(tarea.id); onCambio(null); onCerrar(); }); };
  const sinEvidencia = (tarea.evidencias || 0) === 0;
  // Quien la recibió y no entregó evidencia: si la tarea la pide, primero la evidencia; si no, se le ofrece.
  const completar = () => {
    if (soyAsignado && sinEvidencia && !preguntaEvidencia) { setPreguntaEvidencia(true); return; }
    setPreguntaEvidencia(false);
    ejecutar(() => tareasApi.completar(tarea.id));
  };
  const irAEvidencia = () => { setPreguntaEvidencia(false); evidencia.current?.enfocar(); };
  const recargar = () => ejecutar(() => tareasApi.obtener(tarea.id));
  const abrirCorreo = () => { if (tarea.correo) window.location.href = `/webmail/?folder=${encodeURIComponent(tarea.correo.folder)}&uid=${tarea.correo.uid}`; };

  // En el celular el detalle ocupa toda la pantalla; si no, quedaba cortado junto a la lista (16/12/2026).
  const movil = typeof window !== 'undefined' && window.innerWidth < 768;
  return (
    <div style={{ width: 400, minWidth: 340, background: '#fff', borderLeft: '1px solid #edebe9', height: '100%', overflowY: 'auto', padding: 16, fontFamily: "'Segoe UI', system-ui, sans-serif", boxSizing: 'border-box',
      ...(movil ? { position: 'fixed', inset: 0, width: '100%', minWidth: 0, height: '100%', zIndex: 1000, borderLeft: 'none' } : {}) }}>
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 8 }}>
        <h3 style={{ margin: 0, fontSize: 17, flex: 1, textDecoration: tarea.estado === 'completada' ? 'line-through' : 'none' }}>{tarea.titulo}</h3>
        <button onClick={onCerrar} aria-label="Cerrar" style={{ ...btn, border: 'none', fontSize: 18, lineHeight: 1 }}>×</button>
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, fontSize: 12, color: '#605e5c', marginTop: 8 }}>
        <Semaforo tarea={tarea} /><Dato icono={<IcoCalendario />}>{fechaCorta(tarea.plazo)}</Dato><span>{PRIORIDAD_NOMBRE[tarea.prioridad]}</span>
        <span style={{ background: '#f3f2f1', borderRadius: 10, padding: '1px 7px' }}>{ESTADO_NOMBRE[tarea.estado]}</span>
        {tarea.recurrencia && <Dato icono={<IcoRepetir />}>{RECURRENCIAS.find(r => r.valor === tarea.recurrencia)?.nombre}</Dato>}
        {tarea.pide_evidencia && <span style={{ color: sinEvidencia && tarea.estado !== 'completada' ? '#ca5010' : '#107c10' }}>{sinEvidencia ? 'Pide evidencia' : 'Con evidencia'}</span>}
      </div>
      <div style={{ fontSize: 13, marginTop: 8 }}><b>Asignada a:</b> {tarea.asignados.map(nombreDe).join(', ')} · <b>por:</b> {nombreDe(tarea.asignado_por)}{tarea.creada_por && <> · <b>creada por:</b> {nombreDe(tarea.creada_por)}</>}{tarea.estado === 'completada' && tarea.completada_por && <> · <b>completada por:</b> {nombreDe(tarea.completada_por)}{tarea.asignados.includes(tarea.completada_por) ? '' : ' (no la persona asignada)'}</>}{(tarea.conocimiento || []).length > 0 && <> · <b>en conocimiento:</b> {(tarea.conocimiento || []).map(nombreDe).join(', ')}</>}</div>
      {tarea.aceptacion === 'aceptada' && <div style={{ fontSize: 12, color: '#107c10', marginTop: 4 }}>Aceptada por el asignado</div>}
      {tarea.aceptacion === 'rechazada' && <div style={{ fontSize: 12, color: '#a4262c', marginTop: 4 }}>Rechazada: {tarea.motivo_rechazo || 'sin motivo'}</div>}
      {tarea.escalado_en && <div style={{ fontSize: 12, color: '#a4262c', marginTop: 4 }}>Escalada al jefe el {fechaCorta(tarea.escalado_en)}</div>}
      {tarea.estado === 'espera' && <div style={{ fontSize: 12, color: '#605e5c', marginTop: 4 }}>En espera: empieza cuando se complete la tarea anterior de la cadena.</div>}
      {tarea.activa_tarea_id && <div style={{ fontSize: 12, color: '#605e5c', marginTop: 4 }}>Al completarse activa la siguiente tarea de la cadena.</div>}
      {tarea.descripcion && <div style={{ fontSize: 13, marginTop: 10, whiteSpace: 'pre-wrap', color: '#323130' }} dangerouslySetInnerHTML={{ __html: sanitizeHtml(tarea.descripcion) }} />}
      {tarea.correo && <button onClick={abrirCorreo} style={{ ...btn, marginTop: 8, display: 'inline-flex', alignItems: 'center', gap: 6 }}><IcoClip />Abrir el correo «{tarea.correo.subject || 'sin asunto'}»</button>}

      {/* Acciones */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 14 }}>
        {soyAsignado && tarea.aceptacion !== 'aceptada' && tarea.estado !== 'completada' && tarea.estado !== 'espera' && <>
          {/* Aceptación implícita (fase 4): empezarla o completarla ya es aceptarla; rechazar sigue a mano. */}
          <button disabled={ocupado} style={primario} title="La pone «En curso» y cuenta como aceptarla" onClick={() => ejecutar(() => tareasApi.aceptar(tarea.id))}>Empezar</button>
          <button disabled={ocupado} style={btn} onClick={() => setRechazando(v => !v)}>Rechazar…</button>
        </>}
        {tarea.estado !== 'completada' && tarea.estado !== 'espera' && (soyAsignado || soyAsignador) && <>
          {tarea.estado !== 'en_curso' && <button disabled={ocupado} style={btn} onClick={() => ejecutar(() => tareasApi.estado(tarea.id, 'en_curso'))}>En curso</button>}
          <button disabled={ocupado} style={{ ...primario, background: '#107c10' }} onClick={completar}>Completar</button>
        </>}
        {tarea.estado === 'completada' && (soyAsignado || soyAsignador) && <button disabled={ocupado} style={btn} onClick={() => ejecutar(() => tareasApi.estado(tarea.id, 'pendiente'))}>Reabrir</button>}
        {soyAsignador && <button style={btn} onClick={() => setEditando(v => !v)}>Editar</button>}
        {soyAsignador && <button style={{ ...btn, color: '#a4262c' }} onClick={eliminar}>Eliminar</button>}
      </div>
      {preguntaEvidencia && (
        <div role="alert" style={{ background: tarea.pide_evidencia ? '#fff4ce' : '#eff6fc', borderRadius: 6, padding: '8px 10px', marginTop: 8, fontSize: 13 }}>
          {tarea.pide_evidencia
            ? <>Esta tarea pide evidencia. Antes de completarla sube un archivo, elige un correo o pon un enlace del Drive.
                <div style={{ marginTop: 6 }}><button style={primario} onClick={irAEvidencia}>Adjuntar evidencia</button></div></>
            : <>¿Quieres adjuntar evidencia (un reporte, un correo o un enlace del Drive)?
                <div style={{ display: 'flex', gap: 6, marginTop: 6 }}>
                  <button style={primario} onClick={irAEvidencia}>Adjuntar evidencia</button>
                  <button disabled={ocupado} style={btn} onClick={completar}>Completar sin evidencia</button>
                </div></>}
        </div>
      )}
      {rechazando && (
        <div style={{ marginTop: 8 }}>
          <input value={motivo} onChange={e => setMotivo(e.target.value)} placeholder="Motivo del rechazo" style={inp} />
          <button disabled={ocupado} style={{ ...btn, marginTop: 6, color: '#a4262c' }} onClick={() => ejecutar(async () => { const t = await tareasApi.rechazar(tarea.id, motivo); setRechazando(false); return t; })}>Confirmar rechazo</button>
        </div>
      )}
      {editando && (
        <div style={{ background: '#faf9f8', borderRadius: 6, padding: '4px 12px 12px', marginTop: 10 }}>
          <label style={lbl}>Asignar a</label><SelectorPersonas valor={asignados} onChange={setAsignados} />
          <label style={lbl}>En conocimiento</label><SelectorPersonas valor={conocimiento} onChange={setConocimiento} />
          <label style={lbl}>Tiempo estimado</label>
          <select value={duracion} onChange={e => setDuracion(Number(e.target.value))} style={{ fontSize: 13, padding: '4px 6px' }} aria-label="Tiempo estimado">
            {DURACIONES.map(([m, tx]) => <option key={m} value={m}>{tx}</option>)}
          </select>
          <label style={lbl}>Plazo</label><input type="datetime-local" value={plazo} onChange={e => setPlazo(e.target.value)} style={inp} />
          <label style={lbl}>Prioridad</label>
          <select value={prioridad} onChange={e => setPrioridad(e.target.value as Tarea['prioridad'])} style={inp}>{Object.entries(PRIORIDAD_NOMBRE).map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select>
          <label style={lbl}>Repetir</label>
          <select value={recurrencia} onChange={e => setRecurrencia(e.target.value)} style={inp}>{RECURRENCIAS.map(r => <option key={r.valor} value={r.valor}>{r.nombre}</option>)}</select>
          <label style={lbl}>Jefe para escalamiento</label><SelectorPersonas valor={escalarA} onChange={setEscalarA} multiple={false} placeholder="Opcional" />
          <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, marginTop: 10 }}>
            <input type="checkbox" checked={pideEvidencia} onChange={e => setPideEvidencia(e.target.checked)} />Pide evidencia al completarla
          </label>
          <button disabled={ocupado} style={{ ...primario, marginTop: 10 }} onClick={guardarEdicion}>Guardar cambios</button>
        </div>
      )}
      {error && <div style={{ color: '#a4262c', fontSize: 13, marginTop: 8 }}>{error}</div>}

      <AlertasTarea tarea={tarea} yo={yo} />

      {tarea.plazo && tarea.estado !== 'completada' && (
        <div style={{ fontSize: 12, color: '#605e5c', marginTop: 8 }}>
          📅 Bloque en la «Agenda de tareas»: <b>{textoBloque(tarea.plazo, tarea.duracion_min, tarea.inicio_plan)}</b>
          {' '}· se puede mover desde el calendario
        </div>)}
      <label style={lbl}>Archivos de apoyo</label>
      <AdjuntosTarea cardId={tarea.id} onCambio={() => {}} puedeQuitar={soyAsignador} puedeAgregar={soyAsignado || soyAsignador} />
      <EvidenciaTarea ref={evidencia} tarea={tarea} yo={yo} onCambio={recargar} />

      <label style={lbl}>Subtareas</label>
      <StepsList cardId={tarea.id} soloLectura={!soyAsignado && !soyAsignador} puedeQuitar={soyAsignador} />

      <label style={lbl}>Comentarios ({comentarios.length})</label>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        {comentarios.map(c => (
          <div key={c.id} style={{ background: '#f3f2f1', borderRadius: 6, padding: '6px 10px', fontSize: 13 }}>
            <div style={{ fontSize: 11, color: '#605e5c' }}><b>{nombreDe(c.autor)}</b> · {fechaCorta(c.creado_en)}</div>
            <div style={{ whiteSpace: 'pre-wrap' }}>{c.texto}</div>
          </div>
        ))}
      </div>
      <textarea value={texto} onChange={e => setTexto(e.target.value)} rows={2} placeholder="Escribe un comentario. Menciona con @correo para avisar a alguien." style={{ ...inp, marginTop: 8, resize: 'vertical' }}
        onKeyDown={e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && texto.trim()) comentar(); }} />
      <button disabled={ocupado || !texto.trim()} style={{ ...primario, marginTop: 6 }} onClick={comentar}>Comentar</button>
    </div>
  );
}
