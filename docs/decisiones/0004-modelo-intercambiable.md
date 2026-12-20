# 0004. Modelo intercambiable: local para probar, frontera por API

- **Fecha:** 2026-12-15
- **Estado:** Aceptada
- **Decidido por:** Javier Quejigo Calatayud

## Contexto

Javier quiere probar en su máquina sin claves ni coste, pero un modelo local de 8B rinde peor en tareas complejas con muchas herramientas que un modelo frontera.

## Decisión

El modelo se elige con una variable (`MUSE_MODEL`): Ollama local por defecto (`qwen3:8b`) y OpenAI, Anthropic o Google por API cambiando solo la configuración. Lo mismo para embeddings y para un modelo con visión aparte.

## Motivo

Probar en local no hipoteca el futuro: el mismo agente, memoria y herramientas funcionan con el modelo que toque en cada momento.

## Consecuencias

Hay que probar con más de un modelo y aceptar que el local fallará en tareas que el frontera resuelve. Las claves de API viven en `.env`, nunca en el código.

## Qué la invalidaría

Que un modelo local igualara al frontera en el uso diario de Javier —entonces la API sería opcional— o que un proveedor exigiera funciones propietarias imprescindibles.
