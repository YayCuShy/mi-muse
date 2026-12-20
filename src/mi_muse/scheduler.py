"""Tareas programadas locales (proactividad básica).

Las tareas viven en la misma SQLite (tabla `tareas`) con una expresión
cron de 5 campos, por ejemplo `0 9 * * 1-5` = laborables a las 09:00.

El runner (`mi-muse scheduler`) debe estar en marcha y el ordenador
encendido: revisa cada minuto, ejecuta lo que toque invocando al
agente, guarda el resultado en data/resultados/ y, si Javier ha
configurado MUSE_WEBHOOK_URL, le avisa por ahí. Sin humano delante,
no envía correo ni interactúa con el navegador salvo que se active
MUSE_SCHEDULER_ALLOW_WRITES=1.
"""

from __future__ import annotations

import os
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from croniter import croniter
from langchain.tools import tool

from mi_muse.memory import connect

TZ = ZoneInfo("Europe/Madrid")


def _init() -> None:
    conn = connect()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tareas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                cron TEXT NOT NULL,
                prompt TEXT NOT NULL,
                activa INTEGER NOT NULL DEFAULT 1,
                ultima_ejecucion TEXT,
                creada TEXT NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def add_task(nombre: str, cron: str, prompt: str) -> int:
    if not croniter.is_valid(cron):
        raise ValueError(f"Expresión cron no válida: {cron!r} (ejemplo: '0 9 * * 1-5')")
    _init()
    conn = connect()
    try:
        cursor = conn.execute(
            "INSERT INTO tareas (nombre, cron, prompt, creada) VALUES (?, ?, ?, ?)",
            (nombre.strip(), cron.strip(), prompt.strip(),
             datetime.now(TZ).isoformat(timespec="seconds")),
        )
        conn.commit()
        return int(cursor.lastrowid)
    finally:
        conn.close()


def list_tasks() -> list[dict]:
    _init()
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT id, nombre, cron, prompt, activa, ultima_ejecucion"
            " FROM tareas ORDER BY id"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def cancel_task(task_id: int) -> bool:
    _init()
    conn = connect()
    try:
        cursor = conn.execute(
            "UPDATE tareas SET activa = 0 WHERE id = ? AND activa = 1", (task_id,)
        )
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def due_tasks(now: datetime | None = None) -> list[dict]:
    """Tareas activas cuya hora cron es este minuto y no han corrido ya."""
    now = now or datetime.now(TZ)
    minute = now.strftime("%Y-%m-%d %H:%M")
    due = []
    for task in list_tasks():
        if not task["activa"]:
            continue
        if task["ultima_ejecucion"] == minute:
            continue
        # croniter.match comprueba si el minuto actual encaja con el cron.
        if croniter.match(task["cron"], now):
            due.append(task)
    return due


def _mark_run(task_id: int, now: datetime) -> None:
    conn = connect()
    try:
        conn.execute(
            "UPDATE tareas SET ultima_ejecucion = ? WHERE id = ?",
            (now.strftime("%Y-%m-%d %H:%M"), task_id),
        )
        conn.commit()
    finally:
        conn.close()


def run_scheduler(poll_seconds: int = 30) -> None:
    """Bucle del runner. Ctrl+C para parar."""
    from mi_muse.agent import build_agent  # import tardío: evita ciclos

    print("Scheduler en marcha. Ctrl+C para parar.")
    # Sin aprobaciones: no hay nadie delante. Las tareas las programó
    # Javier, y el resultado queda guardado en data/resultados/.
    agent = build_agent(require_approval=False)
    while True:
        now = datetime.now(TZ)
        # Capa de proactividad: briefing diario e ideas periódicas,
        # con la misma deduplicación que el vigilante.
        try:
            from mi_muse.proactive import check_briefing, check_ideas
            from mi_muse.watcher import notify

            check_briefing(notify, now=now)
            check_ideas(notify, now=now, agent=agent)
        except Exception as exc:
            print(f"Aviso: proactividad falló: {exc}", flush=True)
        for task in due_tasks(now):
            print(f"[{now:%H:%M}] Ejecutando tarea #{task['id']}: {task['nombre']}")
            _mark_run(task["id"], now)
            try:
                result = agent.invoke(
                    {"messages": [{"role": "user", "content": task["prompt"]}]},
                    {"configurable": {"thread_id": f"tarea-{task['id']}"}},
                )
                text = str(result["messages"][-1].content)
            except Exception as exc:
                text = f"Error ejecutando la tarea: {exc}"
            out_dir = Path.cwd() / "data" / "resultados"
            out_dir.mkdir(parents=True, exist_ok=True)
            stamp = now.strftime("%Y%m%d-%H%M")
            out_file = out_dir / f"tarea-{task['id']}-{stamp}.md"
            out_file.write_text(
                f"# {task['nombre']}\n\n{now.isoformat(timespec='seconds')}\n\n{text}\n",
                encoding="utf-8",
            )
            print(f"  Resultado en {out_file}")
            from mi_muse.activity import log_activity

            log_activity(
                "scheduler",
                f"tarea:{task['nombre']}",
                "error" if text.startswith("Error ejecutando") else "hecho",
                text,
            )
            _notify(task, text)
        time.sleep(poll_seconds)


def _notify(task: dict, text: str) -> None:
    """Avisa del resultado por webhook si MUSE_WEBHOOK_URL está puesto.

    Sirve para ntfy, Discord, Slack o un bot propio: se envía JSON con
    {"title": ..., "text": ..., "content": ...} para cubrir los
    formatos habituales. Solo a la URL que Javier configure.
    """
    # Aviso por Telegram si el bot está configurado.
    try:
        from mi_muse.telegram import notify_telegram

        notify_telegram(f"Mi Muse · {task['nombre']}\n\n{text[:3500]}")
    except Exception as exc:
        print(f"  No pude avisar por Telegram: {exc}")
    url = os.getenv("MUSE_WEBHOOK_URL")
    if not url:
        return
    try:
        import httpx

        title = f"Mi Muse · {task['nombre']}"
        httpx.post(
            url,
            json={"title": title, "text": text[:4000], "content": text[:1900]},
            timeout=15,
        )
    except Exception as exc:
        print(f"  No pude avisar por webhook: {exc}")


@tool
def programar_tarea(nombre: str, cron: str, prompt: str) -> str:
    """Programa una tarea recurrente para el agente.

    `cron` son 5 campos: minuto hora día mes día-semana.
    Ejemplo: '0 9 * * 1-5' = laborables a las 09:00.
    Requiere que el runner `mi-muse scheduler` esté en marcha.
    """
    try:
        task_id = add_task(nombre, cron, prompt)
    except ValueError as exc:
        return str(exc)
    return f"Tarea programada (#{task_id}): {nombre} · {cron}"


@tool
def listar_tareas() -> str:
    """Lista las tareas programadas."""
    tasks = list_tasks()
    if not tasks:
        return "No hay tareas programadas."
    return "\n".join(
        f"#{t['id']} {'activa' if t['activa'] else 'cancelada'} · "
        f"{t['nombre']} · {t['cron']} · {t['prompt'][:80]}"
        for t in tasks
    )


@tool
def cancelar_tarea(tarea_id: int) -> str:
    """Cancela una tarea programada por su id."""
    return (
        f"Tarea #{tarea_id} cancelada."
        if cancel_task(tarea_id)
        else f"No hay una tarea activa con id #{tarea_id}."
    )


SCHEDULER_TOOLS = [programar_tarea, listar_tareas, cancelar_tarea]
