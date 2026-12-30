"""Tests de memoria, web, conectores, scheduler y aprobaciones.

Sin red y sin LLM real: modelo falso y datos de ejemplo.
"""

from datetime import datetime
from itertools import cycle
from zoneinfo import ZoneInfo

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from mi_muse import memory, scheduler
from mi_muse.agent import build_agent
from mi_muse.cli import _invoke
from mi_muse.connectors import parse_email, parse_ics
from mi_muse.web import _is_public_url, html_to_text, parse_search_results

TZ = ZoneInfo("Europe/Madrid")


@pytest.fixture(autouse=True)
def db_temporal(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    monkeypatch.setenv("MUSE_NOTES_DIR", str(tmp_path / "notas"))
    monkeypatch.setenv("MUSE_EMBED_MODEL", "off")
    monkeypatch.chdir(tmp_path)


def test_memoria_persistente_y_dedupe():
    first_id, is_new = memory.add_memory("Prefiere modelo local con Ollama", "preferencias")
    assert is_new
    again_id, is_new = memory.add_memory("prefiere modelo local con ollama")
    assert again_id == first_id and not is_new
    assert memory.search_memories("ollama")[0]["id"] == first_id
    assert "Ollama" in memory.memories_for_prompt()
    assert memory.delete_memory(first_id)
    assert memory.list_memories() == []


def test_web_texto_y_busqueda():
    assert html_to_text("<p>Hola <b>mundo</b></p><script>x()</script>") == "Hola mundo"
    html = (
        '<a class="result__a" href="//duckduckgo.com/l/?uddg='
        'https%3A%2F%2Fexample.com%2Fdoc">Ejemplo</a>'
    )
    assert parse_search_results(html) == ["- Ejemplo\n  https://example.com/doc"]
    assert not _is_public_url("http://localhost:11434/api")
    assert not _is_public_url("http://127.0.0.1/admin")
    assert not _is_public_url("file:///etc/passwd")


def test_calendario_ics():
    ics = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:1
DTSTART:20261216T100000
SUMMARY:Revisión del proyecto
LOCATION:Madrid
END:VEVENT
BEGIN:VEVENT
UID:2
DTSTART:20261201T100000
SUMMARY:Evento pasado
END:VEVENT
END:VCALENDAR
"""
    now = datetime(2026, 12, 15, 12, 0, tzinfo=TZ)
    events = parse_ics(ics, days=7, now=now)
    assert len(events) == 1
    assert "Revisión del proyecto" in events[0] and "Madrid" in events[0]


def test_correo_parse():
    raw = (
        b"From: Ana <ana@example.com>\r\nSubject: Hola\r\n"
        b"Date: Tue, 15 Dec 2026 10:00:00 +0100\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n\r\nCuerpo del correo.\r\n"
    )
    text = parse_email(raw, include_body=True)
    assert "ana@example.com" in text and "Cuerpo del correo." in text


def test_tareas_programadas():
    task_id = scheduler.add_task("Resumen", "* * * * *", "Resume mi día")
    assert scheduler.list_tasks()[0]["id"] == task_id
    now = datetime(2026, 12, 15, 9, 0, tzinfo=TZ)
    assert [t["id"] for t in scheduler.due_tasks(now)] == [task_id]
    scheduler._mark_run(task_id, now)
    assert scheduler.due_tasks(now) == []
    assert scheduler.cancel_task(task_id)
    with pytest.raises(ValueError):
        scheduler.add_task("Mal", "no es cron", "x")


class FakeToolModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def _fake_agent():
    messages = cycle(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "guardar_nota",
                        "args": {"titulo": "Prueba", "contenido": "Hola"},
                        "id": "call-1",
                    }
                ],
            ),
            AIMessage(content="Nota guardada."),
        ]
    )
    return build_agent(model=FakeToolModel(messages=messages))


def test_aprobacion_antes_de_escribir(monkeypatch, tmp_path):
    agent = _fake_agent()
    config = {"configurable": {"thread_id": "aprobacion"}}
    monkeypatch.setattr("builtins.input", lambda prompt="": "s")
    result, _printed = _invoke(
        agent,
        {"messages": [{"role": "user", "content": "Guarda una nota"}]},
        config,
    )
    assert result["messages"][-1].content == "Nota guardada."
    assert (tmp_path / "notas" / "prueba.md").exists()


def test_rechazo_no_escribe(monkeypatch, tmp_path):
    agent = _fake_agent()
    config = {"configurable": {"thread_id": "rechazo"}}
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")
    _invoke(
        agent,
        {"messages": [{"role": "user", "content": "Guarda una nota"}]},
        config,
    )
    assert not (tmp_path / "notas" / "prueba.md").exists()
