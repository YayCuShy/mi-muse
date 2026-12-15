"""Tests de voz en Telegram con transcriptor/sintetizador falsos."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from mi_muse.telegram import TelegramBot
from tests.test_telegram import FakeApi


class AnswerAgent:
    def invoke(self, payload, config):
        return {"messages": [SimpleNamespace(content="Respuesta del agente.")]}


@pytest.fixture(autouse=True)
def entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    monkeypatch.setenv("TELEGRAM_ALLOWED_USER_IDS", "111")
    monkeypatch.chdir(tmp_path)


def _voice_message(user_id=111):
    return {
        "update_id": 1,
        "message": {
            "voice": {"file_id": "abc", "duration": 3},
            "chat": {"id": user_id},
            "from": {"id": user_id},
        },
    }


def test_nota_de_voz_se_transcribe_y_responde(tmp_path):
    api = FakeApi()
    bot = TelegramBot(
        "token",
        agent=AnswerAgent(),
        api=api,
        transcriber=lambda path: "¿qué hora es?",
        downloader=lambda file_id: tmp_path / "audio.ogg",
    )
    bot.handle_update(_voice_message())
    texts = api.sent_texts()
    assert texts[0] == "🎙 ¿qué hora es?"
    assert texts[-1] == "Respuesta del agente."


def test_respuesta_de_voz(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_TELEGRAM_VOICE_REPLY", "1")
    api = FakeApi()
    bot = TelegramBot(
        "token",
        agent=AnswerAgent(),
        api=api,
        synthesizer=lambda text: Path(tmp_path / "respuesta.ogg"),
    )
    bot.handle_update(
        {
            "message": {
                "text": "hola",
                "chat": {"id": 111},
                "from": {"id": 111},
            }
        }
    )
    methods = [m for m, _ in api.calls]
    assert "sendVoice" in methods


def test_voz_no_autorizada_no_transcribe(tmp_path):
    api = FakeApi()
    called = []
    bot = TelegramBot(
        "token",
        agent=AnswerAgent(),
        api=api,
        transcriber=lambda path: called.append(path) or "x",
        downloader=lambda file_id: tmp_path / "audio.ogg",
    )
    bot.handle_update(_voice_message(user_id=999))
    assert called == []
    assert "999" in api.sent_texts()[0]
