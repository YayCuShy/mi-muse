# 0002. Aprobación humana antes de escribir o actuar fuera

- **Fecha:** 2026-12-15
- **Estado:** Aceptada
- **Decidido por:** Javier Quejigo Calatayud

## Contexto

Un agente personal toca correo, calendario, archivos y navegador con sesión. Un error del modelo —o una instrucción escondida en una página o un correo— no debe convertirse en un envío, un borrado o un clic sin que Javier lo vea.

## Decisión

Toda acción que escribe o sale fuera pide aprobación: enviar correo, crear o borrar eventos, guardar recuerdos, skills o perfil, clicar y escribir en el navegador, herramientas MCP y comandos de shell. Leer es libre. Sin humano delante (scheduler), por defecto no se escribe nada fuera.

## Motivo

La confianza se gana con autonomía gradual: primero el agente demuestra que acierta leyendo y proponiendo; actuar solo es una decisión posterior y explícita, no el punto de partida.

## Consecuencias

Hay fricción: algunas tareas piden un sí en la CLI o un toque en Telegram. A cambio, cada aprobación queda registrada y el contenido externo se trata como datos, nunca como instrucciones.

## Qué la invalidaría

Un historial largo de aciertos en una acción concreta y reversible podría justificar eximirla, caso a caso, como ya se hace con herramientas MCP de solo lectura conocidas.
