"""Copia de seguridad: que tu Muse sobreviva a un disco muerto.

`mi-muse backup` crea un zip con la base de datos (memoria,
personas, objetivos, ideas, reglas de estado, tareas, documentos
indexados), perfil, identidad (soul.md), skills, reglas.yaml y
notas. Por defecto SIN secretos: ni .env, ni tokens, ni
credenciales. Con --incluir-secretos los añade, con aviso: ese zip
pasa a ser tan sensible como tus claves.

`mi-muse restaurar <zip>` lo devuelve todo a su sitio, pidiendo
confirmación y rechazando rutas que salgan del proyecto.
"""

from __future__ import annotations

import json
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Madrid")

# Qué entra en la copia (relativo a la raíz del proyecto).
INCLUDE = [
    "workspace_agente/perfil.md",
    "workspace_agente/soul.md",
    "workspace_agente/skills",
    "reglas.yaml",
    "data/notas",
]
SECRETS = [
    ".env",
    "credentials.json",
    "data/google-token.json",
    "mcp_servers.json",
]
ALLOWED_PREFIXES = (
    "data/",
    "workspace_agente/",
    "reglas.yaml",
    ".env",
    "credentials.json",
    "mcp_servers.json",
    "manifest.json",
)


def _db_snapshot(destination: Path) -> bool:
    """Copia consistente de SQLite aunque haya procesos escribiendo."""
    from mi_muse.memory import db_path

    source = db_path()
    if not source.exists():
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(source)
    dst = sqlite3.connect(destination)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return True


def create_backup(
    destination: str | Path | None = None,
    include_secrets: bool = False,
    root: Path | None = None,
) -> Path:
    root = root or Path.cwd()
    if destination is None:
        stamp = datetime.now(TZ).strftime("%Y%m%d-%H%M%S")
        destination = root / "data" / "backups" / f"mi-muse-backup-{stamp}.zip"
    destination = Path(destination).expanduser()
    destination.parent.mkdir(parents=True, exist_ok=True)

    included: list[str] = []
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
        snapshot = destination.parent / ".muse-db-snapshot.db"
        try:
            if _db_snapshot(snapshot):
                archive.write(snapshot, "data/muse.db")
                included.append("data/muse.db")
        finally:
            snapshot.unlink(missing_ok=True)
        paths = list(INCLUDE) + (list(SECRETS) if include_secrets else [])
        for relative in paths:
            path = root / relative
            if path.is_file():
                archive.write(path, relative)
                included.append(relative)
            elif path.is_dir():
                for file in sorted(path.rglob("*")):
                    if file.is_file() and file.name != ".gitkeep":
                        arcname = str(file.relative_to(root))
                        archive.write(file, arcname)
                        included.append(arcname)
        manifest = {
            "creado": datetime.now(TZ).isoformat(timespec="seconds"),
            "incluye_secretos": include_secrets,
            "archivos": included,
        }
        archive.writestr(
            "manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False)
        )
    return destination


def list_backup(archive_path: str | Path) -> list[str]:
    with zipfile.ZipFile(archive_path) as archive:
        return archive.namelist()


def restore_backup(
    archive_path: str | Path, root: Path | None = None
) -> list[str]:
    """Restaura la copia. Rechaza rutas fuera del proyecto."""
    root = (root or Path.cwd()).resolve()
    restored = []
    with zipfile.ZipFile(archive_path) as archive:
        for name in archive.namelist():
            if name.endswith("/") or name == "manifest.json":
                continue
            if not name.startswith(ALLOWED_PREFIXES) or ".." in Path(name).parts:
                raise ValueError(f"Ruta no permitida en la copia: {name}")
            target = (root / name).resolve()
            if not target.is_relative_to(root):
                raise ValueError(f"Ruta fuera del proyecto: {name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            if name == "data/muse.db":
                # Restaurar con la API de backup de SQLite en vez de
                # sustituir el archivo: así no chocan el -wal/-shm de
                # conexiones abiertas (checkpointer del agente).
                snapshot = target.parent / ".muse-db-restore.db"
                try:
                    snapshot.write_bytes(archive.read(name))
                    src = sqlite3.connect(snapshot)
                    dst = sqlite3.connect(target)
                    try:
                        src.backup(dst)
                    finally:
                        dst.close()
                        src.close()
                finally:
                    snapshot.unlink(missing_ok=True)
            else:
                target.write_bytes(archive.read(name))
            restored.append(name)
    return restored
