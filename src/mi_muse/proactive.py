"""Capa de proactividad: briefing diario e ideas preparadas.

Más allá de reaccionar a eventos (watcher.py), tu Muse se adelanta:

- **Briefing diario** a la hora de MUSE_BRIEFING_TIME (08:00 por
  defecto, Europe/Madrid): eventos del día, correo sin leer,
  cumpleaños próximos, objetivos y próximo paso, tareas programadas
  y documentos recientes. Una vez al día, sin duplicados.
- **Ideas proactivas** cada MUSE_IDEAS_INTERVAL_HOURS horas (24 por
  defecto, 0 = apagado): una propuesta preparada a partir de tu
  perfil, objetivos, personas y conversaciones recientes, generada
  con el agente en modo solo lectura. Queda pendiente hasta que la
  aceptes o descartes; aceptar nunca ejecuta nada por sí solo.

Preferencias y anti-spam, todo en .env:

- MUSE_PROACTIVE=0 apaga toda la proactividad.
- MUSE_QUIET_HOURS=23:00-08:00: en silencio no se avisa, salvo
  eventos inminentes del calendario.
- MUSE_PROACTIVE_PREFS: texto libre con qué quieres y qué no
  quieres recibir; se inyecta al generar briefing e ideas.
- MUSE_PROACTIVE_MAX_PER_DAY: límite diario de avisos proactivos
  (briefing, ideas, cumpleaños, objetivos parados).
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from mi_muse.identity import agent_name, user_name
from mi_muse.memory import connect, read_profile

TZ = ZoneInfo("Europe/Madrid")
WEEKDAYS = [
    "lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo",
]
MONTHS = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
    "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]


# ------------------------------------------------------------- preferencias
def proactive_enabled() -> bool:
    return os.getenv("MUSE_PROACTIVE", "1").strip() != "0"


def proactive_prefs() -> str:
    return os.getenv("MUSE_PROACTIVE_PREFS", "").strip()


def _parse_hhmm(value: str) -> time | None:
    try:
        hour, minute = value.strip().split(":")
        return time(int(hour), int(minute))
    except (ValueError, AttributeError):
        return None


def quiet_hours() -> tuple[time, time] | None:
    raw = os.getenv("MUSE_QUIET_HOURS", "23:00-08:00").strip()
    if raw.lower() in {"", "off", "ninguna"}:
        return None
    parts = raw.split("-")
    if len(parts) != 2:
        return None
    start, end = _parse_hhmm(parts[0]), _parse_hhmm(parts[1])
    return (start, end) if start and end else None


def in_quiet_hours(now: datetime | None = None) -> bool:
    window = quiet_hours()
    if not window:
        return False
    start, end = window
    current = (now or datetime.now(TZ)).time()
    if start <= end:
        return start <= current < end
    return current >= start or current < end  # cruza medianoche


def max_per_day() -> int:
    try:
        return max(0, int(os.getenv("MUSE_PROACTIVE_MAX_PER_DAY", "5")))
    except ValueError:
        return 5


def sent_today(now: datetime | None = None) -> int:
    """Avisos proactivos ya enviados hoy (tabla avisos del watcher)."""
    today = (now or datetime.now(TZ)).date().isoformat()
    conn = connect()
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS avisos ("
            " clave TEXT PRIMARY KEY, texto TEXT NOT NULL, creado TEXT NOT NULL)"
        )
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM avisos WHERE substr(creado, 1, 10) = ?"
            " AND (clave LIKE 'briefing:%' OR clave LIKE 'idea:%'"
            "      OR clave LIKE 'cumpleanos:%'"
            "      OR clave LIKE 'objetivo-parado:%'"
            "      OR clave LIKE 'regla:%')",
            (today,),
        ).fetchone()
        return int(row["n"])
    finally:
        conn.close()


def can_notify(now: datetime | None = None, urgent: bool = False) -> bool:
    """¿Se puede avisar ahora? Urgente = evento inminente: siempre."""
    if urgent:
        return True
    if not proactive_enabled():
        return False
    if in_quiet_hours(now):
        return False
    limit = max_per_day()
    return limit == 0 or sent_today(now) < limit


# ----------------------------------------------------------------- briefing
def _section(title: str, body: str) -> str:
    return f"{title}\n{body.strip()}"


def _events_section() -> str:
    try:
        from mi_muse.google_tools import google_eventos, load_credentials

        if load_credentials() is not None:
            text = google_eventos.invoke({"dias": 1})
            if text and "no autorizado" not in text.lower():
                return text
    except Exception:
        pass
    if os.getenv("CALENDAR_ICS_URLS"):
        try:
            from mi_muse.connectors import proximos_eventos

            return proximos_eventos.invoke({"dias": 1})
        except Exception:
            return ""
    return ""


def _mail_section() -> str:
    try:
        from mi_muse.google_tools import gmail_buscar, load_credentials

        if load_credentials() is not None:
            text = gmail_buscar.invoke(
                {"consulta": "is:unread newer_than:2d", "limite": 5}
            )
            if text and "no autorizado" not in text.lower():
                return "" if text == "Sin resultados." else text
    except Exception:
        pass
    if os.getenv("IMAP_HOST") and os.getenv("IMAP_USER"):
        try:
            from mi_muse.connectors import leer_correos_recientes

            text = leer_correos_recientes.invoke({"limite": 5})
            return text[:1500]
        except Exception:
            return ""
    return ""


def compose_briefing(now: datetime | None = None) -> str:
    """Compone el briefing con lo disponible; omite secciones vacías."""
    now = now or datetime.now(TZ)
    header = (
        f"☀️ Briefing de {agent_name()} — {WEEKDAYS[now.weekday()]} "
        f"{now.day} de {MONTHS[now.month - 1]}"
    )
    sections = [header]
    prefs = proactive_prefs()
    if prefs:
        sections.append(f"(Teniendo en cuenta tus preferencias: {prefs})")

    events = _events_section()
    if events:
        sections.append(_section("📅 Hoy:", events))

    mail = _mail_section()
    if mail:
        sections.append(_section("📩 Correo sin leer:", mail))

    try:
        from mi_muse.people import upcoming_birthdays

        birthdays = upcoming_birthdays(
            today=now.date(), in_days=tuple(range(8))
        )
        if birthdays:
            lines = []
            for person in birthdays:
                when = (
                    "hoy"
                    if person["en_dias"] == 0
                    else f"en {person['en_dias']} días ({person['fecha']:%d/%m})"
                )
                lines.append(f"- 🎂 {person['nombre']}: {when}")
            sections.append(_section("Cumpleaños próximos:", "\n".join(lines)))
    except Exception:
        pass

    try:
        from mi_muse.goals import list_goals, stale_goals

        goals = list_goals("activo")
        if goals:
            stale_ids = {g["id"] for g in stale_goals(today=now.date())}
            lines = []
            for goal in goals:
                line = f"- 🎯 {goal['titulo']}"
                if goal["fecha_objetivo"]:
                    line += f" (para el {goal['fecha_objetivo']})"
                if goal["proximo_paso"]:
                    line += f"\n  Próximo paso: {goal['proximo_paso']}"
                if goal["id"] in stale_ids:
                    line += "\n  ⚠ Sin progreso reciente."
                lines.append(line)
            sections.append(_section("Objetivos activos:", "\n".join(lines)))
    except Exception:
        pass

    try:
        from mi_muse.scheduler import list_tasks

        tasks = [t for t in list_tasks() if t["activa"]]
        if tasks:
            lines = [f"- ⏰ {t['nombre']} · {t['cron']}" for t in tasks]
            sections.append(_section("Tareas programadas:", "\n".join(lines)))
    except Exception:
        pass

    try:
        from mi_muse.documents import list_documents

        documents = sorted(
            list_documents(), key=lambda d: d["indexado"], reverse=True
        )[:5]
        if documents:
            lines = [
                f"- 📄 {Path(d['ruta']).name} ({d['indexado'][:10]})"
                for d in documents
            ]
            sections.append(_section("Documentos recientes:", "\n".join(lines)))
    except Exception:
        pass

    if len(sections) == 1 or (prefs and len(sections) == 2):
        sections.append(
            "Sin novedades: ni eventos, ni correo, ni cumpleaños ni "
            "objetivos activos que destacar. Buen día."
        )
    return "\n\n".join(sections)


def briefing_time() -> time | None:
    raw = os.getenv("MUSE_BRIEFING_TIME", "08:00").strip()
    if raw.lower() in {"", "off"}:
        return None
    return _parse_hhmm(raw)


def check_briefing(notifier=None, now: datetime | None = None) -> int:
    """Envía el briefing si ya es su hora y no se envió hoy."""
    from mi_muse.watcher import _emit, notify

    notifier = notifier or notify
    now = now or datetime.now(TZ)
    when = briefing_time()
    if when is None or now.time() < when:
        return 0
    if not can_notify(now):
        return 0
    key = f"briefing:{now.date().isoformat()}"
    return int(_emit(key, compose_briefing(now), notifier, now=now))


# -------------------------------------------------------------------- ideas
def _ensure_ideas(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ideas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            titulo TEXT NOT NULL,
            texto TEXT NOT NULL,
            estado TEXT NOT NULL DEFAULT 'pendiente',
            creado TEXT NOT NULL,
            actualizado TEXT NOT NULL
        )
        """
    )


def _now_iso(now: datetime | None = None) -> str:
    return (now or datetime.now(TZ)).isoformat(timespec="seconds")


def save_idea(titulo: str, texto: str, now: datetime | None = None) -> dict:
    conn = connect()
    try:
        _ensure_ideas(conn)
        cursor = conn.execute(
            "INSERT INTO ideas (titulo, texto, creado, actualizado)"
            " VALUES (?, ?, ?, ?)",
            (titulo.strip()[:200], texto.strip(), _now_iso(now), _now_iso(now)),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM ideas WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


def list_ideas(estado: str = "pendiente") -> list[dict]:
    conn = connect()
    try:
        _ensure_ideas(conn)
        if estado in {"pendiente", "aceptada", "descartada"}:
            rows = conn.execute(
                "SELECT * FROM ideas WHERE estado = ? ORDER BY id DESC",
                (estado,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM ideas ORDER BY id DESC"
            ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def set_idea_status(idea_id: int, estado: str) -> dict | None:
    if estado not in {"pendiente", "aceptada", "descartada"}:
        raise ValueError(f"Estado no válido: {estado}")
    conn = connect()
    try:
        _ensure_ideas(conn)
        cursor = conn.execute(
            "UPDATE ideas SET estado = ?, actualizado = ? WHERE id = ?",
            (estado, _now_iso(), idea_id),
        )
        conn.commit()
        if not cursor.rowcount:
            return None
        row = conn.execute(
            "SELECT * FROM ideas WHERE id = ?", (idea_id,)
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


def format_ideas(ideas: list[dict]) -> str:
    if not ideas:
        return "No hay ideas pendientes."
    marks = {"pendiente": "💡", "aceptada": "✅", "descartada": "🗑"}
    lines = []
    for idea in ideas:
        lines.append(
            f"{marks.get(idea['estado'], '💡')} #{idea['id']} "
            f"{idea['titulo']} ({idea['creado'][:10]})"
        )
        if idea["texto"] and idea["texto"] != idea["titulo"]:
            lines.append(f"   {idea['texto'][:300]}")
    lines.append("Acepta con /idea_aceptar <id> o descarta con /idea_descartar <id>.")
    return "\n".join(lines)


def accept_idea(idea_id: int) -> str:
    idea = set_idea_status(idea_id, "aceptada")
    if not idea:
        return f"No existe la idea #{idea_id}."
    return (
        f"✅ Idea #{idea['id']} aceptada: {idea['titulo']}\n"
        "No ejecuto nada por mi cuenta: cuando quieras, dime "
        f"«vamos con la idea #{idea['id']}» y la ponemos en marcha "
        "paso a paso, con tu aprobación en cada acción."
    )


def discard_idea(idea_id: int) -> str:
    idea = set_idea_status(idea_id, "descartada")
    if not idea:
        return f"No existe la idea #{idea_id}."
    return f"🗑 Idea #{idea['id']} descartada: {idea['titulo']}"


def ideas_for_prompt(limit: int = 5) -> str:
    ideas = list_ideas("pendiente")[:limit]
    if not ideas:
        return ""
    lines = [f"- #{i['id']} {i['titulo']}" for i in ideas]
    return (
        "\n\nIdeas proactivas pendientes de decisión:\n"
        + "\n".join(lines)
        + "\nSi acepta una, ponla en marcha paso a paso con su "
        "aprobación; nunca la ejecutes sin que lo pida."
    )


def _recent_conversations(limit: int = 20) -> str:
    conn = connect()
    try:
        try:
            rows = conn.execute(
                "SELECT rol, texto, creado FROM mensajes ORDER BY id DESC"
                " LIMIT ?",
                (limit,),
            ).fetchall()
        except sqlite3.OperationalError:
            return ""
        return "\n".join(
            f"[{r['creado'][:10]} · {r['rol']}] {r['texto'][:200]}"
            for r in reversed(rows)
        )
    finally:
        conn.close()


def idea_prompt() -> str:
    """Contexto para generar una idea: perfil, objetivos, gente, charlas."""
    from mi_muse.goals import format_goals, list_goals
    from mi_muse.people import format_people, list_people

    parts = [
        f"Prepara UNA propuesta útil y concreta para {user_name()}, "
        "como su agente personal que se adelanta. Que sea accionable "
        "esta semana, pequeña y con el primer paso claro. Nada de "
        "consejos genéricos: apóyate en lo que sabes de él.",
        "Formato: primera línea el título breve; después 3-6 líneas "
        "con qué propones, por qué ahora y el primer paso.",
        "No uses herramientas de escritura ni ejecutes nada: solo "
        "redacta la propuesta.",
    ]
    prefs = proactive_prefs()
    if prefs:
        parts.append(f"Preferencias de proactividad de {user_name()}: {prefs}")
    profile = read_profile()
    if profile:
        parts.append(f"Perfil:\n{profile[:2000]}")
    goals = list_goals("activo")
    if goals:
        parts.append(f"Objetivos activos:\n{format_goals(goals)}")
    people = list_people()
    if people:
        parts.append(f"Personas importantes:\n{format_people(people)}")
    recent = _recent_conversations()
    if recent:
        parts.append(f"Conversaciones recientes:\n{recent}")
    return "\n\n".join(parts)


def generate_idea(agent=None, now: datetime | None = None) -> dict | None:
    """Genera y guarda una idea con el agente en modo solo lectura."""
    if agent is None:
        from mi_muse.agent import build_agent

        # Sin humano delante: escrituras bloqueadas por defecto.
        agent = build_agent(require_approval=False)
    try:
        result = agent.invoke(
            {"messages": [{"role": "user", "content": idea_prompt()}]},
            {"configurable": {"thread_id": "ideas-proactivas"}},
        )
        text = str(result["messages"][-1].content).strip()
    except Exception as exc:
        print(f"Aviso: no pude generar una idea: {exc}", flush=True)
        return None
    if not text:
        return None
    title = text.splitlines()[0].strip().lstrip("#").strip()[:200]
    return save_idea(title or "Idea", text, now=now)


def ideas_interval_hours() -> float:
    try:
        return float(os.getenv("MUSE_IDEAS_INTERVAL_HOURS", "24"))
    except ValueError:
        return 24.0


def check_ideas(notifier=None, now: datetime | None = None, agent=None) -> int:
    """Genera una idea si toca por intervalo y avisa de ella."""
    from mi_muse.watcher import _emit, notify

    notifier = notifier or notify
    now = now or datetime.now(TZ)
    interval = ideas_interval_hours()
    if interval <= 0 or not can_notify(now):
        return 0
    existing = list_ideas("todas")
    if existing:
        last = datetime.fromisoformat(existing[0]["creado"])
        if now - last < timedelta(hours=interval):
            return 0
    idea = generate_idea(agent=agent, now=now)
    if not idea:
        return 0
    text = (
        f"💡 Idea para ti: {idea['titulo']}\n{idea['texto']}\n\n"
        f"Acepta con /idea_aceptar {idea['id']} o descarta con "
        f"/idea_descartar {idea['id']}."
    )
    return int(_emit(f"idea:{idea['id']}", text, notifier, now=now))
