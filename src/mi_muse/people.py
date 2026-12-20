"""Personas importantes: la gente de tu vida, no solo tus tareas.

Tabla `personas` en el mismo SQLite que la memoria: nombre, relación
(solo la que digas tú, nunca inferida), cumpleaños opcional,
gustos/notas y último contacto. El vigilante avisa de cumpleaños
hoy y dentro de 7 días. Todo local y auditable con /personas.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from datetime import date, datetime
from zoneinfo import ZoneInfo

from langchain.tools import tool

from mi_muse.identity import user_name
from mi_muse.memory import connect

TZ = ZoneInfo("Europe/Madrid")


def _ensure(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS personas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            nombre_norm TEXT NOT NULL UNIQUE,
            relacion TEXT NOT NULL DEFAULT '',
            cumpleanos TEXT NOT NULL DEFAULT '',
            notas TEXT NOT NULL DEFAULT '',
            ultimo_contacto TEXT NOT NULL DEFAULT '',
            creado TEXT NOT NULL,
            actualizado TEXT NOT NULL
        )
        """
    )


def _normalize(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.lower())
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", ascii_text).strip()


def _now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _validate_birthday(value: str) -> str:
    """Acepta 'MM-DD' o 'YYYY-MM-DD'; devuelve el texto validado."""
    value = value.strip()
    if not value:
        return ""
    match = re.fullmatch(r"(?:(\d{4})-)?(\d{2})-(\d{2})", value)
    if not match:
        raise ValueError(
            "Cumpleaños no válido: usa MM-DD o YYYY-MM-DD, p. ej. 03-14."
        )
    year = int(match.group(1)) if match.group(1) else 2000  # 2000: bisiesto
    try:
        date(year, int(match.group(2)), int(match.group(3)))
    except ValueError as exc:
        raise ValueError(f"Cumpleaños no válido: {value}") from exc
    return value


def save_person(
    nombre: str, relacion: str = "", cumpleanos: str = "", notas: str = ""
) -> dict:
    """Guarda o actualiza una persona (por nombre). No infiere nada."""
    nombre = nombre.strip()
    if not nombre:
        raise ValueError("El nombre está vacío.")
    cumpleanos = _validate_birthday(cumpleanos)
    conn = connect()
    try:
        _ensure(conn)
        existing = conn.execute(
            "SELECT * FROM personas WHERE nombre_norm = ?", (_normalize(nombre),)
        ).fetchone()
        if existing:
            merged_notes = existing["notas"]
            if notas.strip() and notas.strip() not in merged_notes:
                merged_notes = (
                    f"{merged_notes}; {notas.strip()}" if merged_notes else notas.strip()
                )
            conn.execute(
                "UPDATE personas SET nombre = ?, relacion = ?, cumpleanos = ?,"
                " notas = ?, actualizado = ? WHERE id = ?",
                (
                    nombre,
                    relacion.strip() or existing["relacion"],
                    cumpleanos or existing["cumpleanos"],
                    merged_notes,
                    _now(),
                    existing["id"],
                ),
            )
            person_id = int(existing["id"])
        else:
            cursor = conn.execute(
                "INSERT INTO personas (nombre, nombre_norm, relacion,"
                " cumpleanos, notas, creado, actualizado)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    nombre,
                    _normalize(nombre),
                    relacion.strip(),
                    cumpleanos,
                    notas.strip(),
                    _now(),
                    _now(),
                ),
            )
            person_id = int(cursor.lastrowid)
        conn.commit()
        row = conn.execute(
            "SELECT * FROM personas WHERE id = ?", (person_id,)
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


def list_people() -> list[dict]:
    conn = connect()
    try:
        _ensure(conn)
        rows = conn.execute(
            "SELECT * FROM personas ORDER BY nombre_norm"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def search_people(query: str) -> list[dict]:
    terms = [t for t in _normalize(query).split() if t]
    people = list_people()
    if not terms:
        return people
    return [
        person
        for person in people
        if all(
            term
            in _normalize(
                f"{person['nombre']} {person['relacion']} {person['notas']}"
            )
            for term in terms
        )
    ]


def _find(conn: sqlite3.Connection, nombre_o_id: str) -> sqlite3.Row | None:
    text = str(nombre_o_id).strip()
    if text.isdigit():
        row = conn.execute(
            "SELECT * FROM personas WHERE id = ?", (int(text),)
        ).fetchone()
        if row:
            return row
    return conn.execute(
        "SELECT * FROM personas WHERE nombre_norm = ?", (_normalize(text),)
    ).fetchone()


def register_contact(nombre_o_id: str, fecha: str = "") -> dict | None:
    """Marca el último contacto (hoy por defecto, o YYYY-MM-DD)."""
    when = fecha.strip() or datetime.now(TZ).date().isoformat()
    try:
        date.fromisoformat(when)
    except ValueError as exc:
        raise ValueError("Fecha no válida: usa YYYY-MM-DD.") from exc
    conn = connect()
    try:
        _ensure(conn)
        row = _find(conn, nombre_o_id)
        if not row:
            return None
        conn.execute(
            "UPDATE personas SET ultimo_contacto = ?, actualizado = ? WHERE id = ?",
            (when, _now(), row["id"]),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM personas WHERE id = ?", (row["id"],)
        ).fetchone()
        return dict(updated)
    finally:
        conn.close()


def delete_person(nombre_o_id: str) -> bool:
    conn = connect()
    try:
        _ensure(conn)
        row = _find(conn, nombre_o_id)
        if not row:
            return False
        conn.execute("DELETE FROM personas WHERE id = ?", (row["id"],))
        conn.commit()
        return True
    finally:
        conn.close()


def _birthday_date(cumpleanos: str, year: int) -> date | None:
    parts = cumpleanos.split("-")
    month, day = int(parts[-2]), int(parts[-1])
    try:
        return date(year, month, day)
    except ValueError:
        # 29 de febrero en año no bisiesto: se celebra el 28.
        return date(year, 2, 28) if (month, day) == (2, 29) else None


def upcoming_birthdays(
    today: date | None = None, in_days: tuple[int, ...] = (0, 7)
) -> list[dict]:
    """Personas cuyo cumpleaños cae exactamente dentro de N días."""
    today = today or datetime.now(TZ).date()
    result = []
    for person in list_people():
        if not person["cumpleanos"]:
            continue
        for year in (today.year, today.year + 1):
            when = _birthday_date(person["cumpleanos"], year)
            if when and (when - today).days in in_days:
                result.append(
                    {**person, "fecha": when, "en_dias": (when - today).days}
                )
                break
    return result


def format_people(people: list[dict]) -> str:
    if not people:
        return "No hay personas guardadas todavía."
    lines = []
    for person in people:
        bits = [f"#{person['id']} {person['nombre']}"]
        if person["relacion"]:
            bits.append(person["relacion"])
        if person["cumpleanos"]:
            bits.append(f"cumpleaños {person['cumpleanos']}")
        if person["ultimo_contacto"]:
            bits.append(f"último contacto {person['ultimo_contacto']}")
        line = " · ".join(bits)
        if person["notas"]:
            line += f"\n   {person['notas']}"
        lines.append(line)
    return "\n".join(lines)


def people_for_prompt(limit: int = 30) -> str:
    people = list_people()[:limit]
    if not people:
        return ""
    lines = []
    for person in people:
        bits = [person["nombre"]]
        if person["relacion"]:
            bits.append(person["relacion"])
        if person["cumpleanos"]:
            bits.append(f"cumpleaños {person['cumpleanos']}")
        if person["ultimo_contacto"]:
            bits.append(f"último contacto {person['ultimo_contacto']}")
        lines.append("- " + " · ".join(bits))
    return (
        f"\n\nPersonas importantes para {user_name()}:\n"
        + "\n".join(lines)
        + "\nUsa buscar_personas para el detalle. Nunca inventes la "
        "relación de alguien: solo consta la que él haya dicho."
    )


@tool
def guardar_persona(
    nombre: str, relacion: str = "", cumpleanos: str = "", notas: str = ""
) -> str:
    """Guarda o actualiza una persona importante. Pide aprobación.

    relacion: solo la que el usuario haya dicho expresamente (madre,
    amigo, compañera de trabajo...); nunca la infieras. cumpleanos en
    MM-DD o YYYY-MM-DD. notas: gustos, ideas de regalo, contexto.
    """
    person = save_person(nombre, relacion, cumpleanos, notas)
    return f"Persona guardada:\n{format_people([person])}"


@tool
def buscar_personas(consulta: str) -> str:
    """Busca personas por nombre, relación o notas."""
    return format_people(search_people(consulta))


@tool
def listar_personas() -> str:
    """Lista las personas importantes guardadas."""
    return format_people(list_people())


@tool
def registrar_contacto(nombre: str, fecha: str = "") -> str:
    """Marca cuándo fue el último contacto con una persona. Pide aprobación.

    fecha en YYYY-MM-DD; vacío = hoy. Úsalo cuando el usuario cuente
    que ha hablado o quedado con alguien.
    """
    person = register_contact(nombre, fecha)
    if not person:
        return f"No tengo guardada a «{nombre}». Guárdala primero con guardar_persona."
    return f"Último contacto con {person['nombre']}: {person['ultimo_contacto']}."


@tool
def borrar_persona(nombre_o_id: str) -> str:
    """Borra una persona por nombre o id. Pide aprobación."""
    return (
        f"Persona borrada: {nombre_o_id}."
        if delete_person(nombre_o_id)
        else f"No existe la persona «{nombre_o_id}»."
    )


PEOPLE_TOOLS = [
    guardar_persona,
    buscar_personas,
    listar_personas,
    registrar_contacto,
    borrar_persona,
]
PEOPLE_WRITE_TOOLS = ["guardar_persona", "registrar_contacto", "borrar_persona"]
