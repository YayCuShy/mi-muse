"""Fotos y visión: mándale una imagen y pregúntale por ella.

- Telegram: foto con pie de foto opcional (solo usuarios autorizados;
  sin autorización ni siquiera se descarga).
- CLI: `mi-muse foto factura.jpg "¿cuánto es el total?"`.

La imagen viaja al modelo como contenido multimodal. Necesita un
modelo con visión: los de API (OpenAI, Anthropic, Google) ya lo
tienen; en local, qwen3:8b es solo texto, así que configura
MUSE_VISION_MODEL con uno multimodal, p. ej. ollama:qwen2.5vl
(descárgalo con `ollama pull qwen2.5vl`) o un modelo de API. Si el
modelo no tiene visión, se avisa en claro en vez de fallar raro.
"""

from __future__ import annotations

import base64
import mimetypes
import os
from pathlib import Path

MAX_IMAGE_BYTES = 10_000_000
VISION_HINTS = ("vl", "vision", "llava", "moondream", "minicpm-v", "bakllava")


def vision_model_name() -> str:
    return os.getenv("MUSE_VISION_MODEL", "").strip() or os.getenv(
        "MUSE_MODEL", ""
    ).strip()


def model_supports_vision(model_name: str) -> bool:
    name = (model_name or "").lower()
    if not name:
        return False
    if name.startswith(("openai:", "anthropic:", "google_genai:", "google:")):
        return True
    return any(hint in name for hint in VISION_HINTS)


def no_vision_message() -> str:
    current = vision_model_name() or "(sin modelo configurado)"
    return (
        f"Tu modelo actual ({current}) no tiene visión, así que no "
        "puedo mirar fotos todavía. Configura MUSE_VISION_MODEL en "
        ".env con un modelo multimodal: en local, por ejemplo "
        "MUSE_VISION_MODEL=ollama:qwen2.5vl (antes: ollama pull "
        "qwen2.5vl); o cualquier modelo frontera por API, que ya ve."
    )


def image_content(path: str | Path, question: str) -> list[dict]:
    """Contenido multimodal LangChain: texto + imagen en data URI."""
    path = Path(path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"No existe la imagen: {path}")
    data = path.read_bytes()
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("La imagen es demasiado grande (máximo 10 MB).")
    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    if not mime.startswith("image/"):
        raise ValueError(f"Eso no parece una imagen: {path.name} ({mime})")
    encoded = base64.b64encode(data).decode("ascii")
    return [
        {"type": "text", "text": question.strip() or "Describe esta imagen."},
        {
            "type": "image_url",
            "image_url": {"url": f"data:{mime};base64,{encoded}"},
        },
    ]


def photo_payload(path: str | Path, question: str) -> dict:
    return {
        "messages": [
            {"role": "user", "content": image_content(path, question)}
        ]
    }
