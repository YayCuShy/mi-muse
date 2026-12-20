"""Servidor MCP de memoria/conocimiento, autónomo.

Sirve a todos los agentes del usuario — Mi Muse incluido como un
cliente más — desde una única fuente de verdad local: el SQLite
(recuerdos, decisiones, objetivos, personas, documentos indexados,
conversaciones, actividad) y los archivos de workspace_agente/
(skills y perfil).

No depende del agente Deep Agents ni de su prompt: solo usa la capa
de datos. Configuración propia por entorno, con equivalencias a las
variables de Mi Muse para compartir la misma BD sin duplicar:

- MEMORIA_DB_PATH       (o MUSE_DB_PATH)     ruta del SQLite
- MEMORIA_WORKSPACE     carpeta con skills/ y perfil.md
                        (por defecto ./workspace_agente)
- MEMORIA_WRITE=1       (o MUSE_KNOWLEDGE_WRITE=1) permite escribir
- MEMORIA_TOKEN         (o MUSE_KNOWLEDGE_TOKEN)  token Bearer HTTP
- MEMORIA_EMBED_MODEL   (o MUSE_EMBED_MODEL) embeddings de búsqueda

Seguridad: por stdio local la lectura es libre (quien puede lanzar
el proceso ya tiene acceso a tus archivos); la escritura solo si
MEMORIA_WRITE=1. Por HTTP solo escucha en 127.0.0.1 y exige token
Bearer: sin token no arranca. Nunca expone .env, tokens,
credenciales ni soul.md/perfil completos. Cada escritura registra
qué agente la hizo (parámetro `agente`) en el registro de actividad.
"""

from __future__ import annotations

import argparse
import hmac
import os
import sys
from pathlib import Path


def _apply_config() -> None:
    """Traduce MEMORIA_* a las variables que usa la capa de datos."""
    mapping = {
        "MEMORIA_DB_PATH": "MUSE_DB_PATH",
        "MEMORIA_EMBED_MODEL": "MUSE_EMBED_MODEL",
    }
    for source, target in mapping.items():
        if os.getenv(source) and not os.getenv(target):
            os.environ[target] = os.environ[source]
    workspace = os.getenv("MEMORIA_WORKSPACE")
    if workspace:
        base = Path(workspace).expanduser()
        os.environ.setdefault("MUSE_SKILLS_DIR", str(base / "skills"))
        os.environ.setdefault("MUSE_PROFILE_PATH", str(base / "perfil.md"))


def write_enabled() -> bool:
    return (
        os.getenv("MEMORIA_WRITE") == "1"
        or os.getenv("MUSE_KNOWLEDGE_WRITE") == "1"
    )


def knowledge_token() -> str:
    return (
        os.getenv("MEMORIA_TOKEN", "").strip()
        or os.getenv("MUSE_KNOWLEDGE_TOKEN", "").strip()
    )


# ------------------------------------------------------------ herramientas
# Funciones planas, probables sin MCP; create_server las registra.


def buscar_conocimiento(consulta: str, limite: int = 5) -> str:
    """Busca en recuerdos, decisiones, documentos y conversaciones."""
    _apply_config()
    from mi_muse.decisions import format_decisions, search_decisions
    from mi_muse.documents import search_documents
    from mi_muse.memory import search_conversations, search_memories

    limite = max(1, min(limite, 20))
    sections = []
    memories = search_memories(consulta, limit=limite)
    if memories:
        sections.append(
            "[recuerdos]\n"
            + "\n".join(
                f"- #{m['id']} [{m['categoria']}] {m['texto']}" for m in memories
            )
        )
    decisions = search_decisions(consulta, limit=limite)
    if decisions:
        sections.append("[decisiones]\n" + format_decisions(decisions))
    documents = search_documents(consulta, limit=limite)
    if documents:
        sections.append(
            "[documentos]\n"
            + "\n\n".join(
                f"- {Path(d['ruta']).name} · fragmento {d['orden'] + 1}: "
                f"{d['texto'][:400]}"
                for d in documents
            )
        )
    conversations = search_conversations(consulta, limit=limite)
    if conversations:
        sections.append(
            "[conversaciones]\n"
            + "\n".join(
                f"- [{c['creado'][:10]} · {c['rol']}] {c['texto'][:300]}"
                for c in conversations
            )
        )
    if not sections:
        return f"Sin resultados de conocimiento para «{consulta}»."
    return "\n\n".join(sections)


def listar_decisiones(estado: str = "vigente") -> str:
    _apply_config()
    from mi_muse.decisions import format_decisions
    from mi_muse.decisions import list_decisions

    return format_decisions(list_decisions(estado))


def _write_denied() -> str:
    return (
        "Escritura denegada: el servidor de memoria está en solo "
        "lectura. Actívala con MEMORIA_WRITE=1 (o MUSE_KNOWLEDGE_WRITE=1) "
        "al arrancar mi-muse-memoria si quieres que los agentes escriban."
    )


def registrar_decision(
    titulo: str,
    decision: str = "",
    contexto: str = "",
    motivo: str = "",
    consecuencias: str = "",
    invalidaria: str = "",
    objetivo: str = "",
    agente: str = "desconocido",
) -> str:
    if not write_enabled():
        return _write_denied()
    _apply_config()
    from mi_muse.activity import log_activity
    from mi_muse.decisions import create_decision, format_decisions

    item = create_decision(
        titulo,
        decision=decision,
        contexto=contexto,
        motivo=motivo,
        consecuencias=consecuencias,
        invalidaria=invalidaria,
        autor=agente.strip() or "desconocido",
        objetivo=objetivo,
    )
    log_activity(
        f"mcp-memoria:{agente}", "registrar_decision", "hecho", titulo
    )
    return f"Decisión registrada:\n{format_decisions([item])}"


def listar_objetivos(estado: str = "activo") -> str:
    _apply_config()
    from mi_muse.goals import format_goals, list_goals

    return format_goals(list_goals(estado))


def registrar_progreso_objetivo(
    objetivo: str, nota: str, agente: str = "desconocido"
) -> str:
    if not write_enabled():
        return _write_denied()
    _apply_config()
    from mi_muse.activity import log_activity
    from mi_muse.goals import add_progress, format_goals

    goal = add_progress(objetivo, nota)
    if not goal:
        return f"No encuentro el objetivo «{objetivo}»."
    log_activity(
        f"mcp-memoria:{agente}",
        "registrar_progreso_objetivo",
        "hecho",
        f"{objetivo}: {nota}",
    )
    return f"Progreso registrado:\n{format_goals([goal])}"


def listar_personas(incluir_notas: bool = False) -> str:
    """Personas importantes. Por defecto solo nombre y relación."""
    _apply_config()
    from mi_muse.people import format_people, list_people

    people = list_people()
    if incluir_notas:
        return format_people(people)
    if not people:
        return "No hay personas guardadas todavía."
    return "\n".join(
        f"- {p['nombre']}" + (f" · {p['relacion']}" if p["relacion"] else "")
        for p in people
    )


def listar_skills() -> str:
    _apply_config()
    from mi_muse.skills import list_skills

    skills = list_skills()
    if not skills:
        return "Todavía no hay skills guardadas."
    return "\n".join(f"- {s['nombre']}: {s['descripcion']}" for s in skills)


def leer_skill(nombre: str) -> str:
    _apply_config()
    from mi_muse.skills import list_skills, slugify

    slug = slugify(nombre)
    for skill in list_skills():
        if skill["nombre"] == slug:
            return skill["texto"]
    return f"No existe la skill «{nombre}»."


def perfil_resumen() -> str:
    """Resumen breve del perfil, nunca el archivo completo."""
    _apply_config()
    from mi_muse.memory import read_profile

    profile = read_profile()
    if not profile:
        return "El perfil aún está vacío."
    summary = profile[:800].strip()
    if len(profile) > 800:
        summary += "\n… (resumen recortado; el perfil completo no se expone)"
    return summary


TOOLS = [
    buscar_conocimiento,
    listar_decisiones,
    registrar_decision,
    listar_objetivos,
    registrar_progreso_objetivo,
    listar_personas,
    listar_skills,
    leer_skill,
    perfil_resumen,
]


# ---------------------------------------------------------------- servidor


def create_server(host: str = "127.0.0.1", port: int = 8766):
    """Crea el servidor FastMCP con las herramientas de conocimiento."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError(
            'Falta el SDK MCP. Instala el extra: pip install -e ".[mcp]"'
        ) from exc
    _apply_config()
    server = FastMCP(
        "memoria-muse",
        instructions=(
            "Conocimiento compartido del usuario: recuerdos, decisiones, "
            "objetivos, personas, skills, documentos y conversaciones. "
            "Consulta buscar_conocimiento y listar_decisiones antes de "
            "reabrir temas ya decididos. Identifícate con el parámetro "
            "agente al escribir."
        ),
        host=host,
        port=port,
    )
    for func in TOOLS:
        server.tool()(func)
    return server


class _BearerAuth:
    """Middleware ASGI: exige Authorization: Bearer <token>."""

    def __init__(self, app, token: str):
        self.app = app
        self.token = token

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = dict(scope.get("headers") or [])
            provided = headers.get(b"authorization", b"").decode("latin-1")
            expected = f"Bearer {self.token}"
            if not hmac.compare_digest(provided, expected):
                body = b'{"error": "token no valido"}'
                await send(
                    {
                        "type": "http.response.start",
                        "status": 401,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode()),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)


def run_http(port: int = 8766, token: str | None = None) -> None:
    """HTTP (streamable) solo en 127.0.0.1 y solo con token."""
    token = knowledge_token() if token is None else token.strip()
    if not token:
        raise SystemExit(
            "Sin token no arranco en HTTP: define MEMORIA_TOKEN "
            "(o MUSE_KNOWLEDGE_TOKEN) en el entorno. Para uso local "
            "sin red, usa el transporte stdio por defecto."
        )
    import uvicorn

    server = create_server(host="127.0.0.1", port=port)
    app = _BearerAuth(server.streamable_http_app(), token)
    print(
        f"Memoria Muse en http://127.0.0.1:{port}/mcp "
        f"(escritura {'activada' if write_enabled() else 'desactivada'})",
        file=sys.stderr,
    )
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="mi-muse-memoria",
        description=(
            "Servidor MCP de memoria/conocimiento compartido para "
            "todos tus agentes (Mi Muse incluido, como cliente)."
        ),
    )
    parser.add_argument(
        "--http",
        type=int,
        nargs="?",
        const=8766,
        default=None,
        metavar="PUERTO",
        help="Servir por HTTP en 127.0.0.1 (exige MEMORIA_TOKEN)",
    )
    parser.add_argument(
        "--escribir",
        action="store_true",
        help="Permitir escritura (equivale a MEMORIA_WRITE=1)",
    )
    args = parser.parse_args(argv)
    if args.escribir:
        os.environ["MEMORIA_WRITE"] = "1"
    _apply_config()
    if args.http is not None:
        run_http(port=args.http)
    else:
        create_server().run(transport="stdio")


if __name__ == "__main__":
    main()
