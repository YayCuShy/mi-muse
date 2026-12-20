"""Registro de decisiones: qué se decidió, por qué y qué lo invalidaría.

Tabla `decisiones` en el mismo SQLite que la memoria. Es la memoria
de trabajo del agente: antes de reabrir un tema ya decidido, consulta
las vigentes; cuando el usuario decide algo importante, propone
registrarlo. Una decisión no se borra: se sustituye por otra que la
enlaza (`sustituye_a`) o se revoca, y queda como historia.

No confundir con `docs/decisiones/` del repositorio (ADR del
proyecto Mi Muse): estas son las decisiones de la vida y los
proyectos del usuario, viven en su BD local y se pueden exportar a
Markdown estilo ADR en `workspace_agente/decisiones/` con
`mi-muse decisiones exportar`.
"""

from __future__ import annotations

import os
import re
import sqlite3
import unicodedata
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from langchain.tools import tool

from mi_muse.memory import connect

TZ = ZoneInfo("Europe/Madrid")
ESTADOS = {"vigente", "sustituida", "revocada"}


def _ensure(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS decisiones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            titulo TEXT NOT NULL,
            titulo_norm TEXT NOT NULL,
            contexto TEXT NOT NULL DEFAULT '',
            decision TEXT NOT NULL DEFAULT '',
            motivo TEXT NOT NULL DEFAULT '',
            consecuencias TEXT NOT NULL DEFAULT '',
            invalidaria TEXT NOT NULL DEFAULT '',
            estado TEXT NOT NULL DEFAULT 'vigente',
            autor TEXT NOT NULL DEFAULT 'agente',
            objetivo TEXT NOT NULL DEFAULT '',
            sustituye_a INTEGER REFERENCES decisiones(id),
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


def _find(conn: sqlite3.Connection, ref: str | int) -> sqlite3.Row | None:
    text = str(ref).strip()
    if text.isdigit():
        row = conn.execute(
            "SELECT * FROM decisiones WHERE id = ?", (int(text),)
        ).fetchone()
        if row:
            return row
    row = conn.execute(
        "SELECT * FROM decisiones WHERE titulo_norm = ?"
        " ORDER BY estado = 'vigente' DESC, id DESC",
        (_normalize(text),),
    ).fetchone()
    if row:
        return row
    rows = conn.execute(
        "SELECT * FROM decisiones WHERE titulo_norm LIKE ?",
        (f"%{_normalize(text)}%",),
    ).fetchall()
    return rows[0] if len(rows) == 1 else None


def create_decision(
    titulo: str,
    decision: str = "",
    contexto: str = "",
    motivo: str = "",
    consecuencias: str = "",
    invalidaria: str = "",
    autor: str = "agente",
    objetivo: str = "",
    sustituye_a: int | None = None,
) -> dict:
    titulo = titulo.strip()
    if not titulo:
        raise ValueError("El título está vacío.")
    conn = connect()
    try:
        _ensure(conn)
        cursor = conn.execute(
            "INSERT INTO decisiones (titulo, titulo_norm, contexto, decision,"
            " motivo, consecuencias, invalidaria, estado, autor, objetivo,"
            " sustituye_a, creado, actualizado)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, 'vigente', ?, ?, ?, ?, ?)",
            (
                titulo,
                _normalize(titulo),
                contexto.strip(),
                decision.strip(),
                motivo.strip(),
                consecuencias.strip(),
                invalidaria.strip(),
                autor.strip() or "agente",
                objetivo.strip(),
                sustituye_a,
                _now(),
                _now(),
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM decisiones WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


def list_decisions(estado: str = "vigente", limit: int = 50) -> list[dict]:
    conn = connect()
    try:
        _ensure(conn)
        if estado in ESTADOS:
            rows = conn.execute(
                "SELECT * FROM decisiones WHERE estado = ?"
                " ORDER BY id DESC LIMIT ?",
                (estado, max(1, min(limit, 200))),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM decisiones ORDER BY id DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def search_decisions(query: str, limit: int = 20) -> list[dict]:
    terms = [t for t in _normalize(query).split() if len(t) > 2]
    decisions = list_decisions("todas", limit=200)
    if not terms:
        return decisions[:limit]
    scored = []
    for item in decisions:
        haystack = _normalize(
            " ".join(
                str(item[field])
                for field in (
                    "titulo", "contexto", "decision", "motivo",
                    "consecuencias", "invalidaria", "objetivo",
                )
            )
        )
        score = sum(1 for term in terms if term in haystack) / len(terms)
        if score > 0:
            # Las vigentes primero: son las que mandan hoy.
            scored.append((score + (0.5 if item["estado"] == "vigente" else 0), item))
    scored.sort(key=lambda pair: -pair[0])
    return [item for _, item in scored[:limit]]


def supersede_decision(
    anterior: str | int,
    titulo: str,
    decision: str = "",
    contexto: str = "",
    motivo: str = "",
    consecuencias: str = "",
    invalidaria: str = "",
    autor: str = "agente",
    objetivo: str = "",
) -> dict | None:
    """Crea la decisión nueva y marca la anterior como sustituida."""
    conn = connect()
    try:
        _ensure(conn)
        old = _find(conn, anterior)
        if not old:
            return None
        old_id = int(old["id"])
        old_objetivo = old["objetivo"]
    finally:
        conn.close()
    new = create_decision(
        titulo,
        decision=decision,
        contexto=contexto,
        motivo=motivo,
        consecuencias=consecuencias,
        invalidaria=invalidaria,
        autor=autor,
        objetivo=objetivo or old_objetivo,
        sustituye_a=old_id,
    )
    conn = connect()
    try:
        _ensure(conn)
        conn.execute(
            "UPDATE decisiones SET estado = 'sustituida', actualizado = ?"
            " WHERE id = ?",
            (_now(), old_id),
        )
        conn.commit()
    finally:
        conn.close()
    return new


def revoke_decision(ref: str | int) -> dict | None:
    conn = connect()
    try:
        _ensure(conn)
        row = _find(conn, ref)
        if not row:
            return None
        conn.execute(
            "UPDATE decisiones SET estado = 'revocada', actualizado = ?"
            " WHERE id = ?",
            (_now(), row["id"]),
        )
        conn.commit()
        updated = conn.execute(
            "SELECT * FROM decisiones WHERE id = ?", (row["id"],)
        ).fetchone()
        return dict(updated)
    finally:
        conn.close()


def format_decisions(decisions: list[dict]) -> str:
    if not decisions:
        return "No hay decisiones registradas todavía."
    marks = {"vigente": "🧭", "sustituida": "↪", "revocada": "✖"}
    lines = []
    for item in decisions:
        mark = marks.get(item["estado"], "·")
        bits = [f"{mark} #{item['id']} {item['titulo']} [{item['estado']}]"]
        bits.append(item["creado"][:10])
        if item["autor"]:
            bits.append(f"por {item['autor']}")
        if item["objetivo"]:
            bits.append(f"objetivo: {item['objetivo']}")
        if item["sustituye_a"]:
            bits.append(f"sustituye a #{item['sustituye_a']}")
        lines.append(" · ".join(bits))
        if item["decision"]:
            lines.append(f"   Decisión: {item['decision']}")
        if item["motivo"]:
            lines.append(f"   Motivo: {item['motivo']}")
        if item["invalidaria"]:
            lines.append(f"   La invalidaría: {item['invalidaria']}")
    return "\n".join(lines)


def decisions_for_prompt(limit: int = 10) -> str:
    decisions = list_decisions("vigente", limit=limit)
    if not decisions:
        return ""
    lines = []
    for item in decisions:
        line = f"- #{item['id']} {item['titulo']}"
        if item["decision"]:
            line += f": {item['decision']}"
        lines.append(line)
    return (
        "\n\nDecisiones vigentes registradas:\n"
        + "\n".join(lines)
        + "\nAntes de reabrir un tema ya decidido, consulta el detalle "
        "con buscar_decisiones y respeta la decisión vigente salvo que "
        "haya cambiado lo que la invalidaría."
    )


def export_dir() -> Path:
    configured = os.getenv("MUSE_DECISIONS_DIR")
    path = (
        Path(configured).expanduser()
        if configured
        else Path.cwd() / "workspace_agente" / "decisiones"
    )
    path.mkdir(parents=True, exist_ok=True)
    return path


def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", _normalize(text)).strip("-")
    return slug[:60] or "decision"


def _adr_markdown(item: dict) -> str:
    estado = {
        "vigente": "Vigente",
        "sustituida": "Sustituida",
        "revocada": "Revocada",
    }.get(item["estado"], item["estado"])
    lines = [
        f"# {item['id']:04d}. {item['titulo']}",
        "",
        f"- **Fecha:** {item['creado'][:10]}",
        f"- **Estado:** {estado}",
        f"- **Decidido por:** {item['autor'] or '—'}",
    ]
    if item["objetivo"]:
        lines.append(f"- **Objetivo relacionado:** {item['objetivo']}")
    if item["sustituye_a"]:
        lines.append(f"- **Sustituye a:** #{item['sustituye_a']}")
    sections = [
        ("Contexto", item["contexto"]),
        ("Decisión", item["decision"]),
        ("Motivo", item["motivo"]),
        ("Consecuencias", item["consecuencias"]),
        ("Qué la invalidaría", item["invalidaria"]),
    ]
    for title, body in sections:
        lines += ["", f"## {title}", "", body.strip() or "—"]
    return "\n".join(lines) + "\n"


def export_decisions(destino: Path | None = None) -> list[Path]:
    """Exporta todas las decisiones a Markdown estilo ADR + índice."""
    destino = destino or export_dir()
    destino.mkdir(parents=True, exist_ok=True)
    decisions = list(reversed(list_decisions("todas", limit=200)))
    written = []
    index = [
        "# Decisiones",
        "",
        "Registro exportado desde Mi Muse (`mi-muse decisiones exportar`).",
        "La fuente de verdad es la base de datos local; estos archivos",
        "son una copia legible estilo ADR.",
        "",
        "| # | Decisión | Estado | Fecha |",
        "|---|----------|--------|-------|",
    ]
    for item in decisions:
        name = f"{item['id']:04d}-{_slug(item['titulo'])}.md"
        path = destino / name
        path.write_text(_adr_markdown(item), encoding="utf-8")
        written.append(path)
        index.append(
            f"| [{item['id']:04d}]({name}) | {item['titulo']} | "
            f"{item['estado']} | {item['creado'][:10]} |"
        )
    index_path = destino / "README.md"
    index_path.write_text("\n".join(index) + "\n", encoding="utf-8")
    written.append(index_path)
    return written


@tool
def registrar_decision(
    titulo: str,
    decision: str = "",
    contexto: str = "",
    motivo: str = "",
    consecuencias: str = "",
    invalidaria: str = "",
    objetivo: str = "",
) -> str:
    """Registra una decisión importante con su motivo. Pide aprobación.

    Úsala cuando el usuario decida algo que seguirá importando dentro
    de semanas: qué se eligió, por qué, qué consecuencias tiene y qué
    tendría que cambiar para revisarla (invalidaria). Así no se reabre
    el debate en cada conversación.
    """
    item = create_decision(
        titulo,
        decision=decision,
        contexto=contexto,
        motivo=motivo,
        consecuencias=consecuencias,
        invalidaria=invalidaria,
        autor="agente",
        objetivo=objetivo,
    )
    return f"Decisión registrada:\n{format_decisions([item])}"


@tool
def buscar_decisiones(consulta: str) -> str:
    """Busca decisiones registradas, vigentes primero.

    Consúltala antes de reabrir un tema que pudo decidirse antes
    («qué decidimos sobre...») y respeta la decisión vigente.
    """
    results = search_decisions(consulta)
    if not results:
        return "No hay decisiones registradas sobre eso."
    return format_decisions(results)


@tool
def listar_decisiones(estado: str = "vigente") -> str:
    """Lista decisiones: estado 'vigente', 'sustituida', 'revocada' o 'todas'."""
    return format_decisions(list_decisions(estado))


@tool
def sustituir_decision(
    anterior: str,
    titulo: str,
    decision: str = "",
    contexto: str = "",
    motivo: str = "",
    consecuencias: str = "",
    invalidaria: str = "",
    objetivo: str = "",
) -> str:
    """Sustituye una decisión anterior por una nueva. Pide aprobación.

    anterior: id o título de la decisión que deja de estar vigente;
    queda enlazada como historia, no se borra.
    """
    item = supersede_decision(
        anterior,
        titulo,
        decision=decision,
        contexto=contexto,
        motivo=motivo,
        consecuencias=consecuencias,
        invalidaria=invalidaria,
        autor="agente",
        objetivo=objetivo,
    )
    if not item:
        return f"No encuentro la decisión «{anterior}»."
    return f"Decisión actualizada:\n{format_decisions([item])}"


DECISION_TOOLS = [
    registrar_decision,
    buscar_decisiones,
    listar_decisiones,
    sustituir_decision,
]
DECISION_WRITE_TOOLS = ["registrar_decision", "sustituir_decision"]
