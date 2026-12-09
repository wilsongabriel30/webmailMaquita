/**
 * Aviso rojo de posible fraude (09/12/2026).
 *
 * El servidor (rspamd) antepone al asunto «[FRAUDE PROBABLE]» cuando el puntaje de spam, sin contar
 * la publicidad, llega a 15 (regla maq_fraude_probable.lua), y «[FRAUDE ALTO - NO RESPONDER]» en los
 * avisos falsos de Microsoft Teams (maq_teams_fraude.lua). Este aviso solo lee esa marca del asunto:
 * no consulta nada al servidor y funciona en cualquier carpeta (también si la persona lo saca de
 * No deseado).
 */

const MARCAS_FRAUDE = ['[FRAUDE PROBABLE]', '[FRAUDE ALTO'];

/** true si el asunto lleva una marca de fraude puesta por el servidor. */
export function esFraudeMarcado(asunto: string | null | undefined): boolean {
  if (!asunto) return false;
  const a = asunto.toUpperCase();
  return MARCAS_FRAUDE.some((m) => a.includes(m));
}

interface Props {
  asunto: string | null | undefined;
}

export default function AvisoFraude({ asunto }: Props) {
  if (!esFraudeMarcado(asunto)) return null;

  return (
    <div
      role="alert"
      style={{
        marginTop: 12,
        padding: '10px 14px',
        background: '#fde7e9',
        border: '1px solid #d13438',
        borderLeft: '4px solid #a4262c',
        borderRadius: 4,
        display: 'flex',
        alignItems: 'flex-start',
        gap: 10,
        fontSize: 13,
        color: '#3b0a0c',
      }}
    >
      <svg width="20" height="20" viewBox="0 0 16 16" fill="#a4262c" style={{ flexShrink: 0, marginTop: 1 }}>
        <path d="M8.9 1.5a1 1 0 00-1.8 0L.6 13.5A1 1 0 001.5 15h13a1 1 0 00.9-1.5L8.9 1.5zM8.75 11.5h-1.5V10h1.5v1.5zm0-3h-1.5V5h1.5v3.5z" />
      </svg>
      <div>
        <div style={{ fontWeight: 700, color: '#a4262c', marginBottom: 2 }}>
          Cuidado: este correo parece un fraude
        </div>
        <div>
          El filtro encontró señales claras de engaño (remitente falso, servidores de spam o enlaces
          peligrosos). <strong>No abras los enlaces ni los adjuntos, no respondas y no hagas pagos.</strong>{' '}
          Si crees que es legítimo, confírmalo por teléfono con quien dice enviarlo o consulta a Tecnología.
        </div>
      </div>
    </div>
  );
}
