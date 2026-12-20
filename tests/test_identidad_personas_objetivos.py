"""Tests de identidad, personas y objetivos (v1.2), sin red."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from itertools import cycle

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from mi_muse import goals, identity, people, proactive, watcher
from mi_muse.agent import (
    WRITE_TOOLS,
    build_agent,
    scheduler_blocked_tools,
    system_prompt,
)
from mi_muse.memory import connect
from mi_muse.telegram import TelegramBot


class FakeToolModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


@pytest.fixture(autouse=True)
def entorno(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    monkeypatch.setenv("MUSE_EMBED_MODEL", "off")
    monkeypatch.delenv("MUSE_AGENT_NAME", raising=False)
    monkeypatch.delenv("MUSE_USER_NAME", raising=False)
    monkeypatch.delenv("MUSE_SOUL_PATH", raising=False)
    monkeypatch.delenv("MUSE_GOAL_STALE_DAYS", raising=False)


# ---------------------------------------------------------------- identidad
def test_identidad_por_defecto_y_nombres(tmp_path, monkeypatch):
    path = identity.ensure_identity()
    assert path == tmp_path / "workspace_agente" / "soul.md"
    text = identity.read_identity()
    assert "# Muse" in text and "agente personal de Javier" in text
    assert "Eres Muse, el agente personal de Javier." in system_prompt()

    monkeypatch.setenv("MUSE_AGENT_NAME", "Nora")
    monkeypatch.setenv("MUSE_USER_NAME", "Lucía")
    assert "Eres Nora, el agente personal de Lucía." in system_prompt()

    result = identity.actualizar_identidad.invoke(
        {"contenido_markdown": "# Nora\n\nSoy Nora, breve y cálida."}
    )
    assert "actualizada" in result
    assert "Soy Nora" in identity.read_identity()
    assert "actualizar_identidad" in WRITE_TOOLS


def test_agente_carga_identidad(tmp_path):
    fake = FakeToolModel(messages=cycle([AIMessage(content="Hola.")]))
    agent = build_agent(model=fake)
    soul = tmp_path / "workspace_agente" / "soul.md"
    assert soul.exists() and "# Muse" in soul.read_text(encoding="utf-8")
    result = agent.invoke(
        {"messages": [{"role": "user", "content": "Hola"}]},
        {"configurable": {"thread_id": "test-identidad"}},
    )
    assert result["messages"][-1].content == "Hola."


def test_scheduler_no_escribe_identidad_personas_objetivos():
    blocked = scheduler_blocked_tools()
    for name in (
        "actualizar_identidad",
        "guardar_persona",
        "registrar_contacto",
        "borrar_persona",
        "crear_objetivo",
        "registrar_progreso",
        "actualizar_objetivo",
        "completar_objetivo",
    ):
        assert name in blocked
        assert name in WRITE_TOOLS
    # La lectura sí queda disponible para el scheduler.
    assert "listar_personas" not in blocked
    assert "listar_objetivos" not in blocked


# ------------------------------------------------------------------ personas
def test_personas_crud():
    saved = people.guardar_persona.invoke(
        {
            "nombre": "María García",
            "relacion": "madre",
            "cumpleanos": "03-14",
            "notas": "Le gustan las plantas",
        }
    )
    assert "María García" in saved and "madre" in saved

    # Actualizar por nombre no duplica y acumula notas.
    people.save_person("María García", notas="Idea: un libro de jardinería")
    assert len(people.list_people()) == 1
    found = people.buscar_personas.invoke({"consulta": "plantas"})
    assert "María García" in found and "jardinería" in found
    assert "María García" in people.listar_personas.invoke({})

    # Sin relación dicha, no se inventa ninguna.
    people.save_person("Pedro")
    pedro = people.search_people("Pedro")[0]
    assert pedro["relacion"] == ""

    contact = people.registrar_contacto.invoke(
        {"nombre": "Pedro", "fecha": "2026-12-01"}
    )
    assert "2026-12-01" in contact
    assert people.search_people("Pedro")[0]["ultimo_contacto"] == "2026-12-01"

    with pytest.raises(ValueError):
        people.save_person("Ana", cumpleanos="14/03")

    assert "borrada" in people.borrar_persona.invoke({"nombre_o_id": "Pedro"})
    assert people.search_people("Pedro") == []


def test_watcher_cumpleanos_sin_duplicados():
    today = date(2026, 12, 16)
    people.save_person("Hoy", cumpleanos="12-16", notas="Le gusta el té")
    people.save_person("EnUnaSemana", cumpleanos="12-23")
    people.save_person("Lejos", cumpleanos="01-10")
    sent = []
    assert watcher.check_birthdays(sent.append, today=today) == 2
    # Cuentan para el límite diario del día inyectado, no del real.
    assert proactive.sent_today(
        datetime(2026, 12, 16, 9, 0, tzinfo=ZoneInfo("Europe/Madrid"))
    ) == 2
    assert any("Hoy es el cumpleaños de Hoy" in text for text in sent)
    assert any("En 7 días" in text and "EnUnaSemana" in text for text in sent)
    # Segunda pasada: sin duplicados.
    assert watcher.check_birthdays(sent.append, today=today) == 0
    assert len(sent) == 2


# ----------------------------------------------------------------- objetivos
def test_objetivos_crud():
    created = goals.crear_objetivo.invoke(
        {
            "titulo": "Correr una media maratón",
            "descripcion": "En primavera",
            "fecha_objetivo": "2027-04-11",
            "proximo_paso": "Salir a correr 5 km el sábado",
        }
    )
    assert "media maratón" in created and "5 km" in created

    progress = goals.registrar_progreso.invoke(
        {"objetivo": "media maratón", "nota": "Primera tirada de 8 km"}
    )
    assert "8 km" in progress

    updated = goals.actualizar_objetivo.invoke(
        {"objetivo": "Correr una media maratón", "proximo_paso": "Series el martes"}
    )
    assert "Series el martes" in updated

    assert "media maratón" in goals.listar_objetivos.invoke({})
    done = goals.completar_objetivo.invoke({"objetivo": "Correr una media maratón"})
    assert "completado" in done
    assert goals.list_goals("activo") == []
    assert len(goals.list_goals("completado")) == 1
    assert "No encuentro" in goals.registrar_progreso.invoke(
        {"objetivo": "inexistente", "nota": "x"}
    )


def test_watcher_objetivo_parado_sin_duplicados(monkeypatch):
    goal = goals.create_goal("Aprender piano", proximo_paso="Practicar escalas")
    # Simula que se creó hace 10 días y no ha habido progreso.
    old = (date.today() - timedelta(days=10)).isoformat() + "T09:00:00+01:00"
    conn = connect()
    conn.execute(
        "UPDATE objetivos SET creado = ?, actualizado = ? WHERE id = ?",
        (old, old, goal["id"]),
    )
    conn.commit()
    conn.close()

    sent = []
    assert watcher.check_stale_goals(sent.append) == 1
    assert "Aprender piano" in sent[0] and "Practicar escalas" in sent[0]
    # Sin spam: segunda pasada no repite.
    assert watcher.check_stale_goals(sent.append) == 0

    # Con progreso reciente deja de estar parado; y 0 días lo apaga.
    goals.add_progress("Aprender piano", "Primera clase")
    assert goals.stale_goals() == []
    monkeypatch.setenv("MUSE_GOAL_STALE_DAYS", "0")
    assert goals.stale_goals() == []


# ------------------------------------------------------------------ telegram
def test_comandos_telegram(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_ALLOWED_USER_IDS", "111")
    people.save_person("María", relacion="madre")
    goals.create_goal("Leer 12 libros", proximo_paso="Elegir el primero")
    calls = []

    def api(method, payload):
        calls.append((method, payload))
        return {"ok": True, "result": []}

    bot = TelegramBot("token", agent=object(), api=api)
    for command in ("/identidad", "/personas", "/objetivos"):
        bot.handle_update(
            {
                "update_id": 1,
                "message": {
                    "text": command,
                    "chat": {"id": 111},
                    "from": {"id": 111},
                },
            }
        )
    texts = [p["text"] for m, p in calls if m == "sendMessage"]
    assert "# Muse" in texts[0]
    assert "María" in texts[1]
    assert "Leer 12 libros" in texts[2]
