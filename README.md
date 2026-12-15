# Mi Muse

![Python](https://img.shields.io/badge/Python-3.11%2B-blue)
![Deep Agents](https://img.shields.io/badge/Deep%20Agents-0.7-purple)
[![Tests](https://github.com/YayCuShy/mi-muse/actions/workflows/tests.yml/badge.svg)](https://github.com/YayCuShy/mi-muse/actions/workflows/tests.yml)
![License](https://img.shields.io/badge/license-MIT-green)

Un agente personal construido con **Deep Agents** sobre LangChain y
LangGraph. Corre en tu máquina, recuerda entre conversaciones, aprende
procedimientos como skills y te pide aprobación antes de escribir,
enviar o ejecutar nada importante.

Creado por **Javier Quejigo Calatayud** ([@YayCuShy](https://github.com/YayCuShy)).

## Qué hace

- **Modelo a elegir**: local con Ollama (`qwen3:8b` por defecto) o
  frontera por API (OpenAI, Anthropic, Google) cambiando `MUSE_MODEL`
  en `.env`. Modelo de respaldo opcional y modelos distintos por
  subagente.
- **Memoria en tres capas**: recuerdos semánticos con embeddings,
  búsqueda en conversaciones pasadas (SQLite FTS5) y un perfil vivo
  cargado con la memoria nativa de Deep Agents.
- **Skills aprendidas**: procedimientos en
  `workspace_agente/skills/<nombre>/SKILL.md`, con el soporte nativo
  de Deep Agents (`SkillsMiddleware`). El agente propone guardar
  nuevas tras tareas complejas o repetidas, siempre con tu aprobación.
  Fija una con `@nombre tarea`.
- **Subagentes especializados**: investigador (solo lectura, con
  fuentes), organizador (calendario, correo y tareas) y programador
  (código y archivos), cada uno con herramientas acotadas.
- **Interfaces**: CLI, micrófono del PC (`mi-muse hablar`, Whisper +
  Piper locales) y bot de Telegram con notas de voz y botones de
  aprobación.
- **Google con OAuth**: Calendar completo, Gmail (buscar, leer,
  enviar, borradores, archivar) y Drive de solo lectura, con permisos
  revocables.
- **Web y navegador**: búsqueda y lectura web sin claves, y navegador
  Playwright con sesión persistente. Abrir y leer es libre; clicar y
  escribir pide aprobación.
- **Servidores MCP**: cualquier servidor local (stdio) o remoto
  (HTTP/SSE) desde `mcp_servers.json`, con aprobación por defecto.
- **Tareas programadas**: cron con runner local y aviso por Telegram
  o webhook. Sin ti delante, el scheduler no escribe fuera.
- **Autoevaluación con rúbrica**: `/rubrica criterios :: tarea` hace
  que un evaluador revise la respuesta y la mejore hasta cumplirlos.
- **Seguridad por defecto**: aprobaciones humanas, permisos de
  archivos que protegen skills y perfil, bloqueo SSRF, secretos solo
  en `.env` y shell apagado salvo activación expresa
  (`MUSE_ENABLE_SHELL=1`, cada comando aprobado).

## Arquitectura

```text
Deep Agents (harness)
├── planificación, archivos, summarization y contexto
├── SkillsMiddleware        skills aprendidas (Agent Skills)
├── MemoryMiddleware        perfil vivo
├── SubAgentMiddleware      investigador / organizador / programador
├── RubricMiddleware        autoevaluación
└── HumanInTheLoop          aprobaciones
LangGraph
└── estado, checkpoints SQLite y reanudación tras aprobación
Herramientas propias
├── memoria semántica + FTS5, web, navegador Playwright
├── Google OAuth, calendario iCal/CalDAV, correo IMAP/SMTP
├── cliente MCP, Telegram, voz local y scheduler cron
```

## Instalación

Requiere Python 3.11+.

```bash
git clone https://github.com/YayCuShy/mi-muse.git
cd mi-muse
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[todo,dev]"     # o ".[ollama,dev]" para lo mínimo
cp .env.example .env
```

Para probar en local con [Ollama](https://ollama.com):

```bash
ollama pull qwen3:8b             # recomendado con >=16 GB de RAM
ollama pull nomic-embed-text     # embeddings locales de la memoria
playwright install chromium      # solo si usarás el navegador
```

`.env` trae `MUSE_MODEL=ollama:qwen3:8b`. Para un modelo frontera,
cambia esa línea por `openai:...`, `anthropic:...` o
`google_genai:...` y añade su clave. Rellena solo lo que vayas a usar:
todo lo demás es opcional. **Nunca subas `.env` a un repositorio.**

Comprueba que Ollama usa tu GPU con `ollama ps` mientras responde.
Si el reparto CPU/GPU es parcial, baja `MUSE_NUM_CTX` a 16384.

## Uso

```bash
mi-muse                    # chat en terminal
mi-muse chat --thread otra # otra conversación persistente
mi-muse hablar             # hablarle por el micrófono del PC
mi-muse telegram           # bot para el móvil
mi-muse scheduler          # ejecutar tareas programadas
mi-muse tareas             # listar tareas
mi-muse google-auth        # autorizar Google (una vez)
mi-muse voz audio.ogg      # transcribir con Whisper local
mi-muse decir "Hola"       # sintetizar con Piper
```

En el chat: `/recuerdos`, `/olvida <id>`, `/perfil`, `/skills`,
`/reindexar`, `@skill tarea`, `/rubrica criterios :: tarea`, `salir`.

Prueba a pedirle:

- `Recuerda que prefiero respuestas cortas`
- `¿Qué decidimos sobre el servidor casero?`
- `Busca en la web qué es Deep Agents y resume con fuentes`
- `¿Qué eventos tengo esta semana y qué correos urgen?`
- `Programa una tarea laborables a las 9: resume mi calendario y mi correo`

## Configuración opcional

### Telegram

1. Habla con **@BotFather**, crea el bot con `/newbot` y copia el token.
2. Ponlo en `.env` como `TELEGRAM_BOT_TOKEN` y arranca `mi-muse telegram`.
3. Escríbele: te dirá tu id. Ponlo en `TELEGRAM_ALLOWED_USER_IDS` y
   reinicia. Solo te obedece a ti.

### Google (OAuth)

1. Crea un proyecto en [Google Cloud Console](https://console.cloud.google.com/)
   y activa Calendar, Gmail y Drive API.
2. Pantalla de consentimiento externa, con tu cuenta como usuario de
   prueba. Para uso personal no necesitas verificar la app.
3. Credenciales OAuth de **aplicación de escritorio**, descargadas como
   `credentials.json` en la raíz del proyecto.
4. `pip install -e ".[google-oauth]"` y `mi-muse google-auth`.

El token queda en `data/google-token.json`, se renueva solo y puedes
revocar los permisos en
[myaccount.google.com/permissions](https://myaccount.google.com/permissions).

### MCP

Copia `mcp_servers.example.json` como `mcp_servers.json`. Locales por
`command`/`args`, remotos por `url`/`headers`, secretos con `${VAR}`
desde `.env` y `"disabled": true` para apagar uno sin borrarlo. Un
servidor MCP es código de terceros: sus herramientas piden aprobación
por defecto.

### Voz local

Whisper (faster-whisper) escucha y Piper habla, sin APIs. En Linux el
micrófono necesita PortAudio: `sudo apt install libportaudio2`. La
respuesta de voz en Telegram se activa con
`MUSE_TELEGRAM_VOICE_REPLY=1`.

## Tests

```bash
pytest
```

37 tests sin red ni LLM real: agente con modelo falso, memoria,
skills, subagentes, Google con servicios falsos, Telegram, voz,
navegador, MCP y scheduler.

## Estructura

```text
src/mi_muse/
  agent.py        create_deep_agent, subagentes, middleware, permisos
  memory.py       recuerdos semánticos, FTS5 y perfil
  skills.py       guardar/borrar skills con aprobación
  google_tools.py OAuth de Google: Calendar, Gmail y Drive
  connectors.py   calendario iCal/CalDAV y correo IMAP/SMTP
  browser.py      navegador Playwright con sesión persistente
  web.py          búsqueda y lectura web seguras
  mcp_tools.py    cliente MCP con aprobaciones
  telegram.py     bot de Telegram
  voice.py        Whisper, Piper y micrófono
  scheduler.py    tareas cron y runner local
  tools.py        hora y notas
  cli.py          chat, voz, aprobaciones y comandos
examples/mcp_hora.py       servidor MCP de ejemplo
mcp_servers.example.json   plantilla de servidores MCP
tests/                     37 tests
```

Los datos personales — `.env`, `data/`, `workspace_agente/`,
`credentials.json`, tokens y skills — están en `.gitignore` y no se
suben al repositorio.

## Limitaciones

- No tiene app móvil propia: Telegram hace ese papel. Las fotos aún
  no se pueden adjuntar.
- El scheduler, el bot y el navegador necesitan el ordenador encendido.
- Sin compras ni pagos con tarjeta, a propósito.
- Un modelo local pequeño rinde peor que uno frontera en tareas
  complejas con muchas herramientas.

## Autor

**Javier Quejigo Calatayud** — [@YayCuShy](https://github.com/YayCuShy)

## Licencia

[MIT](LICENSE) © 2026 Javier Quejigo Calatayud
