# 0006. Datos personales y secretos fuera de Git

- **Fecha:** 2026-12-15
- **Estado:** Aceptada
- **Decidido por:** Javier Quejigo Calatayud

## Contexto

El repositorio es público y el agente guarda justo lo que no debe publicarse: claves, tokens, correo, perfil, personas, skills aprendidas y reglas personales.

## Decisión

`.env`, `data/`, `workspace_agente/`, credenciales, tokens y reglas personales están en `.gitignore`. Al repositorio solo van código, plantillas sin secretos (`.env.example`, `reglas.example.yaml`) y documentación. Cada paquete se escanea antes de entregarse.

## Motivo

Separar código de vida personal permite compartir el proyecto sin compartir a la persona, y clonar el repo en otra máquina sin arrastrar secretos.

## Consecuencias

Al instalar en otra máquina hay que reconfigurar cuentas y restaurar la copia de seguridad de datos por separado; es el precio de no versionar la vida de nadie.

## Qué la invalidaría

Nada razonable: si algún día hiciera falta versionar configuración, iría cifrada y en un repositorio privado aparte, nunca junto al código público.
