# 0001. Deep Agents como harness, LangGraph para flujos controlados

- **Fecha:** 2026-12-15
- **Estado:** Aceptada
- **Decidido por:** Javier Quejigo Calatayud

## Contexto

Mi Muse necesita planificación, archivos, skills, memoria, subagentes y aprobaciones. Construirlo todo a mano sobre un grafo propio duplicaba piezas que el ecosistema LangChain ya mantiene.

## Decisión

Deep Agents es el harness principal del agente personal. LangGraph queda debajo para estado, checkpoints y flujos con control determinista. Antes de construir una capacidad a mano se comprueba si Deep Agents ya la trae (skills, memoria, middleware, subagentes) y solo se programa el hueco que deja.

## Motivo

Aprovecha mantenimiento ajeno en lo genérico y concentra el código propio en lo personal: identidad, personas, objetivos, proactividad y conectores.

## Consecuencias

El proyecto depende de la evolución de Deep Agents y hay que revisar sus novedades en cada versión. A cambio, skills y memoria usan el formato estándar (Agent Skills, archivos de memoria) en vez de formatos propios.

## Qué la invalidaría

Que Deep Agents dejara de mantenerse, o que una capacidad clave exigiera un control que su harness no permite sin pelearse con él.
