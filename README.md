**English** | [Español](README.es.md)

# Mi Muse

![Python](https://img.shields.io/badge/Python-3.11%2B-blue)
![Deep Agents](https://img.shields.io/badge/Deep%20Agents-0.7-purple)
[![Tests](https://github.com/YayCuShy/mi-muse/actions/workflows/tests.yml/badge.svg)](https://github.com/YayCuShy/mi-muse/actions/workflows/tests.yml)
![License](https://img.shields.io/badge/license-MIT-green)

Your personal agent, built with **Deep Agents** on top of LangChain and
LangGraph. It has an identity of its own, knows you and the people who
matter to you, tracks your goals, gets ahead of your day with a daily
briefing and prepared ideas, and asks for your approval before writing,
sending or running anything important. It runs on your machine, with
your data kept local.

Created by **Javier Quejigo Calatayud** ([@YayCuShy](https://github.com/YayCuShy)).

## What it does

- **Choose your model**: run one locally with Ollama (`qwen3:8b` by
  default) or use a frontier model through an API (OpenAI, Anthropic,
  Google) by changing `MUSE_MODEL` in `.env`. Optional fallback model
  and different models per subagent.
- **Its own identity**: name, personality and way of working in
  `workspace_agente/soul.md`, editable by hand or by asking the agent
  (`actualizar_identidad`, with approval). Names are configurable with
  `MUSE_AGENT_NAME` and `MUSE_USER_NAME`. It is loaded at startup
  through Deep Agents' native memory, together with your profile.
- **Important people**: the people in your life and their relationship
  to you (only what you tell it, never inferred), birthdays,
  likes/notes and last contact. The watcher alerts you to birthdays
  today and within the next 7 days.
- **Goals**: goals on a scale of weeks, with a date, a next step and a
  progress history. It alerts you if one has not moved for
  `MUSE_GOAL_STALE_DAYS` days (7 by default).
- **Three layers of memory**: semantic memories with embeddings,
  search over past conversations (SQLite FTS5) and a living profile
  loaded through Deep Agents' native memory.
- **Learned skills**: procedures in
  `workspace_agente/skills/<nombre>/SKILL.md`, using Deep Agents'
  native support (`SkillsMiddleware`). The agent suggests saving new
  ones after complex or repeated tasks, always with your approval.
  Pin one with `@nombre tarea`.
- **Specialized subagents**: researcher (read-only, with sources),
  organizer (calendar, email and tasks) and programmer (code and
  files), each with a scoped set of tools.
- **Talk to your documents**: index the folders you choose
  (`mi-muse indexar ~/Documentos`, txt/md/pdf/docx/csv/code) and ask
  questions about them; it answers with citations to the file and
  passage. Hybrid semantic + keyword search, all local.
- **Real proactivity**: `mi-muse vigilar` reacts to events, not just
  schedules — new Gmail/IMAP email, events starting within 30 minutes,
  new files in watched folders (indexed automatically), birthdays and
  stalled goals — and alerts you over Telegram/webhook without
  repeating notifications.
- **Daily briefing**: at `MUSE_BRIEFING_TIME` (08:00) you get your day
  at a glance — events, unread email, upcoming birthdays, goals and
  next steps, tasks and recent documents. Once a day; also on demand
  with `mi-muse briefing` or `/briefing`.
- **Proactive ideas**: every `MUSE_IDEAS_INTERVAL_HOURS` hours (24) it
  prepares a suggestion based on your profile, goals, people and
  conversations, with the agent in read-only mode. It stays pending in
  `/ideas`; accepting it (`/idea_aceptar <id>`) never runs anything by
  itself — it only marks it and offers to start it with you.
- **Event rules without touching code**: in `reglas.yaml` you define
  what to watch — a URL that changes or where a text appears, an RSS
  feed, email from someone or with a given subject, files matching a
  glob pattern, events with a keyword and lead time — each rule with a
  name, enabled/disabled state and its own interval. Commented
  template in `reglas.example.yaml`; status with `/reglas`. The agent
  can only list them: editing them means editing the file.
- **Proactivity on your terms**: `MUSE_PROACTIVE=0` turns it all off,
  `MUSE_QUIET_HOURS=23:00-08:00` silences the night (except imminent
  events), `MUSE_PROACTIVE_PREFS` states in free text what you do and
  do not want, and `MUSE_PROACTIVE_MAX_PER_DAY` sets a daily limit.
- **Photos and vision**: send it a photo over Telegram with a caption,
  or run `mi-muse foto factura.jpg "what is the total?"`. It needs a
  vision-capable model: API models can already see; locally, configure
  `MUSE_VISION_MODEL=ollama:qwen2.5vl` (qwen3:8b is text-only and will
  tell you so plainly).
- **Interfaces**: CLI, PC microphone (`mi-muse hablar`, local Whisper +
  Piper), Telegram bot with voice notes, photos and approval buttons,
  and a **local web interface** (`mi-muse web`, 127.0.0.1 only) with
  chat with approvals and panels for memories, people, goals, tasks,
  ideas and activity.
- **Always on**: `mi-muse todo` starts the bot, scheduler and watcher
  together and restarts whatever crashes. With Docker
  (`docker compose up -d --build`, volumes for data) or with the
  example systemd unit in `deploy/systemd/`.
- **Backup**: `mi-muse backup` saves the database, profile, identity,
  skills, rules and notes into a zip, without secrets by default
  (`--incluir-secretos` if you want them, with a warning).
  `mi-muse restaurar <zip>` brings it all back, with confirmation.
- **Activity log**: what it did and what you approved or rejected, in
  `/actividad` and `mi-muse actividad`.
- **Google with OAuth**: full Calendar, Gmail (search, read, send,
  drafts, archive) and read-only Drive, with revocable permissions.
- **Web and browser**: keyless web search and reading, and a
  Playwright browser with a persistent session. Opening and reading is
  free; clicking and typing asks for approval.
- **Decision log**: what you decided, why, and what would invalidate
  it, with active/superseded/revoked status and a link to the decision
  it replaces. The agent checks the active ones before reopening a
  topic and suggests recording new ones (with approval).
  `/decisiones` in CLI and Telegram, and `mi-muse decisiones exportar`
  exports them to ADR-style Markdown in `workspace_agente/decisiones/`.
- **Shared MCP memory**: `mi-muse-memoria` is an independent MCP
  server — it is not Mi Muse exposed — that serves the knowledge
  (memories, decisions, goals, people, skills, documents and
  conversations) to all your agents from a single local source of
  truth. Mi Muse is just another client, privileged because its
  writes go through your approval.
- **MCP servers**: any local (stdio) or remote (HTTP/SSE) server from
  `mcp_servers.json`, with approval by default.
- **Scheduled tasks**: cron with a local runner and Telegram or
  webhook alerts. With nobody watching, the scheduler does not write
  to the outside world.
- **Rubric self-evaluation**: `/rubrica criterios :: tarea` has an
  evaluator review the answer and improve it until it meets them.
- **Safe by default**: human approvals, file permissions that protect
  skills and profile, SSRF blocking, secrets only in `.env`, and the
  shell off unless explicitly enabled (`MUSE_ENABLE_SHELL=1`, every
  command approved).

## Architecture

```text
Deep Agents (harness)
├── planificación, archivos, summarization y contexto
├── SkillsMiddleware        skills aprendidas (Agent Skills)
├── MemoryMiddleware        identidad (soul.md) y perfil vivo
├── SubAgentMiddleware      investigador / organizador / programador
├── RubricMiddleware        autoevaluación
└── HumanInTheLoop          aprobaciones
LangGraph
└── estado, checkpoints SQLite y reanudación tras aprobación
Herramientas propias
├── identidad, personas, objetivos, decisiones, memoria semántica + FTS5
├── briefing diario, ideas proactivas y vigilante de eventos
├── web, navegador Playwright, Google OAuth, iCal/CalDAV, IMAP/SMTP
├── cliente MCP, Telegram, voz local y scheduler cron

Memoria compartida (componente autónomo, sin el agente)
agentes ──MCP──▶ mi-muse-memoria ──▶ SQLite + workspace_agente/
(Mi Muse, código, otros)              una sola fuente de verdad
```

The reasoning behind these choices — and what would have to change to
revisit them — is in [`docs/decisiones/`](docs/decisiones/README.md).

## Installation

Requires Python 3.11+.

```bash
git clone https://github.com/YayCuShy/mi-muse.git
cd mi-muse
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[todo,dev]"     # o ".[ollama,dev]" para lo mínimo
cp .env.example .env
```

To try it locally with [Ollama](https://ollama.com):

```bash
ollama pull qwen3:8b             # recomendado con >=16 GB de RAM
ollama pull nomic-embed-text     # embeddings locales de la memoria
playwright install chromium      # solo si usarás el navegador
```

`.env` ships with `MUSE_MODEL=ollama:qwen3:8b`. For a frontier model,
change that line to `openai:...`, `anthropic:...` or
`google_genai:...` and add its key. Fill in only what you are going to
use: everything else is optional. **Never commit `.env` to a
repository.**

Check that Ollama is using your GPU with `ollama ps` while it answers.
If the CPU/GPU split is partial, lower `MUSE_NUM_CTX` to 16384.

## Usage

```bash
mi-muse                    # chat en terminal
mi-muse chat --thread otra # otra conversación persistente
mi-muse hablar             # hablarle por el micrófono del PC
mi-muse telegram           # bot para el móvil
mi-muse scheduler          # ejecutar tareas programadas
mi-muse tareas             # listar tareas
mi-muse google-auth        # autorizar Google (una vez)
mi-muse indexar ~/Documentos # indexar tus documentos
mi-muse vigilar            # proactividad: eventos, briefing e ideas
mi-muse briefing           # briefing diario ahora mismo
mi-muse foto factura.jpg "¿cuánto es el total?"  # preguntar por una foto
mi-muse todo               # bot + scheduler + vigilante, siempre encendido
mi-muse web                # interfaz web local en 127.0.0.1:8765
mi-muse backup             # copia de seguridad en zip
mi-muse restaurar copia.zip  # restaurar una copia
mi-muse actividad          # registro de actividad y aprobaciones
mi-muse decisiones         # registro de decisiones vigentes e historia
mi-muse decisiones exportar  # exportarlas a Markdown estilo ADR
mi-muse-memoria            # servidor MCP de conocimiento (stdio)
mi-muse-memoria --http 8766  # idem por HTTP local, exige MEMORIA_TOKEN
mi-muse voz audio.ogg      # transcribir con Whisper local
mi-muse decir "Hola"       # sintetizar con Piper
```

In the chat (CLI and Telegram): `/recuerdos`, `/olvida <id>`,
`/perfil`, `/identidad`, `/personas`, `/objetivos`, `/decisiones`,
`/briefing`, `/ideas`, `/idea_aceptar <id>`, `/idea_descartar <id>`,
`/reglas`, `/actividad`, `/skills`, `/tareas`, `/reindexar`,
`@skill tarea`, `/rubrica criterios :: tarea`, `salir`.

Try asking it:

- `Remember that I prefer short answers`
- `Save María, my mother, her birthday is 14 March and she likes plants`
- `Create the goal of running a half marathon in April, next step a 5 km run on Saturday`
- `I met Pedro today` (records the last contact)
- `What ideas do you have for me?`
- `What did we decide about the home server?`
- `Search the web for what Deep Agents is and summarise it with sources`
- `What events do I have this week and which emails are urgent?`
- `Schedule a weekday 9 a.m. task: summarise my calendar and my email`

## Documentation

The linked guides are currently in Spanish.

- [Documentation index](docs/README.md): paths depending on whether
  you want to use, understand or develop Mi Muse.
- [Getting started guide](docs/guia-de-inicio.md): chat only, daily
  use with `todo`, or shared memory.
- [Modes of use](docs/modos-de-uso.md): what each command does,
  whether it keeps running, and whether it goes through Deep Agents.
- [Architecture](docs/arquitectura.md): diagrams of components,
  approvals, proactivity, data and MCP.
- [Security and privacy](docs/seguridad-y-privacidad.md): permissions,
  unsupervised processes, local web and secrets.
- [Decisions](docs/decisiones/README.md): the reasoning behind the
  main choices.

## Optional configuration

### Telegram

1. Talk to **@BotFather**, create the bot with `/newbot` and copy the
   token.
2. Put it in `.env` as `TELEGRAM_BOT_TOKEN` and start
   `mi-muse telegram`.
3. Message it: it will tell you your id. Put it in
   `TELEGRAM_ALLOWED_USER_IDS` and restart. It only obeys you.

### Google (OAuth)

1. Create a project in
   [Google Cloud Console](https://console.cloud.google.com/) and
   enable the Calendar, Gmail and Drive APIs.
2. External consent screen, with your account as a test user. For
   personal use you do not need to verify the app.
3. OAuth credentials for a **desktop application**, downloaded as
   `credentials.json` in the project root.
4. `pip install -e ".[google-oauth]"` and `mi-muse google-auth`.

The token lives in `data/google-token.json`, renews itself, and you
can revoke the permissions at
[myaccount.google.com/permissions](https://myaccount.google.com/permissions).

### MCP: client and shared memory

As a **client**, copy `mcp_servers.example.json` to
`mcp_servers.json`. Local servers via `command`/`args`, remote ones
via `url`/`headers`, secrets with `${VAR}` from `.env`, and
`"disabled": true` to turn one off without deleting it. An MCP server
is third-party code: its tools ask for approval by default.

As **shared memory**, this repo ships an independent MCP server,
`mi-muse-memoria` (`memoria_muse` package, also
`python -m memoria_muse`). It does not expose the agent: it exposes
the knowledge — `buscar_conocimiento` (memories + decisions +
documents + conversations, with sources), `listar_decisiones`,
`registrar_decision`, `listar_objetivos`,
`registrar_progreso_objetivo`, `listar_personas` (without notes unless
explicitly requested), `listar_skills`, `leer_skill` and
`perfil_resumen` — over the same SQLite database and files Mi Muse
uses. It starts and works without Mi Muse; Mi Muse is just another
client.

```text
tus agentes ──MCP──▶ mi-muse-memoria ──▶ SQLite + workspace_agente/
```

Connect any MCP agent over stdio:

```json
{
  "mcpServers": {
    "memoria": {
      "command": "mi-muse-memoria",
      "args": [],
      "env": { "MEMORIA_WRITE": "1" }
    }
  }
}
```

Or over local HTTP (127.0.0.1 only, token required):

```bash
MEMORIA_TOKEN=un-token-largo mi-muse-memoria --http 8766
```

```json
{
  "mcpServers": {
    "memoria": {
      "url": "http://127.0.0.1:8766/mcp",
      "headers": { "Authorization": "Bearer ${MEMORIA_TOKEN}" }
    }
  }
}
```

Security: free read access over local stdio; writing only with
`MEMORIA_WRITE=1` (or `MUSE_KNOWLEDGE_WRITE=1`); HTTP without a token
will not start. It never exposes `.env`, tokens, credentials or the
full `soul.md`/profile, and every write records which agent made it
(`agente` parameter) in the activity log. Its own configuration:
`MEMORIA_DB_PATH`, `MEMORIA_WORKSPACE`, `MEMORIA_WRITE`,
`MEMORIA_TOKEN` (with `MUSE_KNOWLEDGE_*` equivalents). Equivalent
shortcut: `mi-muse mcp-conocimiento`.

### Identity, people, goals and proactivity

Your Muse is born with a warm identity in `workspace_agente/soul.md`:
edit it by hand or ask it to change it. Set your name and its name
with `MUSE_USER_NAME` and `MUSE_AGENT_NAME` in `.env`.

People and goals are saved by talking: "save…", "create the goal
of…", "I have made progress on…". Everything with your approval, and
visible with `/personas` and `/objetivos`. The watcher alerts you to
birthdays (today and in 7 days) and to goals without progress.

For the daily briefing and ideas, leave `mi-muse vigilar` running (or
the scheduler): briefing at `MUSE_BRIEFING_TIME`, ideas every
`MUSE_IDEAS_INTERVAL_HOURS` hours. Tune the tone in
`MUSE_PROACTIVE_PREFS`, night silence in `MUSE_QUIET_HOURS`, the daily
limit in `MUSE_PROACTIVE_MAX_PER_DAY`, or turn it all off with
`MUSE_PROACTIVE=0`.

### Event rules (`reglas.yaml`)

Copy `reglas.example.yaml` to `reglas.yaml` (not committed to git) and
edit it. Examples of each type:

```yaml
reglas:
  - nombre: Entradas del concierto   # url_cambia: avisa si aparece
    tipo: url_cambia                 # el texto (o cualquier cambio
    url: https://ejemplo.com         # si quitas «contiene»)
    contiene: "Comprar entradas"
    intervalo_minutos: 30
  - nombre: Blog favorito            # rss: entradas nuevas
    tipo: rss
    url: https://ejemplo.com/feed.xml
  - nombre: Correo del banco         # correo: de y/o asunto
    tipo: correo
    de: banco
    asunto: extracto
  - nombre: Facturas nuevas          # archivo: patrón glob
    tipo: archivo
    carpeta: ~/Descargas
    patron: "factura*.pdf"
  - nombre: Vuelos próximos          # calendario: palabra clave
    tipo: calendario                 # con antelación configurable
    palabra_clave: vuelo
    antelacion_minutos: 1440
```

They are evaluated on every `mi-muse vigilar` pass, with a silent
first pass, no duplicates, respecting night silence and the daily
limit. A malformed rule is reported on the console and ignored. URLs
must be public (SSRF protection). Configurable path with
`MUSE_RULES_FILE`.

### Always on (Docker or systemd)

Without Docker: run `mi-muse todo` and leave it running. With Docker:

```bash
cp .env.example .env   # rellénalo; con Ollama local añade
                       # OLLAMA_HOST=http://host.docker.internal:11434
docker compose up -d --build
docker compose logs -f
```

Data lives in `./data` and `./workspace_agente` (volumes), not in the
image. Without Docker but with automatic startup on Linux: copy
`deploy/systemd/mi-muse.service` to `~/.config/systemd/user/`, adjust
the paths and run `systemctl --user enable --now mi-muse`.

### Local voice

Whisper (faster-whisper) listens and Piper speaks, with no APIs. On
Linux the microphone needs PortAudio: `sudo apt install
libportaudio2`. Voice replies on Telegram are enabled with
`MUSE_TELEGRAM_VOICE_REPLY=1`.

## Tests

```bash
pytest
```

88 tests with no network and no real LLM: agent with a fake model,
identity, people, goals, decisions, shared MCP memory (stdio with a
real client and Mi Muse as a client), briefing and ideas, memory,
skills, subagents, Google with fake services, event rules, photos,
backup, activity, local web, the `todo` command, Telegram, voice,
browser, MCP and scheduler.

## Structure

```text
src/mi_muse/
  agent.py        create_deep_agent, subagentes, middleware, permisos
  identity.py     identidad en soul.md y nombres configurables
  people.py       personas importantes y cumpleaños
  goals.py        objetivos, progreso y próximo paso
  decisions.py    registro de decisiones y exportación ADR
  proactive.py    briefing diario, ideas y preferencias anti-spam
  rules.py        reglas de eventos en reglas.yaml
  vision.py       fotos y modelo con visión
  runall.py       supervisor de mi-muse todo
  backup.py       copia de seguridad y restauración
  activity.py     registro de actividad y aprobaciones
  webui.py        interfaz web local (stdlib, solo 127.0.0.1)
  memory.py       recuerdos semánticos, FTS5 y perfil
  skills.py       guardar/borrar skills con aprobación
  google_tools.py OAuth de Google: Calendar, Gmail y Drive
  documents.py    índice local de documentos con citas
  watcher.py      proactividad por eventos con avisos sin duplicados
  connectors.py   calendario iCal/CalDAV y correo IMAP/SMTP
  browser.py      navegador Playwright con sesión persistente
  web.py          búsqueda y lectura web seguras
  mcp_tools.py    cliente MCP con aprobaciones
  telegram.py     bot de Telegram
  voice.py        Whisper, Piper y micrófono
  scheduler.py    tareas cron y runner local
  tools.py        hora y notas
  cli.py          chat, voz, aprobaciones y comandos
src/memoria_muse/          servidor MCP de conocimiento (autónomo)
examples/mcp_hora.py       servidor MCP de ejemplo
mcp_servers.example.json   plantilla de servidores MCP
reglas.example.yaml        plantilla de reglas de eventos
Dockerfile, docker-compose.yml  siempre encendido con Docker
deploy/systemd/            unidad systemd de ejemplo
docs/decisiones/           decisiones y su motivo (ADR)
tests/                     88 tests
```

Personal data — `.env`, `data/`, `workspace_agente/`,
`credentials.json`, tokens and skills — is in `.gitignore` and is not
committed to the repository.

## Limitations

- Verification status: the 88 tests and installation from the clean
  package are verified, with a fake model and fake services. It has
  not yet been tested end to end on a real PC with a real LLM (Ollama
  or API), real Google, IMAP/SMTP or Telegram accounts, a microphone,
  or the built Docker image: that is the first thing to validate when
  installing it.
- It has no mobile app of its own: Telegram and the local web play
  that role.
- The scheduler, bot, watcher and browser need the computer on (or a
  home server/VPS with Docker).
- The local web has no password: it only listens on 127.0.0.1 by
  default; do not expose it to the internet.
- No shopping or card payments, on purpose.
- A small local model performs worse than a frontier one on complex
  tasks with many tools.

## Author

**Javier Quejigo Calatayud** — [@YayCuShy](https://github.com/YayCuShy)

## License

[MIT](LICENSE) © 2026 Javier Quejigo Calatayud
