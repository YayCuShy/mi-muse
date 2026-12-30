# Modos de uso y comandos

Mi Muse tiene varias formas de arrancar porque no todo debe pasar por un
modelo de lenguaje. Algunas son interfaces para hablar con el agente, otras
son procesos que trabajan en segundo plano y otras son utilidades puntuales.

Para instalar y configurar el proyecto, sigue primero el
[README](../README.md#instalación) y revisa
[`.env.example`](../.env.example). Esta guía sirve para elegir qué arrancar
después.

## La regla que explica los modos

> **Deep Agents decide cuando la petición es abierta. El código
> determinista decide cuando la condición se puede comprobar.**

Por eso:

- «Organízame el día» pasa por el agente: debe interpretar, consultar
  fuentes y preparar una propuesta.
- «Son las 08:00», «ha llegado un correo», «hoy es un cumpleaños» o «esta
  carpeta tiene un archivo nuevo» lo comprueba código Python normal.
- El briefing diario se compone con una plantilla determinista; una tarea
  programada con un prompt abierto sí se entrega al agente cuando vence.
- Las ideas proactivas son la excepción dentro de la proactividad: el
  código decide cuándo toca generar una y el agente redacta la propuesta.

Todos los modos que usan el agente comparten el mismo núcleo construido en
`src/mi_muse/agent.py`. Cambian la interfaz, la conversación persistente
(`thread_id`), el modelo en el caso de visión y si hay una persona delante
para aprobar acciones.

## Tabla completa

En la columna «Deep Agents»:

- **Sí**: la petición principal la resuelve el agente.
- **Parcial**: el proceso es determinista, pero una parte concreta invoca al
  agente.
- **No**: no se construye el agente para esa operación. Puede usar modelos
  locales especializados —embeddings, Whisper o Piper— sin ser Deep Agents.

| Comando | Tipo | Deep Agents | Aprobaciones | Configuración necesaria | Cuándo usarlo |
|---|---|---:|---|---|---|
| `mi-muse` o `mi-muse chat [--thread nombre]` | Continuo hasta salir | Sí, salvo comandos `/...` deterministas | Sí, en terminal antes de escrituras y acciones externas | `MUSE_MODEL` y extra del proveedor; Ollama o clave API | Primera prueba y conversación normal desde el PC |
| `mi-muse hablar [--thread nombre] [--sin-voz]` | Continuo hasta salir | Sí | Sí, en terminal; la voz no elimina aprobaciones | Modelo, extra `voz`, micrófono y altavoces si responde hablando | Hablar por el micrófono del PC, pulsando Enter para grabar y enviar |
| `mi-muse web [--puerto N]` | Proceso continuo | Sí en el chat; no en los paneles | Sí, con botones en la página | Modelo; opcionalmente `MUSE_WEB_HOST` y `MUSE_WEB_PORT` | Usar una interfaz local en el navegador y consultar paneles |
| `mi-muse telegram` | Proceso continuo | Sí para texto, voz y fotos; no para comandos `/...` | Sí, con botones inline | Modelo, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_USER_IDS`; extra `voz` y modelo con visión según el uso | Hablar desde el móvil sin exponer un servidor propio |
| `mi-muse scheduler` | Proceso continuo | Parcial: sí al ejecutar tareas e ideas; no para mirar el reloj ni componer el briefing | No hay persona delante; por defecto se retiran muchas escrituras | Modelo; tareas creadas previamente; Telegram o `MUSE_WEBHOOK_URL` si quieres avisos | Ejecutar prompts recurrentes a una hora, por ejemplo organizar el día |
| `mi-muse vigilar` | Proceso continuo | Parcial: casi todo es determinista; las ideas usan el agente | No pide aprobación para avisar; no ejecuta las ideas | Fuentes que quieras vigilar y canal de aviso Telegram/webhook; modelo si las ideas están activas | Reaccionar a correo, calendario, archivos, cumpleaños, objetivos y reglas |
| `mi-muse todo` | Proceso continuo supervisor | Parcial, según los procesos hijos | Las de cada proceso hijo | La de Telegram si hay token, scheduler y vigilante | Dejar Mi Muse siempre encendido con un solo comando |
| `mi-muse briefing` | Puntual | No | No; al pedirlo a mano se envía aunque sea hora de silencio | Fuentes opcionales de calendario/correo; Telegram/webhook si quieres recibirlo fuera de la terminal | Ver o enviar ahora el resumen determinista del día |
| `mi-muse foto ruta ["pregunta"]` | Puntual | Sí, con modelo con visión | Sí, en terminal si el agente quiere escribir o actuar | Modelo con visión en `MUSE_VISION_MODEL` o modelo principal multimodal | Preguntar por una imagen concreta desde el PC |
| `mi-muse indexar [ruta]` | Puntual | No | No en CLI, porque lo invocas tú; la herramienta equivalente del agente sí pide aprobación | Ruta o `MUSE_DOCS_DIRS`; extra `documentos` para PDF/DOCX; embeddings opcionales | Preparar documentos locales para búsqueda y preguntas con citas |
| `mi-muse google-auth` | Puntual, normalmente una vez | No | Consentimiento OAuth en Google | Extra `google-oauth`, proyecto de Google y `credentials.json` | Autorizar Calendar, Gmail y Drive |
| `mi-muse tareas` | Puntual | No | No | Ninguna especial | Listar tareas programadas, su cron y si están activas |
| `mi-muse actividad [--limite N]` | Puntual | No | No | Ninguna especial | Revisar acciones, aprobaciones y rechazos registrados |
| `mi-muse decisiones` | Puntual | No | No | Ninguna especial | Listar decisiones vigentes e históricas |
| `mi-muse decisiones exportar` | Puntual | No | No | Opcionalmente `MUSE_DECISIONS_DIR` | Exportar decisiones a Markdown estilo ADR |
| `mi-muse backup [--salida ruta] [--incluir-secretos]` | Puntual | No | No; incluir secretos exige pedirlo expresamente | Ninguna especial | Crear una copia ZIP de datos, perfil, identidad, skills, reglas y notas |
| `mi-muse restaurar copia.zip [--si]` | Puntual | No | Pide confirmación salvo `--si` | Una copia creada por `backup` | Restaurar datos, sobrescribiendo los actuales |
| `mi-muse voz audio.ogg` | Puntual | No | No | Extra `voz`; Whisper se descarga la primera vez | Transcribir un archivo de audio con Whisper local |
| `mi-muse decir "Hola" [--salida ruta.wav] [--sin-reproducir]` | Puntual | No | No | Extra `voz`; Piper y su voz se descargan la primera vez | Sintetizar texto a WAV con Piper local y reproducirlo (salvo `--sin-reproducir`) |
| `mi-muse-memoria` | Continuo mientras el cliente MCP lo mantiene abierto | No | Lectura local libre; escritura solo si se activa al arrancar | Extra `mcp`; opcionalmente `MEMORIA_DB_PATH`, `MEMORIA_WORKSPACE`, `MEMORIA_WRITE` | Compartir conocimiento con otros agentes por stdio |
| `mi-muse-memoria --http [puerto]` | Proceso continuo | No | Token Bearer obligatorio; escritura solo si se activa | Extra `mcp`, `MEMORIA_TOKEN`; escucha solo en `127.0.0.1` | Compartir conocimiento con clientes MCP locales por HTTP |
| `mi-muse mcp-conocimiento [--http [puerto]] [--escribir]` | Igual que el anterior | No | Igual que `mi-muse-memoria` | Igual que `mi-muse-memoria` | Atajo equivalente al servidor de memoria |

`python -m memoria_muse` también arranca el servidor de memoria. No es un
modo distinto: es otra entrada al mismo componente.

## Interfaces para hablar con el agente

### Chat en terminal

```bash
mi-muse
mi-muse chat --thread trabajo
```

Sin subcomando arranca el chat. Cada `--thread` mantiene una conversación
persistente separada. Los mensajes normales van a Deep Agents; comandos
como `/recuerdos`, `/personas`, `/objetivos`, `/decisiones`, `/briefing`,
`/ideas`, `/reglas`, `/actividad` y `/skills` se resuelven directamente en
Python y no consumen una llamada al modelo.

Cuando el agente quiere usar una herramienta de escritura —guardar un
recuerdo, programar una tarea, enviar correo, crear un evento, clicar en el
navegador, usar una herramienta MCP protegida, etc.— la ejecución se pausa
y la terminal muestra la acción y sus argumentos para aprobar o rechazar.

### Micrófono del PC

```bash
mi-muse hablar
mi-muse hablar --sin-voz
```

Es una conversación push-to-talk: pulsas Enter, hablas y pulsas Enter otra
vez para enviar. Whisper transcribe en local, Deep Agents responde y Piper
puede leer la respuesta. No hay palabra de activación ni llamada continua.
Si la respuesta requiere una escritura, la aprobación sigue apareciendo en
la terminal.

### Web local

```bash
mi-muse web
# http://127.0.0.1:8765
```

La página contiene un chat y paneles de solo lectura de recuerdos,
personas, objetivos, tareas, ideas y actividad. El chat usa el agente y
muestra botones de aprobación; los paneles leen directamente los módulos de
datos.

Es una interfaz mínima, no una aplicación web completa: no hay streaming,
al recargar no se repinta el historial visual, los paneles se cargan al
abrir la página y no tiene contraseña. Por eso escucha en `127.0.0.1` por
defecto. Lee [Seguridad y privacidad](seguridad-y-privacidad.md#web-local)
antes de cambiar `MUSE_WEB_HOST`.

### Telegram

```bash
mi-muse telegram
```

El bot usa long polling: tu ordenador pregunta a Telegram si hay mensajes,
sin abrir puertos ni publicar un webhook. Solo obedece a los IDs de
`TELEGRAM_ALLOWED_USER_IDS`.

- Texto normal: Deep Agents.
- Nota de voz: Whisper local y después Deep Agents.
- Foto: agente con modelo con visión.
- Comandos `/...`: en su mayoría, código determinista.
- Escrituras: botones de aprobar o rechazar en el propio chat.

## Procesos en segundo plano

### Scheduler: el reloj y los prompts recurrentes

```bash
mi-muse scheduler
mi-muse tareas
```

El scheduler revisa periódicamente qué tareas cron vencen. Esa comprobación
es determinista. Cuando una tarea vence, su prompt guardado se envía a Deep
Agents como un mensaje nuevo, en una conversación `tarea-<id>`. El resultado
se guarda en `data/resultados/` y puede avisarse por Telegram o webhook.

También comprueba el briefing diario y las ideas proactivas, con la misma
deduplicación que el vigilante. Si ejecutas `mi-muse todo`, scheduler y
vigilante conviven; no necesitas lanzarlos además por separado.

#### Ejemplo: «organízame el día»

1. En el chat dices: «Cada laborable a las 08:00, organízame el día».
2. El agente interpreta la petición y propone guardar una tarea. Como
   `programar_tarea` escribe estado, te pide aprobación.
3. La tarea queda guardada en SQLite con nombre, expresión cron y prompt.
4. `mi-muse scheduler` —o `mi-muse todo`— comprueba la hora sin usar el
   modelo.
5. A las 08:00 envía el prompt a Deep Agents.
6. El agente puede consultar calendario, correo, objetivos, personas,
   recuerdos, documentos o web, según lo que esté configurado, y redacta un
   plan con la información de ese día.
7. El plan se guarda y se te avisa por el canal configurado.

La diferencia con hablarle en directo es que no estás delante para aprobar.
Por defecto el agente del scheduler no recibe muchas herramientas de
escritura externa o personal: no envía correo, no crea eventos de Google o
CalDAV, no interactúa con el navegador, no usa herramientas MCP y no
modifica memoria, perfil, identidad, personas, objetivos, decisiones,
skills ni índice documental. Puede proponer el plan, pero no convertirlo en
eventos o correos por su cuenta.

No conviene describirlo como «solo lectura absoluta»: el código actual
mantiene algunas capacidades locales del harness, como notas y archivos de
`workspace_agente/`, además de programar o cancelar tareas. La opción
`MUSE_SCHEDULER_ALLOW_WRITES=1` devuelve las herramientas retiradas sin
aprobación humana y es especialmente delicada; ver
[Seguridad y privacidad](seguridad-y-privacidad.md#scheduler-e-ideas-sin-supervisión).

### Vigilar: eventos y proactividad

```bash
mi-muse vigilar
```

Cada `MUSE_WATCH_INTERVAL` segundos —300 por defecto— comprueba, según la
configuración disponible:

- correo nuevo en Gmail o IMAP;
- eventos próximos de Google Calendar o iCal;
- archivos nuevos o modificados en `MUSE_WATCH_DIRS`, indexando documentos
  compatibles;
- cumpleaños de hoy y dentro de siete días;
- objetivos activos sin progreso;
- briefing diario;
- ideas proactivas;
- reglas personalizadas de `reglas.yaml`: URL, RSS, correo, archivos y
  calendario.

Casi todo es código determinista: detecta, deduplica, respeta horas de
silencio y límite diario, y avisa por Telegram o webhook. La primera pasada
registra el estado existente de correo, calendario, carpetas y reglas sin
avisar de todo lo antiguo, salvo que actives
`MUSE_WATCH_NOTIFY_EXISTING=1`.

La excepción son las ideas: cuando toca generar una, se invoca Deep Agents
con las mismas restricciones generales de un proceso sin supervisión. La
idea queda guardada como propuesta. Aceptarla nunca la ejecuta por sí sola.

### Todo: supervisor siempre encendido

```bash
mi-muse todo
```

`todo` no es otro agente. Es un supervisor que arranca subprocesos:

- `vigilar`, siempre;
- `scheduler`, siempre;
- `telegram`, solo si existe `TELEGRAM_BOT_TOKEN`.

Si un proceso cae, lo reinicia con una espera creciente, con un máximo de
60 segundos entre intentos. Ctrl+C para el conjunto.

No incluye la web ni el servidor MCP de memoria. Si los quieres, arráncalos
aparte:

```bash
mi-muse web
mi-muse-memoria --http 8766
```

Docker y systemd, descritos en el README, son formas de mantener este modo
siempre encendido; no cambian qué hace el agente.

## Briefing frente a tarea programada

|  | Briefing | Tarea «organízame el día» |
|---|---|---|
| Quién decide cuándo | Código, a `MUSE_BRIEFING_TIME` | Código, según el cron guardado |
| Quién compone el contenido | Plantilla determinista | Deep Agents al vencer la tarea |
| Fuentes | Secciones fijas: eventos, correo, cumpleaños, objetivos, tareas y documentos recientes | Las que el agente considere necesarias y tenga configuradas |
| Resultado | Resumen predecible del estado | Plan o respuesta abierta, distinta según el contexto |
| Escrituras | No redacta ni ejecuta acciones | Por defecto propone; muchas escrituras están retiradas sin supervisión |
| Uso manual | `mi-muse briefing` o `/briefing` | Pedirlo en el chat en ese momento |

El briefing responde a «¿qué hay?»; la tarea programada responde a «con lo
que hay, ¿qué me propones hacer?».

## Utilidades puntuales

### Foto

```bash
mi-muse foto factura.jpg "¿cuánto es el total?"
```

Construye el agente con el modelo de visión configurado. Si el modelo no
puede ver imágenes, lo dice en claro en vez de inventar una descripción. La
pregunta puede llevar a usar otras herramientas; las escrituras siguen
pidiendo aprobación en terminal.

### Indexar documentos

```bash
mi-muse indexar ~/Documentos
mi-muse indexar
```

Sin ruta usa `MUSE_DOCS_DIRS`. Trocea documentos compatibles, calcula
embeddings si están activados y guarda el índice en SQLite para buscar con
citas. No interviene Deep Agents. Cuando es el agente quien propone indexar
desde una conversación, esa herramienta sí pide aprobación.

### Autorizar Google

```bash
mi-muse google-auth
```

Ejecuta el flujo OAuth y guarda el token local. No usa el agente. Después,
las herramientas de Calendar, Gmail y Drive quedan disponibles para los
modos que sí lo usan, con aprobación para las escrituras de Google.

### Consultar estado

```bash
mi-muse tareas
mi-muse actividad
mi-muse decisiones
mi-muse decisiones exportar
```

Son lecturas o exportaciones deterministas. Sirven para inspeccionar el
sistema sin gastar llamadas al modelo.

### Copia y restauración

```bash
mi-muse backup
mi-muse restaurar copia.zip
```

La copia excluye secretos por defecto. `--incluir-secretos` convierte el ZIP
en material sensible. Restaurar sobrescribe datos actuales y pide
confirmación salvo que uses `--si`.

### Voz sin agente

```bash
mi-muse voz audio.ogg
mi-muse decir "Hola"
```

`voz` solo transcribe con Whisper. `decir` sintetiza un WAV con Piper y lo reproduce; con `--sin-reproducir` solo guarda el archivo.
Son útiles para comprobar la instalación de voz antes de usar `hablar` o las
notas de voz de Telegram.

## Memoria compartida MCP

```bash
mi-muse-memoria
mi-muse-memoria --escribir
mi-muse-memoria --http 8766
mi-muse mcp-conocimiento
```

Este servidor no expone a Mi Muse como agente. Expone conocimiento:
búsqueda en recuerdos, decisiones, documentos y conversaciones; decisiones;
objetivos; personas; skills; y un resumen recortado del perfil.

- Por **stdio**, lo lanza cada cliente MCP cuando lo necesita. La lectura
  local es libre porque quien puede lanzar el proceso ya accede a tus
  archivos.
- Por **HTTP**, escucha solo en `127.0.0.1`, usa el puerto 8766 por defecto
  y exige `MEMORIA_TOKEN`.
- La escritura está apagada salvo `MEMORIA_WRITE=1` o `--escribir`. Es un
  permiso del servidor completo, no una aprobación por operación.
- Nunca expone `.env`, tokens, credenciales ni `soul.md` o el perfil
  completos.

Mi Muse puede consumirlo como un cliente MCP más, pero también tiene
herramientas internas sobre la misma base de datos. La arquitectura y el
motivo están en [Arquitectura](arquitectura.md#memoria-compartida-mcp) y en la
[decisión 0007](decisiones/0007-memoria-compartida-via-mcp.md).

## Qué arrancar según el caso

| Quieres… | Arranca |
|---|---|
| Probar si el modelo responde | `mi-muse` |
| Hablar desde el PC con una página local | `mi-muse web` |
| Hablar desde el móvil | `mi-muse telegram` |
| Tareas recurrentes y avisos de eventos | `mi-muse todo` |
| Uso diario completo en el PC y móvil | `mi-muse todo` y, si quieres navegador, `mi-muse web` aparte |
| Que otros agentes lean el conocimiento | Su cliente MCP lanzando `mi-muse-memoria`, o HTTP local si necesitan un proceso continuo |
| Solo comprobar voz, datos o copias | El comando puntual correspondiente |

La [guía de inicio](guia-de-inicio.md) convierte estas combinaciones en
rutas paso a paso sin activar todo a la vez.
