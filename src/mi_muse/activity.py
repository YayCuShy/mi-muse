"""Registro de actividad: qué hizo tu Muse y qué aprobaste.

Tabla `actividad` en el mismo SQLite: fecha, origen (cli, telegram,
vigilar, scheduler...), acción, resultado (aprobada, rechazada,
enviado, hecho, error) y un resumen breve. Se alimenta de las
aprobaciones en CLI/Telegram, de los avisos del vigilante
(briefing, ideas, reglas, cumpleaños...) y de las tareas
programadas. Consúltalo con /actividad o `mi-muse actividad`.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo

from mi_muse.memory import connect

TZ = ZoneInfo("Europe/Madrid")


def _ensure(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS actividad (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            creado TEXT NOT NULL,
            origen TEXT NOT NULL,
            accion TEXT NOT NULL,
            resultado TEXT NOT NULL,
            resumen TEXT NOT NULL DEFAULT ''
        )
        """
    )


def log_activity(
    origen: str, accion: str, resultado: str, resumen: str = ""
) -> None:
    """Registra una actividad. Nunca rompe el flujo que la genera."""
    try:
        conn = connect()
        try:
            _ensure(conn)
            conn.execute(
                "INSERT INTO actividad (creado, origen, accion, resultado,"
                " resumen) VALUES (?, ?, ?, ?, ?)",
                (
                    datetime.now(TZ).isoformat(timespec="seconds"),
                    origen,
                    accion,
                    resultado,
                    resumen.strip()[:300],
                ),
            )
            conn.commit()
        finally:
            conn.close()
    except Exception:
        pass


def list_activity(limit: int = 30) -> list[dict]:
    conn = connect()
    try:
        _ensure(conn)
        rows = conn.execute(
            "SELECT * FROM actividad ORDER BY id DESC LIMIT ?",
            (max(1, min(limit, 200)),),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def format_activity(entries: list[dict]) -> str:
    if not entries:
        return "Sin actividad registrada todavía."
    marks = {
        "aprobada": "✅",
        "rechazada": "❌",
        "enviado": "📩",
        "hecho": "✔",
        "error": "⚠",
    }
    lines = []
    for entry in entries:
        mark = marks.get(entry["resultado"], "·")
        line = (
            f"{mark} {entry['creado'][:16].replace('T', ' ')} · "
            f"{entry['origen']} · {entry['accion']} · {entry['resultado']}"
        )
        if entry["resumen"]:
            line += f"\n   {entry['resumen'][:160]}"
        lines.append(line)
    return "\n".join(lines)
