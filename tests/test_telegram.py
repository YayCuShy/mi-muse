"""Tests del bot de Telegram con API y agente falsos, sin red."""

from types import SimpleNamespace

import pytest

from mi_muse.telegram import TelegramBot, split_message


class FakeApi:
    def __init__(self):
        self.calls = []

    def __call__(self, method, payload):
        self.calls.append((method, payload))
        return {"ok": True, "result": []}

    def sent_texts(self):
        return [p["text"] for m, p in self.calls if m == "sendMessage"]


class FakeAgent:
    """Primero pide aprobación; al reanudar, responde."""

    def __init__(self):
        self.resumed = None

    def invoke(self, payload, config):
        if hasattr(payload, "resume"):
            self.resumed = payload.resume
            return {"messages": [SimpleNamespace(content="Hecho.")]}
        interrupt = SimpleNamespace(
            value={
                "action_requests": [
                    {"name": "guardar_nota", "args": {"titulo": "X"}}
                ]
            }
        )
        return {"__interrupt__": [interrupt], "messages": []}


@pytest.fixture(autouse=True)
def entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    monkeypatch.setenv("TELEGRAM_ALLOWED_USER_IDS", "111")
    monkeypatch.chdir(tmp_path)


def _message(user_id, text):
    return {
        "update_id": 1,
        "message": {
            "text": text,
            "chat": {"id": user_id},
            "from": {"id": user_id},
        },
    }


def test_no_autorizado_recibe_su_id():
    api = FakeApi()
    bot = TelegramBot("token", agent=FakeAgent(), api=api)
    bot.handle_update(_message(999, "hola"))
    assert "999" in api.sent_texts()[0]
    assert "TELEGRAM_ALLOWED_USER_IDS" in api.sent_texts()[0]


def test_aprobacion_con_botones():
    api = FakeApi()
    agent = FakeAgent()
    bot = TelegramBot("token", agent=agent, api=api)
    bot.handle_update(_message(111, "Guarda una nota"))
    payload = [p for m, p in api.calls if m == "sendMessage"][-1]
    assert "guardar_nota" in payload["text"]
    assert "inline_keyboard" in payload["reply_markup"]

    bot.handle_update(
        {
            "update_id": 2,
            "callback_query": {
                "id": "cb1",
                "data": "approve",
                "from": {"id": 111},
                "message": {"chat": {"id": 111}},
            },
        }
    )
    assert agent.resumed == {"decisions": [{"type": "approve"}]}
    assert api.sent_texts()[-1] == "Hecho."


def test_comandos_y_troceo():
    api = FakeApi()
    bot = TelegramBot("token", agent=FakeAgent(), api=api)
    bot.handle_update(_message(111, "/recuerdos"))
    assert api.sent_texts()[-1] == "Sin recuerdos guardados."
    bot.handle_update(_message(111, "/tareas"))
    assert api.sent_texts()[-1] == "No hay tareas programadas."
    chunks = split_message("a" * 9000)
    assert len(chunks) == 3 and all(len(c) <= 4000 for c in chunks)
