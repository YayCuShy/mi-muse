"""Tests de reglas de eventos personalizables, sin red."""

from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from mi_muse import proactive, rules

TZ = ZoneInfo("Europe/Madrid")
NOW = datetime(2026, 12, 16, 10, 0, tzinfo=TZ)

RSS = """<?xml version="1.0"?>
<rss version="2.0"><channel><title>Blog</title>
<item><title>Primera entrada</title><link>https://ejemplo.com/1</link>
<guid>entrada-1</guid></item>
<item><title>Segunda entrada</title><link>https://ejemplo.com/2</link>
<guid>entrada-2</guid></item>
</channel></rss>"""


@pytest.fixture(autouse=True)
def entorno(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MUSE_DB_PATH", str(tmp_path / "muse.db"))
    monkeypatch.setenv("MUSE_RULES_FILE", str(tmp_path / "reglas.yaml"))
    rules._printed_errors.clear()


def _write_rules(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "reglas.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_parseo_e_invalida_ignorada(tmp_path):
    path = _write_rules(
        tmp_path,
        """
reglas:
  - nombre: Blog
    tipo: rss
    url: https://ejemplo.com/feed.xml
    intervalo_minutos: 60
  - nombre: Rota
    tipo: inventado
  - tipo: rss
    url: https://ejemplo.com/otro.xml
  - nombre: Sin url
    tipo: url_cambia
  - nombre: Apagada
    tipo: archivo
    carpeta: ~/Descargas
    activa: false
""",
    )
    loaded, errors = rules.load_rules(path)
    assert [r["nombre"] for r in loaded] == ["Blog", "Apagada"]
    assert loaded[0]["activa"] is True and loaded[0]["intervalo_minutos"] == 60
    assert loaded[1]["activa"] is False
    assert len(errors) == 3
    assert "Blog · rss · activa, cada 60 min" in rules.format_rules()
    assert "ignorada" in rules.format_rules()


def test_url_cambia_con_fetch_falso(tmp_path):
    _write_rules(
        tmp_path,
        """
reglas:
  - nombre: Entradas
    tipo: url_cambia
    url: https://ejemplo.com/concierto
    contiene: "Comprar entradas"
""",
    )
    pages = iter(
        [
            "Próximamente, entradas a la venta pronto.",
            "Ya puedes: Comprar entradas aquí.",
            "Ya puedes: Comprar entradas aquí.",
        ]
    )
    sent = []
    fetcher = lambda url: next(pages)  # noqa: E731
    # Primera lectura: línea base silenciosa.
    assert rules.check_rules(sent.append, now=NOW, fetcher=fetcher) == 0
    # Aparece el texto: avisa.
    assert rules.check_rules(sent.append, now=NOW, fetcher=fetcher) == 1
    assert "Entradas" in sent[0] and "Comprar entradas" in sent[0]
    # Sin cambios: no repite.
    assert rules.check_rules(sent.append, now=NOW, fetcher=fetcher) == 0


def test_url_cambia_cualquier_cambio(tmp_path):
    _write_rules(
        tmp_path,
        """
reglas:
  - nombre: Precio
    tipo: url_cambia
    url: https://ejemplo.com/producto
""",
    )
    pages = iter(["Precio: 100", "Precio: 90", "Precio: 90"])
    sent = []
    fetcher = lambda url: next(pages)  # noqa: E731
    assert rules.check_rules(sent.append, now=NOW, fetcher=fetcher) == 0
    assert rules.check_rules(sent.append, now=NOW, fetcher=fetcher) == 1
    assert "ha cambiado" in sent[0]
    assert rules.check_rules(sent.append, now=NOW, fetcher=fetcher) == 0


def test_rss_entradas_nuevas_sin_duplicados(tmp_path):
    _write_rules(
        tmp_path,
        """
reglas:
  - nombre: Blog
    tipo: rss
    url: https://ejemplo.com/feed.xml
""",
    )
    sent = []
    fetcher = lambda url: RSS  # noqa: E731
    assert rules.check_rules(sent.append, now=NOW, fetcher=fetcher) == 2
    # Cuentan para el límite diario del día inyectado, no del real.
    assert proactive.sent_today(NOW) == 2
    assert any("Primera entrada" in text for text in sent)
    # Deduplicación por guid: segunda pasada, nada nuevo.
    assert rules.check_rules(sent.append, now=NOW, fetcher=fetcher) == 0
    assert len(sent) == 2


def test_archivo_con_patron_e_intervalo(tmp_path):
    folder = tmp_path / "descargas"
    folder.mkdir()
    (folder / "factura-enero.pdf").write_text("x", encoding="utf-8")
    (folder / "foto.jpg").write_text("x", encoding="utf-8")
    _write_rules(
        tmp_path,
        f"""
reglas:
  - nombre: Facturas
    tipo: archivo
    carpeta: {folder}
    patron: "factura*.pdf"
    intervalo_minutos: 60
""",
    )
    sent = []
    assert rules.check_rules(sent.append, now=NOW) == 1
    assert "factura-enero.pdf" in sent[0]
    # Dentro del intervalo no se reevalúa, aunque llegue otro archivo.
    (folder / "factura-febrero.pdf").write_text("x", encoding="utf-8")
    assert rules.check_rules(sent.append, now=NOW + timedelta(minutes=5)) == 0
    # Pasado el intervalo, avisa del nuevo sin repetir el anterior.
    assert rules.check_rules(sent.append, now=NOW + timedelta(minutes=61)) == 1
    assert "factura-febrero.pdf" in sent[-1]


def test_regla_que_falla_no_tumba_el_resto(tmp_path):
    folder = tmp_path / "descargas"
    folder.mkdir()
    (folder / "nota.txt").write_text("x", encoding="utf-8")
    _write_rules(
        tmp_path,
        f"""
reglas:
  - nombre: Caída
    tipo: rss
    url: https://ejemplo.com/feed.xml
  - nombre: Notas
    tipo: archivo
    carpeta: {folder}
    patron: "*.txt"
""",
    )

    def fetcher(url):
        raise RuntimeError("sin red")

    sent = []
    assert rules.check_rules(sent.append, now=NOW, fetcher=fetcher) == 1
    assert "nota.txt" in sent[0]


def test_plantilla_del_repo_es_valida():
    template = Path(__file__).parent.parent / "reglas.example.yaml"
    loaded, errors = rules.load_rules(template)
    assert errors == []
    assert {r["tipo"] for r in loaded} == rules.RULE_TYPES
