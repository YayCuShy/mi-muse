"""Herramientas locales del agente.

Empieza con herramientas pequeñas y seguras: el agente solo puede
escribir notas dentro de data/notas (o de MUSE_NOTES_DIR si lo defines).
Nada de shell libre ni de borrar archivos en esta primera versión.
"""

from __future__ import annotations

import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from langchain.tools import tool


def _notes_dir() -> Path:
    configured = os.getenv("MUSE_NOTES_DIR")
    path = Path(configured).expanduser() if configured else Path.cwd() / "data" / "notas"
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def _slug(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text).strip("-").lower()
    return slug[:80] or "nota"


@tool
def hora_actual() -> str:
    """Devuelve la fecha y hora actuales en Europa/Madrid."""
    return datetime.now(ZoneInfo("Europe/Madrid")).isoformat(timespec="seconds")


@tool
def guardar_nota(titulo: str, contenido: str) -> str:
    """Guarda una nota en Markdown. No sobrescribe notas existentes."""
    notes_dir = _notes_dir()
    base = _slug(titulo)
    candidate = notes_dir / f"{base}.md"
    counter = 2
    while candidate.exists():
        candidate = notes_dir / f"{base}-{counter}.md"
        counter += 1

    candidate.write_text(f"# {titulo.strip()}\n\n{contenido.strip()}\n", encoding="utf-8")
    return f"Nota guardada como {candidate.name}"


@tool
def listar_notas() -> str:
    """Lista las notas guardadas."""
    notes = sorted(path.name for path in _notes_dir().glob("*.md"))
    return "\n".join(notes) if notes else "No hay notas guardadas."


@tool
def leer_nota(nombre: str) -> str:
    """Lee una nota por su nombre de archivo, por ejemplo 'ideas.md'."""
    notes_dir = _notes_dir()
    # Solo el nombre base: impide salir de la carpeta de notas con ../
    candidate = (notes_dir / Path(nombre).name).resolve()
    if candidate.parent != notes_dir or candidate.suffix != ".md":
        return "Nombre de nota no válido."
    if not candidate.exists():
        return f"No existe la nota {candidate.name}."
    return candidate.read_text(encoding="utf-8")


TOOLS = [hora_actual, guardar_nota, listar_notas, leer_nota]
