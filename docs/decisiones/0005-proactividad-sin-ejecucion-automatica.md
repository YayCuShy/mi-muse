# 0005. Proactividad que avisa y propone, no ejecuta sola

- **Fecha:** 2026-12-15
- **Estado:** Aceptada
- **Decidido por:** Javier Quejigo Calatayud

## Contexto

Un agente personal útil se adelanta: briefing diario, eventos próximos, correo nuevo, cumpleaños, objetivos parados. Pero adelantarse ejecutando sin permiso rompe la confianza que lo hace usable.

## Decisión

La proactividad lee, avisa y propone ideas que Javier acepta o descarta; aceptar una idea nunca la ejecuta. Hay horas de silencio, límite diario de avisos, deduplicación y primera pasada silenciosa para no inundar al arrancar.

## Motivo

El valor está en llegar a tiempo con el contexto, no en actuar a escondidas. La decisión sigue siendo de Javier; el trabajo de vigilar y preparar es del agente.

## Consecuencias

Hace falta un proceso siempre encendido (bot, scheduler y vigilante) y afinar preferencias para que avise de lo que importa y calle el resto.

## Qué la invalidaría

Permisos explícitos y acotados de Javier para acciones concretas y reversibles, registrados como tales, podrían mover alguna de proponer a hacer.
