"""Memoria larga persistente.

Dos capas, ambas en un SQLite local (data/muse.db por defecto):
- El checkpointer de LangGraph guarda las conversaciones por thread_id.
- La tabla `recuerdos` guarda hechos duraderos sobre Javier
  (preferencias, datos, decisiones), entre conversaciones.

La búsqueda es híbrida: semántica con embeddings si hay un modelo
configurado (MUSE_EMBED_MODEL) y por palabras como respaldo. Sigue
siendo explícita y auditable: Javier puede verla y borrarla con
/recuerdos y /olvida <id> en la CLI.
"""

from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import unicodedata
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from langchain.tools import tool


def db_path() -> Path:
    configured = os.getenv("MUSE_DB_PATH")
    path = Path(configured).expanduser() if configured else Path.cwd() / "data" / "muse.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS recuerdos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            texto TEXT NOT NULL,
            texto_norm TEXT NOT NULL UNIQUE,
            categoria TEXT NOT NULL DEFAULT 'general',
            creado TEXT NOT NULL,
            actualizado TEXT NOT NULL
        )
        """
    )
    columns = {row[1] for row in conn.execute("PRAGMA table_info(recuerdos)")}
    if "embedding" not in columns:
        conn.execute("ALTER TABLE recuerdos ADD COLUMN embedding TEXT")
    conn.commit()
    return conn


def embed_text(text: str) -> list[float] | None:
    """Embedding con Ollama local u OpenAI, según MUSE_EMBED_MODEL.

    Formatos: 'ollama:nomic-embed-text' (por defecto, local) u
    'openai:text-embedding-3-small'. Devuelve None si no está
    disponible; la memoria sigue funcionando por palabras.
    """
    configured = os.getenv("MUSE_EMBED_MODEL", "ollama:nomic-embed-text")
    if configured.lower() in {"", "none", "off"}:
        return None
    try:
        import httpx

        if configured.startswith("ollama:"):
            base = os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
            with httpx.Client(trust_env=False, timeout=30) as client:
                response = client.post(
                    f"{base}/api/embed",
                    json={
                        "model": configured.removeprefix("ollama:"),
                        "input": text,
                    },
                )
            response.raise_for_status()
            return response.json()["embeddings"][0]
        if configured.startswith("openai:"):
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                return None
            response = httpx.post(
                "https://api.openai.com/v1/embeddings",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": configured.removeprefix("openai:"),
                    "input": text,
                },
                timeout=30,
            )
            response.raise_for_status()
            return response.json()["data"][0]["embedding"]
    except Exception:
        return None
    return None


def _cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def reindex_memories() -> int:
    """Calcula embeddings para recuerdos que no lo tengan. Devuelve cuántos."""
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT id, texto FROM recuerdos WHERE embedding IS NULL"
        ).fetchall()
        done = 0
        for row in rows:
            vector = embed_text(row["texto"])
            if vector is None:
                break
            conn.execute(
                "UPDATE recuerdos SET embedding = ? WHERE id = ?",
                (json.dumps(vector), row["id"]),
            )
            done += 1
        conn.commit()
        return done
    finally:
        conn.close()


def _normalize(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.lower())
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", ascii_text).strip()


def _now() -> str:
    return datetime.now(ZoneInfo("Europe/Madrid")).isoformat(timespec="seconds")


def add_memory(texto: str, categoria: str = "general") -> tuple[int, bool]:
    """Guarda un recuerdo. Devuelve (id, es_nuevo). Deduplica por texto."""
    texto = texto.strip()
    if not texto:
        raise ValueError("El recuerdo está vacío.")
    conn = connect()
    try:
        existing = conn.execute(
            "SELECT id FROM recuerdos WHERE texto_norm = ?", (_normalize(texto),)
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE recuerdos SET actualizado = ? WHERE id = ?",
                (_now(), existing["id"]),
            )
            conn.commit()
            return int(existing["id"]), False
        vector = embed_text(texto)
        cursor = conn.execute(
            "INSERT INTO recuerdos"
            " (texto, texto_norm, categoria, creado, actualizado, embedding)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                texto,
                _normalize(texto),
                categoria.strip() or "general",
                _now(),
                _now(),
                json.dumps(vector) if vector else None,
            ),
        )
        conn.commit()
        return int(cursor.lastrowid), True
    finally:
        conn.close()


def list_memories(limit: int = 100) -> list[dict]:
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT id, texto, categoria, creado FROM recuerdos"
            " ORDER BY actualizado DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def search_memories(query: str, limit: int = 20) -> list[dict]:
    terms = [t for t in _normalize(query).split() if len(t) > 2]
    if not terms:
        return list_memories(limit)
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT id, texto, categoria, creado, embedding FROM recuerdos"
            " ORDER BY actualizado DESC"
        ).fetchall()
    finally:
        conn.close()
    query_vector = embed_text(query)
    scored = []
    for row in rows:
        norm = _normalize(row["texto"] + " " + row["categoria"])
        keyword_score = sum(1 for term in terms if term in norm) / len(terms)
        semantic_score = 0.0
        if query_vector and row["embedding"]:
            try:
                semantic_score = max(
                    0.0, _cosine(query_vector, json.loads(row["embedding"]))
                )
            except (ValueError, TypeError):
                semantic_score = 0.0
        score = max(keyword_score, semantic_score)
        if score >= 0.35:
            result = {k: row[k] for k in ("id", "texto", "categoria", "creado")}
            scored.append((score, result))
    scored.sort(key=lambda item: -item[0])
    return [row for _, row in scored[:limit]]


def delete_memory(memory_id: int) -> bool:
    conn = connect()
    try:
        cursor = conn.execute("DELETE FROM recuerdos WHERE id = ?", (memory_id,))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def memories_for_prompt(limit: int = 50) -> str:
    """Bloque para el system prompt con lo que el agente sabe de Javier."""
    memories = list_memories(limit)
    if not memories:
        return ""
    lines = [f"- [{m['categoria']}] {m['texto']}" for m in reversed(memories)]
    return (
        "\n\nLo que recuerdas de Javier de conversaciones anteriores:\n"
        + "\n".join(lines)
        + "\nUsa estos recuerdos cuando sean relevantes, sin recitarlos sin motivo."
    )


def _format(memories: list[dict]) -> str:
    if not memories:
        return "No hay recuerdos guardados."
    return "\n".join(
        f"#{m['id']} [{m['categoria']}] {m['texto']} ({m['creado'][:10]})"
        for m in memories
    )


@tool
def recordar(texto: str, categoria: str = "general") -> str:
    """Guarda un hecho duradero sobre Javier para futuras conversaciones.

    Úsalo solo para preferencias, datos o decisiones que seguirán siendo
    útiles dentro de semanas. Nunca guardes contraseñas, claves ni datos
    bancarios. Di a Javier qué has guardado.
    """
    memory_id, is_new = add_memory(texto, categoria)
    return (
        f"Recuerdo guardado (#{memory_id}): {texto}"
        if is_new
        else f"Ese recuerdo ya existía (#{memory_id})."
    )


@tool
def buscar_recuerdos(consulta: str) -> str:
    """Busca en la memoria larga recuerdos relacionados con la consulta."""
    return _format(search_memories(consulta))


@tool
def listar_recuerdos() -> str:
    """Lista todos los recuerdos guardados sobre Javier."""
    return _format(list_memories())


@tool
def olvidar(recuerdo_id: int) -> str:
    """Borra un recuerdo por su id. Úsalo solo si Javier lo pide."""
    return (
        f"Recuerdo #{recuerdo_id} borrado."
        if delete_memory(recuerdo_id)
        else f"No existe el recuerdo #{recuerdo_id}."
    )


MEMORY_TOOLS = [recordar, buscar_recuerdos, listar_recuerdos, olvidar]


# ------------------------------------------------- conversaciones pasadas
def _ensure_messages(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS mensajes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            thread TEXT NOT NULL,
            rol TEXT NOT NULL,
            texto TEXT NOT NULL,
            creado TEXT NOT NULL
        )
        """
    )
    try:
        conn.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS mensajes_fts "
            "USING fts5(texto, content='mensajes', content_rowid='id')"
        )
    except sqlite3.OperationalError:
        pass  # sin FTS5 se busca con LIKE


def record_message(thread: str, rol: str, texto: str) -> None:
    texto = str(texto).strip()
    if not texto:
        return
    conn = connect()
    try:
        _ensure_messages(conn)
        cursor = conn.execute(
            "INSERT INTO mensajes (thread, rol, texto, creado) VALUES (?, ?, ?, ?)",
            (thread, rol, texto[:8000], _now()),
        )
        try:
            conn.execute(
                "INSERT INTO mensajes_fts (rowid, texto) VALUES (?, ?)",
                (cursor.lastrowid, texto[:8000]),
            )
        except sqlite3.OperationalError:
            pass
        conn.commit()
    finally:
        conn.close()


def record_exchange(thread: str, user_text: str, assistant_text: str) -> None:
    record_message(thread, "javier", user_text)
    record_message(thread, "muse", assistant_text)


def recent_messages(thread: str, limit: int = 10) -> list[dict]:
    """Últimos mensajes de un hilo, en orden cronológico.

    Sirve para repintar el historial al rearrancar la CLI: la
    conversación ya persistía en SQLite, pero no se veía.
    """
    if limit <= 0:
        return []
    conn = connect()
    try:
        _ensure_messages(conn)
        rows = conn.execute(
            "SELECT rol, texto, creado FROM mensajes WHERE thread = ? "
            "ORDER BY id DESC LIMIT ?",
            (thread, limit),
        ).fetchall()
        return [dict(row) for row in reversed(rows)]
    finally:
        conn.close()


def search_conversations(query: str, limit: int = 20) -> list[dict]:
    terms = [t for t in _normalize(query).split() if len(t) > 2]
    if not terms:
        return []
    conn = connect()
    try:
        _ensure_messages(conn)
        rows = []
        try:
            fts_query = " OR ".join(f'"{term}"' for term in terms)
            rows = conn.execute(
                "SELECT m.thread, m.rol, m.texto, m.creado FROM mensajes_fts f "
                "JOIN mensajes m ON m.id = f.rowid "
                "WHERE mensajes_fts MATCH ? ORDER BY m.id DESC LIMIT ?",
                (fts_query, limit),
            ).fetchall()
        except sqlite3.OperationalError:
            rows = []
        if not rows:
            conditions = " OR ".join("texto LIKE ?" for _ in terms)
            rows = conn.execute(
                f"SELECT thread, rol, texto, creado FROM mensajes "
                f"WHERE {conditions} ORDER BY id DESC LIMIT ?",
                [f"%{term}%" for term in terms] + [limit],
            ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


@tool
def buscar_conversaciones(consulta: str) -> str:
    """Busca en conversaciones pasadas con Javier.

    Úsalo cuando pregunte por algo hablado antes («qué decidimos
    sobre...», «cuándo te dije...») y no esté en los recuerdos.
    """
    results = search_conversations(consulta)
    if not results:
        return "No encontré nada sobre eso en conversaciones pasadas."
    return "\n".join(
        f"[{r['creado'][:10]} · {r['thread']} · {r['rol']}] {r['texto'][:300]}"
        for r in results
    )


# -------------------------------------------------------- perfil de Javier
def profile_path() -> Path:
    configured = os.getenv("MUSE_PROFILE_PATH")
    path = (
        Path(configured).expanduser()
        if configured
        else Path.cwd() / "workspace_agente" / "perfil.md"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    legacy = Path.cwd() / "data" / "perfil.md"
    if not path.exists() and legacy.exists() and legacy != path:
        path.write_text(legacy.read_text(encoding="utf-8"), encoding="utf-8")
    return path


def read_profile() -> str:
    path = profile_path()
    return path.read_text(encoding="utf-8").strip() if path.exists() else ""


def profile_block() -> str:
    profile = read_profile()
    if not profile:
        return ""
    return f"\n\nPerfil de Javier (mantenlo al día con actualizar_perfil):\n{profile[:4000]}"


@tool
def leer_perfil() -> str:
    """Lee el perfil vivo de Javier: quién es, proyectos y preferencias."""
    return read_profile() or "El perfil aún está vacío."


@tool
def actualizar_perfil(contenido_markdown: str) -> str:
    """Reescribe el perfil de Javier. Pide aprobación.

    Mantén un resumen breve y estructurado: quién es, proyectos en
    curso, preferencias, gente importante y decisiones vigentes.
    Corrige lo que quede obsoleto. Nunca incluyas contraseñas, claves
    ni datos bancarios.
    """
    profile_path().write_text(contenido_markdown.strip() + "\n", encoding="utf-8")
    return "Perfil actualizado."


MEMORY_TOOLS = MEMORY_TOOLS + [
    buscar_conversaciones,
    leer_perfil,
    actualizar_perfil,
]
