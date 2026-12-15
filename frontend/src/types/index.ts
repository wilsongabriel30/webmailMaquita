export interface Folder {
  name: string;
  delimiter: string;
  flags: string[];
  type: 'inbox' | 'sent' | 'drafts' | 'trash' | 'junk' | 'archive' | 'folder';
  unseen: number;
}

export interface MessageSummary {
  uid: number;
  folder: string;
  message_id: string | null;
  thread_id: string;
  from: string;
  to: string;
  subject: string;
  date: string | null;
  /** Llegada a nuestro servidor (INTERNALDATE); la fecha que vale. */
  received_date?: string | null;
  size: number;
  flags: string[];
  seen: boolean;
  flagged: boolean;
  snippet: string;
  has_attachments: boolean;
  /** Reacciones que tiene el correo (marca en la lista). */
  reacciones?: { total: number; emojis: string[] } | null;
  /** Nombres de los adjuntos (hasta 3) para verlos en la fila, como Outlook (07/11/2026). */
  adjuntos?: string[];
  importance: 'normal' | 'high' | 'low';
  /** Solo en búsquedas por niveles: coincidencia exacta o solo en el contenido (lib/nivelesBusqueda.ts). */
  coincidencia?: 'exacta' | 'contenido';
}

export interface AttachmentInfo {
  filename: string;
  content_type: string;
  size: number;
  part_number: string;
  is_inline: boolean;
  /** Si viene dentro de un correo adjunto (.eml): nombre de ese .eml (06/11/2026). */
  dentro_de?: string;
}

/** Invitación de calendario que el backend detecta dentro de un correo. */
export interface CalendarInvite {
  summary?: string;
  organizer?: string;
  location?: string;
  starts_at?: string;
  ends_at?: string;
  attendees?: { name?: string; email?: string; status?: string; role?: string }[];
  description?: string;
  method?: string;
  /**
   * El backend envía la invitación tal como viene del calendario del remitente,
   * con campos que varían según quién la genere (dtstart, organizer_name, y los
   * que traiga cada cliente). Se declaran arriba los que esta vista usa siempre
   * y se deja el resto abierto: enumerarlos todos sería perseguir un contrato
   * que no controlamos.
   */
  [clave: string]: unknown;
}

export interface MessageFull extends MessageSummary {
  cc: string;
  text_body: string;
  html_body: string;
  attachments: AttachmentInfo[];
  has_remote_images: boolean;
  /** Dirección del remitente cuando el backend la separa del nombre visible. */
  from_addr?: string;
  /** Invitación de calendario, si el correo la lleva. */
  calendar_invite?: CalendarInvite;
  /** Aviso de «no entregado» explicado (backend: parsers/rebote.py); ausente si el correo no es un rebote. */
  rebote?: import('../components/mail/AvisoRebote').Rebote | null;
  blocked_image_count: number;
  /** Enlaces desenvueltos por el backend (rastreadores retirados). */
  unwrapped_link_count?: number;
  /** Aviso de rastreadores que NO se pudieron retirar. Ver TrackingNotice.tsx */
  tracking_notice?: {
    hay_rastreo: boolean;
    es_publicidad: boolean;
    servicios: string[];
    mensaje: string;
  } | null;
  references: string;
  in_reply_to: string;
  /** El remitente pidió confirmación de lectura y aún no se contestó (09/11/2026). */
  acuse_lectura?: { to: string; mismo_remitente: boolean } | null;
}

export interface UserInfo {
  username: string;
  is_admin: boolean;
}

export interface MessagesResponse {
  messages: MessageSummary[];
  total: number;
  page: number;
  per_page: number;
  /** Solo en búsquedas por niveles: cuántos resultados son coincidencias exactas (van delante). */
  total_exactos?: number;
}

export interface ComposeData {
  to: string[];
  cc?: string[];
  bcc?: string[];
  subject: string;
  text_body: string;
  html_body: string;
  in_reply_to?: string;
  references?: string;
  draft_uid?: number | null;
  /** Intento de envío anterior de esta redacción, si no se supo si salió (lib/intentoEnvio.ts). */
  envio_previo?: { id: string; huella: string };
  /** Adjuntos ya guardados en el borrador (se descargan al reabrirlo). */
  adjuntos_borrador?: AttachmentInfo[];
  /** Correo que se reenvía: sus adjuntos se descargan y viajan con el reenvío. */
  reenvio_de?: { folder: string; uid: number; adjuntos?: AttachmentInfo[] };
  /** Correo al que se responde: sus adjuntos se ofrecen con un botón (compose/IncluirAdjuntosOriginal.tsx). */
  respuesta_de?: { folder: string; uid: number; adjuntos?: AttachmentInfo[] };
  // Archivos del Almacén a adjuntar al abrir el redactor (accion "Enviar por correo")
  adjuntos_almacen?: { nombre: string; ruta: string }[];
  /** Correos que se reenvían como adjunto .eml (lib/correosComoAdjunto.ts). */
  correos_adjuntos?: { folder: string; uid: number; subject: string }[];
  /** Cuerpo sugerido por el asistente de respuesta rápida. */
  prefill_body?: string;
  /** Id del handoff de adjuntos en IndexedDB (lib/adjuntosHandoff.ts): los File cruzan por aquí
   *  a la redacción, también si se abre en ventana aparte. */
  adjuntos_handoff?: string;
  /** Origen del handoff (p. ej. 'firmar-responder'): activa el aviso «dice que adjunta pero no hay». */
  adjuntos_handoff_origen?: string;
}
