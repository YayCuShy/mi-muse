"""Proactividad real: reaccionar a eventos, no solo a horarios.

`mi-muse vigilar` revisa cada MUSE_WATCH_INTERVAL segundos (300 por
defecto):

- Correo nuevo sin leer en Gmail (OAuth) o IMAP, filtrado por
  MUSE_WATCH_MAIL_QUERY si quieres solo lo importante.
- Eventos de Google Calendar que empiezan en los próximos
  MUSE_WATCH_EVENT_LEAD_MINUTES minutos (30 por defecto).
- Archivos nuevos en las carpetas de MUSE_WATCH_DIRS, que además se
  indexan solos si son documentos.
- Cumpleaños de tus personas importantes: hoy y dentro de 7 días.
- Objetivos activos sin progreso en MUSE_GOAL_STALE_DAYS días
  (7 por defecto; 0 lo apaga).

Cada aviso se registra en SQLite para no repetirlo nunca, y se envía
por Telegram y/o webhook, igual que el scheduler. Solo lee: la
proactividad avisa, no actúa sin ti.

Además, este proceso ejecuta la capa de proactividad (proactive.py):
el briefing diario a su hora y las ideas periódicas. Respeta
MUSE_PROACTIVE, las horas de silencio y el límite diario de avisos;
los eventos inminentes del calendario avisan siempre.
"""

from __future__ import annotations

import os
import sqlite3
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from mi_muse.memory import connect

TZ = ZoneInfo("Europe/Madrid")


def _ensure(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS avisos (
            clave TEXT PRIMARY KEY,
            texto TEXT NOT NULL,
            creado TEXT NOT NULL
        )
        """
    )


def already_notified(key: str) -> bool:
    conn = connect()
    try:
        _ensure(conn)
        row = conn.execute(
            "SELECT 1 FROM avisos WHERE clave = ?", (key,)
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def mark_notified(
    key: str, text: str, now: datetime | None = None
) -> bool:
    """Registra el aviso. False si ya existía (no repetir)."""
    conn = connect()
    try:
        _ensure(conn)
        cursor = conn.execute(
            "INSERT OR IGNORE INTO avisos (clave, texto, creado) VALUES (?, ?, ?)",
            (
                key,
                text,
                (now or datetime.now(TZ)).isoformat(timespec="seconds"),
            ),
        )
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def notify(text: str, urgent: bool = False, force: bool = False,
           echo: bool = True, now: datetime | None = None) -> bool:
    """Envía el aviso. False si la proactividad lo frena (apagada,
    horas de silencio o límite diario); en ese caso no se marca como
    enviado y se reintentará en la siguiente pasada. Los eventos
    inminentes (urgent) y los envíos pedidos a mano (force) pasan."""
    if not force:
        from mi_muse.proactive import can_notify

        if not can_notify(now, urgent=urgent):
            return False
    if echo:
        print(text, flush=True)
    webhook = os.getenv("MUSE_WEBHOOK_URL")
    if webhook:
        try:
            import httpx

            httpx.post(
                webhook,
                json={"title": "Mi Muse", "text": text, "content": text},
                timeout=15,
            )
        except Exception:
            pass
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    user_ids = os.getenv("TELEGRAM_ALLOWED_USER_IDS", "")
    if token and user_ids:
        try:
            import httpx

            for user_id in user_ids.split(","):
                if user_id.strip():
                    httpx.post(
                        f"https://api.telegram.org/bot{token}/sendMessage",
                        json={"chat_id": int(user_id), "text": text},
                        timeout=15,
                    )
        except Exception:
            pass
    return True


def _emit(
    key: str,
    text: str,
    notifier=notify,
    urgent: bool = False,
    now: datetime | None = None,
) -> bool:
    if already_notified(key):
        return False
    # Primero enviar, después marcar: si el aviso se frena por
    # silencio/apagado/límite, no queda registrado y se reintenta.
    if notifier is notify:
        sent = notify(text, urgent=urgent, now=now)
    else:
        sent = notifier(text)
    if sent is False:
        return False
    marked = mark_notified(key, text, now=now)
    if marked:
        from mi_muse.activity import log_activity

        log_activity("vigilar", key.split(":")[0], "enviado", text)
    return marked


# ------------------------------------------------------------------ correo
def check_gmail(notifier=notify) -> int:
    from mi_muse.google_tools import get_service, load_credentials

    if load_credentials() is None:
        return 0
    query = os.getenv("MUSE_WATCH_MAIL_QUERY", "is:unread newer_than:1d")
    service = get_service("gmail", "v1")
    result = (
        service.users()
        .messages()
        .list(userId="me", q=query, maxResults=10)
        .execute()
    )
    sent = 0
    for ref in result.get("messages", []):
        key = f"gmail:{ref['id']}"
        if already_notified(key):
            continue
        message = (
            service.users()
            .messages()
            .get(userId="me", id=ref["id"], format="metadata")
            .execute()
        )
        headers = {
            h["name"].lower(): h["value"]
            for h in message.get("payload", {}).get("headers", [])
        }
        text = (
            f"📩 Correo nuevo de {headers.get('from', '?')}: "
            f"{headers.get('subject', '(sin asunto)')}"
        )
        sent += _emit(key, text, notifier)
    return sent


def check_imap(notifier=notify) -> int:
    host = os.getenv("IMAP_HOST")
    user = os.getenv("IMAP_USER")
    password = os.getenv("IMAP_PASSWORD")
    if not (host and user and password):
        return 0
    import email
    import imaplib
    from email.header import decode_header

    sent = 0
    with imaplib.IMAP4_SSL(host) as mailbox:
        mailbox.login(user, password)
        mailbox.select(os.getenv("IMAP_MAILBOX", "INBOX"), readonly=True)
        _, data = mailbox.search(None, "UNSEEN")
        for num in (data[0].split() if data and data[0] else [])[-10:]:
            _, fetched = mailbox.fetch(num, "(BODY.PEEK[HEADER])")
            raw = fetched[0][1] if fetched and fetched[0] else b""
            message = email.message_from_bytes(raw)
            message_id = message.get("Message-ID") or num.decode()
            subject = message.get("Subject", "(sin asunto)")
            decoded = decode_header(subject)
            subject = "".join(
                part.decode(charset or "utf-8", "replace")
                if isinstance(part, bytes)
                else part
                for part, charset in decoded
            )
            text = f"📩 Correo nuevo de {message.get('From', '?')}: {subject}"
            sent += _emit(f"imap:{message_id}", text, notifier)
    return sent


# --------------------------------------------------------------- calendario
def check_calendar(notifier=notify, now: datetime | None = None) -> int:
    from mi_muse.google_tools import get_service, load_credentials

    if load_credentials() is None:
        return 0
    lead = int(os.getenv("MUSE_WATCH_EVENT_LEAD_MINUTES", "30"))
    now = now or datetime.now(TZ)
    service = get_service("calendar", "v3")
    result = (
        service.events()
        .list(
            calendarId="primary",
            timeMin=now.isoformat(),
            timeMax=(now + timedelta(minutes=lead)).isoformat(),
            singleEvents=True,
            orderBy="startTime",
        )
        .execute()
    )
    sent = 0
    for event in result.get("items", []):
        start = event.get("start", {}).get("dateTime")
        if not start:
            continue
        when = datetime.fromisoformat(start)
        minutes = max(0, int((when - now).total_seconds() // 60))
        text = (
            f"⏰ En {minutes} min: {event.get('summary', '(sin título)')} "
            f"a las {when:%H:%M}"
            + (f" en {event['location']}" if event.get("location") else "")
        )
        sent += _emit(
            f"evento:{event.get('id')}:{start}", text, notifier,
            urgent=True, now=now,
        )
    return sent


# ----------------------------------------------------------------- carpetas
def check_folders(notifier=notify) -> int:
    configured = os.getenv("MUSE_WATCH_DIRS", "")
    if not configured:
        return 0
    from mi_muse.documents import EXTENSIONS, index_file

    sent = 0
    for part in configured.replace(";", ":").split(":"):
        base = Path(part.strip()).expanduser()
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file() or any(
                p.startswith(".") for p in path.parts
            ):
                continue
            key = f"archivo:{path.resolve()}:{int(path.stat().st_mtime)}"
            if already_notified(key):
                continue
            indexed = ""
            if path.suffix.lower() in EXTENSIONS:
                try:
                    index_file(path)
                    indexed = " Ya está indexado: puedes preguntarme por él."
                except Exception:
                    pass
            sent += _emit(key, f"📄 Archivo nuevo: {path}.{indexed}", notifier)
    return sent



# ------------------------------------------------- personas y objetivos
def check_birthdays(notifier=notify, today: date | None = None) -> int:
    from mi_muse.people import upcoming_birthdays

    now = datetime.combine(today, datetime.min.time(), TZ) if today else None

    sent = 0
    for person in upcoming_birthdays(today=today):
        when = person["fecha"]
        key = f"cumpleanos:{person['id']}:{when.year}:{person['en_dias']}"
        if person["en_dias"] == 0:
            text = f"🎂 Hoy es el cumpleaños de {person['nombre']}."
        else:
            text = (
                f"🎂 En {person['en_dias']} días ({when:%d/%m}) es el "
                f"cumpleaños de {person['nombre']}."
            )
        if person["notas"]:
            text += f" Notas: {person['notas']}"
        sent += _emit(key, text, notifier, now=now)
    return sent


def check_stale_goals(notifier=notify, today: date | None = None) -> int:
    from mi_muse.goals import stale_goals

    now = datetime.combine(today, datetime.min.time(), TZ) if today else None

    sent = 0
    for goal in stale_goals(today=today):
        # La clave incluye la última actividad: un aviso por racha
        # parada; si hay progreso y vuelve a pararse, avisa otra vez.
        key = f"objetivo-parado:{goal['id']}:{goal['ultima_actividad'][:10]}"
        text = (
            f"🎯 Objetivo sin progreso en {goal['dias_parado']} días: "
            f"{goal['titulo']}."
        )
        if goal["proximo_paso"]:
            text += f" Próximo paso: {goal['proximo_paso']}"
        sent += _emit(key, text, notifier, now=now)
    return sent


def check_briefing(notifier=notify) -> int:
    from mi_muse.proactive import check_briefing as _check

    return _check(notifier)


def check_ideas(notifier=notify) -> int:
    from mi_muse.proactive import check_ideas as _check

    return _check(notifier)


def check_rules(notifier=notify) -> int:
    from mi_muse.rules import check_rules as _check

    return _check(notifier)


CHECKS = [
    check_gmail,
    check_imap,
    check_calendar,
    check_folders,
    check_birthdays,
    check_stale_goals,
    check_briefing,
    check_ideas,
    check_rules,
]


def run_once(notifier=notify, checks=None) -> int:
    total = 0
    for check in checks if checks is not None else CHECKS:
        try:
            total += check(notifier)
        except Exception as exc:
            print(f"Aviso: {check.__name__} falló: {exc}", flush=True)
    return total


def run_watcher() -> None:
    interval = int(os.getenv("MUSE_WATCH_INTERVAL", "300"))
    print(
        "Vigilando correo, calendario, carpetas, cumpleaños, objetivos, "
        "briefing e ideas. "
        f"Revisión cada {interval} s. Ctrl+C para parar.",
        flush=True,
    )
    # Primera pasada sin avisar de lo ya existente en carpetas/correo
    # antiguo: se marca como visto y solo avisa de lo nuevo.
    # Cumpleaños y objetivos parados sí avisan desde el principio:
    # son pocos, con fecha, y silenciarlos los haría inútiles.
    if os.getenv("MUSE_WATCH_NOTIFY_EXISTING") != "1":
        run_once(
            notifier=lambda text: None,
            checks=[
                check_gmail, check_imap, check_calendar,
                check_folders, check_rules,
            ],
        )
        print("Estado inicial registrado; avisaré solo de novedades.", flush=True)
    while True:
        run_once()
        time.sleep(interval)
