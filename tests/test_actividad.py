"""Tests del registro de actividad."""

from types import SimpleNamespace

import pytest

from mi_muse import activity, watcher
from mi_muse.telegram import TelegramBot


@pytest.fixture(autouse=True)
def entorno(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    monkeypatch.setenv("TELEGRAM_ALLOWED_USER_IDS", "111")


def test_registrar_y_listar():
    activity.log_activity("cli", "guardar_nota", "aprobada", "{'titulo': 'X'}")
    activity.log_activity("vigilar", "briefing", "enviado", "Briefing de hoy")
    entries = activity.list_activity()
    assert len(entries) == 2
    assert entries[0]["accion"] == "briefing"  # lo último primero
    text = activity.format_activity(entries)
    assert "✅" in text and "guardar_nota" in text and "aprobada" in text


def test_avisos_del_vigilante_quedan_registrados():
    sent = []
    assert watcher._emit("cumpleanos:1:2026:0", "🎂 Hoy cumple María", sent.append)
    entries = activity.list_activity()
    assert entries[0]["origen"] == "vigilar"
    assert entries[0]["accion"] == "cumpleanos"
    assert entries[0]["resultado"] == "enviado"


class FakeAgent:
    def invoke(self, payload, config):
        if hasattr(payload, "resume"):
            return {"messages": [SimpleNamespace(content="Hecho.")]}
        interrupt = SimpleNamespace(
            value={
                "action_requests": [
                    {"name": "enviar_correo", "args": {"asunto": "Hola"}}
                ]
            }
        )
        return {"__interrupt__": [interrupt], "messages": []}


def test_aprobacion_telegram_queda_registrada():
    calls = []
    bot = TelegramBot(
        "token",
        agent=FakeAgent(),
        api=lambda m, p: calls.append((m, p)) or {"ok": True},
    )
    bot.handle_update(
        {
            "update_id": 1,
            "message": {
                "text": "Envía un correo",
                "chat": {"id": 111},
                "from": {"id": 111},
            },
        }
    )
    bot.handle_update(
        {
            "update_id": 2,
            "callback_query": {
                "id": "cb1",
                "data": "reject",
                "from": {"id": 111},
                "message": {"chat": {"id": 111}},
            },
        }
    )
    entries = activity.list_activity()
    assert entries[0]["origen"] == "telegram"
    assert entries[0]["accion"] == "enviar_correo"
    assert entries[0]["resultado"] == "rechazada"

    bot.handle_update(
        {
            "update_id": 3,
            "message": {
                "text": "/actividad",
                "chat": {"id": 111},
                "from": {"id": 111},
            },
        }
    )
    texts = [p["text"] for m, p in calls if m == "sendMessage"]
    assert "enviar_correo" in texts[-1] and "rechazada" in texts[-1]
