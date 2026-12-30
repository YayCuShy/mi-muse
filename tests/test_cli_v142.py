"""Tests del pulido de terminal v1.4.2.

Cubre lo que falló en la primera prueba real con qwen3:8b local:
«recuerda que…» sin llamada a herramienta, sin streaming, sin
historial al rearrancar, avisos del scheduler en otra terminal y
`decir` que no reproducía.
"""

from types import SimpleNamespace

import pytest

from mi_muse import memory
from mi_muse.activity import log_activity
from mi_muse.cli import (
    _handle_intent,
    _invoke,
    _print_history,
    _scheduler_notices,
)


@pytest.fixture(autouse=True)
def entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    monkeypatch.setenv("MUSE_EMBED_MODEL", "off")
    monkeypatch.chdir(tmp_path)


# La detección de «recuerda que…» vive desde la v1.4.3 en el router
# de intenciones (tests/test_intents.py); aquí queda la aprobación
# s/N de la terminal sobre ese router.


def test_recuerda_guarda_con_aprobacion():
    printed = []
    handled = _handle_intent(
        "Recuerda que mi micrófono es el Anua CM 900",
        "hilo",
        input_fn=lambda prompt="": "s",
        print_fn=printed.append,
    )
    assert handled
    memories = memory.list_memories()
    assert [m["texto"] for m in memories] == ["mi micrófono es el Anua CM 900"]
    assert any("Recuerdo guardado" in line for line in printed)


def test_recuerda_rechazado_no_guarda():
    handled = _handle_intent(
        "Recuerda que esto no se guarda",
        "hilo",
        input_fn=lambda prompt="": "n",
        print_fn=lambda *a, **k: None,
    )
    assert handled
    assert memory.list_memories() == []


def test_mensaje_normal_no_se_intercepta():
    assert not _handle_intent(
        "¿Qué hora es?",
        "hilo",
        input_fn=lambda prompt="": "s",
        print_fn=lambda *a, **k: None,
    )


def test_historial_al_arrancar(monkeypatch):
    memory.record_exchange("hilo", "Hola Muse", "Hola Javier")
    memory.record_exchange("otro", "No salgo", "Ni yo")
    printed = []
    _print_history("hilo", print_fn=printed.append)
    text = "\n".join(printed)
    assert "Tú: Hola Muse" in text
    assert "Muse: Hola Javier" in text
    assert "No salgo" not in text
    monkeypatch.setenv("MUSE_CLI_HISTORY", "0")
    printed.clear()
    _print_history("hilo", print_fn=printed.append)
    assert printed == []


class StreamingAgent:
    def stream(self, payload, config, stream_mode=None):
        assert stream_mode == ["messages", "values"]
        yield "messages", (SimpleNamespace(content="Hola "), {"langgraph_node": "model"})
        yield "messages", (SimpleNamespace(content="Javier"), {"langgraph_node": "model"})
        # Tokens de otros nodos no se imprimen.
        yield "messages", (SimpleNamespace(content="interno"), {"langgraph_node": "tools"})
        yield "values", {"messages": [SimpleNamespace(content="Hola Javier")]}


def test_streaming_imprime_tokens():
    printed = []

    def print_fn(*args, **kwargs):
        printed.append("".join(str(a) for a in args))

    result, text = _invoke(
        StreamingAgent(),
        {"messages": [{"role": "user", "content": "hola"}]},
        {"configurable": {"thread_id": "hilo"}},
        stream=True,
        print_fn=print_fn,
    )
    assert text == "Hola Javier"
    assert result["messages"][-1].content == "Hola Javier"
    assert "interno" not in "".join(printed)


def test_avisos_scheduler_nuevos():
    log_activity("cli", "recordar", "aprobada", "x")
    _, last_id = _scheduler_notices(0)
    log_activity("scheduler", "tarea:saludo", "hecho", "Hola Javier")
    notices, new_last = _scheduler_notices(last_id)
    assert [n["accion"] for n in notices] == ["tarea:saludo"]
    assert new_last > last_id
    # Sin novedades, silencio.
    notices, _ = _scheduler_notices(new_last)
    assert notices == []


def test_decir_reproduce(monkeypatch, tmp_path):
    from mi_muse import cli, voice

    played = []
    monkeypatch.setattr(
        voice, "synthesize_speech", lambda texto, salida: tmp_path / "r.wav"
    )
    monkeypatch.setattr(voice, "play_audio", played.append)
    monkeypatch.setattr("sys.argv", ["mi-muse", "decir", "Hola"])
    cli.main()
    assert played == [tmp_path / "r.wav"]
    played.clear()
    monkeypatch.setattr(
        "sys.argv", ["mi-muse", "decir", "Hola", "--sin-reproducir"]
    )
    cli.main()
    assert played == []
