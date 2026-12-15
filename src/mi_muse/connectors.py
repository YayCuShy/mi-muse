"""Calendario y correo.

Lectura: URLs iCal secretas o .ics locales (CALENDAR_ICS_URLS), con
eventos recurrentes expandidos, y correo IMAP con contraseña de
aplicación (nunca marca como leído: BODY.PEEK).

Escritura, siempre con aprobación de Javier en la CLI:
- Crear eventos por CalDAV (CALDAV_CALENDAR_URL, CALDAV_USER,
  CALDAV_PASSWORD). La URL iCal secreta es de solo lectura; para
  escribir hace falta CalDAV (iCloud, Fastmail, Nextcloud...) u OAuth
  de Google/Microsoft, que queda fuera por complejidad de registro.
- Enviar correo por SMTP (SMTP_HOST, SMTP_PORT, SMTP_USER,
  SMTP_PASSWORD, SMTP_FROM).
"""

from __future__ import annotations

import email
import imaplib
import os
import smtplib
import uuid
from datetime import datetime, timedelta
from email.header import decode_header
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from icalendar import Calendar
from langchain.tools import tool

TZ = ZoneInfo("Europe/Madrid")


# ---------------------------------------------------------------- calendario
def _event_start(component) -> datetime | None:
    dt = component.get("DTSTART")
    if dt is None:
        return None
    value = dt.dt
    if isinstance(value, datetime):
        return value.astimezone(TZ) if value.tzinfo else value.replace(tzinfo=TZ)
    # Evento de día completo (date)
    return datetime(value.year, value.month, value.day, tzinfo=TZ)


def parse_ics(text: str, days: int = 7, now: datetime | None = None) -> list[str]:
    """Eventos entre ahora y `days` días, ordenados, con los eventos
    recurrentes expandidos (RRULE, EXDATE y excepciones)."""
    now = now or datetime.now(TZ)
    until = now + timedelta(days=days)
    calendar = Calendar.from_ical(text)
    try:
        import recurring_ical_events

        components = recurring_ical_events.of(calendar).between(
            now - timedelta(hours=12), until
        )
    except Exception:
        components = list(calendar.walk("VEVENT"))
    events: list[tuple[datetime, str]] = []
    for component in components:
        start = _event_start(component)
        if start is None or not (now - timedelta(hours=12) <= start <= until):
            continue
        summary = str(component.get("SUMMARY", "(sin título)"))
        location = str(component.get("LOCATION", "")).strip()
        line = f"- {start.strftime('%a %d/%m %H:%M')} · {summary}"
        if location:
            line += f" · {location}"
        events.append((start, line))
    events.sort(key=lambda item: item[0])
    return [line for _, line in events]


@tool
def proximos_eventos(dias: int = 7) -> str:
    """Lista los eventos de calendario de los próximos días (solo lectura)."""
    sources = [
        s.strip() for s in os.getenv("CALENDAR_ICS_URLS", "").split(",") if s.strip()
    ]
    if not sources:
        return (
            "Calendario no configurado. Añade CALENDAR_ICS_URLS a .env con "
            "la URL iCal secreta de tu calendario (o la ruta a un .ics)."
        )
    lines: list[str] = []
    for source in sources:
        try:
            if source.startswith("http"):
                response = httpx.get(source, timeout=20, follow_redirects=True)
                response.raise_for_status()
                text = response.text
            else:
                text = Path(source).expanduser().read_text(encoding="utf-8")
            lines.extend(parse_ics(text, days=max(1, min(dias, 60))))
        except Exception as exc:
            lines.append(f"- (no pude leer un calendario: {exc})")
    return "\n".join(sorted(lines)) if lines else "Sin eventos en ese periodo."


# -------------------------------------------------------------------- correo
def _decode(value: str | None) -> str:
    if not value:
        return ""
    parts = []
    for chunk, charset in decode_header(value):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(charset or "utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return "".join(parts).strip()


def parse_email(raw: bytes, include_body: bool = False) -> str:
    message = email.message_from_bytes(raw)
    lines = [
        f"De: {_decode(message.get('From'))}",
        f"Asunto: {_decode(message.get('Subject'))}",
        f"Fecha: {message.get('Date', '')}",
    ]
    if include_body:
        body = ""
        if message.is_multipart():
            for part in message.walk():
                if part.get_content_type() == "text/plain":
                    payload = part.get_payload(decode=True) or b""
                    body = payload.decode(
                        part.get_content_charset() or "utf-8", errors="replace"
                    )
                    break
        else:
            payload = message.get_payload(decode=True) or b""
            body = payload.decode(
                message.get_content_charset() or "utf-8", errors="replace"
            )
        lines.append(body.strip()[:4000])
    return "\n".join(lines)


@tool
def leer_correos_recientes(limite: int = 10, buscar: str = "") -> str:
    """Lee los correos recientes por IMAP (solo lectura, no marca leídos).

    `buscar` filtra por texto en asunto/remitente si el servidor lo permite.
    """
    host = os.getenv("IMAP_HOST")
    user = os.getenv("IMAP_USER")
    password = os.getenv("IMAP_PASSWORD")
    if not (host and user and password):
        return (
            "Correo no configurado. Añade IMAP_HOST, IMAP_USER e "
            "IMAP_PASSWORD (contraseña de aplicación) a .env."
        )
    limite = max(1, min(limite, 30))
    try:
        with imaplib.IMAP4_SSL(host) as mailbox:
            mailbox.login(user, password)
            mailbox.select("INBOX", readonly=True)
            criteria = f'(TEXT "{buscar}")' if buscar else "ALL"
            _, data = mailbox.search(None, criteria)
            ids = data[0].split()[-limite:]
            messages = []
            for message_id in reversed(ids):
                _, fetched = mailbox.fetch(message_id, "(BODY.PEEK[])")
                raw = fetched[0][1]
                messages.append(parse_email(raw))
            return "\n\n---\n\n".join(messages) if messages else "Sin correos."
    except Exception as exc:
        return f"No pude leer el correo: {exc}"


# ------------------------------------------------------- escritura aprobada
def build_event_ics(
    titulo: str,
    inicio: datetime,
    fin: datetime,
    descripcion: str = "",
    lugar: str = "",
) -> tuple[str, str]:
    """Devuelve (uid, contenido .ics) de un evento."""
    from icalendar import Calendar as ICalendar
    from icalendar import Event

    uid = f"{uuid.uuid4()}@mi-muse"
    calendar = ICalendar()
    calendar.add("prodid", "-//Mi Muse//ES")
    calendar.add("version", "2.0")
    event = Event()
    event.add("uid", uid)
    event.add("dtstamp", datetime.now(TZ))
    event.add("dtstart", inicio)
    event.add("dtend", fin)
    event.add("summary", titulo)
    if descripcion:
        event.add("description", descripcion)
    if lugar:
        event.add("location", lugar)
    calendar.add_component(event)
    return uid, calendar.to_ical().decode("utf-8")


@tool
def crear_evento(
    titulo: str,
    inicio_iso: str,
    duracion_minutos: int = 60,
    descripcion: str = "",
    lugar: str = "",
) -> str:
    """Crea un evento en el calendario CalDAV configurado.

    `inicio_iso` en formato ISO, p. ej. '2026-12-16T10:00:00'.
    Pide aprobación a Javier antes de ejecutarse.
    """
    url = os.getenv("CALDAV_CALENDAR_URL")
    user = os.getenv("CALDAV_USER")
    password = os.getenv("CALDAV_PASSWORD")
    if not (url and user and password):
        return (
            "Escritura de calendario no configurada. Añade "
            "CALDAV_CALENDAR_URL (URL de la colección del calendario), "
            "CALDAV_USER y CALDAV_PASSWORD a .env."
        )
    try:
        inicio = datetime.fromisoformat(inicio_iso)
        if inicio.tzinfo is None:
            inicio = inicio.replace(tzinfo=TZ)
        fin = inicio + timedelta(minutes=max(5, duracion_minutos))
        uid, ics = build_event_ics(titulo, inicio, fin, descripcion, lugar)
        resource = url.rstrip("/") + "/" + uid.split("@")[0] + ".ics"
        response = httpx.put(
            resource,
            content=ics.encode("utf-8"),
            headers={"Content-Type": "text/calendar; charset=utf-8"},
            auth=(user, password),
            timeout=20,
        )
        response.raise_for_status()
        return f"Evento creado: {titulo} · {inicio:%d/%m/%Y %H:%M}"
    except Exception as exc:
        return f"No pude crear el evento: {exc}"


@tool
def enviar_correo(destinatario: str, asunto: str, cuerpo: str) -> str:
    """Envía un correo por SMTP. Pide aprobación a Javier antes de
    ejecutarse; enséñale destinatario, asunto y cuerpo antes de llamar."""
    host = os.getenv("SMTP_HOST")
    user = os.getenv("SMTP_USER")
    password = os.getenv("SMTP_PASSWORD")
    sender = os.getenv("SMTP_FROM") or user
    port = int(os.getenv("SMTP_PORT", "587"))
    if not (host and user and password and sender):
        return (
            "Envío de correo no configurado. Añade SMTP_HOST, SMTP_PORT, "
            "SMTP_USER, SMTP_PASSWORD (contraseña de aplicación) y "
            "SMTP_FROM a .env."
        )
    message = EmailMessage()
    message["From"] = sender
    message["To"] = destinatario
    message["Subject"] = asunto
    message.set_content(cuerpo)
    try:
        if port == 465:
            server = smtplib.SMTP_SSL(host, port, timeout=20)
        else:
            server = smtplib.SMTP(host, port, timeout=20)
            server.starttls()
        with server:
            server.login(user, password)
            server.send_message(message)
        return f"Correo enviado a {destinatario}: {asunto}"
    except Exception as exc:
        return f"No pude enviar el correo: {exc}"


CONNECTOR_TOOLS = [
    proximos_eventos,
    leer_correos_recientes,
    crear_evento,
    enviar_correo,
]
