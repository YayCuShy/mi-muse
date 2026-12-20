"""Tests v1.4: registro de decisiones y MCP de memoria compartida."""

import asyncio
import json
import os
import sys

import pytest

from memoria_muse import server as memoria
from mi_muse import decisions
from mi_muse.agent import WRITE_TOOLS, scheduler_blocked_tools
from mi_muse.goals import create_goal
from mi_muse.memory import add_memory
from mi_muse.people import save_person


@pytest.fixture(autouse=True)
def entorno(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    monkeypatch.setenv("MUSE_EMBED_MODEL", "off")
    for var in (
        "MEMORIA_WRITE", "MUSE_KNOWLEDGE_WRITE",
        "MEMORIA_TOKEN", "MUSE_KNOWLEDGE_TOKEN",
        "MEMORIA_DB_PATH", "MEMORIA_WORKSPACE",
    ):
        monkeypatch.delenv(var, raising=False)


# -------------------------------------------------------------- decisiones
def test_decisiones_crud_buscar_y_sustituir():
    item = decisions.create_decision(
        "Servidor casero",
        decision="Usar la torre como servidor siempre encendido",
        motivo="Ya está en casa y sobra potencia",
        invalidaria="Que el consumo eléctrico se dispare",
        autor="javier",
        objetivo="Mi Muse siempre encendido",
    )
    assert item["estado"] == "vigente"
    assert decisions.search_decisions("torre servidor")[0]["id"] == item["id"]
    assert decisions.list_decisions("vigente")[0]["titulo"] == "Servidor casero"

    nueva = decisions.supersede_decision(
        item["id"],
        "Mini-PC dedicado",
        decision="Comprar un mini-PC de bajo consumo",
        motivo="La torre consume demasiado",
        autor="javier",
    )
    assert nueva["sustituye_a"] == item["id"]
    assert nueva["objetivo"] == "Mi Muse siempre encendido"
    estados = {d["id"]: d["estado"] for d in decisions.list_decisions("todas")}
    assert estados[item["id"]] == "sustituida"
    assert estados[nueva["id"]] == "vigente"
    # La vigente manda en la búsqueda.
    assert decisions.search_decisions("servidor consumo")[0]["id"] == nueva["id"]

    revocada = decisions.revoke_decision(nueva["id"])
    assert revocada["estado"] == "revocada"
    assert decisions.list_decisions("vigente") == []


def test_decisiones_herramientas_y_aprobaciones():
    result = decisions.registrar_decision.invoke(
        {"titulo": "KVM", "decision": "Comprar el de emulación EDID"}
    )
    assert "Decisión registrada" in result
    assert "KVM" in decisions.buscar_decisiones.invoke({"consulta": "KVM"})
    assert "registrar_decision" in WRITE_TOOLS
    assert "sustituir_decision" in WRITE_TOOLS
    blocked = scheduler_blocked_tools()
    assert "registrar_decision" in blocked
    assert "sustituir_decision" in blocked
    assert "buscar_decisiones" not in blocked


def test_decisiones_exportar_adr(tmp_path):
    decisions.create_decision(
        "Modelo local para probar",
        decision="Ollama qwen3:8b",
        motivo="Sin claves y gratis",
        invalidaria="Que se quede corto de calidad",
    )
    destino = tmp_path / "exportadas"
    written = decisions.export_decisions(destino)
    names = {p.name for p in written}
    assert "README.md" in names
    adr = next(p for p in written if p.name.startswith("0001-"))
    text = adr.read_text(encoding="utf-8")
    assert "# 0001. Modelo local para probar" in text
    assert "## Qué la invalidaría" in text
    assert "Modelo local" in (destino / "README.md").read_text(encoding="utf-8")


# ------------------------------------------------------- MCP de conocimiento
def test_memoria_lectura_y_busqueda_con_fuentes():
    add_memory("Prefiere respuestas cortas", "preferencias")
    decisions.create_decision(
        "Respuestas cortas", decision="Responder breve por defecto"
    )
    create_goal("Media maratón", proximo_paso="Salir 5 km el sábado")
    save_person("María", relacion="madre", notas="Le gustan las plantas")

    result = memoria.buscar_conocimiento("respuestas cortas")
    assert "[recuerdos]" in result and "[decisiones]" in result
    assert "Media maratón" in memoria.listar_objetivos()
    personas = memoria.listar_personas()
    assert "María · madre" in personas
    assert "plantas" not in personas  # notas fuera por defecto
    assert "plantas" in memoria.listar_personas(incluir_notas=True)


def test_memoria_escritura_denegada_sin_flag(monkeypatch):
    result = memoria.registrar_decision("Algo", decision="X", agente="otro")
    assert "denegada" in result
    assert decisions.list_decisions("todas") == []
    create_goal("Objetivo")
    result = memoria.registrar_progreso_objetivo("Objetivo", "avance")
    assert "denegada" in result

    monkeypatch.setenv("MEMORIA_WRITE", "1")
    result = memoria.registrar_decision(
        "Algo", decision="X", agente="agente-codigo"
    )
    assert "registrada" in result
    assert decisions.list_decisions()[0]["autor"] == "agente-codigo"
    result = memoria.registrar_progreso_objetivo(
        "Objetivo", "avance", agente="agente-codigo"
    )
    assert "Progreso registrado" in result

    from mi_muse.activity import list_activity

    origenes = {a["origen"] for a in list_activity()}
    assert "mcp-memoria:agente-codigo" in origenes


def test_memoria_http_sin_token_no_arranca():
    with pytest.raises(SystemExit, match="Sin token"):
        memoria.run_http(port=0, token="")


def test_memoria_perfil_resumen_recortado():
    from mi_muse.memory import profile_path

    profile_path().write_text("# Perfil\n" + "dato " * 400, encoding="utf-8")
    resumen = memoria.perfil_resumen()
    assert len(resumen) < 1000
    assert "no se expone" in resumen


def test_memoria_stdio_con_cliente_real(tmp_path):
    """Arranca mi-muse-memoria por stdio, sin construir el agente."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = {
        **os.environ,
        "MUSE_DB_PATH": str(tmp_path / "muse.db"),
        "MUSE_EMBED_MODEL": "off",
        "MEMORIA_WRITE": "1",
        "PYTHONPATH": os.pathsep.join(
            [str(p) for p in sys.path if p]
        ),
    }

    async def run():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "memoria_muse"],
            env=env,
            cwd=str(tmp_path),
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                names = {t.name for t in tools.tools}
                assert {
                    "buscar_conocimiento", "listar_decisiones",
                    "registrar_decision", "listar_objetivos",
                    "registrar_progreso_objetivo", "listar_personas",
                    "listar_skills", "leer_skill", "perfil_resumen",
                } <= names
                created = await session.call_tool(
                    "registrar_decision",
                    {
                        "titulo": "Memoria compartida",
                        "decision": "Un MCP independiente para todos",
                        "agente": "test-stdio",
                    },
                )
                assert "registrada" in created.content[0].text
                found = await session.call_tool(
                    "buscar_conocimiento", {"consulta": "memoria compartida"}
                )
                assert "[decisiones]" in found.content[0].text

    asyncio.run(run())
    assert decisions.list_decisions()[0]["autor"] == "test-stdio"


def test_mi_muse_cliente_del_mcp_de_memoria(tmp_path, monkeypatch):
    """Mi Muse carga mi-muse-memoria como un servidor MCP más."""
    from mi_muse.mcp_tools import load_mcp_tools

    config = {
        "mcpServers": {
            "memoria": {
                "command": sys.executable,
                "args": ["-m", "memoria_muse"],
                "env": {
                    "MUSE_DB_PATH": str(tmp_path / "muse.db"),
                    "MUSE_EMBED_MODEL": "off",
                    "MEMORIA_WRITE": "1",
                    "PYTHONPATH": os.pathsep.join(
                        [str(p) for p in sys.path if p]
                    ),
                },
            }
        }
    }
    config_path = tmp_path / "mcp_servers.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setenv("MUSE_MCP_CONFIG", str(config_path))

    tools = load_mcp_tools()
    names = {t.name for t in tools}
    assert "buscar_conocimiento" in names
    assert "registrar_decision" in names
    buscar = next(t for t in tools if t.name == "buscar_conocimiento")
    result = buscar.invoke({"consulta": "lo que sea"})
    assert "Sin resultados" in str(result)
