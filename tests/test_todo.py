"""Tests del comando todo (supervisor) y archivos de despliegue."""

from pathlib import Path

from mi_muse import runall

ROOT = Path(__file__).parent.parent


def test_servicios_segun_configuracion(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    assert runall.services_to_run() == ["vigilar", "scheduler"]
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "token")
    assert runall.services_to_run() == ["telegram", "vigilar", "scheduler"]


class FakeProcess:
    def __init__(self, alive_polls=0):
        self.alive_polls = alive_polls
        self.returncode = 1
        self.terminated = False

    def poll(self):
        if self.alive_polls > 0:
            self.alive_polls -= 1
            return None
        return self.returncode

    def terminate(self):
        self.terminated = True

    def wait(self, timeout=None):
        return self.returncode

    def kill(self):
        pass


def test_supervisor_reinicia_y_para():
    started = []

    def popen(command):
        started.append(command[-1])
        return FakeProcess(alive_polls=0)  # muere al instante

    # Con max_restarts=1: arranca, reinicia una vez y lo deja.
    runall.run_all(
        services=["vigilar"],
        popen=popen,
        sleep=lambda seconds: None,
        max_restarts=1,
    )
    assert started == ["vigilar", "vigilar"]


def test_archivos_de_despliegue():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert 'CMD ["mi-muse", "todo"]' in dockerfile
    assert "/app/data" in dockerfile and "/app/workspace_agente" in dockerfile

    import yaml

    compose = yaml.safe_load(
        (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    )
    service = compose["services"]["mi-muse"]
    assert service["restart"] == "unless-stopped"
    assert service["env_file"] == ".env"
    assert any("/app/data" in v for v in service["volumes"])

    unit = (ROOT / "deploy/systemd/mi-muse.service").read_text(
        encoding="utf-8"
    )
    assert "mi-muse todo" in unit and "Restart=on-failure" in unit
