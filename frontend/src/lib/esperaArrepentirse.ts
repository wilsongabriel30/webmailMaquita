// Espera para arrepentirse de un envío (13/12/2026).
//
// El correo entre personas de la casa sale al instante: si alguien se arrepiente, tiene
// «Recuperar correo», que lo retira mientras no se haya leído. Si hay algún destinatario de
// fuera (ahí no se puede recuperar) se mantienen los 3 s con «Deshacer».
import { cargarDominiosPropios, esRemitenteInterno } from './pestanaPrioritarios';

const SEGUNDOS_CON_EXTERNOS = 3;

/** 0 si TODOS los destinatarios son de un dominio de la casa; 3 en cualquier otro caso o duda. */
export function segundosParaArrepentirse(...listas: Array<string[] | undefined>): number {
  void cargarDominiosPropios();   // por si aún no se pidieron: valdrá para el siguiente envío
  const todos = listas.flatMap((l) => l || []);
  if (!todos.length) return SEGUNDOS_CON_EXTERNOS;
  return todos.every((d) => esRemitenteInterno(d)) ? 0 : SEGUNDOS_CON_EXTERNOS;
}

/** La copia en la cola de salida sigue retenida al menos 3 s, también cuando el envío es inmediato. */
export const SEGUNDOS_RETENIDO_EN_COLA = SEGUNDOS_CON_EXTERNOS;
