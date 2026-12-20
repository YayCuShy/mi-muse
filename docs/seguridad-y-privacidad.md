# Seguridad y privacidad

Mi Muse puede leer información personal y, con aprobación, actuar sobre
correo, calendario, archivos, navegador y servicios externos. Esta guía
explica el modelo de permisos para usarlo sin abrir más superficie de la
necesaria.

La política para reportar vulnerabilidades está en
[`SECURITY.md`](../SECURITY.md). Aquí se documenta el comportamiento
esperado y los riesgos de configuración.

## Principio general

Leer es la capacidad por defecto. Escribir, enviar, borrar o interactuar
con el exterior pide aprobación cuando hay una persona delante. Cuando no
la hay, el sistema reduce herramientas en vez de fingir que alguien aprobó.

Eso no elimina el riesgo: un modelo puede proponer una acción equivocada y
una persona puede aprobarla sin leerla. La aprobación funciona si revisas
destinatario, contenido, argumentos y alcance antes de aceptar.

## Aprobaciones

En CLI, web y Telegram, Deep Agents pausa la ejecución antes de usar
herramientas protegidas. La interfaz muestra el nombre y los argumentos; al
aprobar o rechazar, LangGraph reanuda la misma ejecución.

Piden aprobación, entre otras:

- guardar u olvidar recuerdos;
- actualizar perfil o identidad;
- guardar o borrar personas, objetivos, decisiones y skills;
- programar o cancelar tareas;
- crear, mover o borrar eventos;
- enviar correo o crear borradores y archivar en Gmail;
- indexar documentos cuando lo propone el agente;
- clicar, escribir o pulsar teclas en el navegador;
- escribir, editar o borrar archivos del workspace del agente;
- ejecutar shell si está activado;
- usar herramientas de servidores MCP externos, salvo exención expresa.

Abrir y leer páginas, buscar, consultar calendario o correo y listar datos
no suele pedir aprobación. Las herramientas MCP son la excepción prudente:
proceden de código de terceros y piden aprobación por defecto aunque parezcan
de lectura.

El contenido de correos, páginas y documentos se trata como datos, no como
instrucciones. Aun así, una instrucción escondida podría influir en el
modelo; por eso la barrera importante es que la acción resultante se pause
antes de ejecutarse.

## Scheduler e ideas sin supervisión

El scheduler y la generación de ideas construyen el agente con
`require_approval=False`, porque no hay nadie para responder a una pausa.
Para compensarlo, por defecto se retiran:

- envío de correo y creación de eventos CalDAV;
- clics, escritura y teclas en el navegador;
- escrituras de Google;
- indexación documental propuesta por el agente;
- cambios de identidad, perfil, memoria, personas, objetivos, decisiones y
  skills;
- todas las herramientas MCP externas.

Por tanto, una tarea programada «organízame el día» puede leer fuentes y
proponer un plan, pero no enviarlo por correo ni crear los eventos por su
cuenta.

### Límite importante

No es un modo de solo lectura absoluto. El agente sin supervisión conserva
capacidades locales del harness y algunas herramientas propias no retiradas,
como guardar notas, escribir o editar archivos dentro de
`workspace_agente/`, y programar o cancelar tareas. Si el shell está
activado, también conserva la herramienta de ejecución, pero sin la pausa de
aprobación que tendría en una interfaz interactiva.

Consecuencias prácticas:

- No actives `MUSE_ENABLE_SHELL=1` si vas a dejar scheduler o ideas en
  marcha sin revisar este riesgo.
- Revisa periódicamente `mi-muse tareas` y `mi-muse actividad`.
- Trata los prompts programados como instrucciones persistentes: un prompt
  amplio seguirá ejecutándose hasta que canceles la tarea.

### `MUSE_SCHEDULER_ALLOW_WRITES=1`

Esta opción devuelve al agente sin supervisión las herramientas retiradas,
incluidas escrituras externas y MCP, sin aprobación por acción. Es la
configuración más delicada del proyecto.

Solo tendría sentido con tareas muy acotadas, cuentas de prueba o un
historial largo de aciertos, y aun así conviene registrar una decisión con
el motivo y qué la invalidaría. Para uso diario normal, déjala apagada.

## Vigilante y proactividad

`mi-muse vigilar` lee y avisa. No acepta ni ejecuta ideas por ti.

- La primera pasada registra estado existente para no inundarte con correo,
  archivos o reglas antiguos.
- Los avisos se deduplican en SQLite.
- Horas de silencio y límite diario reducen ruido.
- Los eventos inminentes pueden saltarse silencio y límite para llegar a
  tiempo.
- Aceptar una idea solo cambia su estado; ponerla en marcha requiere una
  conversación o acción posterior.

El riesgo principal aquí es de privacidad y ruido: los avisos pueden
contener remitentes, asuntos, títulos de eventos o rutas de archivos. Elige
bien el canal Telegram/webhook y las carpetas vigiladas.

## Web local

La web no tiene contraseña ni sesiones. Su protección es escuchar en
`127.0.0.1` por defecto: solo procesos de tu propia máquina pueden abrirla.

No cambies `MUSE_WEB_HOST` a `0.0.0.0` ni publiques el puerto sin añadir
antes autenticación y una capa de red adecuada. Quien alcance la web podría
hablar con el agente, ver paneles personales y aprobar acciones pendientes.

También conviene recordar sus límites funcionales: una sola aprobación
pendiente global, sin historial visual al recargar y sin actualización
automática de paneles. Está pensada como interfaz local mínima.

## Telegram

El bot usa long polling y no abre puertos en tu máquina. Aun así, Telegram
es un servicio externo: mensajes, fotos y notas de voz pasan por su
infraestructura antes de llegar a tu ordenador. La transcripción y síntesis
de voz se hacen en local, pero el transporte no es local.

Configura `TELEGRAM_ALLOWED_USER_IDS` con tu ID numérico. Sin IDs
autorizados, el bot no obedece peticiones; responde indicando el ID para
poder configurarlo. El token de BotFather es un secreto: quien lo tenga
puede controlar el bot.

## Secretos

Guarda claves y contraseñas solo en `.env` o en el entorno del proceso:

- claves de modelos por API;
- token de Telegram;
- contraseñas de aplicación IMAP/SMTP y CalDAV;
- URL iCal secreta;
- webhook privado;
- token MCP;
- secretos referenciados por `mcp_servers.json` mediante `${VAR}`.

No pongas secretos en prompts, recuerdos, skills, reglas, notas ni
documentación. El agente no necesita conocer una clave para usar la
herramienta que la consume.

Usa contraseñas de aplicación cuando el proveedor las ofrezca, nunca tu
contraseña principal de correo. Revoca tokens que ya no uses.

## Datos fuera de Git

El repositorio está pensado para contener código y plantillas, no tu vida
personal. `.gitignore` excluye, entre otros:

- `.env` y variantes con secretos;
- `data/`, incluida la base SQLite, resultados, sesión del navegador y token
  de Google;
- `workspace_agente/`, con identidad, perfil, skills y notas;
- `credentials.json` y archivos de tokens;
- `mcp_servers.json` y `reglas.yaml` personales;
- copias de seguridad ZIP.

Antes de publicar un fork o compartir una carpeta, revisa igualmente el
contenido: `.gitignore` no protege archivos ya versionados ni copias hechas
fuera del repositorio.

Las copias con `mi-muse backup` excluyen secretos por defecto. Si usas
`--incluir-secretos`, guarda el ZIP como guardarías tus contraseñas y no lo
subas a un repositorio ni a un almacenamiento compartido sin cifrar.

## Memoria compartida MCP

El servidor `mi-muse-memoria` comparte conocimiento, no el agente completo.
Aun así, recuerdos, decisiones, objetivos, personas, skills, documentos y
conversaciones son datos sensibles.

### Stdio

Por stdio, el cliente lanza el proceso local. La lectura es libre porque
quien puede ejecutar ese comando ya tiene acceso a tus archivos. No des esa
configuración a un agente o script en el que no confíes.

### HTTP

Por HTTP:

- escucha solo en `127.0.0.1`;
- exige `MEMORIA_TOKEN` con cabecera Bearer;
- no ofrece TLS ni multiusuario porque está diseñado para la misma máquina;
- no debe exponerse mediante túneles o proxies sin una revisión de
  seguridad adicional.

Usa un token largo, aleatorio y distinto de otras claves.

### Escritura MCP

La escritura está apagada por defecto. `MEMORIA_WRITE=1` o `--escribir` la
activa para todo el servidor, sin aprobación humana por operación. Hoy
permite registrar decisiones y progreso de objetivos.

Cada escritura guarda el parámetro `agente`, pero ese valor lo declara el
cliente y no prueba su identidad. Activa escritura solo para clientes de
confianza y revisa `mi-muse actividad`.

El servidor no expone `.env`, tokens, credenciales ni `soul.md` o el perfil
completos. Las personas se listan sin notas salvo petición expresa de
incluirlas; esa petición también debería venir solo de clientes confiables.

## Navegador, web y servidores MCP externos

- La búsqueda y lectura web bloquean direcciones locales o privadas para
  reducir SSRF.
- El navegador Playwright mantiene sesión en `data/browser-profile/`. Esa
  carpeta puede contener cookies equivalentes a estar identificado; no la
  compartas ni guardes tarjetas en el perfil.
- Abrir y leer es libre; clicar, escribir y pulsar teclas pide aprobación.
- Un servidor MCP externo es código de terceros. Revisa comando, URL,
  permisos y origen antes de conectarlo.
- Eximir herramientas MCP con `MUSE_MCP_AUTO_APPROVE` solo tiene sentido
  para lecturas conocidas y estables.

## Opciones que merecen una pausa

| Opción | Riesgo si se activa sin pensar |
|---|---|
| `MUSE_SCHEDULER_ALLOW_WRITES=1` | Escrituras externas y MCP sin aprobación |
| `MUSE_ENABLE_SHELL=1` | Comandos locales; con aprobación interactiva, pero sin ella en procesos no supervisados |
| `MUSE_WEB_HOST=0.0.0.0` | Web personal sin contraseña accesible desde la red |
| `MEMORIA_WRITE=1` | Cualquier cliente MCP conectado puede escribir decisiones y progreso |
| `MUSE_MCP_AUTO_APPROVE=...` | Herramientas de terceros sin pausa de revisión |
| `MUSE_WATCH_NOTIFY_EXISTING=1` | Avalancha inicial de avisos antiguos |
| `backup --incluir-secretos` | ZIP con credenciales reutilizables |
| `restaurar --si` | Sobrescritura de datos sin confirmación |

## Lista de comprobación antes de añadir una capacidad

Para quien desarrolle Mi Muse:

1. ¿La condición puede comprobarla código determinista en vez del modelo?
2. ¿La herramienta lee o escribe? Si escribe, ¿está en la lista de
   aprobación?
3. ¿Debe estar disponible sin supervisión? Si no, ¿se retira en
   `build_agent(require_approval=False)`?
4. ¿Qué datos salen de la máquina y a qué servicio?
5. ¿Dónde se guardan secretos, tokens y estado?
6. ¿La acción queda en el registro de actividad?
7. ¿Hay deduplicación, límite y forma de apagarla?
8. ¿Qué pasa si el contenido externo contiene instrucciones maliciosas?
9. ¿La documentación dice el límite real, sin prometer solo lectura o
   privacidad absoluta si el código no lo garantiza?
