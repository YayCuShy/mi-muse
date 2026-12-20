# 0007. Memoria compartida vía MCP independiente, una fuente de verdad

- **Fecha:** 2026-12-16
- **Estado:** Aceptada
- **Decidido por:** Javier

## Contexto

Cada agente (Mi Muse, agentes de código, futuros asistentes) tendía a
guardar su propio conocimiento: recuerdos, decisiones, objetivos y
personas dispersos o duplicados. Exponer «Mi Muse como MCP» acoplaba
la memoria a un agente concreto: si ese agente no está en marcha, o
quieres otro con otros permisos, el conocimiento queda secuestrado.

## Decisión

El conocimiento vive en un componente separado y autónomo,
`memoria_muse` (entrypoint `mi-muse-memoria`, `python -m
memoria_muse`), un servidor MCP sin dependencia del agente Deep
Agents ni de su prompt. Todos los agentes lo consumen como clientes;
Mi Muse es uno más, privilegiado porque sus escrituras pasan por la
aprobación del usuario. Una sola fuente de verdad: el SQLite y los
archivos locales existentes.

```text
agentes (Mi Muse, código, otros) ──MCP──▶ mi-muse-memoria ──▶ SQLite + workspace_agente/
```

## Motivo

- **Desacoplar memoria de agente**: el conocimiento sobrevive a
  cambiar de harness, modelo o interfaz.
- **Disponibilidad**: el servidor arranca solo, sin construir el
  agente ni cargar su prompt; cualquier cliente MCP lo usa.
- **Permisos por agente**: lectura libre en local, escritura solo
  con `MEMORIA_WRITE=1`, HTTP solo en 127.0.0.1 con token Bearer, y
  cada escritura registra qué agente la hizo.

## Consecuencias

- Mi Muse mantiene sus herramientas internas de decisiones sobre la
  misma BD (aprobaciones), y además puede consumir el servidor como
  cliente MCP.
- El servidor nunca expone `.env`, tokens, credenciales ni
  `soul.md`/perfil completos; personas sin notas salvo petición
  expresa.
- Hay un proceso más que mantener si se quiere acceso HTTP continuo;
  por stdio lo lanza cada cliente cuando lo necesita.

## Qué la invalidaría

Que aparezca un estándar consolidado de memoria entre agentes (p.
ej. espacios tipo GitHub Noodles con API abierta) al que merezca
migrar, o que el conocimiento necesite sincronización multi-máquina:
entonces la fuente de verdad dejaría de ser un SQLite local.
