"""Skills: memoria de procedimientos, formato nativo de Deep Agents.

Deep Agents ya trae SkillsMiddleware: con skills=["/skills/"] en
create_deep_agent carga el índice (nombre y descripción) en el prompt
y el agente lee el SKILL.md completo solo cuando encaja
(progressive disclosure, especificación Agent Skills).

Aquí solo queda lo que Deep Agents no hace: que el agente proponga
guardar o borrar skills aprendidas, con aprobación de Javier. Cada
skill vive en workspace_agente/skills/<nombre>/SKILL.md.
"""

from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path

from langchain.tools import tool


def skills_dir() -> Path:
    configured = os.getenv("MUSE_SKILLS_DIR")
    path = (
        Path(configured).expanduser()
        if configured
        else Path.cwd() / "workspace_agente" / "skills"
    )
    path.mkdir(parents=True, exist_ok=True)
    return path


def slugify(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name.lower())
    ascii_name = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-")
    return slug[:60] or "skill"


def _parse(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    description = ""
    match = re.search(r"^description:\s*(.+)$", text, re.MULTILINE)
    if match:
        description = match.group(1).strip()
    return {"nombre": path.parent.name, "descripcion": description, "texto": text}


def list_skills() -> list[dict]:
    return [_parse(path) for path in sorted(skills_dir().glob("*/SKILL.md"))]


def save_skill(nombre: str, descripcion: str, pasos: str) -> Path:
    slug = slugify(nombre)
    skill_dir = skills_dir() / slug
    skill_dir.mkdir(parents=True, exist_ok=True)
    path = skill_dir / "SKILL.md"
    description = " ".join(descripcion.split())[:1024]
    path.write_text(
        f"---\nname: {slug}\ndescription: {description}\n---\n\n"
        f"# {nombre.strip()}\n\n{pasos.strip()}\n",
        encoding="utf-8",
    )
    return path


@tool
def listar_skills() -> str:
    """Lista las skills aprendidas con su descripción."""
    skills = list_skills()
    if not skills:
        return "Todavía no hay skills guardadas."
    return "\n".join(
        f"- {s['nombre']}: {s['descripcion']}" for s in skills
    )


@tool
def guardar_skill(nombre: str, descripcion: str, pasos: str) -> str:
    """Guarda o actualiza una skill. Pide aprobación.

    Úsala tras una tarea compleja o repetida que merezca repetirse
    igual: pasos concretos, herramientas usadas, formato de salida y
    errores a evitar. Nunca guardes contraseñas ni datos sensibles.
    """
    path = save_skill(nombre, descripcion, pasos)
    return f"Skill guardada: {path.parent.name}/SKILL.md"


@tool
def borrar_skill(nombre: str) -> str:
    """Borra una skill aprendida. Pide aprobación."""
    skill_dir = skills_dir() / slugify(nombre)
    path = skill_dir / "SKILL.md"
    if not path.exists():
        return f"No existe la skill «{nombre}»."
    path.unlink()
    try:
        skill_dir.rmdir()
    except OSError:
        pass
    return f"Skill borrada: {skill_dir.name}"


SKILL_TOOLS = [guardar_skill, borrar_skill]
SKILL_WRITE_TOOLS = ["guardar_skill", "borrar_skill"]
