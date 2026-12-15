"""OAuth de Google: Calendar, Gmail y Drive con permisos revocables.

Puesta en marcha (una vez, ver README):
1. Proyecto en Google Cloud con Calendar, Gmail y Drive API activadas.
2. Credenciales OAuth de tipo "Aplicación de escritorio" descargadas
   como credentials.json en la raíz del proyecto (o la ruta de
   GOOGLE_CLIENT_SECRETS).
3. `mi-muse google-auth`: abre el navegador, autorizas tu cuenta y
   el token queda en data/google-token.json, renovándose solo.

Permisos pedidos (scopes): calendario completo, Gmail modificar
(leer, enviar, borradores, etiquetas; no borrar definitivamente) y
Drive solo lectura. Puedes revocarlos en myaccount.google.com.

Las herramientas que escriben piden aprobación, como el resto.
"""

from __future__ import annotations

import base64
import os
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo

from langchain.tools import tool

TZ = ZoneInfo("Europe/Madrid")
SCOPES = [
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/drive.readonly",
]

_services: dict = {}


def _secrets_path() -> Path:
    configured = os.getenv("GOOGLE_CLIENT_SECRETS")
    return Path(configured).expanduser() if configured else Path.cwd() / "credentials.json"


def _token_path() -> Path:
    configured = os.getenv("GOOGLE_TOKEN_PATH")
    path = (
        Path(configured).expanduser()
        if configured
        else Path.cwd() / "data" / "google-token.json"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def load_credentials():
    """Credenciales guardadas y renovadas, o None si no hay autorización."""
    token_path = _token_path()
    if not token_path.exists():
        return None
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
    except ImportError:
        return None
    credentials = Credentials.from_authorized_user_file(str(token_path), SCOPES)
    if credentials and credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
        token_path.write_text(credentials.to_json(), encoding="utf-8")
    return credentials if credentials and credentials.valid else None


def authorize() -> str:
    """Flujo OAuth interactivo: abre el navegador y guarda el token."""
    secrets = _secrets_path()
    if not secrets.exists():
        raise SystemExit(
            f"No encuentro {secrets}. Crea las credenciales OAuth de "
            "escritorio en Google Cloud y descarga el JSON con ese "
            "nombre (guía en el README, sección Google)."
        )
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        raise SystemExit(
            'Falta el paquete de Google. Instala: pip install -e ".[google]"'
        ) from None
    flow = InstalledAppFlow.from_client_secrets_file(str(secrets), SCOPES)
    credentials = flow.run_local_server(port=0)
    _token_path().write_text(credentials.to_json(), encoding="utf-8")
    return f"Google autorizado. Token guardado en {_token_path()}"


def get_service(name: str, version: str):
    key = (name, version)
    if key not in _services:
        credentials = load_credentials()
        if credentials is None:
            raise RuntimeError(
                "Google no está autorizado. Ejecuta `mi-muse google-auth` "
                "una vez (guía en el README)."
            )
        from googleapiclient.discovery import build

        _services[key] = build(name, version, credentials=credentials)
    return _services[key]


def _guard(fn):
    try:
        return fn()
    except Exception as exc:
        return f"Error con Google: {exc}"


# -------------------------------------------------------------- Calendar
def format_events(items: list[dict]) -> str:
    if not items:
        return "Sin eventos en ese periodo."
    lines = []
    for event in items:
        start = event.get("start", {})
        when = start.get("dateTime") or start.get("date") or "?"
        lines.append(
            f"- {when} · {event.get('summary', '(sin título)')} "
            f"[id: {event.get('id')}]"
        )
    return "\n".join(lines)


@tool
def google_eventos(dias: int = 7, calendario: str = "primary") -> str:
    """Lista eventos próximos de Google Calendar, con su id."""
    def run():
        service = get_service("calendar", "v3")
        now = datetime.now(TZ)
        result = (
            service.events()
            .list(
                calendarId=calendario,
                timeMin=now.isoformat(),
                timeMax=(now + timedelta(days=max(1, min(dias, 60)))).isoformat(),
                singleEvents=True,
                orderBy="startTime",
                maxResults=50,
            )
            .execute()
        )
        return format_events(result.get("items", []))

    return _guard(run)


def build_event_body(
    titulo: str,
    inicio_iso: str,
    duracion_minutos: int = 60,
    descripcion: str = "",
    lugar: str = "",
    invitados: str = "",
) -> dict:
    inicio = datetime.fromisoformat(inicio_iso)
    if inicio.tzinfo is None:
        inicio = inicio.replace(tzinfo=TZ)
    fin = inicio + timedelta(minutes=max(5, duracion_minutos))
    body = {
        "summary": titulo,
        "start": {"dateTime": inicio.isoformat(), "timeZone": "Europe/Madrid"},
        "end": {"dateTime": fin.isoformat(), "timeZone": "Europe/Madrid"},
    }
    if descripcion:
        body["description"] = descripcion
    if lugar:
        body["location"] = lugar
    if invitados:
        body["attendees"] = [
            {"email": email.strip()}
            for email in invitados.split(",")
            if email.strip()
        ]
    return body


@tool
def google_crear_evento(
    titulo: str,
    inicio_iso: str,
    duracion_minutos: int = 60,
    descripcion: str = "",
    lugar: str = "",
    invitados: str = "",
) -> str:
    """Crea un evento en Google Calendar. Pide aprobación.

    inicio_iso: '2026-12-16T10:00:00'. invitados: correos separados
    por comas; se les envía invitación.
    """
    def run():
        service = get_service("calendar", "v3")
        body = build_event_body(
            titulo, inicio_iso, duracion_minutos, descripcion, lugar, invitados
        )
        event = (
            service.events()
            .insert(calendarId="primary", body=body, sendUpdates="all")
            .execute()
        )
        return f"Evento creado: {titulo} [id: {event.get('id')}]"

    return _guard(run)


@tool
def google_mover_evento(evento_id: str, nuevo_inicio_iso: str) -> str:
    """Mueve un evento de Google Calendar a otra hora. Pide aprobación."""
    def run():
        service = get_service("calendar", "v3")
        event = service.events().get(calendarId="primary", eventId=evento_id).execute()
        old_start = datetime.fromisoformat(event["start"]["dateTime"])
        old_end = datetime.fromisoformat(event["end"]["dateTime"])
        duration = old_end - old_start
        new_start = datetime.fromisoformat(nuevo_inicio_iso)
        if new_start.tzinfo is None:
            new_start = new_start.replace(tzinfo=TZ)
        event["start"] = {
            "dateTime": new_start.isoformat(),
            "timeZone": "Europe/Madrid",
        }
        event["end"] = {
            "dateTime": (new_start + duration).isoformat(),
            "timeZone": "Europe/Madrid",
        }
        service.events().update(
            calendarId="primary", eventId=evento_id, body=event, sendUpdates="all"
        ).execute()
        return f"Evento movido a {new_start:%d/%m/%Y %H:%M}."

    return _guard(run)


@tool
def google_borrar_evento(evento_id: str) -> str:
    """Borra un evento de Google Calendar. Pide aprobación."""
    def run():
        get_service("calendar", "v3").events().delete(
            calendarId="primary", eventId=evento_id, sendUpdates="all"
        ).execute()
        return "Evento borrado."

    return _guard(run)


# ----------------------------------------------------------------- Gmail
def _headers(message: dict) -> dict:
    return {
        h["name"].lower(): h["value"]
        for h in message.get("payload", {}).get("headers", [])
    }


def format_message_summary(message: dict) -> str:
    headers = _headers(message)
    return (
        f"[id: {message.get('id')}] De: {headers.get('from', '?')} · "
        f"Asunto: {headers.get('subject', '(sin asunto)')} · "
        f"{headers.get('date', '')}\n  {message.get('snippet', '')[:160]}"
    )


def extract_body(payload: dict) -> str:
    if payload.get("mimeType") == "text/plain":
        data = payload.get("body", {}).get("data")
        if data:
            return base64.urlsafe_b64decode(data).decode("utf-8", "replace")
    for part in payload.get("parts", []) or []:
        text = extract_body(part)
        if text:
            return text
    return ""


@tool
def gmail_buscar(consulta: str, limite: int = 10) -> str:
    """Busca en Gmail con su sintaxis (from:, subject:, after:...)."""
    def run():
        service = get_service("gmail", "v1")
        result = (
            service.users()
            .messages()
            .list(userId="me", q=consulta, maxResults=max(1, min(limite, 30)))
            .execute()
        )
        lines = []
        for ref in result.get("messages", []):
            message = (
                service.users()
                .messages()
                .get(userId="me", id=ref["id"], format="metadata")
                .execute()
            )
            lines.append(format_message_summary(message))
        return "\n".join(lines) if lines else "Sin resultados."

    return _guard(run)


@tool
def gmail_leer(mensaje_id: str) -> str:
    """Lee un correo de Gmail completo por su id."""
    def run():
        service = get_service("gmail", "v1")
        message = (
            service.users()
            .messages()
            .get(userId="me", id=mensaje_id, format="full")
            .execute()
        )
        headers = _headers(message)
        body = extract_body(message.get("payload", {}))
        return (
            f"De: {headers.get('from', '?')}\n"
            f"Asunto: {headers.get('subject', '')}\n"
            f"Fecha: {headers.get('date', '')}\n\n{body[:6000]}"
        )

    return _guard(run)


def _raw_message(destinatario: str, asunto: str, cuerpo: str) -> str:
    message = EmailMessage()
    message["To"] = destinatario
    message["Subject"] = asunto
    message.set_content(cuerpo)
    return base64.urlsafe_b64encode(message.as_bytes()).decode()


@tool
def gmail_enviar(destinatario: str, asunto: str, cuerpo: str) -> str:
    """Envía un correo desde Gmail. Pide aprobación; enseña el contenido."""
    def run():
        get_service("gmail", "v1").users().messages().send(
            userId="me",
            body={"raw": _raw_message(destinatario, asunto, cuerpo)},
        ).execute()
        return f"Correo enviado a {destinatario}: {asunto}"

    return _guard(run)


@tool
def gmail_borrador(destinatario: str, asunto: str, cuerpo: str) -> str:
    """Crea un borrador en Gmail sin enviarlo. Pide aprobación."""
    def run():
        draft = (
            get_service("gmail", "v1")
            .users()
            .drafts()
            .create(
                userId="me",
                body={"message": {"raw": _raw_message(destinatario, asunto, cuerpo)}},
            )
            .execute()
        )
        return f"Borrador creado [id: {draft.get('id')}]: {asunto}"

    return _guard(run)


@tool
def gmail_archivar(mensaje_id: str) -> str:
    """Archiva un correo de Gmail (quita INBOX). Pide aprobación."""
    def run():
        get_service("gmail", "v1").users().messages().modify(
            userId="me",
            id=mensaje_id,
            body={"removeLabelIds": ["INBOX", "UNREAD"]},
        ).execute()
        return "Correo archivado."

    return _guard(run)


# ----------------------------------------------------------------- Drive
@tool
def drive_buscar(consulta: str, limite: int = 10) -> str:
    """Busca archivos en Google Drive por nombre y contenido."""
    def run():
        service = get_service("drive", "v3")
        safe = consulta.replace("'", "\\'")
        result = (
            service.files()
            .list(
                q=f"(name contains '{safe}' or fullText contains '{safe}') "
                "and trashed = false",
                pageSize=max(1, min(limite, 30)),
                fields="files(id,name,mimeType,modifiedTime)",
            )
            .execute()
        )
        files = result.get("files", [])
        if not files:
            return "Sin resultados en Drive."
        return "\n".join(
            f"- {f['name']} ({f.get('mimeType', '')}) [id: {f['id']}]"
            for f in files
        )

    return _guard(run)


@tool
def drive_leer(archivo_id: str) -> str:
    """Lee un documento de Drive como texto (Docs, Sheets, texto)."""
    def run():
        service = get_service("drive", "v3")
        meta = service.files().get(fileId=archivo_id, fields="name,mimeType").execute()
        mime = meta.get("mimeType", "")
        if mime.startswith("application/vnd.google-apps"):
            export_mime = (
                "text/csv" if mime.endswith("spreadsheet") else "text/plain"
            )
            data = (
                service.files()
                .export(fileId=archivo_id, mimeType=export_mime)
                .execute()
            )
        else:
            data = service.files().get_media(fileId=archivo_id).execute()
        text = data.decode("utf-8", "replace") if isinstance(data, bytes) else str(data)
        return f"{meta.get('name')}\n\n{text[:8000]}"

    return _guard(run)


GOOGLE_TOOLS = [
    google_eventos,
    google_crear_evento,
    google_mover_evento,
    google_borrar_evento,
    gmail_buscar,
    gmail_leer,
    gmail_enviar,
    gmail_borrador,
    gmail_archivar,
    drive_buscar,
    drive_leer,
]

GOOGLE_WRITE_TOOLS = [
    "google_crear_evento",
    "google_mover_evento",
    "google_borrar_evento",
    "gmail_enviar",
    "gmail_borrador",
    "gmail_archivar",
]
