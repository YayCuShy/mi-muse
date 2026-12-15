"""Tests v0.3: recurrentes, memoria semántica, escritura aprobada."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from mi_muse import memory
from mi_muse.browser import _friendly_error, _proxy_config, navegador_abrir
from mi_muse.connectors import build_event_ics, crear_evento, enviar_correo, parse_ics

TZ = ZoneInfo("Europe/Madrid")


@pytest.fixture(autouse=True)
def db_temporal(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    monkeypatch.chdir(tmp_path)
    for var in (
        "CALDAV_CALENDAR_URL",
        "CALDAV_USER",
        "CALDAV_PASSWORD",
        "SMTP_HOST",
        "SMTP_USER",
        "SMTP_PASSWORD",
    ):
        monkeypatch.delenv(var, raising=False)


def test_calendario_recurrente_con_excepcion():
    ics = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//test//ES
BEGIN:VEVENT
UID:semanal
DTSTART;TZID=Europe/Madrid:20261214T100000
DTEND;TZID=Europe/Madrid:20261214T110000
RRULE:FREQ=WEEKLY;COUNT=4
EXDATE;TZID=Europe/Madrid:20261228T100000
SUMMARY:Reunión semanal
END:VEVENT
END:VCALENDAR
"""
    now = datetime(2026, 12, 15, 12, 0, tzinfo=TZ)
    events = parse_ics(ics, days=30, now=now)
    # 21/12 y 04/01; el 28/12 está excluido por EXDATE.
    assert len(events) == 2
    assert "21/12" in events[0] and "04/01" in events[1]


def test_memoria_semantica(monkeypatch):
    vectors = {
        "Le gusta el café solo por la mañana": [1.0, 0.0],
        "Tiene una RX 6700 XT": [0.0, 1.0],
        "qué desayuna": [0.95, 0.05],
    }
    monkeypatch.setattr(memory, "embed_text", lambda text: vectors.get(text))
    memory.add_memory("Le gusta el café solo por la mañana")
    memory.add_memory("Tiene una RX 6700 XT")
    results = memory.search_memories("qué desayuna")
    assert results and "café" in results[0]["texto"]


def test_evento_ics_y_sin_configurar():
    inicio = datetime(2026, 12, 16, 10, 0, tzinfo=TZ)
    uid, ics = build_event_ics("Prueba", inicio, inicio + timedelta(hours=1))
    assert uid in ics and "SUMMARY:Prueba" in ics
    assert "no configurada" in crear_evento.invoke(
        {"titulo": "X", "inicio_iso": "2026-12-16T10:00:00"}
    )
    assert "no configurado" in enviar_correo.invoke(
        {"destinatario": "a@example.com", "asunto": "Hola", "cuerpo": "Texto"}
    )


def test_navegador_bloquea_local():
    assert "no permitida" in navegador_abrir.invoke(
        {"url": "http://localhost:11434/"}
    )


def test_navegador_sin_chromium_da_instruccion_clara():
    error = RuntimeError(
        "BrowserType.launch_persistent_context: Executable doesn't exist at "
        "/home/x/.cache/ms-playwright/chromium_headless_shell-1259/chrome"
    )
    mensaje = _friendly_error("abrir", error)
    assert "playwright install chromium" in mensaje
    assert "/home/x" not in mensaje


def test_navegador_proxy_y_error_red(monkeypatch):
    monkeypatch.setenv("MUSE_BROWSER_PROXY", "http://usuario:clave@proxy.local:8080")
    config = _proxy_config()
    assert config == {
        "server": "http://proxy.local:8080",
        "username": "usuario",
        "password": "clave",
    }
    message = _friendly_error("abrir", Exception("net::ERR_TUNNEL_CONNECTION_FAILED"))
    assert "MUSE_BROWSER_PROXY" in message
