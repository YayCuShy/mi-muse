"""Navegación web de solo lectura: buscar y leer páginas.

Sin claves de API: búsqueda web (Bing HTML) y lectura de páginas
con extracción de texto. No hace clics, no inicia sesión y no envía
formularios; para eso haría falta un navegador automatizado aparte.

Seguridad: se bloquean direcciones locales/privadas (SSRF) y se limita
el tamaño de descarga y de texto devuelto al modelo.
"""

from __future__ import annotations

import base64
import html as html_lib
import ipaddress
import os
import re
import socket
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import httpx
from langchain.tools import tool

USER_AGENT = "MiMuse/0.2 (+agente personal local)"
MAX_BYTES = 2_000_000
MAX_CHARS = 12_000


def _is_public_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in {"localhost"} or host.endswith(".local"):
        return False
    # IP literal privada: siempre bloqueada.
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        return not (
            literal.is_private or literal.is_loopback
            or literal.is_link_local or literal.is_reserved
        )
    # Algunas redes (VPN, DNS filtrado) resuelven nombres públicos a IPs
    # no públicas. Solo si Javier lo activa expresamente se omite el
    # chequeo DNS; los literales privados siguen bloqueados arriba.
    if os.getenv("MUSE_WEB_ALLOW_PRIVATE_DNS") == "1":
        return True
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return False
    return True


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "svg"}:
            self._skip += 1
        if tag in {"p", "br", "li", "h1", "h2", "h3", "tr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "svg"} and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.parts.append(data.strip())


def html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    text = " ".join(parser.parts)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def _fetch(url: str) -> httpx.Response:
    if not _is_public_url(url):
        raise ValueError(f"URL no permitida o no pública: {url}")
    with httpx.Client(
        follow_redirects=True,
        timeout=20,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        response = client.get(url)
        response.raise_for_status()
        if len(response.content) > MAX_BYTES:
            raise ValueError("La página es demasiado grande.")
        # La redirección final también debe ser pública.
        if not _is_public_url(str(response.url)):
            raise ValueError("La página redirige a una dirección no pública.")
        return response


@tool
def buscar_web(consulta: str, max_resultados: int = 5) -> str:
    """Busca en la web y devuelve títulos, enlaces y fragmentos.

    Úsalo para información actual o que no conozcas. Cita las fuentes
    con su enlace en la respuesta a Javier.
    """
    max_resultados = max(1, min(max_resultados, 10))
    try:
        response = _fetch(
            "https://www.bing.com/search?q=" + quote_plus(consulta)
        )
    except Exception as exc:  # red caída, bloqueo, etc.
        return f"No pude buscar en la web: {exc}"

    results = parse_search_results(response.text, max_resultados)
    return "\n".join(results) if results else "Sin resultados para esa búsqueda."


def parse_search_results(html: str, max_resultados: int = 5) -> list[str]:
    results: list[str] = []
    patterns = [
        r'<li class="b_algo".*?<h2[^>]*><a[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
        r'class="result__a" href="([^"]+)"[^>]*>(.*?)</a>',
    ]
    matches = []
    for pattern in patterns:
        matches = list(re.finditer(pattern, html, re.S))
        if matches:
            break
    for match in matches:
        href, title = match.groups()
        href = html_lib.unescape(href)
        parsed = urlparse(href)
        query = parse_qs(parsed.query)
        if "uddg" in query:  # redirect de DuckDuckGo
            target = unquote(query["uddg"][0])
        elif "u" in query and query["u"][0].startswith("a1"):
            # redirect de Bing: u=a1<url en base64>
            encoded = query["u"][0][2:]
            encoded += "=" * (-len(encoded) % 4)
            try:
                target = base64.urlsafe_b64decode(encoded).decode()
            except Exception:
                target = href
        else:
            target = href
        title_text = html_to_text(title)
        if title_text and target.startswith("http"):
            results.append(f"- {title_text}\n  {target}")
        if len(results) >= max_resultados:
            break
    return results


@tool
def leer_pagina(url: str) -> str:
    """Lee una página web pública y devuelve su texto principal."""
    try:
        response = _fetch(url)
    except Exception as exc:
        return f"No pude leer la página: {exc}"
    text = html_to_text(response.text)
    if not text:
        return "La página no devolvió texto legible (puede requerir JavaScript)."
    return text[:MAX_CHARS]


WEB_TOOLS = [buscar_web, leer_pagina]
