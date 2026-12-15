"""Navegador real con Playwright: clics, formularios y sesión persistente.

La sesión (cookies) vive en data/browser-profile/, separada de tu
navegador personal. Para iniciar sesión en un sitio, pon
MUSE_BROWSER_HEADLESS=0, pide al agente que abra la página y entra tú
a mano; nunca le des tu contraseña al agente.

Seguridad: abrir/leer no pide aprobación; hacer clic, escribir y
pulsar teclas sí (están en WRITE_TOOLS de agent.py). Se bloquean
direcciones locales/privadas igual que en web.py. Aun así, una sesión
iniciada es poder real: revisa cada aprobación, sobre todo en compras
o envíos. No guardes tarjetas en este perfil.
"""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import unquote, urlparse

from langchain.tools import tool

from mi_muse.web import _is_public_url

MAX_CHARS = 12_000


def _friendly_error(action: str, exc: Exception) -> str:
    """Traduce los fallos típicos de Playwright a algo accionable."""
    message = str(exc)
    if "Executable doesn't exist" in message or "playwright install" in message:
        return (
            "Falta descargar Chromium para el navegador del agente. "
            "Ejecuta una vez, con el entorno virtual activado: "
            "playwright install chromium"
        )
    if "net::ERR_" in message:
        return (
            "El navegador no pudo conectar con la página "
            f"({message.splitlines()[0]}). Revisa tu conexión o proxy; "
            "puedes fijar MUSE_BROWSER_PROXY en .env."
        )
    return f"Error en el navegador ({action}): {exc}"


def _find_chromium() -> str | None:
    """Chromium completo ya descargado, si el headless shell falta.

    Playwright descarga dos piezas; si una falla, la otra puede servir.
    También permite usar un Chrome del sistema con
    MUSE_BROWSER_EXECUTABLE=/ruta/a/chrome.
    """
    configured = os.getenv("MUSE_BROWSER_EXECUTABLE")
    if configured and Path(configured).expanduser().exists():
        return str(Path(configured).expanduser())
    cache = Path.home() / ".cache" / "ms-playwright"
    for pattern in (
        "chromium-*/chrome-linux*/chrome",
        "chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium",
        "chromium-*/chrome-win*/chrome.exe",
    ):
        for candidate in sorted(cache.glob(pattern), reverse=True):
            if candidate.is_file():
                return str(candidate)
    return None


def _proxy_config() -> dict | None:
    """Proxy de MUSE_BROWSER_PROXY o del entorno (HTTPS_PROXY)."""
    raw = (
        os.getenv("MUSE_BROWSER_PROXY")
        or os.getenv("HTTPS_PROXY")
        or os.getenv("https_proxy")
    )
    if not raw:
        return None
    parsed = urlparse(raw)
    if not parsed.hostname:
        return None
    config = {"server": f"{parsed.scheme}://{parsed.hostname}:{parsed.port or 3128}"}
    if parsed.username:
        config["username"] = unquote(parsed.username)
    if parsed.password:
        config["password"] = unquote(parsed.password)
    return config


def _launch(playwright, headless: bool):
    kwargs = {"headless": headless}
    proxy = _proxy_config()
    if proxy:
        kwargs["proxy"] = proxy
    try:
        return playwright.chromium.launch_persistent_context(
            str(_profile_dir()), **kwargs
        )
    except Exception as exc:
        executable = _find_chromium()
        if executable and (
            "Executable doesn't exist" in str(exc) or "playwright install" in str(exc)
        ):
            return playwright.chromium.launch_persistent_context(
                str(_profile_dir()),
                executable_path=executable,
                **kwargs,
            )
        raise


def _profile_dir() -> Path:
    configured = os.getenv("MUSE_BROWSER_PROFILE")
    path = (
        Path(configured).expanduser()
        if configured
        else Path.cwd() / "data" / "browser-profile"
    )
    path.mkdir(parents=True, exist_ok=True)
    return path


def _page_text(page) -> str:
    text = page.inner_text("body") if page.query_selector("body") else ""
    links = page.eval_on_selector_all(
        "a[href]",
        "els => els.slice(0, 40).map(e => '- ' + (e.innerText||'').trim().slice(0,80) + ' -> ' + e.href)",
    )
    buttons = page.eval_on_selector_all(
        "button, input[type=submit], input[type=button]",
        "els => els.slice(0, 30).map(e => '- botón: ' + ((e.innerText||e.value||'').trim().slice(0,80)))",
    )
    fields = page.eval_on_selector_all(
        "input, textarea, select",
        "els => els.slice(0, 30).map(e => '- campo: ' + (e.name||e.id||e.type||e.tagName) + ' (' + (e.placeholder||e.type||'') + ')')",
    )
    parts = [f"URL: {page.url}", f"Título: {page.title()}", "", text[:MAX_CHARS]]
    if links:
        parts += ["", "Enlaces:", *links]
    if buttons:
        parts += ["", "Botones:", *buttons]
    if fields:
        parts += ["", "Campos:", *fields]
    return "\n".join(parts)


def _run(action: str, url: str = "", selector: str = "", texto: str = "") -> str:
    if action == "abrir" and not _is_public_url(url):
        return f"URL no permitida o no pública: {url}"
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return (
            "Playwright no está instalado. Ejecuta: "
            'pip install -e ".[browser]" y después: playwright install chromium'
        )
    headless = os.getenv("MUSE_BROWSER_HEADLESS", "1") != "0"
    try:
        with sync_playwright() as playwright:
            context = _launch(playwright, headless)
            try:
                page = context.pages[0] if context.pages else context.new_page()
                state_file = _profile_dir().parent / "browser-last-url.txt"
                if action != "abrir" and page.url in {"about:blank", ""}:
                    last = state_file.read_text().strip() if state_file.exists() else ""
                    if last and _is_public_url(last):
                        page.goto(last, wait_until="domcontentloaded", timeout=30_000)
                if action == "abrir":
                    page.goto(url, wait_until="domcontentloaded", timeout=30_000)
                elif action == "click":
                    page.click(selector, timeout=15_000)
                    page.wait_for_load_state("domcontentloaded", timeout=15_000)
                elif action == "escribir":
                    page.fill(selector, texto, timeout=15_000)
                elif action == "tecla":
                    page.keyboard.press(texto)
                    page.wait_for_load_state("domcontentloaded", timeout=15_000)
                elif action == "leer":
                    pass
                if not _is_public_url(page.url):
                    return "La navegación llegó a una dirección no pública; me detengo."
                state_file.write_text(page.url, encoding="utf-8")
                return _page_text(page)
            finally:
                context.close()
    except Exception as exc:
        return _friendly_error(action, exc)


@tool
def navegador_abrir(url: str) -> str:
    """Abre una URL en el navegador del agente y devuelve texto, enlaces,
    botones y campos. La sesión se conserva entre llamadas."""
    return _run("abrir", url=url)


@tool
def navegador_leer() -> str:
    """Lee la página actual del navegador del agente."""
    return _run("leer")


@tool
def navegador_click(selector: str) -> str:
    """Hace clic en un elemento (selector CSS o texto, p. ej. 'text=Enviar').

    Pide aprobación a Javier antes de ejecutarse. Nunca hagas clic en
    comprar/pagar sin que Javier lo haya pedido expresamente.
    """
    return _run("click", selector=selector)


@tool
def navegador_escribir(selector: str, texto: str) -> str:
    """Escribe texto en un campo del navegador (selector CSS).

    Pide aprobación antes de ejecutarse. Nunca escribas contraseñas,
    códigos ni datos de tarjeta: eso lo hace Javier a mano.
    """
    return _run("escribir", selector=selector, texto=texto)


@tool
def navegador_tecla(tecla: str) -> str:
    """Pulsa una tecla en el navegador, p. ej. 'Enter'. Pide aprobación."""
    return _run("tecla", texto=tecla)


BROWSER_TOOLS = [
    navegador_abrir,
    navegador_leer,
    navegador_click,
    navegador_escribir,
    navegador_tecla,
]
