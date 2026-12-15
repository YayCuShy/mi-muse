"""Tests de skills, búsqueda de conversaciones y perfil."""

from mi_muse import memory, skills


def test_skills_guardar_listar_leer(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_SKILLS_DIR", str(tmp_path / "skills"))
    skills.guardar_skill.invoke(
        {
            "nombre": "Resumen semanal",
            "descripcion": "Cómo preparar el resumen de la semana",
            "pasos": "1. Mira el calendario.\n2. Resume en 5 puntos.",
        }
    )
    assert "resumen-semanal" in skills.listar_skills.invoke({})
    skill_file = tmp_path / "skills" / "resumen-semanal" / "SKILL.md"
    text = skill_file.read_text(encoding="utf-8")
    assert "name: resumen-semanal" in text
    assert "description:" in text and "5 puntos" in text
    skills.borrar_skill.invoke({"nombre": "resumen-semanal"})
    assert skills.list_skills() == []


def test_buscar_conversaciones(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    memory.record_exchange(
        "javier", "¿Qué KVM compro para los monitores?", "El de emulación EDID."
    )
    memory.record_exchange("javier", "Otra cosa", "Vale.")
    results = memory.search_conversations("KVM monitores")
    assert results and "EDID" in results[0]["texto"] or any(
        "KVM" in r["texto"] for r in results
    )
    assert "KVM" in memory.buscar_conversaciones.invoke({"consulta": "KVM"})


def test_perfil(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_PROFILE_PATH", str(tmp_path / "perfil.md"))
    assert memory.read_profile() == ""
    memory.actualizar_perfil.invoke(
        {"contenido_markdown": "# Javier\n\n- Sabe Python."}
    )
    assert "Python" in memory.leer_perfil.invoke({})
    assert "Perfil de Javier" in memory.profile_block()
