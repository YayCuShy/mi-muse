"""Tests de la interfaz web local, en puerto efímero y sin red externa."""

import json
import threading
import urllib.request
from types import SimpleNamespace

import pytest

from mi_muse import goals, people
from mi_muse.webui import make_server


class FakeAgent:
    def invoke(self, payload, config):
        if hasattr(payload, "resume"):
            approved = payload.resume["decisions"][0]["type"] == "approve"
            return {
                "messages": [
                    SimpleNamespace(
                        content="Hecho." if approved else "Vale, no lo hago."
                    )
                ]
            }
        text = payload["messages"][0]["content"]
        if "nota" in text:
            interrupt = SimpleNamespace(
                value={
                    "action_requests": [
                        {"name": "guardar_nota", "args": {"titulo": "X"}}
                    ]
                }
            )
            return {"__interrupt__": [interrupt], "messages": []}
        return {"messages": [SimpleNamespace(content="Hola, Javier.")]}


@pytest.fixture()
def server(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    people.save_person("María", relacion="madre")
    goals.create_goal("Leer 12 libros", proximo_paso="Elegir el primero")
    srv = make_server("127.0.0.1", 0, agent=FakeAgent())
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def _get(url):
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.status, response.read().decode("utf-8")


def _post(url, data):
    request = urllib.request.Request(
        url,
        data=json.dumps(data).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def test_pagina_y_paneles(server):
    status, page = _get(server + "/")
    assert status == 200 and "Chat" in page and "Muse" in page
    status, body = _get(server + "/api/estado")
    estado = json.loads(body)
    assert "María" in estado["Personas"]
    assert "Leer 12 libros" in estado["Objetivos"]
    for panel in ("Recuerdos", "Tareas", "Ideas", "Actividad"):
        assert panel in estado


def test_chat_y_aprobacion(server):
    assert _post(server + "/api/chat", {"mensaje": "Hola"}) == {
        "respuesta": "Hola, Javier."
    }
    pending = _post(server + "/api/chat", {"mensaje": "Guarda una nota"})
    assert pending["aprobacion"]["acciones"][0]["nombre"] == "guardar_nota"
    assert _post(server + "/api/aprobar", {"aprobado": True}) == {
        "respuesta": "Hecho."
    }
    # Y rechazando:
    _post(server + "/api/chat", {"mensaje": "Guarda otra nota"})
    assert _post(server + "/api/aprobar", {"aprobado": False}) == {
        "respuesta": "Vale, no lo hago."
    }
