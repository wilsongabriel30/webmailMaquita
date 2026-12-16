// Nombres reales (directorio de nómina) en lugar del correo: «Alejandra Calvache» y no «Asistecgnologia» (16/12/2026).
// Se cargan una sola vez por sesión; cada componente que muestra personas llama a useNombres() para repintarse al llegar.
import { useEffect, useState } from 'react';
import { tareasApi } from './api';
import { registrarNombres } from './tipos';

let carga: Promise<void> | null = null;
let listos = false;

export function useNombres(): boolean {
  const [, setVersion] = useState(0);
  useEffect(() => {
    if (listos) return;
    if (!carga) carga = tareasApi.nombres().then(m => { registrarNombres(m); listos = true; }).catch(() => { carga = null; });
    let vivo = true;
    carga?.then(() => { if (vivo) setVersion(v => v + 1); });
    return () => { vivo = false; };
  }, []);
  return listos;
}
