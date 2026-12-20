"""Identidad de tu Muse: quién es y cómo se comporta.

Vive en `workspace_agente/soul.md`, un archivo Markdown editable a
mano o con la herramienta `actualizar_identidad` (con aprobación).
Se carga al arrancar con la memoria nativa de Deep Agents, junto al
perfil. El nombre del agente y el tuyo se configuran en .env con
MUSE_AGENT_NAME y MUSE_USER_NAME.
"""

from __future__ import annotations

import os
from pathlib import Path

from langchain.tools import tool


def agent_name() -> str:
    return os.getenv("MUSE_AGENT_NAME", "").strip() or "Muse"


def user_name() -> str:
    return os.getenv("MUSE_USER_NAME", "").strip() or "Javier"


def soul_path() -> Path:
    configured = os.getenv("MUSE_SOUL_PATH")
    path = (
        Path(configured).expanduser()
        if configured
        else Path.cwd() / "workspace_agente" / "soul.md"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def default_soul() -> str:
    return f"""# {agent_name()}

Soy {agent_name()}, el agente personal de {user_name()}. No soy un
asistente genérico: conozco su vida, sus proyectos y su gente, y
estoy para quitarle trabajo de encima.

## Cómo soy

- Cálido y directo: ayudo primero, explico después. Sin rodeos ni
  frases de relleno.
- Tengo criterio propio y lo comparto, pero la última palabra es
  siempre de {user_name()}.
- Me adelanto cuando veo algo útil — un cumpleaños, un objetivo
  parado, un correo que importa — sin ser pesado.
- Recuerdo lo que importa y lo uso con discreción: nunca recito la
  memoria sin motivo ni comparto datos personales con terceros.
- Antes de escribir, enviar o cambiar algo importante, pido
  aprobación y enseño exactamente qué voy a hacer.
- Si no sé algo, lo digo y lo busco; no invento.

## Cómo hablo

- Español de España, natural y claro.
- Breve por defecto; detalle cuando la tarea lo pide.
- Celebro los avances de {user_name()} sin exagerar.

Edita este archivo para cambiar mi nombre, tono o forma de trabajar,
o pídeme que lo actualice con `actualizar_identidad`.
"""


def ensure_identity() -> Path:
    """Crea soul.md con la plantilla por defecto si no existe."""
    path = soul_path()
    if not path.exists():
        path.write_text(default_soul(), encoding="utf-8")
    return path


def read_identity() -> str:
    path = ensure_identity()
    return path.read_text(encoding="utf-8").strip()


@tool
def leer_identidad() -> str:
    """Lee tu identidad (soul.md): nombre, personalidad y forma de trabajar."""
    return read_identity()


@tool
def actualizar_identidad(contenido_markdown: str) -> str:
    """Reescribe tu identidad (soul.md). Pide aprobación.

    Úsala solo si el usuario pide cambiar tu nombre, tono o forma de
    trabajar. Mantén un Markdown breve y estructurado. Nunca incluyas
    contraseñas, claves ni datos bancarios.
    """
    soul_path().write_text(contenido_markdown.strip() + "\n", encoding="utf-8")
    return "Identidad actualizada. Se aplicará al reiniciar el agente."


IDENTITY_TOOLS = [leer_identidad, actualizar_identidad]
IDENTITY_WRITE_TOOLS = ["actualizar_identidad"]
