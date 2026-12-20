# Guía de inicio por rutas

No hace falta activar todas las capacidades de Mi Muse a la vez. Esta guía
propone tres rutas mínimas y el orden en el que añadir piezas.

La instalación detallada, los extras opcionales y la configuración de
cuentas están en el [README](../README.md). Las variables disponibles están
comentadas en [`.env.example`](../.env.example). Aquí solo se decide qué
arrancar y qué comprobar en cada etapa.

## Antes de elegir ruta

1. Instala el proyecto siguiendo el
   [README](../README.md#instalación).
2. Copia `.env.example` como `.env`.
3. Configura un modelo en `MUSE_MODEL`: Ollama local o un proveedor por API
   con su extra y clave.
4. Rellena solo las integraciones que vayas a probar. Telegram, Google,
   correo, navegador, voz y documentos son opcionales.
5. No subas `.env`, `data/` ni `workspace_agente/` a Git.

Si usas Ollama, el README indica qué modelos descargar para conversación y
embeddings. Si usas una API, instala el extra correspondiente y pon la clave
solo en `.env`.

## Ruta 1: solo chat local

**Para quién:** quieres comprobar que el modelo responde, que recuerda entre
sesiones y que las aprobaciones funcionan, sin conectar cuentas ni dejar
procesos en segundo plano.

### Arranque

```bash
mi-muse
```

Eso abre el chat en terminal. No necesitas Telegram, scheduler, vigilante,
web ni servidor MCP.

### Prueba mínima

Pídele cosas pequeñas y verificables:

```text
Recuerda que prefiero respuestas cortas
```

Debe pedir aprobación antes de guardar el recuerdo. Aprueba, sal con
`salir`, vuelve a arrancar `mi-muse` y pregunta:

```text
¿Qué recuerdas de mis preferencias?
```

También puedes inspeccionar el estado sin usar el modelo:

```text
/recuerdos
/perfil
/identidad
/actividad
```

### Qué añadir después

- `mi-muse web` si prefieres navegador a terminal.
- `mi-muse hablar` si instalaste el extra `voz` y quieres micrófono.
- `mi-muse indexar <carpeta>` si quieres preguntar sobre documentos.
- Calendario, correo o Google solo cuando el chat básico ya funcione.

No actives shell, escrituras del scheduler ni exposición de red para esta
primera prueba.

## Ruta 2: uso diario con `todo`, web y Telegram

**Para quién:** quieres que Mi Muse avise, ejecute tareas recurrentes y esté
disponible desde el móvil.

### Orden recomendado

1. **Haz funcionar primero la ruta 1.** El chat debe responder y las
   aprobaciones deben verse claras.
2. **Configura un canal de aviso.** Telegram es el camino principal;
   `MUSE_WEBHOOK_URL` es la alternativa para ntfy, Discord, Slack o un bot
   propio.
3. **Añade fuentes poco a poco.** Por ejemplo, calendario primero y correo
   después. Cada cuenta nueva amplía lo que el agente puede leer.
4. **Crea una tarea recurrente sencilla** desde el chat, por ejemplo:

   ```text
   Programa una tarea laborables a las 08:00: organízame el día con mi
   calendario, correo importante y objetivos activos
   ```

   Revisa y aprueba la tarea antes de guardarla. Puedes verla con
   `mi-muse tareas`.
5. **Arranca el modo siempre encendido:**

   ```bash
   mi-muse todo
   ```

   Esto levanta vigilante y scheduler, y Telegram si hay token. Déjalo en
   una terminal, Docker o systemd según el README.
6. **Abre la web solo si la quieres:**

   ```bash
   mi-muse web
   ```

   La web no forma parte de `todo`. Escucha en `127.0.0.1:8765` por defecto
   y no tiene contraseña.

### Qué esperar

- El briefing llega a la hora configurada y se compone sin modelo.
- Una tarea como «organízame el día» sí pasa por Deep Agents cuando vence.
- El vigilante avisa de eventos y novedades; las ideas son propuestas, no
  acciones automáticas.
- Sin ti delante, el scheduler no puede usar muchas herramientas de
  escritura. Puede preparar un plan, pero no enviarlo por correo ni crear
  eventos por su cuenta por defecto.
- Si el ordenador se apaga, bot, scheduler y vigilante dejan de trabajar.

### Ajustes antes de dejarlo solo

Revisa en `.env`:

- `MUSE_QUIET_HOURS` para no recibir avisos de noche.
- `MUSE_PROACTIVE_MAX_PER_DAY` para limitar avisos proactivos.
- `MUSE_BRIEFING_TIME` e `MUSE_IDEAS_INTERVAL_HOURS`.
- `MUSE_WATCH_DIRS` solo con carpetas que quieras vigilar e indexar.
- `MUSE_PROACTIVE_PREFS` para indicar qué avisos te importan.

Empieza con pocas fuentes y un límite diario conservador. La proactividad
útil se afina observando qué avisa de más o de menos.

## Ruta 3: memoria compartida con otros agentes

**Para quién:** usas varios agentes y quieres que consulten el mismo
conocimiento sin copiar recuerdos, decisiones, objetivos, personas o skills
a cada uno.

### Opción A: stdio, la más simple

Configura el cliente MCP para lanzar:

```bash
mi-muse-memoria
```

El cliente arranca el proceso cuando lo necesita. Sin configuración extra,
el servidor comparte la base y el workspace por defecto y está en solo
lectura.

Esta es la opción recomendada para agentes locales de código o asistentes
que aceptan servidores MCP por comando.

### Opción B: HTTP local continuo

Si un cliente necesita una URL MCP local:

1. Define un `MEMORIA_TOKEN` largo y aleatorio en el entorno del servidor.
2. Arranca:

   ```bash
   mi-muse-memoria --http 8766
   ```

3. Configura el cliente con `http://127.0.0.1:8766/mcp` y cabecera
   `Authorization: Bearer <token>`.

El servidor solo escucha en `127.0.0.1` y no arranca en HTTP sin token. No
lo publiques en internet ni lo reenvíes a otra máquina sin diseñar antes
autenticación, TLS y permisos adecuados.

### Escritura compartida

Déjala apagada al principio. Actívala solo para agentes de confianza:

```bash
mi-muse-memoria --escribir
```

o con `MEMORIA_WRITE=1`. La escritura MCP permite registrar decisiones y
progreso de objetivos sin aprobación humana por operación. Cada escritura
registra el agente declarado, pero ese nombre lo aporta el cliente; no es
una identidad verificada.

Mi Muse no necesita este servidor para acceder a su propia memoria: tiene
herramientas internas con aprobación. El MCP existe para que el
conocimiento no quede atado a un único agente.

## Qué no necesitas al principio

- **Docker o systemd:** solo para mantener `todo` siempre encendido.
- **Navegador Playwright:** solo si quieres que abra sitios con sesión.
- **Google OAuth:** solo si quieres Calendar, Gmail y Drive por esa vía.
- **Reglas YAML:** solo cuando las vigilancias estándar se queden cortas.
- **Shell:** apagado por defecto; actívalo solo si entiendes el riesgo.
- **Escrituras del scheduler:** no son necesarias para recibir planes y
  avisos.
- **MCP HTTP:** stdio basta para muchos clientes locales.

## Siguiente lectura

- [Modos de uso](modos-de-uso.md) para comparar todos los comandos.
- [Arquitectura](arquitectura.md) para entender qué parte razona y qué parte
  comprueba.
- [Seguridad y privacidad](seguridad-y-privacidad.md) antes de conectar
  cuentas, activar procesos continuos o compartir memoria.
