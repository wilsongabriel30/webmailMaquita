"""MIME parser — converts raw email to NormalizedMessage.

Chain: raw email string -> NormalizedMessage (dataclass)
"""

import email
import email.policy
import email.utils
import re
from dataclasses import dataclass, field

from app.mail.parsers import asunto_limpio, cabecera_segura


@dataclass
class AttachmentInfo:
    filename: str
    content_type: str
    size: int
    part_number: str
    is_inline: bool = False
    cid: str = ""
    # Nombre del correo adjunto (.eml) que lo contiene; vacío si es un adjunto directo (06/11/2026).
    dentro_de: str = ""


@dataclass
class CalendarInviteInfo:
    """Parsed calendar invitation from text/calendar MIME part."""

    method: str = ""  # REQUEST, REPLY, CANCEL
    event_uid: str = ""
    summary: str = ""
    dtstart: str = ""
    dtend: str = ""
    location: str = ""
    organizer: str = ""
    organizer_name: str = ""
    description: str = ""
    raw_ics: str = ""
    attendees: list = field(default_factory=list)  # [{email, name, role, partstat}]


@dataclass
class NormalizedMessage:
    """Intermediate representation between raw IMAP and API response."""

    uid: int = 0
    message_id: str = ""
    from_addr: str = ""
    to_addr: str = ""
    cc_addr: str = ""
    subject: str = "(No Subject)"
    date: str | None = None
    date_raw: str = ""
    size: int = 0
    flags: list[str] = field(default_factory=list)
    seen: bool = False
    flagged: bool = False
    text_body: str = ""
    html_body: str = ""
    snippet: str = ""
    attachments: list[AttachmentInfo] = field(default_factory=list)
    has_attachments: bool = False
    cid_map: dict = field(default_factory=dict)
    calendar_invite: CalendarInviteInfo | None = None
    references: str = ""
    in_reply_to: str = ""
    importance: str = "normal"


def parse_headers(
    raw_headers: str, uid: int = 0, flags: list[str] | None = None, size: int = 0
) -> NormalizedMessage:
    """Parse raw headers into a NormalizedMessage (without body)."""
    msg = email.message_from_string(raw_headers, policy=email.policy.default)
    flags = flags or []

    date_str = msg.get("Date", "")
    date_parsed = None
    if date_str:
        try:
            date_parsed = email.utils.parsedate_to_datetime(date_str).isoformat()
        except Exception:
            date_parsed = date_str

    return NormalizedMessage(
        uid=uid,
        message_id=cabecera_segura.leer(msg, raw_headers, "Message-ID") or "",
        from_addr=cabecera_segura.leer(msg, raw_headers, "From") or "",
        to_addr=cabecera_segura.leer(msg, raw_headers, "To") or "",
        cc_addr=cabecera_segura.leer(msg, raw_headers, "Cc") or "",
        subject=asunto_limpio.limpiar(
            cabecera_segura.leer(msg, raw_headers, "Subject") or ""
        )
        or "(No Subject)",
        date=date_parsed,
        date_raw=date_str,
        size=size,
        flags=flags,
        seen="\\Seen" in flags,
        flagged="\\Flagged" in flags,
        references=cabecera_segura.leer(msg, raw_headers, "References") or "",
        in_reply_to=cabecera_segura.leer(msg, raw_headers, "In-Reply-To") or "",
        importance=_detect_importance(msg),
    )


def parse_full_message(
    raw_email: str, uid: int = 0, flags: list[str] | None = None
) -> NormalizedMessage:
    """Parse a complete raw email into NormalizedMessage with body and attachments."""
    # Límite MIME mal declarado (SRI): se corrige antes de interpretar (05/11/2026).
    from app.mail.parsers.mime_reparar import reparar_limite_mime

    msg = email.message_from_string(
        reparar_limite_mime(raw_email), policy=email.policy.default
    )
    flags = flags or []

    date_str = msg.get("Date", "")
    date_parsed = None
    if date_str:
        try:
            date_parsed = email.utils.parsedate_to_datetime(date_str).isoformat()
        except Exception:
            date_parsed = date_str

    text_body, html_body, attachments, cid_map, calendar_invite = _extract_parts(msg)
    snippet = _generate_snippet(text_body, html_body)

    return NormalizedMessage(
        uid=uid,
        message_id=cabecera_segura.leer(msg, raw_email, "Message-ID") or "",
        from_addr=cabecera_segura.leer(msg, raw_email, "From") or "",
        to_addr=cabecera_segura.leer(msg, raw_email, "To") or "",
        cc_addr=cabecera_segura.leer(msg, raw_email, "Cc") or "",
        subject=asunto_limpio.limpiar(
            cabecera_segura.leer(msg, raw_email, "Subject") or ""
        )
        or "(No Subject)",
        date=date_parsed,
        date_raw=date_str,
        size=len(raw_email),
        flags=flags,
        seen="\\Seen" in flags,
        flagged="\\Flagged" in flags,
        text_body=text_body,
        html_body=html_body,
        snippet=snippet,
        attachments=attachments,
        has_attachments=any(not a.is_inline for a in attachments),
        cid_map=cid_map,
        calendar_invite=calendar_invite,
        references=cabecera_segura.leer(msg, raw_email, "References") or "",
        in_reply_to=cabecera_segura.leer(msg, raw_email, "In-Reply-To") or "",
        importance=_detect_importance(msg),
    )


def _extract_parts(
    msg, part_prefix: str = ""
) -> tuple[str, str, list[AttachmentInfo], dict[str, str]]:
    text_body = ""
    html_body = ""
    attachments = []
    cid_map: dict[str, str] = {}
    calendar_invite: CalendarInviteInfo | None = None

    if msg.is_multipart():
        for idx, part in enumerate(msg.get_payload(), 1):
            part_num = f"{part_prefix}{idx}" if part_prefix else str(idx)
            content_type = part.get_content_type()
            disposition = str(part.get("Content-Disposition", ""))
            cid = (part.get("Content-ID", "") or "").strip("<>")

            if "attachment" in disposition:
                # Una invitación text/calendar puede venir como adjunto
                # (Outlook/Google y nuestro propio invite.ics): parsearla
                # igualmente para mostrar el banner RSVP.
                if content_type == "text/calendar" and not calendar_invite:
                    try:
                        calendar_invite = _parse_ics_part(part)
                    except Exception:
                        pass
                payload = part.get_payload(decode=True)
                nombre_adjunto = part.get_filename() or "unnamed"
                internos = _archivos_de_correo_adjunto(part, part_num, nombre_adjunto)
                attachments.append(
                    AttachmentInfo(
                        filename=nombre_adjunto,
                        content_type=content_type,
                        size=len(payload) if payload else _tamano_correo_adjunto(part),
                        part_number=part_num,
                        is_inline=False,
                        cid=cid,
                    )
                )
                attachments.extend(internos)
                # Imagen con Content-ID pero disposición ATTACHMENT (algunos clientes la mandan
                # así y la referencian desde el HTML): también se resuelve el cid: (07/11/2026).
                if cid and payload and content_type.startswith("image/"):
                    import base64

                    cid_map[cid] = (
                        f"data:{content_type};base64,{base64.b64encode(payload).decode('ascii')}"
                    )
            elif part.is_multipart():
                t, h, a, cm, ci = _extract_parts(part, part_num + ".")
                if not text_body:
                    text_body = t
                if not html_body:
                    html_body = h
                attachments.extend(a)
                cid_map.update(cm)
                if ci and not calendar_invite:
                    calendar_invite = ci
            elif content_type == "text/calendar":
                try:
                    calendar_invite = _parse_ics_part(part)
                except Exception:
                    pass  # Si falla el parsing, ignorar silenciosamente
            elif content_type == "text/plain" and not text_body:
                text_body = _decode_payload(part)
            elif content_type == "text/html" and not html_body:
                html_body = _decode_payload(part)
            elif cid or "inline" in disposition:
                payload = part.get_payload(decode=True)
                attachments.append(
                    AttachmentInfo(
                        filename=part.get_filename() or f"inline_{part_num}",
                        content_type=content_type,
                        size=len(payload) if payload else 0,
                        part_number=part_num,
                        # Solo una imagen referenciada por Content-ID va dentro del cuerpo. Un PDF u
                        # otro archivo con disposición «inline» es un adjunto y debe verse (14/12/2026).
                        is_inline=bool(cid) and content_type.startswith("image/"),
                        cid=cid,
                    )
                )
                if cid and payload:
                    import base64

                    b64 = base64.b64encode(payload).decode("ascii")
                    cid_map[cid] = f"data:{content_type};base64,{b64}"
            elif content_type.startswith(("image/", "application/")):
                payload = part.get_payload(decode=True)
                attachments.append(
                    AttachmentInfo(
                        filename=part.get_filename() or f"attachment_{part_num}",
                        content_type=content_type,
                        size=len(payload) if payload else 0,
                        part_number=part_num,
                    )
                )
    else:
        content_type = msg.get_content_type()
        if content_type == "text/calendar":
            try:
                calendar_invite = _parse_ics_part(msg)
            except Exception:
                pass
        elif content_type == "text/html":
            html_body = _decode_payload(msg)
        elif msg.get_content_maintype() == "text":
            text_body = _decode_payload(msg)
        else:
            # Correo de una sola parte que no es texto (p. ej. un informe DMARC que llega
            # como `application/zip` sin cuerpo): es un adjunto, no texto. Antes se volcaba
            # el binario como cuerpo y se veía ilegible. En IMAP, la parte 1 de un correo
            # sin multipart es su propio cuerpo (RFC 3501), así que se descarga igual (08/11/2026).
            payload = msg.get_payload(decode=True)
            attachments.append(
                AttachmentInfo(
                    filename=msg.get_filename() or "attachment_1",
                    content_type=content_type,
                    size=len(payload) if payload else 0,
                    part_number=f"{part_prefix}1" if part_prefix else "1",
                )
            )

    return text_body, html_body, attachments, cid_map, calendar_invite


def _correo_anidado(part):
    """El correo que va dentro de una parte message/rfc822, o None."""
    if part.get_content_type() != "message/rfc822":
        return None
    contenido = part.get_payload()
    if isinstance(contenido, list) and contenido:
        return contenido[0]
    return None


def _tamano_correo_adjunto(part) -> int:
    """Tamaño real de un .eml adjunto (decode=True da None y salía «0 B»)."""
    interno = _correo_anidado(part)
    if interno is None:
        return 0
    try:
        return len(interno.as_bytes())
    except Exception:
        try:
            return len(str(interno))
        except Exception:
            return 0


def _archivos_de_correo_adjunto(part, part_num: str, nombre: str) -> list:
    """Archivos de un correo reenviado «como adjunto», con numeración IMAP (2.2, 2.3…).

    Antes solo se veía el .eml y nadie encontraba los archivos que mencionaba el
    correo (06/11/2026). Nunca rompe la lectura del mensaje: ante cualquier fallo, nada.
    """
    interno = _correo_anidado(part)
    if interno is None or not interno.is_multipart():
        return []
    try:
        _t, _h, adjuntos, _cm, _ci = _extract_parts(interno, part_num + ".")
    except Exception:
        return []
    salida = []
    for a in adjuntos:
        if a.is_inline:
            continue
        if not a.dentro_de:
            a.dentro_de = nombre
        salida.append(a)
    return salida


def _decode_payload(part) -> str:
    payload = part.get_payload(decode=True)
    if not payload:
        return ""
    charset = part.get_content_charset() or "utf-8"
    charset_map = {"windows-1252": "cp1252", "iso-8859-1": "latin-1", "ascii": "utf-8"}
    charset = charset_map.get(charset.lower(), charset)
    try:
        return payload.decode(charset, errors="replace")
    except (LookupError, UnicodeDecodeError):
        return payload.decode("utf-8", errors="replace")


def _generate_snippet(text_body: str, html_body: str, max_length: int = 150) -> str:
    source = text_body
    if not source and html_body:
        source = re.sub(r"<[^>]+>", " ", html_body)
        source = re.sub(r"&\w+;", " ", source)
    if not source:
        return ""
    source = re.sub(r"\s+", " ", source).strip()
    if len(source) > max_length:
        return source[:max_length].rsplit(" ", 1)[0] + "..."
    return source


def _detect_importance(msg) -> str:
    x_priority = msg.get("X-Priority", "")
    if x_priority:
        try:
            p = int(x_priority.strip().split()[0])
            if p <= 2:
                return "high"
            elif p >= 4:
                return "low"
        except (ValueError, IndexError):
            pass
    importance = (msg.get("Importance", "") or "").lower().strip()
    if importance in ("high", "low"):
        return importance
    return "normal"


def _parse_ics_part(part) -> CalendarInviteInfo | None:
    """Parse a text/calendar MIME part into CalendarInviteInfo."""
    import vobject

    raw_ics = _decode_payload(part)
    if not raw_ics:
        return None

    cal = vobject.readOne(raw_ics)
    method = ""
    if hasattr(cal, "method"):
        method = cal.method.value.upper()

    vevent = None
    for child in cal.getChildren():
        if child.name == "VEVENT":
            vevent = child
            break

    if not vevent:
        return None

    # Extract basic fields
    summary = vevent.summary.value if hasattr(vevent, "summary") else ""
    event_uid = vevent.uid.value if hasattr(vevent, "uid") else ""
    location = vevent.location.value if hasattr(vevent, "location") else ""
    description = vevent.description.value if hasattr(vevent, "description") else ""

    # Dates
    dtstart = ""
    dtend = ""
    if hasattr(vevent, "dtstart"):
        dt = vevent.dtstart.value
        dtstart = dt.isoformat() if hasattr(dt, "isoformat") else str(dt)
    if hasattr(vevent, "dtend"):
        dt = vevent.dtend.value
        dtend = dt.isoformat() if hasattr(dt, "isoformat") else str(dt)

    # Organizer
    organizer = ""
    organizer_name = ""
    if hasattr(vevent, "organizer"):
        org = vevent.organizer
        organizer = str(org.value).replace("mailto:", "").replace("MAILTO:", "")
        organizer_name = (
            org.params.get("CN", [""])[0]
            if hasattr(org, "params") and org.params
            else ""
        )

    # Attendees
    attendees = []
    if hasattr(vevent, "attendee_list"):
        for att in vevent.attendee_list:
            email = str(att.value).replace("mailto:", "").replace("MAILTO:", "")
            name = (
                att.params.get("CN", [""])[0]
                if hasattr(att, "params") and att.params
                else ""
            )
            role = (
                att.params.get("ROLE", ["REQ-PARTICIPANT"])[0]
                if hasattr(att, "params") and att.params
                else "REQ-PARTICIPANT"
            )
            partstat = (
                att.params.get("PARTSTAT", ["NEEDS-ACTION"])[0]
                if hasattr(att, "params") and att.params
                else "NEEDS-ACTION"
            )
            attendees.append(
                {
                    "email": email,
                    "name": name,
                    "role": role,
                    "partstat": partstat,
                }
            )

    return CalendarInviteInfo(
        method=method,
        event_uid=event_uid,
        summary=summary,
        dtstart=dtstart,
        dtend=dtend,
        location=location,
        organizer=organizer,
        organizer_name=organizer_name,
        attendees=attendees,
        description=description,
        raw_ics=raw_ics,
    )
