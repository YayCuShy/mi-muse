# Arquitectura de Mi Muse

Mi Muse combina un agente con herramientas y una capa de procesos
deterministas. La separación es deliberada: el modelo razona sobre
peticiones abiertas; el código comprueba horarios, eventos, permisos y
persistencia.

Esta página describe el sistema tal como está construido. El porqué de las
decisiones principales está en [`decisiones/`](decisiones/README.md).

## Componentes

```mermaid
flowchart TB
    usuario["Usuario"]

    subgraph interfaces["Interfaces"]
        cli["CLI<br/>chat y hablar"]
        web["Web local<br/>127.0.0.1:8765"]
        telegram["Bot de Telegram<br/>long polling"]
    end

    subgraph procesos["Procesos deterministas"]
        todo["todo<br/>supervisor"]
        scheduler["scheduler<br/>cron y resultados"]
        watcher["vigilar<br/>eventos y reglas"]
        proactive["proactividad<br/>briefing e ideas"]
    end

    subgraph agente["Núcleo agente"]
        deep["Deep Agents<br/>planificación, skills,<br/>subagentes y contexto"]
        graph["LangGraph<br/>estado, checkpoints<br/>e interrupciones"]
        model["Modelo intercambiable<br/>Ollama o API"]
        tools["Herramientas propias<br/>memoria, correo, calendario,<br/>web, documentos, MCP"]
    end

    subgraph datos["Datos locales"]
        sqlite[("SQLite<br/>conversaciones, recuerdos,<br/>tareas, avisos y actividad")]
        files["workspace_agente/<br/>soul.md, perfil.md,<br/>skills y notas"]
        localdata["data/<br/>resultados, navegador,<br/>token Google y voz"]
    end

    subgraph externos["Servicios y clientes externos"]
        services["Google, IMAP/SMTP,<br/>CalDAV/iCal, web y MCP"]
        memorymcp["mi-muse-memoria<br/>servidor MCP independiente"]
        otheragents["Otros agentes"]
    end

    usuario --> cli
    usuario --> web
    usuario --> telegram

    cli --> deep
    web --> deep
    telegram --> deep

    todo --> scheduler
    todo --> watcher
    todo -. "si hay token" .-> telegram

    scheduler -->|"prompt vencido"| deep
    scheduler --> proactive
    watcher --> proactive
    proactive -->|"solo generar ideas"| deep

    deep --> graph
    deep --> model
    deep --> tools
    tools --> services
    graph --> sqlite
    tools --> sqlite
    tools --> files
    tools --> localdata

    scheduler --> sqlite
    watcher --> sqlite
    proactive --> sqlite
    web -->|"paneles de solo lectura"| sqlite

    otheragents --> memorymcp
    memorymcp --> sqlite
    memorymcp --> files
```

La web y Telegram no son agentes distintos. Son adaptadores sobre el mismo
núcleo. El servidor MCP de memoria tampoco es Mi Muse: es una puerta de
datos para varios agentes.

## Qué hace cada capa

### Deep Agents

`build_agent()` en `src/mi_muse/agent.py` construye el agente con
`create_deep_agent()` y le entrega:

- el modelo elegido en `MUSE_MODEL`;
- herramientas propias y herramientas MCP configuradas;
- identidad (`soul.md`) y perfil vivo como memoria de archivos;
- skills nativas en `workspace_agente/skills/`;
- subagentes investigador, organizador y programador con herramientas
  acotadas;
- middleware de reintentos, límites de llamadas, fallback opcional y
  rúbrica;
- permisos de archivos para proteger skills, perfil e identidad frente a
  escritura directa;
- interrupciones de aprobación para herramientas de escritura.

Deep Agents aporta el harness general: planificación, gestión de contexto,
archivos virtuales o locales acotados, skills, memoria, subagentes y
human-in-the-loop. El código del proyecto aporta lo personal: identidad,
personas, objetivos, decisiones, conectores, proactividad y reglas de
seguridad.

### LangGraph

LangGraph es la base de ejecución y estado del agente. En este proyecto se
nota sobre todo en tres cosas:

1. **Conversaciones persistentes**: cada `thread_id` guarda su estado con un
   checkpointer SQLite y sobrevive a reinicios.
2. **Interrupciones**: una herramienta protegida pausa la ejecución antes de
   actuar.
3. **Reanudación**: la interfaz devuelve la decisión humana con
   `Command(resume=...)` y el grafo continúa desde el punto exacto.

No hay un grafo manual separado para cada capacidad. Los flujos que deben
ser predecibles —cron, vigilancia, briefing, deduplicación— viven en código
Python normal alrededor del agente.

### Código determinista

El código propio decide y comprueba:

- si una tarea cron vence;
- si hay correo, eventos, archivos o reglas que avisar;
- si es hora del briefing;
- si un aviso ya se envió, si es hora de silencio o si se alcanzó el límite
  diario;
- qué herramientas se retiran cuando no hay supervisión;
- qué IDs de Telegram están autorizados;
- qué rutas y direcciones de red están permitidas;
- cómo se guardan datos, copias y actividad.

Esto reduce llamadas al modelo y evita que una condición simple dependa de
que el LLM la interprete bien cada vez.

### Modelo

El modelo es intercambiable: Ollama local o proveedor por API cambiando
`MUSE_MODEL`. Puede haber modelo de fallback, modelos por subagente, modelo
de rúbrica, modelo con visión y modelo de embeddings separados.

Cambiar el modelo no cambia la arquitectura ni los datos. Sí cambia la
calidad, velocidad, coste y privacidad de las peticiones que salen a una
API.

## Flujo de una petición con aprobación

```mermaid
sequenceDiagram
    actor U as Usuario
    participant I as Interfaz<br/>CLI, web o Telegram
    participant A as Deep Agents
    participant L as LangGraph
    participant T as Herramienta
    participant D as SQLite y archivos

    U->>I: "Envía este correo a Ana"
    I->>A: Mensaje y thread_id
    A->>A: Interpreta y planifica
    A->>L: Propone gmail_enviar con argumentos
    L-->>I: Interrupción de aprobación
    I-->>U: Muestra acción y argumentos
    alt Usuario aprueba
        U->>I: Aprobar
        I->>L: Command resume approve
        L->>T: Ejecuta la herramienta
        T->>D: Registra actividad y resultado
        T-->>A: Resultado
        A-->>I: Respuesta final
        I-->>U: Confirmación
    else Usuario rechaza
        U->>I: Rechazar
        I->>L: Command resume reject
        L-->>A: Acción no aprobada
        A-->>I: Explica o propone alternativa
        I-->>U: Respuesta sin ejecutar
    end
```

Las lecturas ordinarias no se interrumpen. Las herramientas MCP piden
aprobación por defecto aunque sean de lectura, salvo exención expresa,
porque proceden de código de terceros.

La aprobación no es una garantía de que la acción sea correcta: es el punto
donde la persona puede revisar destinatario, contenido, ruta o argumentos
antes de que ocurra.

## Scheduler, vigilante y proactividad

```mermaid
flowchart TB
    clock["Reloj y cron"] --> scheduler["scheduler"]
    sources["Correo, calendario,<br/>carpetas y reglas"] --> watcher["vigilar"]

    scheduler --> due{"¿Venció una tarea?"}
    due -->|"no"| wait1["Esperar y volver a comprobar"]
    due -->|"sí"| prompt["Enviar prompt guardado"]
    prompt --> agent["Deep Agents<br/>sin aprobaciones y con<br/>escrituras retiradas"]
    agent --> result["Guardar resultado<br/>en data/resultados/"]
    result --> notify["Avisar por Telegram<br/>o webhook"]

    watcher --> checks["Comprobaciones deterministas"]
    checks --> dedup{"¿Novedad, fuera de silencio<br/>y dentro del límite?"}
    dedup -->|"no"| wait2["No avisar"]
    dedup -->|"sí"| notice["Registrar aviso y enviarlo"]

    scheduler --> briefing["Briefing determinista"]
    watcher --> briefing
    briefing --> dedup

    scheduler --> ideas{"¿Toca idea?"}
    watcher --> ideas
    ideas -->|"sí"| agent
    agent --> proposal["Guardar propuesta pendiente"]
    proposal --> notice
```

### Scheduler

El scheduler construye el agente al arrancar con
`require_approval=False`. Cada 30 segundos comprueba tareas vencidas y la
capa proactiva. Una tarea vencida se marca como ejecutada para ese minuto y
su prompt se invoca en el hilo `tarea-<id>`.

Como no hay una persona para aprobar, `build_agent()` retira por defecto
herramientas de escritura externa y personal y todas las herramientas MCP.
La lista exacta y sus límites están en
[Seguridad y privacidad](seguridad-y-privacidad.md#scheduler-e-ideas-sin-supervisión).

### Vigilante

El vigilante hace una primera pasada silenciosa sobre correo, calendario,
carpetas y reglas para registrar el estado existente. Después repite las
comprobaciones cada `MUSE_WATCH_INTERVAL` segundos.

Cada aviso tiene una clave estable en SQLite. Eso evita repetir el mismo
correo, evento, archivo, cumpleaños, objetivo parado, briefing, idea o
regla. Los eventos inminentes pueden saltarse las horas de silencio y el
límite diario; el resto de la proactividad los respeta.

### Briefing e ideas

El briefing se compone directamente desde calendario, correo, cumpleaños,
objetivos, tareas y documentos recientes. No pasa por el modelo.

Las ideas sí usan el agente, pero solo para redactar una propuesta a partir
de perfil, objetivos, personas y conversaciones recientes. El código decide
el intervalo, guarda la idea y controla el aviso. Aceptarla cambia su estado
y permite retomarla contigo; no ejecuta la acción propuesta.

Scheduler y vigilante comprueban briefing e ideas. Cuando corren juntos en
`mi-muse todo`, comparten claves de deduplicación e intervalo para no enviar
dos veces el mismo aviso.

## Memoria y datos

```mermaid
flowchart LR
    subgraph entradas["Entradas"]
        chat["Conversaciones"]
        userfacts["Recuerdos, personas,<br/>objetivos y decisiones"]
        docs["Documentos locales"]
        skills["Skills"]
    end

    subgraph almacenamiento["Almacenamiento local"]
        checkpoints[("Checkpoints LangGraph<br/>por thread_id")]
        appdb[("SQLite de aplicación<br/>recuerdos, FTS5, personas,<br/>objetivos, decisiones, tareas,<br/>avisos, ideas y actividad")]
        workspace["workspace_agente/<br/>soul.md, perfil.md,<br/>skills, notas y decisiones ADR"]
        datadir["data/<br/>resultados, perfil del navegador,<br/>token Google, audio y copias"]
    end

    subgraph recuperacion["Recuperación"]
        semantic["Búsqueda semántica<br/>embeddings opcionales"]
        fts["FTS5<br/>conversaciones y palabras"]
        prompt["Contexto al arrancar<br/>identidad, perfil y resúmenes"]
        citations["Documentos con<br/>archivo y fragmento"]
    end

    chat --> checkpoints
    chat --> appdb
    userfacts --> appdb
    docs --> appdb
    skills --> workspace

    appdb --> semantic
    appdb --> fts
    appdb --> citations
    workspace --> prompt
    appdb --> prompt
```

La base por defecto es `data/muse.db`. En ella conviven el checkpointer de
LangGraph y las tablas propias. Los archivos Markdown guardan lo que tiene
sentido editar a mano: identidad, perfil y skills. `data/` contiene estado
operativo y credenciales locales como el token de Google o la sesión del
navegador.

Hay tres formas principales de recordar:

1. **Conversación**: estado por `thread_id` e índice FTS5 de intercambios
   registrados.
2. **Recuerdos y conocimiento estructurado**: recuerdos con búsqueda híbrida,
   personas, objetivos y decisiones en SQLite.
3. **Contexto vivo**: `soul.md`, `perfil.md` y resúmenes seleccionados se
   cargan en el prompt o mediante la memoria nativa de Deep Agents.

Los documentos indexados se trocean y guardan con su origen para responder
citando archivo y fragmento. Los embeddings pueden ser locales, por API o
estar apagados; sin embeddings queda búsqueda por palabras.

## Memoria compartida MCP

```mermaid
flowchart TB
    mimuse["Mi Muse<br/>herramientas internas<br/>con aprobación"]
    codeagent["Agente de código"]
    other["Otros agentes"]

    server["mi-muse-memoria<br/>MCP stdio o HTTP local"]
    guard{"Escritura activada<br/>en el servidor?"}
    db[("SQLite compartida")]
    workspace["workspace_agente/<br/>skills y perfil"]

    mimuse -->|"puede ser cliente MCP"| server
    codeagent --> server
    other --> server

    server -->|"lectura"| db
    server -->|"lectura"| workspace
    server --> guard
    guard -->|"sí: decisión o progreso"| db
    guard -->|"no"| denied["Escritura denegada"]

    mimuse -->|"acceso interno a la misma fuente"| db
    mimuse --> workspace
```

El componente `src/memoria_muse/` es autónomo: no construye Deep Agents ni
carga su prompt. Sirve herramientas de conocimiento sobre la misma SQLite y
archivos.

La distinción importante es de permisos:

- Mi Muse escribe mediante herramientas internas que piden aprobación a la
  persona.
- Un cliente MCP escribe solo si el servidor arrancó con escritura
  activada. No hay aprobación humana por operación dentro del servidor.
- Cada escritura MCP registra el parámetro `agente` en actividad.
- HTTP exige token Bearer y escucha solo en `127.0.0.1`; stdio depende de
  quién puede lanzar el proceso local.

## Web local: construcción y límites

La web está en un solo módulo, `src/mi_muse/webui.py`, sin framework web ni
frontend compilado:

- `ThreadingHTTPServer` de la librería estándar sirve la página.
- HTML, CSS y JavaScript van incrustados en el propio archivo.
- `POST /api/chat` invoca el agente en el hilo `web-1`.
- `POST /api/aprobar` reanuda una interrupción con la decisión.
- `GET /api/estado` compone los paneles desde los módulos de datos.

Límites actuales:

- sin autenticación; segura solo por escuchar en local por defecto;
- sin streaming de respuesta;
- sin historial visual al recargar, aunque el hilo persiste;
- paneles cargados al abrir, sin actualización automática;
- una única aprobación pendiente global en el proceso web;
- diseño funcional mínimo, sin sesiones ni varios usuarios.

Si la web crece, lo natural sería separar frontend y backend, añadir
streaming, historial, sesiones y autenticación antes de exponerla fuera de
la máquina.

## Mapa de módulos

| Área | Módulos principales |
|---|---|
| Agente | `agent.py`, `identity.py`, `skills.py` |
| Interfaces | `cli.py`, `webui.py`, `telegram.py`, `voice.py`, `vision.py` |
| Procesos | `scheduler.py`, `watcher.py`, `proactive.py`, `rules.py`, `runall.py` |
| Datos y conocimiento | `memory.py`, `people.py`, `goals.py`, `decisions.py`, `documents.py`, `activity.py`, `backup.py` |
| Conectores y herramientas | `tools.py`, `connectors.py`, `google_tools.py`, `web.py`, `browser.py`, `mcp_tools.py` |
| Memoria compartida | `src/memoria_muse/server.py` |

## Límites arquitectónicos actuales

- Es un sistema personal de un usuario, no multiusuario.
- Los procesos continuos necesitan la máquina encendida o un servidor
  casero/VPS.
- SQLite y archivos locales simplifican copia e inspección, pero no están
  pensados para escrituras concurrentes intensas ni sincronización en
  tiempo real entre dispositivos.
- La calidad del razonamiento depende del modelo elegido; un modelo local
  pequeño puede fallar en tareas largas con muchas herramientas.
- Las aprobaciones reducen el daño de errores e instrucciones escondidas,
  pero no convierten contenido externo en confiable.
- La web local y el MCP HTTP son superficies locales, no servicios públicos
  endurecidos.
