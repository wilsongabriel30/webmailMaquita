import { ROTULO_SIGUIENTE, guardarTamano, leerTamano, siguienteTamano, type TamanoVista } from '../../lib/tamanoVistaPrevia';
import { abrirAdjuntoEnPestana, rotuloAparte, seAbreEnPestana } from '../../lib/abrirAdjuntoEnPestana';
import { useState, useEffect, useCallback, useRef } from 'react';
import { imprimirAdjunto } from './imprimirAdjunto';
import { showToast } from '../common/Toast';
import VistaPreviaCorreo from './VistaPreviaCorreo';
import { BotonFirmarPdf } from './firma/BotonFirmarPdf';
import { DialogoFirmarPdf } from './firma/DialogoFirmarPdf';

interface AttachmentInfo {
  filename: string;
  content_type: string;
  size: number;
  part_number: string;
}

interface AttachmentPreviewProps {
  open: boolean;
  onClose: () => void;
  folder: string;
  uid: number;
  attachment: AttachmentInfo;
  allAttachments?: AttachmentInfo[];
  currentIndex?: number;
  onNavigate?: (index: number) => void;
  /** Firmar PDF (09/11/2026): qué hacer con el PDF firmado además de descargarlo. */
  onResponderCon?: (archivo: File) => void;
  onReenviarCon?: (archivo: File) => void;
}

// Archivos de texto que suelen llegar como application/octet-stream (12/10/2026).
const TEXT_EXTS = new Set(['txt', 'md', 'markdown', 'log', 'json', 'xml', 'yml', 'yaml', 'ini', 'conf', 'cfg', 'sql', 'tsv']);

function getPreviewType(ct: string, filename: string = ''): 'image' | 'pdf' | 'text' | 'office' | 'email' | 'unsupported' {
  const ext = filename.split('.').pop()?.toLowerCase() || '';
  // Un .eml se abre como correo, no como texto crudo (12/10/2026).
  if (ct === 'message/rfc822' || ext === 'eml') return 'email';
  if (ct.startsWith('image/')) return 'image';
  // Verificar PDF por MIME o por extensión (.pdf) — muchos servidores envían
  // adjuntos PDF como application/octet-stream en vez de application/pdf.
  if (ct === 'application/pdf' || ext === 'pdf') return 'pdf';
  if (ct.startsWith('text/') || TEXT_EXTS.has(ext)) return 'text';
  const officeExts = new Set(['docx','doc','odt','rtf','xlsx','xls','ods','csv','pptx','ppt','odp','xlsm','docm','pptm']);
  if (officeExts.has(ext)) return 'office';
  const officeMimes = new Set([
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    'application/msword', 'application/vnd.ms-excel', 'application/vnd.ms-powerpoint',
  ]);
  if (officeMimes.has(ct)) return 'office';
  return 'unsupported';
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1048576) return (bytes / 1024).toFixed(1) + ' KB';
  return (bytes / 1048576).toFixed(1) + ' MB';
}

// Imágenes pesadas: el visor pide una versión ajustada a la pantalla; el original solo al descargar (14/12/2026).
function urlImagenVisor(folder: string, uid: number, partNumber: string, filename: string): string {
  const ancho = Math.min(2400, Math.max(800, Math.round(window.innerWidth * (window.devicePixelRatio || 1))));
  return '/api/mail/preview/' + encodeURIComponent(folder) + '/' + uid + '/' + partNumber + '/' + encodeURIComponent(filename) + '?ancho=' + ancho;
}

function buildUrl(folder: string, uid: number, partNumber: string, filename: string): string {
  return '/api/mail/attachment/' + encodeURIComponent(folder) + '/' + uid + '/' + partNumber + '/' + encodeURIComponent(filename);
}

export function AttachmentPreview({
  open, onClose, folder, uid, attachment, allAttachments, currentIndex, onNavigate,
  onResponderCon, onReenviarCon,
}: AttachmentPreviewProps) {
  const [loading, setLoading] = useState(true);
  // Diálogo «Firmar este PDF» (09/11/2026); mientras está abierto, las teclas del visor no actúan.
  const [firmaAbierta, setFirmaAbierta] = useState(false);
  const [error, setError] = useState(false);
  const [textContent, setTextContent] = useState('');
  const modalRef = useRef<HTMLDivElement>(null);

  // Compute derived values safely (handle null attachment)
  const type = attachment ? getPreviewType(attachment.content_type, attachment.filename) : 'unsupported';
  // Tamaño elegido por la persona: ventana, al lado del correo o pantalla completa.
  const [tamano, setTamano] = useState<TamanoVista>(leerTamano);
  const cambiarTamano = () => { const s = siguienteTamano(tamano); setTamano(s); guardarTamano(s); };
  const altoVisor = tamano === 'ventana' ? 'h-[70vh]' : 'h-[calc(100vh-150px)]';
  const url = attachment ? buildUrl(folder, uid, attachment.part_number, attachment.filename) : '';
  // Si la versión reducida falla, se vuelve al original.
  const [sinReducir, setSinReducir] = useState(false);
  const urlImagen = attachment && !sinReducir && attachment.size > 200 * 1024
    ? urlImagenVisor(folder, uid, attachment.part_number, attachment.filename) : url;
  const hasNav = allAttachments && allAttachments.length > 1 && onNavigate != null;
  const total = allAttachments?.length || 1;
  const idx = currentIndex ?? 0;

  useEffect(() => {
    if (!open || !attachment || type !== 'text') return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- carga del texto al abrir (patrón previo)
    setLoading(true);
    setError(false);
    fetch(url, { credentials: 'include' })
      .then((r) => { if (!r.ok) throw new Error(); return r.text(); })
      .then((t) => { setTextContent(t); setLoading(false); })
      .catch(() => { setError(true); setLoading(false); });
  }, [open, url, type, attachment]);

  useEffect(() => {
    if (!attachment) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reinicio del estado al cambiar de adjunto (patrón previo)
    if (type !== 'text' && type !== 'office') { setLoading(true); setError(false); }
  }, [attachment?.part_number, type]);

  // Convert Office files to PDF via OnlyOffice for preview
  // OnlyOffice editor state (no PDF conversion needed)
  const ooEditorRef = useRef<HTMLDivElement>(null);
  const pdfRef = useRef<HTMLIFrameElement>(null);
  const [imprimiendo, setImprimiendo] = useState(false);
  const imprimir = async () => {
    if (!attachment || imprimiendo) return;
    setImprimiendo(true);
    try {
      const r = await imprimirAdjunto({ tipo: type, url, filename: attachment.filename, folder, uid, partNumber: attachment.part_number, marcoPdf: pdfRef.current, texto: textContent });
      if (r === 'no-soportado') showToast('Este tipo de archivo no se puede imprimir desde aquí: descárgalo e imprímelo');
    } catch {
      showToast('No se pudo preparar el documento para imprimir; descárgalo e imprímelo');
    } finally {
      setTimeout(() => setImprimiendo(false), 1500);
    }
  };
  useEffect(() => {
    if (!open || !attachment || type !== 'office') return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- carga del texto al abrir (patrón previo)
    setLoading(true);
    setError(false);
    // cleared;
    // Get OnlyOffice editor config from backend
    fetch('/api/mail/office-editor-config', {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        folder,
        uid,
        part_number: attachment.part_number,
        filename: attachment.filename,
      }),
    })
      .then(r => { if (!r.ok) throw new Error('Config failed'); return r.json(); })
      .then(config => {
        // Load OnlyOffice API script dynamically
        const scriptId = 'onlyoffice-api-script';
        let script = document.getElementById(scriptId) as HTMLScriptElement | null;
        const initEditor = () => {
          // Set loading=false FIRST so the div ref gets mounted by React,
          // then initialize OnlyOffice in the next tick.
          setLoading(false);
          setTimeout(() => {
            // eslint-disable-next-line @typescript-eslint/no-explicit-any -- DocsAPI lo inyecta el script de OnlyOffice
            if (ooEditorRef.current && (window as any).DocsAPI) {
              ooEditorRef.current.innerHTML = '';
              config.type = 'embedded';
              config.width = '100%';
              config.height = '100%';
              // eslint-disable-next-line @typescript-eslint/no-explicit-any -- DocsAPI lo inyecta el script de OnlyOffice
              new (window as any).DocsAPI.DocEditor("oo-editor-placeholder", config);
            } else {
              setError(true);
            }
          }, 100);
        };
        if (!script) {
          script = document.createElement('script');
          script.id = scriptId;
          script.src = '/onlyoffice/web-apps/apps/api/documents/api.js';
          script.onload = initEditor;
          document.head.appendChild(script);
        } else {
          initEditor();
        }
      })
      .catch(() => { setError(true); setLoading(false); });
  }, [open, attachment?.part_number, type, folder, uid]);

  const onKeyDown = useCallback((e: KeyboardEvent) => {
    if (!open || !attachment || firmaAbierta) return;
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); onClose(); }
    if (e.key === 'ArrowLeft' && hasNav) { e.preventDefault(); onNavigate!((idx - 1 + total) % total); }
    if (e.key === 'ArrowRight' && hasNav) { e.preventDefault(); onNavigate!((idx + 1) % total); }
    if (e.key === 'd' || e.key === 'D') {
      if (document.activeElement?.tagName === 'INPUT' || document.activeElement?.tagName === 'TEXTAREA') return;
      e.preventDefault();
      const a = document.createElement('a');
      a.href = url; a.download = attachment.filename; document.body.appendChild(a); a.click(); a.remove();
    }
  }, [open, onClose, hasNav, onNavigate, idx, total, url, attachment, firmaAbierta]);

  useEffect(() => {
    // captura: el Escape del visor no debe cerrar también el mensaje de fondo
    window.addEventListener('keydown', onKeyDown, true);
    return () => window.removeEventListener('keydown', onKeyDown, true);
  }, [onKeyDown]);

  useEffect(() => {
    if (open) modalRef.current?.focus();
  }, [open]);


  const alFallarCorreo = useCallback(() => setError(true), []);

  // Early returns AFTER all hooks (React rules of hooks)
  if (!attachment) return null;
  if (!open) return null;

  return (
    <div
      className={tamano === 'lado'
        ? 'fixed inset-y-0 right-0 z-[100] flex pointer-events-none'
        : 'fixed inset-0 z-[100] flex items-center justify-center bg-black/50 dark:bg-black/70'}
      onClick={tamano === 'lado' ? undefined : onClose}
    >
      <div
        ref={modalRef}
        tabIndex={-1}
        className={`bg-white dark:bg-[#2d2d2d] rounded-lg shadow-2xl flex flex-col overflow-hidden outline-none ${tamano === 'lado' ? 'pointer-events-auto w-[50vw] min-w-[420px] h-full !rounded-none border-l border-[#c8c6c4]' : tamano === 'completa' ? 'w-screen h-screen !rounded-none' : type === 'office' ? 'w-[96vw] max-w-[1400px] h-[94vh]' : 'w-[90vw] max-w-[900px] max-h-[90vh]'}`}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-3 border-b border-[#edebe9] dark:border-[#444]">
          <div className="flex items-center gap-2 min-w-0 flex-1">
            <svg className="w-5 h-5 flex-shrink-0 text-[#605e5c] dark:text-[#aaa]" fill="none" stroke="currentColor" strokeWidth={1.5} viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m2.25 0H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z" />
            </svg>
            <span className="text-[14px] font-medium text-[#323130] dark:text-[#e0e0e0] truncate">
              {attachment.filename}
            </span>
            {/* En el celular no cabe junto a Firmar / Imprimir / Descargar (09/11/2026) */}
            <span className="hidden sm:inline text-[12px] text-[#605e5c] dark:text-[#999] ml-2 flex-shrink-0">
              {formatSize(attachment.size)}
            </span>
          </div>
          <div className="flex items-center gap-2 ml-3">
            {type === 'pdf' && <BotonFirmarPdf onClick={() => setFirmaAbierta(true)} />}
            {(type === 'pdf' || type === 'image' || type === 'text' || type === 'office') && (
              <button
                onClick={imprimir}
                disabled={imprimiendo}
                title="Imprimir el documento tal cual (no la página)"
                className="flex items-center gap-1 px-3 py-1.5 text-[13px] text-[#0078d4] hover:bg-[#f3f2f1] dark:hover:bg-[#383838] rounded disabled:opacity-60"
              >
                <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={1.5} viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M6.72 13.829c-.24.03-.48.062-.72.096m.72-.096a42.415 42.415 0 0110.56 0m-10.56 0L6.34 18m10.94-4.171c.24.03.48.062.72.096m-.72-.096L17.66 18m0 0l.229 2.523a1.125 1.125 0 01-1.12 1.227H7.231c-.662 0-1.18-.568-1.12-1.227L6.34 18m11.318 0h1.091A2.25 2.25 0 0021 15.75V9.456c0-1.081-.768-2.015-1.837-2.175a48.055 48.055 0 00-1.913-.247M6.34 18H5.25A2.25 2.25 0 013 15.75V9.456c0-1.081.768-2.015 1.837-2.175a48.041 48.041 0 011.913-.247m10.5 0a48.536 48.536 0 00-10.5 0m10.5 0V3.375c0-.621-.504-1.125-1.125-1.125h-8.25c-.621 0-1.125.504-1.125 1.125v3.659M18 10.5h.008v.008H18V10.5zm-3 0h.008v.008H15V10.5z" />
                </svg>
                <span className="hidden sm:inline">{imprimiendo ? 'Preparando…' : 'Imprimir'}</span>
              </button>
            )}
            <button
              type="button"
              onClick={cambiarTamano}
              title="Cambiar el tamaño de esta vista: ventana, al lado del correo o pantalla completa"
              aria-label={ROTULO_SIGUIENTE[tamano]}
              className="flex items-center gap-1 px-3 py-1.5 text-[13px] text-[#0078d4] hover:bg-[#f3f2f1] dark:hover:bg-[#383838] rounded"
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={1.5} viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M3.75 3.75v4.5m0-4.5h4.5m-4.5 0L9 9M3.75 20.25v-4.5m0 4.5h4.5m-4.5 0L9 15M20.25 3.75h-4.5m4.5 0v4.5m0-4.5L15 9m5.25 11.25h-4.5m4.5 0v-4.5m0 4.5L15 15" />
              </svg>
              <span className="hidden sm:inline">{ROTULO_SIGUIENTE[tamano]}</span>
            </button>
            {seAbreEnPestana(attachment.filename) && (
              <button
                type="button"
                onClick={() => { void abrirAdjuntoEnPestana(url, attachment.filename).then(ok => { if (ok) onClose(); else showToast(`No se pudo abrir en una ${rotuloAparte()}.`); }); }}
                title="Abrir este documento aparte, fuera del correo"
                aria-label={`Abrir en ${rotuloAparte()}`}
                className="flex items-center gap-1 px-3 py-1.5 text-[13px] text-[#0078d4] hover:bg-[#f3f2f1] dark:hover:bg-[#383838] rounded"
              >
                <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={1.5} viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M13.5 6H5.25A2.25 2.25 0 003 8.25v10.5A2.25 2.25 0 005.25 21h10.5A2.25 2.25 0 0018 18.75V10.5m-10.5 6L21 3m0 0h-5.25M21 3v5.25" />
                </svg>
                <span className="hidden sm:inline">Abrir en {rotuloAparte()}</span>
              </button>
            )}
            <a
              href={url}
              download={attachment.filename}
              title="Descargar"
              aria-label="Descargar"
              className="flex items-center gap-1 px-3 py-1.5 text-[13px] text-[#0078d4] hover:bg-[#f3f2f1] dark:hover:bg-[#383838] rounded"
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={1.5} viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5M16.5 12L12 16.5m0 0L7.5 12m4.5 4.5V3" />
              </svg>
              <span className="hidden sm:inline">Descargar</span>
            </a>
            <button
              onClick={onClose}
              className="p-1.5 hover:bg-[#f3f2f1] dark:hover:bg-[#383838] rounded text-[#605e5c] dark:text-[#aaa]"
              aria-label="Cerrar"
            >
              <svg className="w-5 h-5" fill="none" stroke="currentColor" strokeWidth={1.5} viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>
        </div>

        {/* Preview area */}
        <div className="flex-1 overflow-auto flex items-center justify-center p-4 bg-[#faf9f8] dark:bg-[#1e1e1e] min-h-[300px]">
          {type === 'image' && (
            <>
              {loading && <div className="animate-spin rounded-full h-8 w-8 border-2 border-[#0078d4] border-t-transparent" />}
              <img
                src={urlImagen}
                alt={attachment.filename}
                className={'max-w-full max-h-[70vh] object-contain' + (loading ? ' hidden' : '')}
                onLoad={() => setLoading(false)}
                onError={() => { if (urlImagen !== url) { setSinReducir(true); return; } setError(true); setLoading(false); }}
              />
            </>
          )}
          {type === 'pdf' && (
            <iframe
              ref={pdfRef}
              src={'/api/mail/preview/' + encodeURIComponent(folder) + '/' + uid + '/' + attachment.part_number + '/' + encodeURIComponent(attachment.filename)}
              className={`w-full ${altoVisor} border-0`}
              title={attachment.filename}
              onLoad={() => setLoading(false)}
            />
          )}
          {type === 'office' && loading && (
            <div className="flex flex-col items-center gap-3">
              <div className="animate-spin rounded-full h-8 w-8 border-2 border-[#0078d4] border-t-transparent" />
              <p className="text-[13px] text-[#605e5c] dark:text-[#999]">Cargando visor...</p>
            </div>
          )}
          {type === 'office' && !loading && !error && (
            <div id="oo-editor-placeholder" ref={ooEditorRef} className="w-full" style={{ height: '100%', minHeight: 520, alignSelf: 'stretch' }} />
          )}
          {type === 'text' && !loading && !error && (
            <pre className="w-full h-[70vh] overflow-auto p-4 bg-[#faf9f8] dark:bg-[#1e1e1e] text-[13px] font-mono text-[#323130] dark:text-[#e0e0e0] whitespace-pre-wrap">
              {textContent}
            </pre>
          )}
          {type === 'text' && loading && (
            <div className="animate-spin rounded-full h-8 w-8 border-2 border-[#0078d4] border-t-transparent" />
          )}
          {type === 'email' && !error && (
            <VistaPreviaCorreo folder={folder} uid={uid} partNumber={attachment.part_number} onError={alFallarCorreo} />
          )}
          {type === 'unsupported' && (
            <div className="flex flex-col items-center justify-center h-[300px] gap-4">
              <svg className="w-16 h-16 text-[#a19f9d] dark:text-[#666]" fill="none" stroke="currentColor" strokeWidth={1} viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m0 12.75h7.5m-7.5 3H12M10.5 2.25H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z" />
              </svg>
              <p className="text-[14px] text-[#605e5c] dark:text-[#999]">Vista previa no disponible para este tipo de archivo</p>
              <p className="text-[12px] text-[#a19f9d] dark:text-[#777]">{attachment.content_type} · {formatSize(attachment.size)}</p>
              <a
                href={url}
                download={attachment.filename}
                className="px-4 py-2 bg-[#0078d4] text-white rounded hover:bg-[#106ebe] text-[14px] font-medium"
              >
                Descargar archivo
              </a>
            </div>
          )}
          {error && type !== 'unsupported' && (
            <div className="flex flex-col items-center gap-3">
              <p className="text-[14px] text-[#a4262c] dark:text-[#f1707b]">Error al cargar la vista previa</p>
              <a href={url} download={attachment.filename} className="text-[#0078d4] text-[13px] hover:underline">
                Descargar en su lugar
              </a>
            </div>
          )}
        </div>

        {/* Navigation footer */}
        {hasNav && (
          <div className="flex items-center justify-center gap-4 px-4 py-2 border-t border-[#edebe9] dark:border-[#444]">
            <button
              onClick={() => onNavigate!((idx - 1 + total) % total)}
              className="px-3 py-1 text-[13px] text-[#323130] dark:text-[#e0e0e0] hover:bg-[#f3f2f1] dark:hover:bg-[#383838] rounded flex items-center gap-1"
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={1.5} viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 19.5L8.25 12l7.5-7.5" />
              </svg>
              Anterior
            </button>
            <span className="text-[13px] text-[#605e5c] dark:text-[#999]">{idx + 1} de {total}</span>
            <button
              onClick={() => onNavigate!((idx + 1) % total)}
              className="px-3 py-1 text-[13px] text-[#323130] dark:text-[#e0e0e0] hover:bg-[#f3f2f1] dark:hover:bg-[#383838] rounded flex items-center gap-1"
            >
              Siguiente
              <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={1.5} viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M8.25 4.5l7.5 7.5-7.5 7.5" />
              </svg>
            </button>
          </div>
        )}
      </div>
      {type === 'pdf' && attachment && (
        <DialogoFirmarPdf
          open={firmaAbierta}
          onClose={() => setFirmaAbierta(false)}
          folder={folder}
          uid={uid}
          partNumber={attachment.part_number}
          filename={attachment.filename}
          onResponderCon={onResponderCon}
          onReenviarCon={onReenviarCon}
        />
      )}
    </div>
  );
}
