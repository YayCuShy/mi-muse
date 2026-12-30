# Changelog

## v1.4.3 — 2026-12-29

Refactor del «recuerda que…» de la v1.4.2 a un router de
intenciones limpio y compartido:

- **Nuevo módulo `mi_muse.intents`**: la intención de recordar se
  declara en un solo sitio (`detect_intent` / `resolve_intent` /
  `execute_intent`), con patrones acotados y solo imperativo al
  principio. Fuera la regex de `cli.py`.
- **Todas las interfaces conversacionales** lo usan con su propia
  aprobación: terminal y voz (s/N), Telegram (botones, también en
  notas de voz transcritas) y web local (botones de la página).
  Antes solo cubría terminal y voz.
- Sin cambios de comportamiento: deduplicación, embedding, registro
  de actividad e historial del hilo como en la v1.4.2. Lo implícito
  sigue siendo trabajo de la herramienta `recordar` del modelo.

## v1.4.2 — 2026-12-29

Pulido de terminal tras la primera prueba real en local (Ollama
`qwen3:8b` al 100 % en GPU, memoria, scheduler y voz validados):

- **«Recuerda que…» funciona sin depender del modelo**: la CLI (y el
  modo voz) detecta la orden, pide aprobación y guarda directamente.
  Antes, un modelo local pequeño podía responder sin llamar a
  `recordar`.
- **Streaming en la terminal**: la respuesta se imprime token a
  token (`MUSE_CLI_STREAM=0` lo apaga), sin perder las aprobaciones.
- **Historial al arrancar**: se repintan los últimos mensajes del
  hilo (`MUSE_CLI_HISTORY`, por defecto 10; 0 lo apaga).
- **Avisos del scheduler en la misma terminal**: cuando una tarea
  termina en otro proceso, el chat lo anuncia
  (`MUSE_CLI_SCHEDULER_NOTICES=0` lo apaga).
- **`mi-muse decir` reproduce el audio** además de guardar el WAV
  (`--sin-reproducir` para solo sintetizar).
- **Menos ruido**: Pillow entra en el extra `voz` (Deep Agents lo
  busca para vídeo opcional y sin él imprimía un traceback) y se
  silencian los warnings conocidos de Hugging Face al descargar
  Whisper en Windows.

## v1.4.1 — 2026-12-20

- **Documentación**: guía de inicio, modos de uso de todos los comandos,
  arquitectura con diagramas Mermaid y seguridad y privacidad, enlazadas
  desde el README y el índice de `docs/`.
- **CI**: el checkout de GitHub Actions usa `GIT_DEFAULT_HASH: sha256`,
  necesario porque el repositorio usa identificadores SHA-256.
- **Avisos proactivos**: briefing, ideas, reglas, cumpleaños, objetivos
  parados y calendario se registran con la fecha inyectada cuando existe,
  en vez de con la fecha real; el límite diario cuenta así el día correcto.
- 88 tests en verde en Python 3.11 y 3.12.

## v1.4.0 — 2026-12-16

- **Registro de decisiones**: título, contexto, decisión, motivo,
  consecuencias, qué la invalidaría, estado
  vigente/sustituida/revocada, autor/origen y objetivo relacionado.
  Herramientas con aprobación, `/decisiones` en CLI y Telegram, y
  exportación a Markdown estilo ADR con `mi-muse decisiones exportar`.
- **Memoria compartida MCP independiente**: paquete `memoria_muse`
  con entrypoint `mi-muse-memoria` (stdio o HTTP local con token),
  sin depender del agente. Sirve recuerdos, decisiones, objetivos,
  personas, skills, documentos y conversaciones a todos tus agentes
  desde una única fuente de verdad; Mi Muse es un cliente más.
  Escritura solo con `MEMORIA_WRITE=1` y origen registrado.
- ADR 0007: memoria compartida vía MCP independiente.
- 88 tests, incluido smoke MCP stdio con cliente real.

## v1.3.0 — 2026-12-16

- **Fotos y visión**: foto por Telegram con pie y `mi-muse foto <ruta>
  "pregunta"`; modelo con visión configurable (`MUSE_VISION_MODEL`) y
  aviso claro si el modelo no ve.
- **Siempre encendido**: `mi-muse todo` (bot + scheduler + vigilante
  con reinicio), `Dockerfile` + `docker-compose.yml` con volúmenes y
  unidad systemd de ejemplo.
- **Copia de seguridad**: `mi-muse backup` sin secretos por defecto y
  `mi-muse restaurar` con confirmación.
- **Registro de actividad**: aprobaciones, avisos y tareas en
  `/actividad` y `mi-muse actividad`.
- **Interfaz web local**: `mi-muse web` en 127.0.0.1, chat con
  aprobaciones y paneles de solo lectura.
- 79 tests, verificados también desde el paquete instalado en limpio.

## v1.2.0 — 2026-12-16

- **Identidad propia** en `soul.md`, con nombres configurables
  (`MUSE_AGENT_NAME`, `MUSE_USER_NAME`) y cambios solo con aprobación.
- **Personas importantes**: relación, cumpleaños, gustos y último
  contacto, con avisos de cumpleaños.
- **Objetivos** con próximo paso, historial de progreso y aviso si se
  paran.
- **Capa proactiva**: briefing diario, ideas preparadas
  aceptables/descartables sin ejecución automática, horas de silencio,
  preferencias en texto libre y límite diario anti-spam.
- **Reglas de eventos** en `reglas.yaml`: URL que cambia, RSS, correo,
  archivos con patrón y calendario con palabra clave, sin tocar código.

## v1.1.0 — 2026-12-16

- Hablar con documentos locales indexados, con citas.
- Proactividad por eventos con `mi-muse vigilar`.

## v1.0.0 — 2026-12-15

- Aprovechamiento de Deep Agents: memoria nativa, subagentes
  especializados, skills nativas, rúbrica, middleware y permisos.
- README, licencia MIT y CI con GitHub Actions.

## Versiones anteriores (resumen)

- **v0.9**: skills aprendidas, búsqueda en conversaciones pasadas y
  perfil vivo.
- **v0.8**: OAuth de Google (Calendar, Gmail, Drive).
- **v0.7**: hablarle por el micrófono del PC.
- **v0.6**: voz local con Whisper y Piper.
- **v0.5**: bot de Telegram con aprobaciones por botones.
- **v0.4**: cliente MCP local y remoto.
- **v0.3**: modelos frontera por API, calendario recurrente, memoria
  semántica, navegador Playwright y envío de correo aprobado.
- **v0.2**: memoria persistente, web de solo lectura, calendario y
  correo de solo lectura, aprobaciones y tareas programadas.
- **v0.1**: proyecto inicial con Deep Agents y modelo local Ollama.
