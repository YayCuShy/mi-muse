# Seguridad

Mi Muse corre en tu máquina y toca cosas sensibles: tu correo, tu
calendario, tus documentos y tu navegador con sesión. Así se protege:

- **Aprobaciones humanas** antes de escribir, enviar, borrar, clicar
  en el navegador o ejecutar comandos. Sin ti delante, el scheduler y
  la capa proactiva solo leen y avisan.
- **Secretos solo en `.env`**, que está en `.gitignore`. Las copias de
  seguridad no incluyen secretos salvo que pidas `--incluir-secretos`.
- **Datos en local**: memoria, personas, objetivos y documentos
  indexados viven en SQLite en tu disco; no hay servidor del proyecto.
- **Protección SSRF**: la web y las reglas de eventos solo pueden
  abrir direcciones públicas http/https.
- **Web local solo en 127.0.0.1** y sin contraseña: no la expongas a
  internet ni a redes que no controles.
- **Shell apagado por defecto** (`MUSE_ENABLE_SHELL=1` lo activa, con
  aprobación por comando).
- **Servidores MCP** son código de terceros: sus herramientas piden
  aprobación por defecto. Revisa lo que conectas.

## Avisar de un problema

Si encuentras una vulnerabilidad, no la publiques en un issue: usa el
reporte privado de seguridad de GitHub
(Security → Report a vulnerability) en
https://github.com/YayCuShy/mi-muse o contacta con
[@YayCuShy](https://github.com/YayCuShy).
