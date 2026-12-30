"""Tests del router de intenciones (v1.4.3).

La orden explícita «recuerda que…» vive en `mi_muse.intents` y la
comparten terminal, voz, Telegram y web, cada una con su aprobación.
Aquí se prueba el router en sí y la integración con Telegram y web
con piezas falsas, sin red ni modelo.
"""

from types import SimpleNamespace

import pytest

from mi_muse import memory
from mi_muse.intents import detect_intent, execute_intent, resolve_intent


@pytest.fixture(autouse=True)
def entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    monkeypatch.setenv("MUSE_EMBED_MODEL", "off")
    monkeypatch.setenv("TELEGRAM_ALLOWED_USER_IDS", "111")
    monkeypatch.chdir(tmp_path)


# ------------------------------------------------------------ router


def test_detecta_ordenes_de_recordar():
    casos = {
        "Recuerda que mi micrófono es el Anua.": "mi micrófono es el Anua",
        "recuerda: prefiero café solo": "prefiero café solo",
        "/recordar vivo en Madrid": "vivo en Madrid",
        "Guarda en memoria que uso Ollama": "uso Ollama",
        "guarda en tu memoria que uso Ollama": "uso Ollama",
        "Apunta que el viernes hay podcast": "el viernes hay podcast",
    }
    for mensaje, texto in casos.items():
        intent = detect_intent(mensaje)
        assert intent is not None and intent.kind == "recordar"
        assert intent.text == texto
        assert intent.raw == mensaje


def test_no_intercepta_preguntas_ni_menciones():
    for mensaje in (
        "¿Recuerdas qué te dije ayer?",
        "Ayer te pedí que recuerdas que no",
        "Hola, ¿qué tal?",
        "¿Qué recuerdas de mis preferencias?",
        "Recuerda",  # sin carga útil no hay orden
    ):
        assert detect_intent(mensaje) is None


def test_ejecutar_con_aprobacion_guarda_y_deduplica():
    intent = detect_intent("Recuerda que mi micrófono es el Anua CM 900")
    message = execute_intent(
        intent, thread="hilo", source="cli", approve=lambda i: True
    )
    assert "Recuerdo guardado" in message
    assert [m["texto"] for m in memory.list_memories()] == [
        "mi micrófono es el Anua CM 900"
    ]
    # Segunda vez: deduplica por texto, no duplica.
    message = execute_intent(
        intent, thread="hilo", source="cli", approve=lambda i: True
    )
    assert "ya existía" in message
    assert len(memory.list_memories()) == 1


def test_rechazo_no_guarda_y_queda_en_actividad():
    intent = detect_intent("Recuerda que esto no se guarda")
    message = resolve_intent(intent, False, thread="hilo", source="web")
    assert message == "No lo guardo."
    assert memory.list_memories() == []
    from mi_muse.activity import list_activity

    assert any(
        e["origen"] == "web" and e["resultado"] == "rechazada"
        for e in list_activity()
    )


# ---------------------------------------------------------- Telegram


class FakeApi:
    def __init__(self):
        self.calls = []

    def __call__(self, method, payload):
        self.calls.append((method, payload))
        return {"ok": True, "result": []}

    def sent(self):
        return [p for m, p in self.calls if m == "sendMessage"]


class ExplodingAgent:
    def invoke(self, payload, config):  # pragma: no cover
        raise AssertionError("la intención no debe pasar por el modelo")


def _tg_message(text):
    return {
        "update_id": 1,
        "message": {"text": text, "chat": {"id": 111}, "from": {"id": 111}},
    }


def _tg_callback(data):
    return {
        "update_id": 2,
        "callback_query": {
            "id": "cb1",
            "from": {"id": 111},
            "message": {"chat": {"id": 111}},
            "data": data,
        },
    }


def test_telegram_recuerda_con_botones():
    from mi_muse.telegram import TelegramBot

    api = FakeApi()
    bot = TelegramBot("token", agent=ExplodingAgent(), api=api)
    bot.handle_update(_tg_message("Recuerda que prefiero respuestas cortas"))
    payload = api.sent()[-1]
    assert "prefiero respuestas cortas" in payload["text"]
    assert "inline_keyboard" in payload["reply_markup"]
    assert memory.list_memories() == []  # aún sin aprobar no guarda

    bot.handle_update(_tg_callback("approve"))
    assert [m["texto"] for m in memory.list_memories()] == [
        "prefiero respuestas cortas"
    ]
    assert "Recuerdo guardado" in api.sent()[-1]["text"]


def test_telegram_rechazo_no_guarda():
    from mi_muse.telegram import TelegramBot

    api = FakeApi()
    bot = TelegramBot("token", agent=ExplodingAgent(), api=api)
    bot.handle_update(_tg_message("Recuerda que esto no"))
    bot.handle_update(_tg_callback("reject"))
    assert memory.list_memories() == []
    assert "No lo guardo" in api.sent()[-1]["text"]


# --------------------------------------------------------------- web


def test_web_recuerda_con_aprobacion():
    from mi_muse.webui import WebApp

    app = WebApp(agent=ExplodingAgent())
    result = app.chat("Recuerda que uso Ollama en local")
    acciones = result["aprobacion"]["acciones"]
    assert acciones == [
        {"nombre": "recordar", "args": {"texto": "uso Ollama en local"}}
    ]
    assert memory.list_memories() == []

    result = app.approve(True)
    assert "Recuerdo guardado" in result["respuesta"]
    assert [m["texto"] for m in memory.list_memories()] == [
        "uso Ollama en local"
    ]


def test_web_rechazo_y_mensaje_normal():
    from mi_muse.webui import WebApp

    class FakeAgent:
        def invoke(self, payload, config):
            return {"messages": [SimpleNamespace(content="Hola, Javier.")]}

    app = WebApp(agent=FakeAgent())
    app.chat("Recuerda que esto no")
    assert app.approve(False)["respuesta"] == "No lo guardo."
    assert memory.list_memories() == []
    # Un mensaje normal sigue yendo al agente.
    assert app.chat("Hola")["respuesta"] == "Hola, Javier."
