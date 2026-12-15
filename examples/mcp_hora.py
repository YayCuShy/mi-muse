"""Servidor MCP de ejemplo: hora actual y eco.

Sirve para probar el cliente MCP sin instalar nada externo.
En mcp_servers.json:

    {"mcpServers": {"hora": {"command": "python",
                             "args": ["examples/mcp_hora.py"]}}}

Usa el python del entorno virtual si 'python' no lo es.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("hora")


@mcp.tool()
def hora_actual() -> str:
    """Devuelve la fecha y hora actual en Europe/Madrid."""
    return datetime.now(ZoneInfo("Europe/Madrid")).isoformat(timespec="seconds")


@mcp.tool()
def eco(texto: str) -> str:
    """Repite el texto recibido."""
    return texto


if __name__ == "__main__":
    mcp.run()
