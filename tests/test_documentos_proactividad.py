"""Tests de documentos y proactividad, sin red."""

from mi_muse import documents, watcher


def test_indexar_y_buscar_documentos(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    monkeypatch.setenv("MUSE_EMBED_MODEL", "off")
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "factura.txt").write_text(
        "La factura de la luz de noviembre es de 84 euros.", encoding="utf-8"
    )
    (docs / "notas.md").write_text("# Ideas\nComprar un KVM con EDID.", encoding="utf-8")

    result = documents.indexar_documentos.invoke({"ruta": str(docs)})
    assert "2 nuevos" in result
    # Reindexar sin cambios no duplica.
    assert "2 sin cambios" in documents.indexar_documentos.invoke(
        {"ruta": str(docs)}
    )
    found = documents.buscar_documentos.invoke({"consulta": "factura luz noviembre"})
    assert "84 euros" in found and "factura.txt" in found
    assert "factura.txt" in documents.listar_documentos.invoke({})


def test_avisos_sin_duplicados(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    sent = []
    assert watcher._emit("clave-1", "Hola", sent.append)
    assert not watcher._emit("clave-1", "Hola otra vez", sent.append)
    assert sent == ["Hola"]


def test_vigilar_carpeta_e_indexa(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    monkeypatch.setenv("MUSE_EMBED_MODEL", "off")
    folder = tmp_path / "descargas"
    folder.mkdir()
    (folder / "contrato.txt").write_text("Contrato de alquiler.", encoding="utf-8")
    monkeypatch.setenv("MUSE_WATCH_DIRS", str(folder))
    sent = []
    assert watcher.check_folders(sent.append) == 1
    assert "contrato.txt" in sent[0] and "indexado" in sent[0]
    # Segunda pasada: sin duplicados.
    assert watcher.check_folders(sent.append) == 0
    assert documents.search_documents("contrato alquiler")
