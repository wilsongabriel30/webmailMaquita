// Sube archivos de apoyo (Word, txt, PDF…) a una tarea recién asignada (16/12/2026). Mismo servicio que los
// adjuntos de las tareas de lista: hasta 25 MB, sin extensiones peligrosas y con análisis antimalware.
const MAX_MB = 25;

/** Devuelve los mensajes de los archivos que no se pudieron subir (vacío si todo salió bien). */
export async function subirAdjuntos(cardId: string, archivos: File[]): Promise<string[]> {
  const errores: string[] = [];
  for (const archivo of archivos) {
    if (archivo.size > MAX_MB * 1024 * 1024) { errores.push(`«${archivo.name}» supera ${MAX_MB} MB`); continue; }
    const datos = new FormData();
    datos.append('archivo', archivo);
    try {
      const res = await fetch(`/api/tasks/tasks/${cardId}/adjuntos`, { method: 'POST', body: datos, credentials: 'include' });
      if (!res.ok) errores.push(`«${archivo.name}» no se pudo subir (HTTP ${res.status})`);
    } catch {
      errores.push(`«${archivo.name}» no se pudo subir`);
    }
  }
  return errores;
}
