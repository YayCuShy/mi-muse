"""Tests de las herramientas, sin llamar a ningún LLM."""

from mi_muse.tools import guardar_nota, leer_nota, listar_notas


def test_guardar_listar_y_leer_nota(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_NOTES_DIR", str(tmp_path))

    result = guardar_nota.invoke(
        {"titulo": "Ideas para el finde", "contenido": "Probar LangGraph."}
    )

    assert "ideas-para-el-finde.md" in result
    assert "ideas-para-el-finde.md" in listar_notas.invoke({})
    assert "Probar LangGraph." in leer_nota.invoke(
        {"nombre": "ideas-para-el-finde.md"}
    )


def test_no_sobrescribe_notas(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_NOTES_DIR", str(tmp_path))

    guardar_nota.invoke({"titulo": "Idea", "contenido": "Primera."})
    result = guardar_nota.invoke({"titulo": "Idea", "contenido": "Segunda."})

    assert "idea-2.md" in result


def test_leer_nota_no_sale_de_la_carpeta(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_NOTES_DIR", str(tmp_path))

    assert "No existe" in leer_nota.invoke({"nombre": "../secreto.md"})
