"""Reglas de eventos personalizables, sin tocar código.

Define en `reglas.yaml` (o la ruta de MUSE_RULES_FILE) qué quieres
que tu Muse vigile. Plantilla comentada en `reglas.example.yaml`:

```yaml
reglas:
  - nombre: Entradas del concierto
    tipo: url_cambia
    url: https://ejemplo.com/concierto
    contiene: "Comprar entradas"   # opcional; sin él, cualquier cambio
    intervalo_minutos: 30          # opcional
  - nombre: Blog favorito
    tipo: rss
    url: https://ejemplo.com/feed.xml
  - nombre: Correo del banco
    tipo: correo
    de: banco                      # y/o asunto:
    asunto: extracto
  - nombre: Facturas nuevas
    tipo: archivo
    carpeta: ~/Descargas
    patron: "factura*.pdf"
  - nombre: Vuelos
    tipo: calendario
    palabra_clave: vuelo
    antelacion_minutos: 1440
```

Cada regla: `nombre`, `tipo`, `activa` (true por defecto) e
`intervalo_minutos` opcional. Se evalúan en cada pasada de
`mi-muse vigilar`, con primera pasada silenciosa, deduplicación en
la tabla de avisos, horas de silencio y límite diario proactivo.
Una regla mal formada se avisa por consola y se ignora; un error en
una regla no tumba el vigilante. Las URL reutilizan la protección
SSRF de la navegación web: solo http/https públicos.

Crear o editar reglas es editar el archivo: el agente solo puede
listarlas con `listar_reglas`, nunca modificarlas.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from langchain.tools import tool

from mi_muse.memory import connect

TZ = ZoneInfo("Europe/Madrid")
RULE_TYPES = {"url_cambia", "rss", "correo", "archivo", "calendario"}
REQUIRED = {
    "url_cambia": ("url",),
    "rss": ("url",),
    "correo": (),  # de y/o asunto, validado aparte
    "archivo": ("carpeta",),
    "calendario": ("palabra_clave",),
}
_printed_errors: set[str] = set()


def rules_file() -> Path:
    configured = os.getenv("MUSE_RULES_FILE")
    return (
        Path(configured).expanduser()
        if configured
        else Path.cwd() / "reglas.yaml"
    )


def _validate(raw: object, index: int) -> tuple[dict | None, str | None]:
    if not isinstance(raw, dict):
        return None, f"regla #{index}: no es un mapa YAML"
    nombre = str(raw.get("nombre", "")).strip()
    tipo = str(raw.get("tipo", "")).strip()
    if not nombre:
        return None, f"regla #{index}: falta «nombre»"
    if tipo not in RULE_TYPES:
        return None, (
            f"regla «{nombre}»: tipo no válido {tipo!r} "
            f"(válidos: {', '.join(sorted(RULE_TYPES))})"
        )
    for field in REQUIRED[tipo]:
        if not str(raw.get(field, "")).strip():
            return None, f"regla «{nombre}»: falta «{field}»"
    if tipo == "correo" and not (
        str(raw.get("de", "")).strip() or str(raw.get("asunto", "")).strip()
    ):
        return None, f"regla «{nombre}»: correo necesita «de» y/o «asunto»"
    intervalo = raw.get("intervalo_minutos")
    if intervalo is not None:
        try:
            intervalo = float(intervalo)
            if intervalo <= 0:
                raise ValueError
        except (TypeError, ValueError):
            return None, f"regla «{nombre}»: intervalo_minutos no válido"
    antelacion = raw.get("antelacion_minutos", 60)
    try:
        antelacion = float(antelacion)
        if antelacion <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return None, f"regla «{nombre}»: antelacion_minutos no válido"
    rule = dict(raw)
    rule.update(
        nombre=nombre,
        tipo=tipo,
        activa=bool(raw.get("activa", True)),
        intervalo_minutos=intervalo,
        antelacion_minutos=antelacion,
    )
    return rule, None


def load_rules(path: Path | None = None) -> tuple[list[dict], list[str]]:
    """Lee y valida reglas.yaml. Devuelve (reglas, errores)."""
    path = path or rules_file()
    if not path.exists():
        return [], []
    try:
        import yaml

        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [], [f"{path.name}: no se pudo leer ({exc})"]
    if data is None:
        return [], []
    items = data.get("reglas") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return [], [f"{path.name}: se esperaba una lista bajo «reglas:»"]
    rules, errors = [], []
    for index, raw in enumerate(items, start=1):
        rule, error = _validate(raw, index)
        if error:
            errors.append(error)
        else:
            rules.append(rule)
    return rules, errors


def format_rules() -> str:
    path = rules_file()
    rules, errors = load_rules(path)
    if not path.exists():
        return (
            f"No hay archivo de reglas ({path}). Copia reglas.example.yaml "
            "como reglas.yaml y edítalo a tu gusto."
        )
    lines = []
    for rule in rules:
        estado = "activa" if rule["activa"] else "inactiva"
        extra = (
            f", cada {rule['intervalo_minutos']:g} min"
            if rule["intervalo_minutos"]
            else ""
        )
        lines.append(f"- {rule['nombre']} · {rule['tipo']} · {estado}{extra}")
    if not lines:
        lines.append("Sin reglas válidas en el archivo.")
    for error in errors:
        lines.append(f"⚠ {error} (ignorada)")
    return "\n".join(lines)


@tool
def listar_reglas() -> str:
    """Lista las reglas de eventos de reglas.yaml y su estado.

    Solo lectura: crear o editar reglas es editar el archivo
    reglas.yaml; tú no puedes modificarlo.
    """
    return format_rules()


RULE_TOOLS = [listar_reglas]


# ------------------------------------------------------------------- estado
def _ensure_state(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS reglas_estado (
            clave TEXT PRIMARY KEY,
            valor TEXT NOT NULL,
            actualizado TEXT NOT NULL
        )
        """
    )


def _state_get(key: str) -> str | None:
    conn = connect()
    try:
        _ensure_state(conn)
        row = conn.execute(
            "SELECT valor FROM reglas_estado WHERE clave = ?", (key,)
        ).fetchone()
        return row["valor"] if row else None
    finally:
        conn.close()


def _state_set(key: str, value: str, now: datetime) -> None:
    conn = connect()
    try:
        _ensure_state(conn)
        conn.execute(
            "INSERT INTO reglas_estado (clave, valor, actualizado)"
            " VALUES (?, ?, ?)"
            " ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor,"
            " actualizado = excluded.actualizado",
            (key, value, now.isoformat(timespec="seconds")),
        )
        conn.commit()
    finally:
        conn.close()


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]


def _default_fetch(url: str) -> str:
    """Descarga con la protección SSRF existente y devuelve texto."""
    from mi_muse.web import _fetch, html_to_text

    response = _fetch(url)
    content_type = response.headers.get("content-type", "")
    if "html" in content_type:
        return html_to_text(response.text)
    return response.text


# -------------------------------------------------------------- tipos de regla
def _check_url(rule: dict, notifier, now: datetime, fetcher) -> int:
    from mi_muse.watcher import _emit

    text = fetcher(str(rule["url"]))
    digest = _hash(text)
    contiene = str(rule.get("contiene", "")).strip()
    state_key = f"url:{rule['nombre']}"
    previous = _state_get(state_key)
    _state_set(state_key, digest, now)
    if previous is None:
        if contiene:
            _state_set(
                state_key + ":contiene",
                "1" if contiene.lower() in text.lower() else "0",
                now,
            )
        return 0  # primera lectura: línea base, sin avisar
    if contiene:
        present = contiene.lower() in text.lower()
        was_present = _state_get(state_key + ":contiene") == "1"
        _state_set(state_key + ":contiene", "1" if present else "0", now)
        if present and not was_present:
            return int(
                _emit(
                    f"regla:{rule['nombre']}:contiene:{digest}",
                    f"🔔 {rule['nombre']}: ya aparece «{contiene}» en "
                    f"{rule['url']}",
                    notifier,
                    now=now,
                )
            )
        return 0
    if digest != previous:
        return int(
            _emit(
                f"regla:{rule['nombre']}:url:{digest}",
                f"🔔 {rule['nombre']}: la página ha cambiado: {rule['url']}",
                notifier,
                now=now,
            )
        )
    return 0


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def parse_feed(xml_text: str) -> list[dict]:
    """Entradas RSS/Atom: título, enlace e identificador estable."""
    root = ET.fromstring(xml_text)
    entries = []
    for item in root.iter():
        if _local(item.tag) not in {"item", "entry"}:
            continue
        title = link = guid = ""
        for child in item:
            name = _local(child.tag)
            if name == "title":
                title = (child.text or "").strip()
            elif name == "link":
                link = (child.text or child.get("href") or "").strip()
            elif name in {"guid", "id"}:
                guid = (child.text or "").strip()
        if title or link:
            entries.append(
                {"titulo": title, "enlace": link, "id": guid or link or title}
            )
    return entries[:20]


def _check_rss(rule: dict, notifier, now: datetime, fetcher) -> int:
    from mi_muse.watcher import _emit

    sent = 0
    for entry in parse_feed(fetcher(str(rule["url"]))):
        text = f"📰 {rule['nombre']}: {entry['titulo']}"
        if entry["enlace"]:
            text += f"\n{entry['enlace']}"
        sent += _emit(
            f"regla:{rule['nombre']}:rss:{_hash(entry['id'])}", text, notifier,
            now=now,
        )
    return sent


def _check_mail(rule: dict, notifier, now: datetime, fetcher) -> int:
    from mi_muse.watcher import _emit

    sender = str(rule.get("de", "")).strip()
    subject = str(rule.get("asunto", "")).strip()
    sent = 0
    try:
        from mi_muse.google_tools import get_service, load_credentials

        if load_credentials() is not None:
            query = "is:unread newer_than:2d"
            if sender:
                query += f" from:({sender})"
            if subject:
                query += f" subject:({subject})"
            service = get_service("gmail", "v1")
            result = (
                service.users()
                .messages()
                .list(userId="me", q=query, maxResults=10)
                .execute()
            )
            for ref in result.get("messages", []):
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
                sent += _emit(
                    f"regla:{rule['nombre']}:gmail:{ref['id']}",
                    f"📩 {rule['nombre']}: correo de "
                    f"{headers.get('from', '?')}: "
                    f"{headers.get('subject', '(sin asunto)')}",
                    notifier,
                    now=now,
                )
            return sent
    except Exception:
        pass
    host, user, password = (
        os.getenv("IMAP_HOST"),
        os.getenv("IMAP_USER"),
        os.getenv("IMAP_PASSWORD"),
    )
    if not (host and user and password):
        return 0
    import email
    import imaplib

    with imaplib.IMAP4_SSL(host) as mailbox:
        mailbox.login(user, password)
        mailbox.select(os.getenv("IMAP_MAILBOX", "INBOX"), readonly=True)
        _, data = mailbox.search(None, "UNSEEN")
        for num in (data[0].split() if data and data[0] else [])[-20:]:
            _, fetched = mailbox.fetch(num, "(BODY.PEEK[HEADER])")
            raw = fetched[0][1] if fetched and fetched[0] else b""
            message = email.message_from_bytes(raw)
            from_header = message.get("From", "")
            subject_header = message.get("Subject", "")
            if sender and sender.lower() not in from_header.lower():
                continue
            if subject and subject.lower() not in subject_header.lower():
                continue
            message_id = message.get("Message-ID") or num.decode()
            sent += _emit(
                f"regla:{rule['nombre']}:imap:{message_id}",
                f"📩 {rule['nombre']}: correo de {from_header}: "
                f"{subject_header or '(sin asunto)'}",
                notifier,
                now=now,
            )
    return sent


def _check_files(rule: dict, notifier, now: datetime, fetcher) -> int:
    from mi_muse.watcher import _emit

    base = Path(str(rule["carpeta"])).expanduser()
    if not base.is_dir():
        return 0
    pattern = str(rule.get("patron", "*")).strip() or "*"
    sent = 0
    for path in sorted(base.glob(pattern)):
        if not path.is_file():
            continue
        key = (
            f"regla:{rule['nombre']}:archivo:{path.resolve()}:"
            f"{int(path.stat().st_mtime)}"
        )
        sent += _emit(key, f"📄 {rule['nombre']}: {path}", notifier, now=now)
    return sent


def _check_calendar(rule: dict, notifier, now: datetime, fetcher) -> int:
    from mi_muse.watcher import _emit

    keyword = str(rule["palabra_clave"]).strip().lower()
    lead = timedelta(minutes=rule["antelacion_minutos"])
    sent = 0
    try:
        from mi_muse.google_tools import get_service, load_credentials

        if load_credentials() is not None:
            service = get_service("calendar", "v3")
            result = (
                service.events()
                .list(
                    calendarId="primary",
                    timeMin=now.isoformat(),
                    timeMax=(now + lead).isoformat(),
                    singleEvents=True,
                    orderBy="startTime",
                )
                .execute()
            )
            for event in result.get("items", []):
                title = event.get("summary", "")
                if keyword not in title.lower():
                    continue
                start = event.get("start", {}).get("dateTime") or event.get(
                    "start", {}
                ).get("date", "")
                sent += _emit(
                    f"regla:{rule['nombre']}:evento:{event.get('id')}:{start}",
                    f"⏰ {rule['nombre']}: {title} ({start})",
                    notifier,
                    now=now,
                )
            return sent
    except Exception:
        pass
    sources = [
        s.strip()
        for s in os.getenv("CALENDAR_ICS_URLS", "").split(",")
        if s.strip()
    ]
    if not sources:
        return 0
    from mi_muse.connectors import parse_ics

    days = max(1, int(lead.total_seconds() // 86400) + 1)
    for source in sources:
        if source.startswith("http"):
            text = fetcher(source)
        else:
            text = Path(source).expanduser().read_text(encoding="utf-8")
        for line in parse_ics(text, days=days, now=now):
            if keyword in line.lower():
                sent += _emit(
                    f"regla:{rule['nombre']}:ical:{_hash(line)}",
                    f"⏰ {rule['nombre']}: {line.lstrip('- ')}",
                    notifier,
                    now=now,
                )
    return sent


CHECKERS = {
    "url_cambia": _check_url,
    "rss": _check_rss,
    "correo": _check_mail,
    "archivo": _check_files,
    "calendario": _check_calendar,
}


def check_rules(notifier=None, now: datetime | None = None, fetcher=None) -> int:
    """Evalúa las reglas activas respetando su intervalo propio."""
    from mi_muse.watcher import notify

    notifier = notifier or notify
    now = now or datetime.now(TZ)
    fetcher = fetcher or _default_fetch
    rules, errors = load_rules()
    for error in errors:
        if error not in _printed_errors:
            print(f"Aviso: {error}; se ignora.", flush=True)
            _printed_errors.add(error)
    sent = 0
    for rule in rules:
        if not rule["activa"]:
            continue
        interval = rule["intervalo_minutos"]
        last_key = f"ultima:{rule['nombre']}"
        if interval:
            last = _state_get(last_key)
            if last:
                try:
                    if now - datetime.fromisoformat(last) < timedelta(
                        minutes=interval
                    ):
                        continue
                except ValueError:
                    pass
        _state_set(last_key, now.isoformat(timespec="seconds"), now)
        try:
            sent += CHECKERS[rule["tipo"]](rule, notifier, now, fetcher)
        except Exception as exc:
            print(
                f"Aviso: la regla «{rule['nombre']}» falló: {exc}",
                flush=True,
            )
    return sent
