# Mi Muse siempre encendido: bot + scheduler + vigilante.
#
#   docker compose up -d --build
#
# Ollama no va dentro: corre en tu máquina y el contenedor lo alcanza
# con OLLAMA_HOST=http://host.docker.internal:11434 en .env
# (docker-compose.yml ya mapea host.docker.internal).
# Si usas modelo por API, ni eso.
FROM python:3.12-slim

# Extras a instalar. Por defecto sin voz ni navegador (pesados y sin
# micrófono/pantalla en el contenedor); añádelos si los necesitas:
#   docker compose build --build-arg EXTRAS="todo"
ARG EXTRAS="api,ollama,mcp,google-oauth,documentos"

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[${EXTRAS}]"

# Tus datos viven en volúmenes, no en la imagen.
RUN useradd --create-home muse \
    && mkdir -p /app/data /app/workspace_agente \
    && chown -R muse:muse /app
USER muse
VOLUME ["/app/data", "/app/workspace_agente"]

CMD ["mi-muse", "todo"]
