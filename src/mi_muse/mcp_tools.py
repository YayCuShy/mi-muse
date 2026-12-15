"""Cliente MCP: conectar servidores MCP externos como herramientas.

Configuración en `mcp_servers.json` (o la ruta de MUSE_MCP_CONFIG),
con el formato habitual de MCP:

    {
      "mcpServers": {
        "hora": {
          "command": "python",
          "args": ["examples/mcp_hora.py"]
        },
        "remoto": {
          "url": "https://ejemplo.com/mcp",
          "headers": {"Authorization": "Bearer ${MI_TOKEN}"}
        }
      }
    }

- Servidores locales por stdio: `command`, `args`, `env`.
- Servidores remotos: `url` (streamable HTTP por defecto, o
  `"transport": "sse"`), `headers`.
- `${VAR}` se sustituye por variables de entorno: los secretos van
  en .env, no en el JSON.

Seguridad: un servidor MCP es código de terceros con acceso a lo que
le des. Por defecto TODAS sus herramientas piden aprobación en la CLI
y el scheduler no las usa. Puedes eximir herramientas concretas de
solo lectura con MUSE_MCP_AUTO_APPROVE=nombre1,nombre2, o desactivar
la aprobación con MUSE_MCP_REQUIRE_APPROVAL=0 (no recomendado).
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path


def config_path() -> Path:
    configured = os.getenv("MUSE_MCP_CONFIG")
    return Path(configured).expanduser() if configured else Path.cwd() / "mcp_servers.json"


def _expand(value):
    if isinstance(value, str):
        return re.sub(
            r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}",
            lambda m: os.getenv(m.group(1), ""),
            value,
        )
    if isinstance(value, list):
        return [_expand(item) for item in value]
    if isinstance(value, dict):
        return {key: _expand(item) for key, item in value.items()}
    return value


def normalize_servers(raw: dict) -> dict:
    """Acepta {"mcpServers": {...}} o el diccionario de servidores."""
    servers = raw.get("mcpServers", raw)
    normalized = {}
    for name, config in servers.items():
        config = _expand(dict(config))
        if config.get("disabled"):
            continue
        if "command" in config:
            config.setdefault("transport", "stdio")
        elif "url" in config:
            config.setdefault("transport", "streamable_http")
        else:
            raise ValueError(
                f"Servidor MCP '{name}': falta 'command' (local) o 'url' (remoto)."
            )
        normalized[name] = config
    return normalized


def load_servers() -> dict:
    path = config_path()
    if not path.exists():
        return {}
    return normalize_servers(json.loads(path.read_text(encoding="utf-8")))


def _wrap_sync(tool):
    """Las herramientas MCP son asíncronas y la CLI es síncrona:
    se envuelven para poder invocarlas con invoke()."""
    from langchain_core.tools import StructuredTool

    async def _acall(**kwargs):
        return await tool.ainvoke(kwargs)

    def _call(**kwargs):
        result = asyncio.run(_acall(**kwargs))
        if isinstance(result, list):
            texts = [
                item.get("text", "")
                for item in result
                if isinstance(item, dict) and item.get("type") == "text"
            ]
            if texts:
                return "\n".join(texts)
        return str(result)

    return StructuredTool.from_function(
        func=_call,
        coroutine=_acall,
        name=tool.name,
        description=tool.description or tool.name,
        args_schema=tool.args_schema,
    )


def load_mcp_tools() -> list:
    """Herramientas de todos los servidores MCP configurados.

    Sin archivo de configuración devuelve lista vacía y el agente
    funciona como siempre. Si un servidor falla, se avisa por
    consola y se sigue sin él, en vez de tumbar el agente.
    """
    servers = load_servers()
    if not servers:
        return []
    try:
        from langchain_mcp_adapters.client import MultiServerMCPClient
    except ImportError:
        print(
            "Hay servidores MCP configurados pero falta el paquete: "
            'pip install -e ".[mcp]"'
        )
        return []

    async def _load() -> list:
        tools = []
        for name, config in servers.items():
            try:
                client = MultiServerMCPClient({name: config})
                tools.extend(await client.get_tools())
            except Exception as exc:
                print(f"Servidor MCP '{name}' no disponible: {exc}")
        return tools

    return [_wrap_sync(tool) for tool in asyncio.run(_load())]


def mcp_tools_requiring_approval(tools: list) -> list[str]:
    """Nombres de herramientas MCP que deben pedir aprobación."""
    if os.getenv("MUSE_MCP_REQUIRE_APPROVAL", "1") == "0":
        return []
    auto = {
        name.strip()
        for name in os.getenv("MUSE_MCP_AUTO_APPROVE", "").split(",")
        if name.strip()
    }
    return [tool.name for tool in tools if tool.name not in auto]
