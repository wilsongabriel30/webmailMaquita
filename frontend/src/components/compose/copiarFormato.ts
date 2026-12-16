/**
 * «Copiar formato» del redactor (como la brocha de Office). Estaba solo en la pestaña «Formato del texto» y no se
 * encontraba; desde el 16/12/2026 también está en «Mensaje» → Portapapeles, como en Outlook. Las dos pestañas
 * comparten el mismo formato copiado.
 */
import { useState } from 'react';
import type { Editor } from '@tiptap/react';
import { showToast } from '../common/Toast';

type FormatoCopiado = {
  marks: string[];
  color?: string;
  backgroundColor?: string;
  fontFamily?: string;
  fontSize?: string;
};

let copiado: FormatoCopiado | null = null;

function capturar(editor: Editor): FormatoCopiado | null {
  const marks = ['bold', 'italic', 'underline', 'strike', 'subscript', 'superscript'].filter((m) => editor.isActive(m));
  const estilo = editor.getAttributes('textStyle') || {};
  const f: FormatoCopiado = {
    marks, color: estilo.color, backgroundColor: estilo.backgroundColor, fontFamily: estilo.fontFamily, fontSize: estilo.fontSize,
  };
  if (!f.marks.length && !f.color && !f.backgroundColor && !f.fontFamily && !f.fontSize) return null;
  return f;
}

function aplicar(editor: Editor, f: FormatoCopiado): boolean {
  const { from, to } = editor.state.selection;
  if (from === to) { showToast('Selecciona texto para aplicar el formato'); return false; }
  let c = editor.chain().focus().unsetAllMarks();
  if (f.fontFamily) c = c.setFontFamily(f.fontFamily);
  if (f.fontSize) c = c.setFontSize(f.fontSize);
  if (f.color) c = c.setColor(f.color);
  c = f.backgroundColor ? c.setHighlight(f.backgroundColor) : c.unsetHighlight();
  if (f.marks.includes('bold')) c = c.toggleBold();
  if (f.marks.includes('italic')) c = c.toggleItalic();
  if (f.marks.includes('underline')) c = c.toggleUnderline();
  if (f.marks.includes('strike')) c = c.toggleStrike();
  if (f.marks.includes('subscript')) c = c.toggleSubscript();
  if (f.marks.includes('superscript')) c = c.toggleSuperscript();
  c.run();
  return true;
}

/** Primer clic: copia el formato donde está el cursor. Segundo clic: lo aplica a lo seleccionado. */
export function useCopiarFormato(editor: Editor, onFormatPaint?: (marks: string[]) => void) {
  const [armado, setArmado] = useState(Boolean(copiado));
  const pulsar = () => {
    if (!copiado) {
      const f = capturar(editor);
      if (!f) { showToast('Coloca el cursor en texto con formato para copiarlo'); return; }
      copiado = f;
      setArmado(true);
      onFormatPaint?.(f.marks);
      showToast('Formato copiado. Selecciona texto y pulsa de nuevo para aplicarlo');
      return;
    }
    if (!aplicar(editor, copiado)) return;
    onFormatPaint?.(copiado.marks);
    copiado = null;
    setArmado(false);
    showToast('Formato aplicado');
  };
  return { armado, pulsar, titulo: armado ? 'Aplicar formato copiado' : 'Copiar formato' };
}

export const ICONO_COPIAR_FORMATO =
  'M8 5H6a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2v-1M8 5a2 2 0 002 2h2a2 2 0 002-2M8 5a2 2 0 012-2h2a2 2 0 012 2';
