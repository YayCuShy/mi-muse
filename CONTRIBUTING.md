# Contribuir a Mi Muse

¡Gracias por tu interés! Es un proyecto personal, pero las mejoras son
bienvenidas.

## Puesta en marcha

```bash
git clone https://github.com/YayCuShy/mi-muse.git
cd mi-muse
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[todo,dev]"
cp .env.example .env   # rellena solo lo que vayas a usar
pytest
```

## Reglas de la casa

- **Tests primero**: cada funcionalidad nueva llega con tests que no
  necesiten red, LLM real ni cuentas; usa modelos y servicios falsos
  como hacen los tests actuales.
- **Seguridad por defecto**: escribir, enviar o ejecutar pide
  aprobación humana; sin humano delante, el scheduler no escribe
  fuera. No debilites eso en un PR.
- **Secretos fuera del repo**: solo en `.env` (ignorado por git).
  Nunca pegues claves, tokens ni datos personales en código, tests o
  issues.
- **Documenta la entrada**: cada capacidad nueva necesita su forma de
  invocarla (comando, comando de chat o pantalla) y su ejemplo en el
  README.
- **Changelog**: añade tu cambio a `CHANGELOG.md`.

## Pull requests

Describe qué cambia, cómo lo probaste y qué queda sin probar. La CI
ejecuta la suite en Python 3.11 y 3.12; tiene que estar verde.
