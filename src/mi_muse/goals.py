"""Objetivos: metas a semanas vista, con progreso y próximo paso.

Tablas `objetivos` y `objetivo_progreso` en el mismo SQLite que la
memoria. Cada objetivo tiene título, descripción, estado
(activo/completado), fecha objetivo opcional, próximo paso y un
historial de progreso con fecha. El vigilante avisa si un objetivo
activo lleva MUSE_GOAL_STALE_DAYS días (7 por defecto) sin progreso.
"""

from __future__ import annotations

import os
import re
import sqlite3
import unicodedata
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from langchain.tools import tool

from mi_muse.identity import user_name
from mi_muse.memory import connect

TZ = ZoneInfo("Europe/Madrid")


def _ensure(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS objetivos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            titulo TEXT NOT NULL,
            titulo_norm TEXT NOT NULL UNIQUE,
            descripcion TEXT NOT NULL DEFAULT '',
            estado TEXT NOT NULL DEFAULT 'activo',
            fecha_objetivo TEXT NOT NULL DEFAULT '',
            proximo_paso TEXT NOT NULL DEFAULT '',
            creado TEXT NOT NULL,
            actualizado TEXT NOT NULL,
            completado_en TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS objetivo_progreso (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            objetivo_id INTEGER NOT NULL REFERENCES objetivos(id),
            nota TEXT NOT NULL,
            creado TEXT NOT NULL
        )
        """
    )


def _normalize(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.lower())
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", ascii_text).strip()


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _validate_date(value: str) -> str:
    value = value.strip()
    if not value:
        return ""
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("Fecha no válida: usa YYYY-MM-DD.") from exc
    return value


def _with_progress(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    goal = dict(row)
    entries = conn.execute(
        "SELECT nota, creado FROM objetivo_progreso"
        " WHERE objetivo_id = ? ORDER BY id DESC LIMIT 5",
        (goal["id"],),
    ).fetchall()
    goal["progreso"] = [dict(entry) for entry in reversed(entries)]
    last = conn.execute(
        "SELECT MAX(creado) AS ultima FROM objetivo_progreso"
        " WHERE objetivo_id = ?",
        (goal["id"],),
    ).fetchone()
    goal["ultima_actividad"] = last["ultima"] or goal["creado"]
    return goal


def _find(conn: sqlite3.Connection, objetivo: str) -> sqlite3.Row | None:
    text = str(objetivo).strip()
    if text.isdigit():
        row = conn.execute(
            "SELECT * FROM objetivos WHERE id = ?", (int(text),)
        ).fetchone()
        if row:
            return row
    row = conn.execute(
        "SELECT * FROM objetivos WHERE titulo_norm = ?", (_normalize(text),)
    ).fetchone()
    if row:
        return row
    # Coincidencia parcial única, para poder decir «el de la media maratón».
    rows = conn.execute(
        "SELECT * FROM objetivos WHERE titulo_norm LIKE ?",
        (f"%{_normalize(text)}%",),
    ).fetchall()
    return rows[0] if len(rows) == 1 else None


def create_goal(
    titulo: str,
    descripcion: str = "",
    fecha_objetivo: str = "",
    proximo_paso: str = "",
) -> dict:
    titulo = titulo.strip()
    if not titulo:
        raise ValueError("El título está vacío.")
    fecha_objetivo = _validate_date(fecha_objetivo)
    conn = connect()
    try:
        _ensure(conn)
        existing = conn.execute(
            "SELECT * FROM objetivos WHERE titulo_norm = ?",
            (_normalize(titulo),),
        ).fetchone()
        if existing:
            return _with_progress(conn, existing)
        cursor = conn.execute(
            "INSERT INTO objetivos (titulo, titulo_norm, descripcion,"
            " fecha_objetivo, proximo_paso, creado, actualizado)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                titulo,
                _normalize(titulo),
                descripcion.strip(),
                fecha_objetivo,
                proximo_paso.strip(),
                _now(),
                _now(),
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM objetivos WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        return _with_progress(conn, row)
    finally:
        conn.close()


def list_goals(estado: str = "activo") -> list[dict]:
    conn = connect()
    try:
        _ensure(conn)
        if estado in {"activo", "completado"}:
            rows = conn.execute(
                "SELECT * FROM objetivos WHERE estado = ?"
                " ORDER BY fecha_objetivo = '', fecha_objetivo, id",
                (estado,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM objetivos ORDER BY estado, id"
            ).fetchall()
        return [_with_progress(conn, row) for row in rows]
    finally:
        conn.close()


def add_progress(objetivo: str, nota: str) -> dict | None:
    nota = nota.strip()
    if not nota:
        raise ValueError("La nota de progreso está vacía.")
    conn = connect()
    try:
        _ensure(conn)
        row = _find(conn, objetivo)
        if not row:
            return None
        conn.execute(
            "INSERT INTO objetivo_progreso (objetivo_id, nota, creado)"
            " VALUES (?, ?, ?)",
            (row["id"], nota, _now()),
        )
        conn.execute(
            "UPDATE objetivos SET actualizado = ? WHERE id = ?",
            (_now(), row["id"]),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM objetivos WHERE id = ?", (row["id"],)
        ).fetchone()
        return _with_progress(conn, updated)
    finally:
        conn.close()


def update_goal(
    objetivo: str,
    proximo_paso: str = "",
    fecha_objetivo: str = "",
    descripcion: str = "",
) -> dict | None:
    fecha_objetivo = _validate_date(fecha_objetivo)
    conn = connect()
    try:
        _ensure(conn)
        row = _find(conn, objetivo)
        if not row:
            return None
        conn.execute(
            "UPDATE objetivos SET proximo_paso = ?, fecha_objetivo = ?,"
            " descripcion = ?, actualizado = ? WHERE id = ?",
            (
                proximo_paso.strip() or row["proximo_paso"],
                fecha_objetivo or row["fecha_objetivo"],
                descripcion.strip() or row["descripcion"],
                _now(),
                row["id"],
            ),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM objetivos WHERE id = ?", (row["id"],)
        ).fetchone()
        return _with_progress(conn, updated)
    finally:
        conn.close()


def complete_goal(objetivo: str) -> dict | None:
    conn = connect()
    try:
        _ensure(conn)
        row = _find(conn, objetivo)
        if not row:
            return None
        conn.execute(
            "UPDATE objetivos SET estado = 'completado', completado_en = ?,"
            " actualizado = ? WHERE id = ?",
            (_now(), _now(), row["id"]),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM objetivos WHERE id = ?", (row["id"],)
        ).fetchone()
        return _with_progress(conn, updated)
    finally:
        conn.close()


def stale_days() -> int:
    try:
        return int(os.getenv("MUSE_GOAL_STALE_DAYS", "7"))
    except ValueError:
        return 7


def stale_goals(
    days: int | None = None, today: date | None = None
) -> list[dict]:
    """Objetivos activos sin progreso desde hace `days` días o más."""
    days = stale_days() if days is None else days
    if days <= 0:
        return []
    today = today or datetime.now(TZ).date()
    limit = today - timedelta(days=days)
    result = []
    for goal in list_goals("activo"):
        last = datetime.fromisoformat(goal["ultima_actividad"]).date()
        if last <= limit:
            result.append({**goal, "dias_parado": (today - last).days})
    return result


def format_goals(goals: list[dict]) -> str:
    if not goals:
        return "No hay objetivos guardados todavía."
    lines = []
    for goal in goals:
        mark = "✅" if goal["estado"] == "completado" else "🎯"
        bits = [f"{mark} #{goal['id']} {goal['titulo']}"]
        if goal["fecha_objetivo"]:
            bits.append(f"para el {goal['fecha_objetivo']}")
        lines.append(" · ".join(bits))
        if goal["descripcion"]:
            lines.append(f"   {goal['descripcion']}")
        if goal["proximo_paso"] and goal["estado"] == "activo":
            lines.append(f"   Próximo paso: {goal['proximo_paso']}")
        for entry in goal.get("progreso", []):
            lines.append(f"   [{entry['creado'][:10]}] {entry['nota']}")
    return "\n".join(lines)


def goals_for_prompt(limit: int = 10) -> str:
    goals = list_goals("activo")[:limit]
    if not goals:
        return ""
    lines = []
    for goal in goals:
        bits = [goal["titulo"]]
        if goal["fecha_objetivo"]:
            bits.append(f"para el {goal['fecha_objetivo']}")
        if goal["proximo_paso"]:
            bits.append(f"próximo paso: {goal['proximo_paso']}")
        lines.append("- " + " · ".join(bits))
    return (
        f"\n\nObjetivos activos de {user_name()}:\n"
        + "\n".join(lines)
        + "\nTenlos presentes: propón el siguiente paso cuando encaje y "
        "registra el progreso con registrar_progreso cuando avance."
    )


@tool
def crear_objetivo(
    titulo: str,
    descripcion: str = "",
    fecha_objetivo: str = "",
    proximo_paso: str = "",
) -> str:
    """Crea un objetivo a semanas vista. Pide aprobación.

    fecha_objetivo en YYYY-MM-DD (opcional). Define siempre un
    proximo_paso concreto y pequeño para poder avanzar.
    """
    goal = create_goal(titulo, descripcion, fecha_objetivo, proximo_paso)
    return f"Objetivo guardado:\n{format_goals([goal])}"


@tool
def listar_objetivos(estado: str = "activo") -> str:
    """Lista objetivos: estado 'activo', 'completado' o 'todos'."""
    return format_goals(list_goals(estado))


@tool
def registrar_progreso(objetivo: str, nota: str) -> str:
    """Registra un avance en un objetivo (por id o título). Pide aprobación."""
    goal = add_progress(objetivo, nota)
    if not goal:
        return f"No encuentro el objetivo «{objetivo}»."
    return f"Progreso registrado:\n{format_goals([goal])}"


@tool
def actualizar_objetivo(
    objetivo: str,
    proximo_paso: str = "",
    fecha_objetivo: str = "",
    descripcion: str = "",
) -> str:
    """Actualiza próximo paso, fecha o descripción de un objetivo. Pide aprobación."""
    goal = update_goal(objetivo, proximo_paso, fecha_objetivo, descripcion)
    if not goal:
        return f"No encuentro el objetivo «{objetivo}»."
    return f"Objetivo actualizado:\n{format_goals([goal])}"


@tool
def completar_objetivo(objetivo: str) -> str:
    """Marca un objetivo como completado. Pide aprobación."""
    goal = complete_goal(objetivo)
    if not goal:
        return f"No encuentro el objetivo «{objetivo}»."
    return f"🎉 Objetivo completado:\n{format_goals([goal])}"


GOAL_TOOLS = [
    crear_objetivo,
    listar_objetivos,
    registrar_progreso,
    actualizar_objetivo,
    completar_objetivo,
]
GOAL_WRITE_TOOLS = [
    "crear_objetivo",
    "registrar_progreso",
    "actualizar_objetivo",
    "completar_objetivo",
]
