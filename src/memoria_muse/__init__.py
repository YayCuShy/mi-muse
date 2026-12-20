"""Memoria Muse: conocimiento compartido para todos tus agentes.

Componente autónomo e independiente del agente Mi Muse: un servidor
MCP de memoria/conocimiento que cualquier agente puede consultar
(recuerdos, decisiones, objetivos, personas, skills, documentos y
conversaciones) sobre una única fuente de verdad local: el SQLite y
los archivos de workspace_agente/.

Mi Muse es un cliente más de este servidor (privilegiado, porque sus
escrituras pasan por tu aprobación), no el servidor. Arranca con
`mi-muse-memoria` o `python -m memoria_muse`, sin construir el
agente Deep Agents ni cargar su prompt.
"""

__all__ = ["create_server", "main"]


def __getattr__(name):
    if name in __all__:
        from memoria_muse import server

        return getattr(server, name)
    raise AttributeError(name)
