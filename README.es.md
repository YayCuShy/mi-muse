**Español** | [English](README.md)

# Mi Muse

![Python](https://img.shields.io/badge/Python-3.11%2B-blue)
![Deep Agents](https://img.shields.io/badge/Deep%20Agents-0.7-purple)
[![Tests](https://github.com/YayCuShy/mi-muse/actions/workflows/tests.yml/badge.svg)](https://github.com/YayCuShy/mi-muse/actions/workflows/tests.yml)
![License](https://img.shields.io/badge/license-MIT-green)

Tu agente personal, construido con **Deep Agents** sobre LangChain y
LangGraph. Tiene identidad propia, te conoce a ti y a tu gente, sigue
tus objetivos, se adelanta con un briefing diario e ideas preparadas,
y te pide aprobación antes de escribir, enviar o ejecutar nada
importante. Corre en tu máquina, con tus datos en local.

Creado por **Javier Quejigo Calatayud** ([@YayCuShy](https://github.com/YayCuShy)).

## Qué hace

- **Modelo a elegir**: local con Ollama (`qwen3:8b` por defecto) o
  frontera por API (OpenAI, Anthropic, Google) cambiando `MUSE_MODEL`
  en `.env`. Modelo de respaldo opcional y modelos distintos por
  subagente.
- **Identidad propia**: nombre, personalidad y forma de trabajar en
  `workspace_agente/soul.md`, editable a mano o pidiéndoselo
  (`actualizar_identidad`, con aprobación). Nombres configurables con
  `MUSE_AGENT_NAME` y `MUSE_USER_NAME`. Se carga al arrancar con la
  memoria nativa de Deep Agents, junto al perfil.
- **Personas importantes**: tu gente con relación (solo la que digas
  tú, nunca inferida), cumpleaños, gustos/notas y último contacto.
  El vigilante avisa de cumpleaños hoy y dentro de 7 días.
- **Objetivos**: metas a semanas vista con fecha, próximo paso e
  historial de progreso. Aviso si uno lleva `MUSE_GOAL_STALE_DAYS`
  días (7 por defecto) sin avanzar.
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
- **Hablar con tus documentos**: indexa las carpetas que elijas
  (`mi-muse indexar ~/Documentos`, txt/md/pdf/docx/csv/código) y
  pregunta sobre ellas; responde citando archivo y fragmento.
  Búsqueda híbrida semántica + palabras, todo en local.
- **Proactividad real**: `mi-muse vigilar` reacciona a eventos, no
  solo a horarios — correo nuevo en Gmail/IMAP, eventos que empiezan
  en 30 minutos, archivos nuevos en carpetas vigiladas (que se
  indexan solos), cumpleaños y objetivos parados — y avisa por
  Telegram/webhook sin repetir avisos.
- **Briefing diario**: a la hora de `MUSE_BRIEFING_TIME` (08:00) te
  llega el día de un vistazo — eventos, correo sin leer, cumpleaños
  próximos, objetivos y próximo paso, tareas y documentos recientes.
  Una vez al día; también a mano con `mi-muse briefing` o `/briefing`.
- **Ideas proactivas**: cada `MUSE_IDEAS_INTERVAL_HOURS` horas (24)
  prepara una propuesta a partir de tu perfil, objetivos, personas y
  conversaciones, con el agente en solo lectura. Queda pendiente en
  `/ideas`; aceptar (`/idea_aceptar <id>`) nunca ejecuta nada por sí
  solo, solo la marca y te ofrece ponerla en marcha contigo.
- **Reglas de eventos sin tocar código**: en `reglas.yaml` defines
  qué vigilar — una URL que cambia o donde aparece un texto, un feed
  RSS, correo de alguien o con cierto asunto, archivos con un patrón
  glob, eventos con una palabra clave y antelación — cada regla con
  nombre, activa/inactiva e intervalo propio. Plantilla comentada en
  `reglas.example.yaml`; estado con `/reglas`. El agente solo puede
  listarlas: editarlas es editar el archivo.
- **Proactividad a tu medida**: `MUSE_PROACTIVE=0` lo apaga todo,
  `MUSE_QUIET_HOURS=23:00-08:00` silencia la noche (salvo eventos
  inminentes), `MUSE_PROACTIVE_PREFS` dice en texto libre qué quieres
  y qué no, y `MUSE_PROACTIVE_MAX_PER_DAY` pone límite diario.
- **Fotos y visión**: mándale una foto por Telegram con pie de foto,
  o `mi-muse foto factura.jpg "¿cuánto es el total?"`. Necesita
  modelo con visión: los de API ya ven; en local configura
  `MUSE_VISION_MODEL=ollama:qwen2.5vl` (qwen3:8b es solo texto y te
  lo dirá en claro).
- **Interfaces**: CLI, micrófono del PC (`mi-muse hablar`, Whisper +
  Piper locales), bot de Telegram con notas de voz, fotos y botones
  de aprobación, e **interfaz web local** (`mi-muse web`, solo
  127.0.0.1) con chat con aprobaciones y paneles de recuerdos,
  personas, objetivos, tareas, ideas y actividad.
- **Siempre encendido**: `mi-muse todo` levanta bot, scheduler y
  vigilante juntos y reinicia lo que caiga. Con Docker
  (`docker compose up -d --build`, volúmenes para datos) o con la
  unidad systemd de ejemplo en `deploy/systemd/`.
- **Copia de seguridad**: `mi-muse backup` guarda base de datos,
  perfil, identidad, skills, reglas y notas en un zip, sin secretos
  por defecto (`--incluir-secretos` si los quieres, con aviso).
  `mi-muse restaurar <zip>` lo devuelve todo, con confirmación.
- **Registro de actividad**: qué hizo y qué aprobaste o rechazaste,
  en `/actividad` y `mi-muse actividad`.
- **Google con OAuth**: Calendar completo, Gmail (buscar, leer,
  enviar, borradores, archivar) y Drive de solo lectura, con permisos
  revocables.
- **Web y navegador**: búsqueda y lectura web sin claves, y navegador
  Playwright con sesión persistente. Abrir y leer es libre; clicar y
  escribir pide aprobación.
- **Registro de decisiones**: qué decidiste, por qué y qué lo
  invalidaría, con estado vigente/sustituida/revocada y enlace a la
  decisión que sustituye. El agente consulta las vigentes antes de
  reabrir un tema y propone registrar las nuevas (con aprobación).
  `/decisiones` en CLI y Telegram, y `mi-muse decisiones exportar`
  las vuelca a Markdown estilo ADR en `workspace_agente/decisiones/`.
- **Memoria compartida MCP**: `mi-muse-memoria` es un servidor MCP
  independiente — no es Mi Muse expuesto — que sirve el conocimiento
  (recuerdos, decisiones, objetivos, personas, skills, documentos y
  conversaciones) a todos tus agentes desde una única fuente de
  verdad local. Mi Muse es un cliente más, privilegiado porque sus
  escrituras pasan por tu aprobación.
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

El porqué de estas elecciones —y qué tendría que cambiar para
revisarlas— está en [`docs/decisiones/`](docs/decisiones/README.md).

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

En el chat (CLI y Telegram): `/recuerdos`, `/olvida <id>`, `/perfil`,
`/identidad`, `/personas`, `/objetivos`, `/decisiones`, `/briefing`, `/ideas`,
`/idea_aceptar <id>`, `/idea_descartar <id>`, `/reglas`,
`/actividad`, `/skills`,
`/tareas`,
`/reindexar`, `@skill tarea`, `/rubrica criterios :: tarea`, `salir`.

Prueba a pedirle:

- `Recuerda que prefiero respuestas cortas`
- `Guarda a María, mi madre, cumple el 14 de marzo y le gustan las plantas`
- `Crea el objetivo de correr una media maratón en abril, próximo paso salir 5 km el sábado`
- `He quedado hoy con Pedro` (registra el último contacto)
- `¿Qué ideas tienes para mí?`
- `¿Qué decidimos sobre el servidor casero?`
- `Busca en la web qué es Deep Agents y resume con fuentes`
- `¿Qué eventos tengo esta semana y qué correos urgen?`
- `Programa una tarea laborables a las 9: resume mi calendario y mi correo`

## Documentación

- [Índice de documentación](docs/README.md): rutas según quieras usar,
  entender o desarrollar Mi Muse.
- [Guía de inicio](docs/guia-de-inicio.md): solo chat, uso diario con
  `todo` o memoria compartida.
- [Modos de uso](docs/modos-de-uso.md): qué hace cada comando, si queda en
  marcha y si pasa por Deep Agents.
- [Arquitectura](docs/arquitectura.md): diagramas de componentes,
  aprobaciones, proactividad, datos y MCP.
- [Seguridad y privacidad](docs/seguridad-y-privacidad.md): permisos,
  procesos sin supervisión, web local y secretos.
- [Decisiones](docs/decisiones/README.md): el porqué de las elecciones
  principales.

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

### MCP: cliente y memoria compartida

Como **cliente**, copia `mcp_servers.example.json` como
`mcp_servers.json`. Locales por `command`/`args`, remotos por
`url`/`headers`, secretos con `${VAR}` desde `.env` y
`"disabled": true` para apagar uno sin borrarlo. Un servidor MCP es
código de terceros: sus herramientas piden aprobación por defecto.

Como **memoria compartida**, este repo trae un servidor MCP
independiente, `mi-muse-memoria` (paquete `memoria_muse`, también
`python -m memoria_muse`). No expone el agente: expone el
conocimiento — `buscar_conocimiento` (recuerdos + decisiones +
documentos + conversaciones, con fuente), `listar_decisiones`,
`registrar_decision`, `listar_objetivos`,
`registrar_progreso_objetivo`, `listar_personas` (sin notas salvo
petición expresa), `listar_skills`, `leer_skill` y `perfil_resumen`
— sobre la misma BD SQLite y archivos que usa Mi Muse. Arranca y
funciona sin Mi Muse; Mi Muse es un cliente más.

```text
tus agentes ──MCP──▶ mi-muse-memoria ──▶ SQLite + workspace_agente/
```

Conecta cualquier agente MCP por stdio:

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

O por HTTP local (solo 127.0.0.1, token obligatorio):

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

Seguridad: lectura libre por stdio local; escritura solo con
`MEMORIA_WRITE=1` (o `MUSE_KNOWLEDGE_WRITE=1`); HTTP sin token no
arranca. Nunca expone `.env`, tokens, credenciales ni
`soul.md`/perfil completos, y cada escritura registra qué agente la
hizo (parámetro `agente`) en el registro de actividad.
Configuración propia: `MEMORIA_DB_PATH`, `MEMORIA_WORKSPACE`,
`MEMORIA_WRITE`, `MEMORIA_TOKEN` (con equivalencias
`MUSE_KNOWLEDGE_*`). Atajo equivalente: `mi-muse mcp-conocimiento`.

### Identidad, personas, objetivos y proactividad

Tu Muse nace con una identidad cálida en `workspace_agente/soul.md`:
edítala a mano o pídele que la cambie. Pon tu nombre y el suyo con
`MUSE_USER_NAME` y `MUSE_AGENT_NAME` en `.env`.

Personas y objetivos se guardan hablando: «guarda a…», «crea el
objetivo de…», «he avanzado en…». Todo con tu aprobación, y visible
con `/personas` y `/objetivos`. El vigilante avisa de cumpleaños
(hoy y en 7 días) y de objetivos sin progreso.

Para el briefing diario y las ideas deja corriendo `mi-muse vigilar`
(o el scheduler): briefing a las `MUSE_BRIEFING_TIME`, ideas cada
`MUSE_IDEAS_INTERVAL_HOURS` horas. Ajusta el tono en
`MUSE_PROACTIVE_PREFS`, el silencio nocturno en `MUSE_QUIET_HOURS`,
el límite diario en `MUSE_PROACTIVE_MAX_PER_DAY`, o apágalo todo con
`MUSE_PROACTIVE=0`.

### Reglas de eventos (`reglas.yaml`)

Copia `reglas.example.yaml` como `reglas.yaml` (no se sube a git) y
edítalo. Ejemplos de cada tipo:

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

Se evalúan en cada pasada de `mi-muse vigilar`, con primera pasada
silenciosa, sin duplicados, respetando silencio nocturno y límite
diario. Una regla mal formada se avisa por consola y se ignora. Las
URL solo pueden ser públicas (protección SSRF). Ruta configurable
con `MUSE_RULES_FILE`.

### Siempre encendido (Docker o systemd)

Sin Docker: `mi-muse todo` y déjalo corriendo. Con Docker:

```bash
cp .env.example .env   # rellénalo; con Ollama local añade
                       # OLLAMA_HOST=http://host.docker.internal:11434
docker compose up -d --build
docker compose logs -f
```

Los datos viven en `./data` y `./workspace_agente` (volúmenes), no
en la imagen. Sin Docker pero con arranque automático en Linux:
copia `deploy/systemd/mi-muse.service` a `~/.config/systemd/user/`,
ajusta las rutas y `systemctl --user enable --now mi-muse`.

### Voz local

Whisper (faster-whisper) escucha y Piper habla, sin APIs. En Linux el
micrófono necesita PortAudio: `sudo apt install libportaudio2`. La
respuesta de voz en Telegram se activa con
`MUSE_TELEGRAM_VOICE_REPLY=1`.

## Tests

```bash
pytest
```

88 tests sin red ni LLM real: agente con modelo falso, identidad,
personas, objetivos, decisiones, memoria compartida MCP (stdio con
cliente real y Mi Muse como cliente), briefing e ideas, memoria,
skills, subagentes, Google con servicios falsos, reglas de eventos,
fotos, backup, actividad, web local, comando todo, Telegram, voz,
navegador, MCP y scheduler.

## Estructura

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

Los datos personales — `.env`, `data/`, `workspace_agente/`,
`credentials.json`, tokens y skills — están en `.gitignore` y no se
suben al repositorio.

## Limitaciones

- Estado de verificación: los 88 tests y la instalación desde el
  paquete en limpio están comprobados, con modelo falso y servicios
  falsos. Todavía no está probado de extremo a extremo en un PC real
  con un LLM de verdad (Ollama o API), cuentas reales de Google,
  IMAP/SMTP o Telegram, micrófono, ni la imagen Docker construida:
  eso es lo primero a validar al instalarlo.
- No tiene app móvil propia: Telegram y la web local hacen ese papel.
- El scheduler, el bot, el vigilante y el navegador necesitan el
  ordenador encendido (o un servidor casero/VPS con Docker).
- La web local no tiene contraseña: solo escucha en 127.0.0.1 por
  defecto; no la expongas a internet.
- Sin compras ni pagos con tarjeta, a propósito.
- Un modelo local pequeño rinde peor que uno frontera en tareas
  complejas con muchas herramientas.

## Autor

**Javier Quejigo Calatayud** — [@YayCuShy](https://github.com/YayCuShy)

## Licencia

[MIT](LICENSE) © 2026 Javier Quejigo Calatayud
