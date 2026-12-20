# Documentación de Mi Muse

Esta carpeta amplía el [README principal](../README.md). El README sigue
siendo la referencia para instalar el proyecto y ver la lista rápida de
capacidades; estos documentos explican cómo elegir un modo de arranque,
cómo encajan las piezas y qué límites de seguridad conviene conocer.

## Si quieres usarlo

1. [Guía de inicio](guia-de-inicio.md): tres rutas mínimas según quieras
   probar solo el chat, usarlo a diario o compartir su memoria con otros
   agentes.
2. [Modos de uso](modos-de-uso.md): tabla completa de comandos, si quedan
   en marcha o terminan, si interviene Deep Agents y qué configuración
   necesita cada uno.
3. [Seguridad y privacidad](seguridad-y-privacidad.md): aprobaciones,
   procesos sin supervisión, web local, secretos y opciones peligrosas.

## Si quieres entenderlo

- [Arquitectura](arquitectura.md): diagramas de componentes, petición con
  aprobación, scheduler, vigilante, proactividad, datos y memoria MCP.
- [Decisiones](decisiones/README.md): el porqué de Deep Agents,
  aprobaciones, SQLite local, modelo intercambiable, proactividad y MCP
  independiente.
- [Modos de uso](modos-de-uso.md#la-regla-que-explica-los-modos): la
  frontera entre razonamiento del agente y código determinista.

## Si quieres desarrollarlo

- [Arquitectura](arquitectura.md#mapa-de-módulos): qué módulo es dueño de
  cada responsabilidad.
- [Decisiones](decisiones/README.md): contexto que conviene no reabrir sin
  una decisión nueva.
- [Seguridad y privacidad](seguridad-y-privacidad.md#lista-de-comprobación-antes-de-añadir-una-capacidad):
  comprobaciones antes de añadir herramientas o procesos.
- [Política de seguridad](../SECURITY.md): cómo avisar de una
  vulnerabilidad.
- [Guía de contribución](../CONTRIBUTING.md): forma de colaborar en el
  repositorio.

## Una idea para orientarse

Mi Muse no es un único programa que siempre hace lo mismo. Es un núcleo
agente compartido por varias interfaces, rodeado de procesos y utilidades
deterministas:

- **Deep Agents** interpreta peticiones abiertas, planifica y elige
  herramientas.
- **LangGraph** mantiene el estado de la conversación y permite pausar y
  reanudar una ejecución cuando hace falta aprobación.
- **El código propio** vigila horarios y eventos, compone el briefing,
  guarda datos, sirve la web local y expone la memoria compartida.

No necesitas arrancar todo. Para una primera prueba basta el chat; el modo
siempre encendido solo tiene sentido cuando quieres tareas programadas,
avisos o Telegram.
