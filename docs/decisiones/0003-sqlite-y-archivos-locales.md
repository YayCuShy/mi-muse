# 0003. SQLite y archivos locales, sin servidor de datos

- **Fecha:** 2026-12-15
- **Estado:** Aceptada
- **Decidido por:** Javier Quejigo Calatayud

## Contexto

La memoria de un agente personal es pequeña, de un solo usuario y debe sobrevivir a reinicios sin montar infraestructura. Recuerdos, personas, objetivos, conversaciones, documentos y avisos necesitan persistencia consultable.

## Decisión

Todo el estado vive en SQLite (con FTS5 para buscar conversaciones y vectores para memoria semántica) y en archivos Markdown para identidad, perfil y skills. Sin servidor de base de datos ni servicio externo.

## Motivo

Un archivo se copia, se respalda y se inspecciona con herramientas normales. Markdown hace la identidad y el perfil editables por Javier sin pasar por el agente.

## Consecuencias

No escala a muchos usuarios ni a escrituras concurrentes intensas; no hace falta. La copia de seguridad es copiar la carpeta de datos, sin secretos por defecto.

## Qué la invalidaría

Pasar a varios usuarios, a sincronización entre dispositivos en tiempo real o a un volumen de documentos donde SQLite se quede corto.
