"""Tests de Google OAuth con servicios falsos, sin red ni cuenta."""

import base64

from mi_muse import google_tools as g


def test_evento_y_formato():
    body = g.build_event_body(
        "Reunión", "2026-12-16T10:00:00", 90, invitados="ana@example.com"
    )
    assert body["end"]["dateTime"].startswith("2026-12-16T11:30")
    assert body["attendees"] == [{"email": "ana@example.com"}]
    text = g.format_events(
        [{"id": "e1", "summary": "Reunión", "start": {"dateTime": "2026-12-16T10:00"}}]
    )
    assert "Reunión" in text and "e1" in text


def test_gmail_cuerpo_y_raw():
    payload = {
        "mimeType": "multipart/alternative",
        "parts": [
            {
                "mimeType": "text/plain",
                "body": {
                    "data": base64.urlsafe_b64encode("Hola Javier".encode()).decode()
                },
            }
        ],
    }
    assert g.extract_body(payload) == "Hola Javier"
    raw = base64.urlsafe_b64decode(g._raw_message("a@example.com", "Asunto", "Texto"))
    assert b"Subject: Asunto" in raw and b"Texto" in raw


class _Execute:
    def __init__(self, value):
        self.value = value

    def execute(self):
        return self.value


class FakeGmail:
    def users(self):
        return self

    def messages(self):
        return self

    def list(self, **kwargs):
        assert kwargs["q"] == "factura"
        return _Execute({"messages": [{"id": "m1"}]})

    def get(self, **kwargs):
        return _Execute(
            {
                "id": "m1",
                "snippet": "Tu factura",
                "payload": {
                    "headers": [
                        {"name": "From", "value": "luz@example.com"},
                        {"name": "Subject", "value": "Factura"},
                    ]
                },
            }
        )


def test_gmail_buscar_con_servicio_falso(monkeypatch):
    monkeypatch.setattr(g, "get_service", lambda name, version: FakeGmail())
    result = g.gmail_buscar.invoke({"consulta": "factura"})
    assert "Factura" in result and "m1" in result


def test_sin_autorizar_error_claro(monkeypatch, tmp_path):
    monkeypatch.setenv("GOOGLE_TOKEN_PATH", str(tmp_path / "token.json"))
    g._services.clear()
    result = g.google_eventos.invoke({"dias": 7})
    assert "google-auth" in result
