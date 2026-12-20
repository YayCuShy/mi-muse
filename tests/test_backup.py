"""Tests de copia de seguridad y restauración, ida y vuelta."""

import zipfile

import pytest

from mi_muse import backup, people


@pytest.fixture(autouse=True)
def entorno(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "data" / "muse.db"))


def _seed(tmp_path):
    people.save_person("María", relacion="madre", cumpleanos="03-14")
    (tmp_path / "workspace_agente").mkdir(exist_ok=True)
    (tmp_path / "workspace_agente" / "soul.md").write_text(
        "# Muse\nSoy tu Muse.", encoding="utf-8"
    )
    (tmp_path / "workspace_agente" / "perfil.md").write_text(
        "# Javier", encoding="utf-8"
    )
    skill = tmp_path / "workspace_agente" / "skills" / "resumen"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: resumen\ndescription: Resumir\n---\nPasos.",
        encoding="utf-8",
    )
    (tmp_path / "reglas.yaml").write_text("reglas: []\n", encoding="utf-8")
    (tmp_path / ".env").write_text("OPENAI_API_KEY=secreto\n", encoding="utf-8")


def test_backup_sin_secretos_y_restaurar(tmp_path):
    _seed(tmp_path)
    archive = backup.create_backup(tmp_path / "copia.zip", root=tmp_path)
    names = backup.list_backup(archive)
    assert "data/muse.db" in names
    assert "workspace_agente/soul.md" in names
    assert "workspace_agente/skills/resumen/SKILL.md" in names
    assert "reglas.yaml" in names
    assert ".env" not in names  # sin secretos por defecto

    # Borra los datos y restaura: ida y vuelta comparando.
    people.delete_person("María")
    (tmp_path / "workspace_agente" / "soul.md").unlink()
    restored = backup.restore_backup(archive, root=tmp_path)
    assert "data/muse.db" in restored
    assert people.search_people("María")[0]["relacion"] == "madre"
    assert "Soy tu Muse" in (
        tmp_path / "workspace_agente" / "soul.md"
    ).read_text(encoding="utf-8")


def test_backup_con_secretos_solo_si_se_pide(tmp_path):
    _seed(tmp_path)
    archive = backup.create_backup(
        tmp_path / "copia.zip", include_secrets=True, root=tmp_path
    )
    assert ".env" in backup.list_backup(archive)


def test_restaurar_rechaza_rutas_fuera(tmp_path):
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as archive:
        archive.writestr("../fuera.txt", "mal")
    with pytest.raises(ValueError):
        backup.restore_backup(evil, root=tmp_path)
    assert not (tmp_path.parent / "fuera.txt").exists()


def test_restaurar_con_wal_abierto(tmp_path):
    # El checkpointer del agente deja la BD en modo WAL con la
    # conexión abierta; restaurar debe descartar el -wal antiguo.
    import sqlite3

    _seed(tmp_path)
    conn = sqlite3.connect(tmp_path / "data" / "muse.db")
    conn.execute("PRAGMA journal_mode=WAL")
    archive = backup.create_backup(tmp_path / "copia.zip", root=tmp_path)
    people.delete_person("María")
    backup.restore_backup(archive, root=tmp_path)
    assert people.search_people("María")[0]["relacion"] == "madre"
    conn.close()
