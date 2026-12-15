"""Tests del cliente MCP: configuración y aprobaciones, sin red."""

import pytest

from mi_muse.mcp_tools import (
    load_mcp_tools,
    mcp_tools_requiring_approval,
    normalize_servers,
)


def test_normalizar_servidores(monkeypatch):
    monkeypatch.setenv("MI_TOKEN", "secreto")
    servers = normalize_servers(
        {
            "mcpServers": {
                "local": {"command": "python", "args": ["srv.py"]},
                "remoto": {
                    "url": "https://ejemplo.com/mcp",
                    "headers": {"Authorization": "Bearer ${MI_TOKEN}"},
                },
                "apagado": {"command": "python", "disabled": True},
            }
        }
    )
    assert servers["local"]["transport"] == "stdio"
    assert servers["remoto"]["transport"] == "streamable_http"
    assert servers["remoto"]["headers"]["Authorization"] == "Bearer secreto"
    assert "apagado" not in servers
    with pytest.raises(ValueError):
        normalize_servers({"mal": {"nada": True}})


def test_sin_configuracion_no_hay_herramientas(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_MCP_CONFIG", str(tmp_path / "no-existe.json"))
    assert load_mcp_tools() == []


class _Tool:
    def __init__(self, name):
        self.name = name


def test_aprobaciones_mcp(monkeypatch):
    tools = [_Tool("leer"), _Tool("escribir")]
    monkeypatch.delenv("MUSE_MCP_REQUIRE_APPROVAL", raising=False)
    monkeypatch.delenv("MUSE_MCP_AUTO_APPROVE", raising=False)
    assert mcp_tools_requiring_approval(tools) == ["leer", "escribir"]
    monkeypatch.setenv("MUSE_MCP_AUTO_APPROVE", "leer")
    assert mcp_tools_requiring_approval(tools) == ["escribir"]
    monkeypatch.setenv("MUSE_MCP_REQUIRE_APPROVAL", "0")
    assert mcp_tools_requiring_approval(tools) == []
