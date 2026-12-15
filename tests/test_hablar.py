"""Test del bucle de voz por micrófono con piezas falsas."""

from pathlib import Path
from types import SimpleNamespace

from mi_muse.cli import _voice_chat


class AnswerAgent:
    def invoke(self, payload, config):
        return {"messages": [SimpleNamespace(content="Respuesta hablada.")]}


def test_hablar_por_microfono(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    inputs = iter(["", "salir"])
    printed = []
    played = []

    def recorder(path, input_fn=None, print_fn=None):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(b"wav")
        return path

    _voice_chat(
        "prueba-voz",
        agent=AnswerAgent(),
        recorder=recorder,
        transcriber=lambda path: "hola Muse",
        synthesizer=lambda text, out: out,
        player=lambda path: played.append(path),
        input_fn=lambda prompt="": next(inputs),
        print_fn=printed.append,
    )
    assert any("Tú: hola Muse" in line for line in printed)
    assert any("Respuesta hablada." in line for line in printed)
    assert len(played) == 1
