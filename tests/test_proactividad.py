"""Tests de la capa de proactividad: briefing e ideas, sin red."""

from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from mi_muse import goals, people, proactive, watcher
from mi_muse.documents import index_file
from mi_muse.scheduler import add_task
from mi_muse.telegram import TelegramBot

TZ = ZoneInfo("Europe/Madrid")
MORNING = datetime(2026, 12, 16, 9, 0, tzinfo=TZ)  # miércoles


@pytest.fixture(autouse=True)
def entorno(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    monkeypatch.setenv("MUSE_EMBED_MODEL", "off")
    for var in (
        "MUSE_PROACTIVE",
        "MUSE_QUIET_HOURS",
        "MUSE_PROACTIVE_PREFS",
        "MUSE_PROACTIVE_MAX_PER_DAY",
        "MUSE_BRIEFING_TIME",
        "MUSE_IDEAS_INTERVAL_HOURS",
        "CALENDAR_ICS_URLS",
        "IMAP_HOST",
        "IMAP_USER",
        "TELEGRAM_BOT_TOKEN",
        "MUSE_WEBHOOK_URL",
    ):
        monkeypatch.delenv(var, raising=False)


class FakeAgent:
    def invoke(self, payload, config):
        assert "propuesta" in payload["messages"][0]["content"]
        return {
            "messages": [
                SimpleNamespace(
                    content=(
                        "Reserva la cena de cumpleaños de María\n"
                        "Su cumpleaños es en dos días y le gustan las "
                        "plantas. Primer paso: elige restaurante hoy."
                    )
                )
            ]
        }


def test_briefing_compone_secciones(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "MUSE_PROACTIVE_PREFS", "nada de trabajo los fines de semana"
    )
    people.save_person("María", relacion="madre", cumpleanos="12-18")
    goals.create_goal(
        "Correr una media maratón", proximo_paso="Salir 5 km el sábado"
    )
    add_task("Resumen semanal", "0 9 * * 1", "Resume la semana")
    doc = tmp_path / "contrato.txt"
    doc.write_text("Contrato de alquiler.", encoding="utf-8")
    index_file(doc)

    text = proactive.compose_briefing(now=MORNING)
    assert "Briefing de Muse — miércoles 16 de diciembre" in text
    assert "nada de trabajo" in text  # preferencias inyectadas
    assert "🎂 María: en 2 días" in text
    assert "media maratón" in text and "Salir 5 km" in text
    assert "Resumen semanal" in text
    assert "contrato.txt" in text


def test_briefing_no_duplica_en_el_dia(monkeypatch):
    monkeypatch.setenv("MUSE_QUIET_HOURS", "off")
    sent = []
    # Antes de su hora (08:00) no sale.
    early = datetime(2026, 12, 16, 7, 0, tzinfo=TZ)
    assert proactive.check_briefing(sent.append, now=early) == 0
    assert proactive.check_briefing(sent.append, now=MORNING) == 1
    assert "Briefing" in sent[0]
    # Segunda pasada el mismo día: sin duplicados.
    assert proactive.check_briefing(sent.append, now=MORNING) == 0
    assert len(sent) == 1


def test_silencio_y_apagado(monkeypatch):
    night = datetime(2026, 12, 16, 23, 30, tzinfo=TZ)
    assert proactive.in_quiet_hours(night)  # 23:00-08:00 por defecto
    assert not proactive.can_notify(night)
    assert proactive.can_notify(night, urgent=True)  # evento inminente
    sent = []
    assert proactive.check_briefing(sent.append, now=night) == 0
    # No quedó marcado: al salir del silencio sí se envía.
    monkeypatch.setenv("MUSE_QUIET_HOURS", "off")
    assert proactive.check_briefing(sent.append, now=night) == 1

    monkeypatch.setenv("MUSE_PROACTIVE", "0")
    assert not proactive.can_notify(MORNING)
    assert proactive.check_briefing(sent.append, now=MORNING) == 0
    assert proactive.check_ideas(sent.append, now=MORNING, agent=FakeAgent()) == 0


def test_limite_diario(monkeypatch):
    monkeypatch.setenv("MUSE_QUIET_HOURS", "off")
    monkeypatch.setenv("MUSE_PROACTIVE_MAX_PER_DAY", "1")
    sent = []
    assert proactive.check_briefing(sent.append, now=MORNING) == 1
    assert proactive.sent_today(MORNING) == 1
    assert not proactive.can_notify(MORNING)
    # Con el límite alcanzado no se generan ni envían ideas.
    assert proactive.check_ideas(sent.append, now=MORNING, agent=FakeAgent()) == 0
    assert proactive.list_ideas("todas") == []


def test_ideas_crud_y_estados(monkeypatch):
    monkeypatch.setenv("MUSE_QUIET_HOURS", "off")
    sent = []
    assert proactive.check_ideas(sent.append, now=MORNING, agent=FakeAgent()) == 1
    assert "💡 Idea para ti" in sent[0] and "/idea_aceptar 1" in sent[0]
    # Dentro del intervalo (24 h) no genera otra.
    assert proactive.check_ideas(sent.append, now=MORNING, agent=FakeAgent()) == 0

    pending = proactive.list_ideas()
    assert len(pending) == 1 and pending[0]["estado"] == "pendiente"
    assert "Reserva la cena" in proactive.format_ideas(pending)

    accepted = proactive.accept_idea(pending[0]["id"])
    assert "aceptada" in accepted and "No ejecuto nada" in accepted
    assert proactive.list_ideas() == []
    assert len(proactive.list_ideas("aceptada")) == 1

    other = proactive.save_idea("Otra idea", "Detalle")
    assert "descartada" in proactive.discard_idea(other["id"])
    assert len(proactive.list_ideas("descartada")) == 1
    assert "No existe" in proactive.accept_idea(999)

    # Intervalo a 0 = apagado.
    monkeypatch.setenv("MUSE_IDEAS_INTERVAL_HOURS", "0")
    assert proactive.check_ideas(sent.append, now=MORNING, agent=FakeAgent()) == 0


def test_watcher_incluye_briefing_e_ideas():
    names = [check.__name__ for check in watcher.CHECKS]
    assert "check_briefing" in names and "check_ideas" in names


def test_comandos_telegram_briefing_e_ideas(monkeypatch):
    monkeypatch.setenv("TELEGRAM_ALLOWED_USER_IDS", "111")
    idea = proactive.save_idea("Plan de sábado", "Mercado y paseo")
    calls = []

    def api(method, payload):
        calls.append((method, payload))
        return {"ok": True, "result": []}

    bot = TelegramBot("token", agent=object(), api=api)
    for command in ("/briefing", "/ideas", f"/idea_aceptar {idea['id']}"):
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
    assert "Briefing de Muse" in texts[0]
    assert "Plan de sábado" in texts[1]
    assert "aceptada" in texts[2]
    assert proactive.list_ideas("aceptada")[0]["id"] == idea["id"]
