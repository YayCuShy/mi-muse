"""Hablar con tus documentos: índice local con búsqueda híbrida.

Indexa carpetas que tú elijas (MUSE_DOCS_DIRS o `mi-muse indexar
<ruta>`): txt, md, pdf, docx, csv y código. El texto se trocea, se
guarda en SQLite con embeddings locales si están disponibles y se
busca por significado + palabras. Cada resultado cita archivo y
fragmento para que el agente responda con fuente, no de memoria.

Nada sale de tu máquina salvo que uses embeddings por API.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from langchain.tools import tool

from mi_muse.memory import _cosine, _normalize, connect, embed_text

EXTENSIONS = {
    ".txt", ".md", ".markdown", ".pdf", ".docx", ".csv", ".json",
    ".py", ".js", ".ts", ".java", ".html", ".css", ".xml", ".yaml", ".yml",
}
MAX_FILE_BYTES = 20 * 1024 * 1024
CHUNK_CHARS = 1200
CHUNK_OVERLAP = 200


def _ensure(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS documentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ruta TEXT NOT NULL UNIQUE,
            hash TEXT NOT NULL,
            modificado TEXT NOT NULL,
            indexado TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS fragmentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            documento_id INTEGER NOT NULL REFERENCES documentos(id),
            orden INTEGER NOT NULL,
            texto TEXT NOT NULL,
            embedding TEXT
        )
        """
    )


def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            raise RuntimeError(
                'Para PDF instala el extra: pip install -e ".[documentos]"'
            ) from None
        reader = PdfReader(str(path))
        return "\n\n".join(
            f"[página {i + 1}]\n{page.extract_text() or ''}"
            for i, page in enumerate(reader.pages)
        )
    if suffix == ".docx":
        try:
            import docx
        except ImportError:
            raise RuntimeError(
                'Para DOCX instala el extra: pip install -e ".[documentos]"'
            ) from None
        document = docx.Document(str(path))
        return "\n".join(paragraph.text for paragraph in document.paragraphs)
    return path.read_text(encoding="utf-8", errors="replace")


def chunk_text(text: str) -> list[str]:
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = min(len(text), start + CHUNK_CHARS)
        if end < len(text):
            boundary = text.rfind("\n", start + CHUNK_CHARS // 2, end)
            if boundary > start:
                end = boundary
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(start + 1, end - CHUNK_OVERLAP)
    return [chunk for chunk in chunks if chunk]


def _now() -> str:
    return datetime.now(ZoneInfo("Europe/Madrid")).isoformat(timespec="seconds")


def index_file(path: Path, conn: sqlite3.Connection | None = None) -> str:
    """Indexa un archivo. Devuelve 'nuevo', 'actualizado' o 'sin cambios'."""
    path = path.expanduser().resolve()
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    own_conn = conn is None
    conn = conn or connect()
    try:
        _ensure(conn)
        existing = conn.execute(
            "SELECT id, hash FROM documentos WHERE ruta = ?", (str(path),)
        ).fetchone()
        if existing and existing["hash"] == digest:
            return "sin cambios"
        text = extract_text(path)
        chunks = chunk_text(text)
        if existing:
            conn.execute(
                "DELETE FROM fragmentos WHERE documento_id = ?", (existing["id"],)
            )
            conn.execute(
                "UPDATE documentos SET hash = ?, modificado = ?, indexado = ? "
                "WHERE id = ?",
                (digest, _now(), _now(), existing["id"]),
            )
            doc_id, status = existing["id"], "actualizado"
        else:
            cursor = conn.execute(
                "INSERT INTO documentos (ruta, hash, modificado, indexado) "
                "VALUES (?, ?, ?, ?)",
                (str(path), digest, _now(), _now()),
            )
            doc_id, status = cursor.lastrowid, "nuevo"
        for order, chunk in enumerate(chunks):
            vector = embed_text(chunk)
            conn.execute(
                "INSERT INTO fragmentos (documento_id, orden, texto, embedding) "
                "VALUES (?, ?, ?, ?)",
                (doc_id, order, chunk, json.dumps(vector) if vector else None),
            )
        conn.commit()
        return status
    finally:
        if own_conn:
            conn.close()


def configured_dirs() -> list[Path]:
    configured = os.getenv("MUSE_DOCS_DIRS", "")
    return [
        Path(part).expanduser()
        for part in re.split(r"[;:]", configured)
        if part.strip()
    ]


def index_paths(paths: list[Path]) -> dict:
    counts = {"nuevo": 0, "actualizado": 0, "sin cambios": 0, "errores": 0}
    conn = connect()
    try:
        _ensure(conn)
        for base in paths:
            base = base.expanduser()
            files = [base] if base.is_file() else sorted(base.rglob("*"))
            for path in files:
                if (
                    not path.is_file()
                    or path.suffix.lower() not in EXTENSIONS
                    or path.stat().st_size > MAX_FILE_BYTES
                    or any(part.startswith(".") for part in path.parts)
                ):
                    continue
                try:
                    counts[index_file(path, conn)] += 1
                except Exception:
                    counts["errores"] += 1
        return counts
    finally:
        conn.close()


def search_documents(query: str, limit: int = 8) -> list[dict]:
    terms = [t for t in _normalize(query).split() if len(t) > 2]
    conn = connect()
    try:
        _ensure(conn)
        rows = conn.execute(
            "SELECT d.ruta, f.orden, f.texto, f.embedding FROM fragmentos f "
            "JOIN documentos d ON d.id = f.documento_id"
        ).fetchall()
    finally:
        conn.close()
    query_vector = embed_text(query)
    scored = []
    for row in rows:
        norm = _normalize(row["texto"] + " " + Path(row["ruta"]).name)
        keyword = (
            sum(1 for term in terms if term in norm) / len(terms) if terms else 0
        )
        semantic = 0.0
        if query_vector and row["embedding"]:
            try:
                semantic = max(
                    0.0, _cosine(query_vector, json.loads(row["embedding"]))
                )
            except (ValueError, TypeError):
                pass
        score = max(keyword, semantic)
        if score >= 0.25:
            scored.append((score, dict(row)))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [row for _, row in scored[:limit]]


def list_documents() -> list[dict]:
    conn = connect()
    try:
        _ensure(conn)
        rows = conn.execute(
            "SELECT d.ruta, d.indexado, COUNT(f.id) AS fragmentos "
            "FROM documentos d LEFT JOIN fragmentos f ON f.documento_id = d.id "
            "GROUP BY d.id ORDER BY d.ruta"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


@tool
def indexar_documentos(ruta: str = "") -> str:
    """Indexa una carpeta o archivo para poder preguntar sobre él.

    Pide aprobación. Sin ruta usa MUSE_DOCS_DIRS de .env.
    """
    paths = [Path(ruta)] if ruta else configured_dirs()
    if not paths:
        return (
            "No hay carpetas configuradas. Pon MUSE_DOCS_DIRS en .env "
            "o dime una ruta concreta."
        )
    counts = index_paths(paths)
    return (
        f"Indexación terminada: {counts['nuevo']} nuevos, "
        f"{counts['actualizado']} actualizados, "
        f"{counts['sin cambios']} sin cambios, {counts['errores']} errores."
    )


@tool
def buscar_documentos(consulta: str) -> str:
    """Busca en los documentos indexados de Javier, con citas.

    Úsalo para responder sobre sus archivos: cita siempre el archivo
    y el fragmento del que sale cada dato.
    """
    results = search_documents(consulta)
    if not results:
        return (
            "No encontré nada en los documentos indexados. "
            "Puede que falte indexar la carpeta con indexar_documentos."
        )
    return "\n\n".join(
        f"[{Path(r['ruta']).name} · fragmento {r['orden'] + 1} · {r['ruta']}]\n"
        f"{r['texto'][:900]}"
        for r in results
    )


@tool
def listar_documentos() -> str:
    """Lista los documentos indexados y sus fragmentos."""
    documents = list_documents()
    if not documents:
        return "No hay documentos indexados todavía."
    return "\n".join(
        f"- {d['ruta']} ({d['fragmentos']} fragmentos)" for d in documents
    )


DOCUMENT_TOOLS = [indexar_documentos, buscar_documentos, listar_documentos]
DOCUMENT_WRITE_TOOLS = ["indexar_documentos"]
