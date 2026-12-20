"""Tests de fotos/visión, sin red ni modelo real."""

from types import SimpleNamespace

import pytest

from mi_muse import vision
from mi_muse.telegram import TelegramBot

# PNG mínimo válido (1x1 transparente).
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000a49444154789c6360000000020001e221bc3300000000"
    "49454e44ae426082"
)


@pytest.fixture(autouse=True)
def entorno(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    monkeypatch.setenv("TELEGRAM_ALLOWED_USER_IDS", "111")
    monkeypatch.delenv("MUSE_VISION_MODEL", raising=False)
    monkeypatch.setenv("MUSE_MODEL", "ollama:qwen3:8b")


def test_modelos_con_y_sin_vision(monkeypatch):
    assert not vision.model_supports_vision("ollama:qwen3:8b")
    assert vision.model_supports_vision("ollama:qwen2.5vl")
    assert vision.model_supports_vision("ollama:llava:7b")
    assert vision.model_supports_vision("openai:gpt-4.1")
    assert vision.model_supports_vision("anthropic:claude-sonnet-4-5")
    assert "MUSE_VISION_MODEL" in vision.no_vision_message()
    assert "qwen2.5vl" in vision.no_vision_message()


def test_contenido_multimodal(tmp_path):
    photo = tmp_path / "factura.png"
    photo.write_bytes(PNG)
    content = vision.image_content(photo, "¿Cuánto es el total?")
    assert content[0] == {"type": "text", "text": "¿Cuánto es el total?"}
    assert content[1]["type"] == "image_url"
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")
    with pytest.raises(FileNotFoundError):
        vision.image_content(tmp_path / "no.png", "hola")


class FakeVisionAgent:
    def __init__(self):
        self.payload = None

    def invoke(self, payload, config):
        self.payload = payload
        return {"messages": [SimpleNamespace(content="Es una factura de 84 €.")]}


def _photo_update(user_id):
    return {
        "update_id": 1,
        "message": {
            "photo": [{"file_id": "pequena"}, {"file_id": "grande"}],
            "caption": "¿Cuánto es el total?",
            "chat": {"id": user_id},
            "from": {"id": user_id},
        },
    }


def test_telegram_foto_no_autorizado_no_descarga(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_VISION_MODEL", "ollama:qwen2.5vl")
    downloads = []
    calls = []
    bot = TelegramBot(
        "token",
        agent=FakeVisionAgent(),
        api=lambda m, p: calls.append((m, p)) or {"ok": True},
        downloader=lambda file_id: downloads.append(file_id),
    )
    bot.handle_update(_photo_update(999))
    assert downloads == []  # ni se descarga
    assert "No estás autorizado" in calls[-1][1]["text"]


def test_telegram_foto_autorizado(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_VISION_MODEL", "ollama:qwen2.5vl")
    photo = tmp_path / "foto.png"
    photo.write_bytes(PNG)
    agent = FakeVisionAgent()
    calls = []
    bot = TelegramBot(
        "token",
        agent=agent,
        api=lambda m, p: calls.append((m, p)) or {"ok": True},
        downloader=lambda file_id: photo,
    )
    bot.handle_update(_photo_update(111))
    content = agent.payload["messages"][0]["content"]
    assert content[0]["text"] == "¿Cuánto es el total?"
    assert content[1]["type"] == "image_url"
    texts = [p["text"] for m, p in calls if m == "sendMessage"]
    assert "84 €" in texts[-1]


def test_telegram_foto_sin_modelo_de_vision(tmp_path):
    # MUSE_MODEL=qwen3:8b (texto): avisa en claro y no descarga.
    downloads = []
    calls = []
    bot = TelegramBot(
        "token",
        agent=FakeVisionAgent(),
        api=lambda m, p: calls.append((m, p)) or {"ok": True},
        downloader=lambda file_id: downloads.append(file_id),
    )
    bot.handle_update(_photo_update(111))
    assert downloads == []
    assert "no tiene visión" in calls[-1][1]["text"]
    assert "MUSE_VISION_MODEL" in calls[-1][1]["text"]
