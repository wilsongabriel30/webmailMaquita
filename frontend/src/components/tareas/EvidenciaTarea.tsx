// Evidencia de una tarea con seguimiento (17/12/2026): quien la recibe entrega un archivo pequeño, un correo de su
// buzón (se guarda una copia) o un enlace del Drive Maquita. Lo grande va al Drive: el servidor de correo no guarda
// archivos pesados. La ven y la descargan quienes participan en la tarea.
import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react';
import { SelectorCorreoAdjunto } from '../compose/SelectorCorreoAdjunto';
import { tareasApi } from './api';
import type { Evidencia, Tarea } from './tipos';
import { fechaCorta, nombreDe } from './tipos';

const MAX_MB = 10;
const btn: React.CSSProperties = { padding: '5px 10px', borderRadius: 4, border: '1px solid #c8c6c4', background: '#fff', cursor: 'pointer', fontSize: 12 };
const inp: React.CSSProperties = { width: '100%', border: '1px solid #c8c6c4', borderRadius: 4, padding: '6px 8px', fontSize: 13, boxSizing: 'border-box' };

function tamano(bytes?: number | null): string {
  if (!bytes) return '';
  if (bytes < 1024 * 1024) return ` · ${Math.max(1, Math.round(bytes / 1024))} KB`;
  return ` · ${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

async function explicar(res: Response): Promise<string> {
  try {
    const d = (await res.json()).detail;
    if (typeof d === 'string') return d;
    if (d?.reason) return d.reason;
    if (d?.attachment_blocked) return 'El análisis de seguridad bloqueó el archivo.';
  } catch { /* respuesta sin JSON */ }
  return res.status === 413 ? `Pesa más de ${MAX_MB} MB: súbelo al Drive Maquita y pon aquí el enlace.` : `No se pudo subir (HTTP ${res.status}).`;
}

const ETIQUETA: Record<Evidencia['tipo'], string> = { archivo: 'Archivo', correo: 'Correo', enlace: 'Enlace' };

export interface EvidenciaTareaRef { enfocar: () => void }
interface Props { tarea: Tarea; yo: string; onCambio: () => void }

export const EvidenciaTarea = forwardRef<EvidenciaTareaRef, Props>(function EvidenciaTarea({ tarea, yo, onCambio }, ref) {
  const [lista, setLista] = useState<Evidencia[]>([]);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  const [enlace, setEnlace] = useState<{ url: string; titulo: string } | null>(null);
  const [eligiendoCorreo, setEligiendoCorreo] = useState(false);
  const entrada = useRef<HTMLInputElement>(null);
  const caja = useRef<HTMLDivElement>(null);
  const completada = tarea.estado === 'completada';
  const participa = [...tarea.asignados, tarea.asignado_por].some(c => c.toLowerCase() === yo.toLowerCase());

  useImperativeHandle(ref, () => ({ enfocar: () => caja.current?.scrollIntoView({ behavior: 'smooth', block: 'center' }) }));

  useEffect(() => {
    let vigente = true;
    tareasApi.evidencias(tarea.id).then(l => { if (vigente) { setLista(l); setError(''); } })
      .catch(() => { if (vigente) setError('No se pudo cargar la evidencia.'); });
    return () => { vigente = false; };
  }, [tarea.id, tarea.evidencias]);

  const hecho = (nueva?: Evidencia) => { if (nueva) setLista(p => [...p, nueva]); onCambio(); };

  const ejecutar = async (fn: () => Promise<Evidencia | void>) => {
    setOcupado(true); setError('');
    try { const n = await fn(); if (n) hecho(n); }
    catch (e) { setError(e instanceof Error && e.message ? e.message : 'No se pudo guardar la evidencia.'); }
    finally { setOcupado(false); }
  };

  const subir = async (archivos: FileList | null) => {
    if (!archivos?.length) return;
    setOcupado(true); setError('');
    for (const archivo of Array.from(archivos)) {
      if (archivo.size > MAX_MB * 1024 * 1024) { setError(`«${archivo.name}» pesa más de ${MAX_MB} MB: súbelo al Drive Maquita y pon aquí el enlace.`); continue; }
      const datos = new FormData();
      datos.append('archivo', archivo);
      try {
        const res = await fetch(`/api/tareas/${tarea.id}/evidencias/archivo`, { method: 'POST', body: datos, credentials: 'include' });
        if (!res.ok) { setError(`«${archivo.name}»: ${await explicar(res)}`); continue; }
        hecho(await res.json());
      } catch { setError(`«${archivo.name}»: no se pudo subir. Revisa la conexión.`); }
    }
    setOcupado(false);
    if (entrada.current) entrada.current.value = '';
  };

  const quitar = (ev: Evidencia) => {
    if (!confirm(`¿Quitar «${ev.titulo}» de la evidencia?`)) return;
    ejecutar(async () => { await tareasApi.quitarEvidencia(tarea.id, ev.id); setLista(p => p.filter(x => x.id !== ev.id)); onCambio(); });
  };

  const falta = tarea.pide_evidencia && lista.length === 0 && !completada;

  return (
    <div ref={caja} style={{ marginTop: 4 }}>
      <div style={{ fontSize: 12, fontWeight: 600, color: '#605e5c', margin: '12px 0 4px' }}>
        Evidencia{lista.length ? ` (${lista.length})` : ''}{tarea.pide_evidencia && <span style={{ fontWeight: 400, color: falta ? '#ca5010' : '#107c10' }}> · {falta ? 'se pide al completarla' : 'pedida'}</span>}
      </div>
      {lista.length === 0 && <div style={{ fontSize: 12, color: '#605e5c' }}>{tarea.pide_evidencia ? 'Esta tarea pide evidencia: un reporte, un correo enviado o un enlace del Drive.' : 'Sin evidencia. Si aplica, adjunta un reporte, un correo o un enlace del Drive.'}</div>}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        {lista.map(ev => (
          <div key={ev.id} style={{ background: '#f3f2f1', borderRadius: 6, padding: '6px 10px', fontSize: 13 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <span style={{ fontSize: 11, background: '#fff', borderRadius: 8, padding: '0 6px', color: '#605e5c' }}>{ETIQUETA[ev.tipo]}</span>
              {ev.tipo === 'enlace' && ev.url
                ? <a href={ev.url} target="_blank" rel="noopener noreferrer" style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: '#0078d4' }} title={ev.url}>{ev.titulo}</a>
                : <a href={`/api/tareas/${tarea.id}/evidencias/${ev.id}/descargar`} download style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: '#0078d4' }}
                    title={ev.tipo === 'correo' ? 'Descargar la copia del correo (.eml)' : 'Descargar'}>{ev.titulo}</a>}
              {ev.subido_por.toLowerCase() === yo.toLowerCase() && !completada &&
                <button type="button" onClick={() => quitar(ev)} disabled={ocupado} aria-label={`Quitar ${ev.titulo}`} style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#a4262c', fontSize: 15, lineHeight: 1 }}>×</button>}
            </div>
            {ev.tipo === 'correo' && ev.correo && <div style={{ fontSize: 11, color: '#605e5c', marginTop: 2 }}>Para: {ev.correo.para || '—'}{ev.correo.fecha ? ` · ${fechaCorta(ev.correo.fecha)}` : ''}</div>}
            <div style={{ fontSize: 11, color: '#605e5c', marginTop: 2 }}>{nombreDe(ev.subido_por)} · {fechaCorta(ev.creado_en)}{tamano(ev.tamano)}</div>
          </div>
        ))}
      </div>

      {participa && !completada && <>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 8 }}>
          <button type="button" style={btn} disabled={ocupado} onClick={() => entrada.current?.click()} title={`Hasta ${MAX_MB} MB por archivo`}>Subir archivo</button>
          <button type="button" style={btn} disabled={ocupado} onClick={() => setEligiendoCorreo(true)}>Elegir un correo</button>
          <button type="button" style={btn} disabled={ocupado} onClick={() => setEnlace(e => e ? null : { url: '', titulo: '' })}>Enlace del Drive</button>
          <input ref={entrada} type="file" multiple hidden onChange={e => subir(e.target.files)} />
        </div>
        <div style={{ fontSize: 11, color: '#8a8886', marginTop: 4 }}>Archivos de hasta {MAX_MB} MB. Si pesa más, súbelo al Drive Maquita y pega aquí el enlace.</div>
        {enlace && (
          <div style={{ background: '#faf9f8', borderRadius: 6, padding: 8, marginTop: 6, display: 'flex', flexDirection: 'column', gap: 6 }}>
            <input value={enlace.url} onChange={e => setEnlace({ ...enlace, url: e.target.value })} placeholder="https://datos.maquita.com.ec/…" aria-label="Enlace del Drive" style={inp} autoFocus />
            <input value={enlace.titulo} onChange={e => setEnlace({ ...enlace, titulo: e.target.value })} placeholder="Nombre (opcional), p. ej. «Reporte de noviembre»" aria-label="Nombre del enlace" style={inp} />
            <div style={{ display: 'flex', gap: 6 }}>
              <button type="button" style={{ ...btn, background: '#0078d4', color: '#fff', border: 'none' }} disabled={ocupado || !enlace.url.trim()}
                onClick={() => ejecutar(async () => { const n = await tareasApi.evidenciaEnlace(tarea.id, enlace.url.trim(), enlace.titulo.trim()); setEnlace(null); return n; })}>Guardar enlace</button>
              <button type="button" style={btn} onClick={() => setEnlace(null)}>Cancelar</button>
            </div>
          </div>
        )}
      </>}
      {error && <div style={{ color: '#a4262c', fontSize: 12, marginTop: 6 }}>{error}</div>}
      {eligiendoCorreo && (
        <SelectorCorreoAdjunto unoSolo carpetaInicial="Sent" titulo="Elegir un correo como evidencia" textoBoton="Usar como evidencia"
          ayuda={`Se guarda una copia del correo en la tarea para que quien la asignó pueda verla. Hasta ${MAX_MB} MB con sus adjuntos.`}
          onCerrar={() => setEligiendoCorreo(false)}
          onElegir={c => { if (c[0]) ejecutar(() => tareasApi.evidenciaCorreo(tarea.id, c[0].folder, c[0].uid)); }} />
      )}
    </div>
  );
});
