"""Interfaz de terminal: chat con aprobaciones, memoria y scheduler."""

from __future__ import annotations

import argparse
import os
import threading
from pathlib import Path

from langgraph.types import Command

from mi_muse.agent import build_agent
from mi_muse.intents import detect_intent, execute_intent
from mi_muse.memory import (
    delete_memory,
    list_memories,
    read_profile,
    recent_messages,
    record_exchange,
    reindex_memories,
)
from mi_muse.scheduler import list_tasks, run_scheduler


def _ask_approval(action: dict) -> bool:
    name = action.get("name", "?")
    args = action.get("args", {})
    print(f"\n⚠ El agente quiere usar «{name}» con: {args}")
    answer = input("¿Lo apruebas? [s/N] ").strip().lower()
    return answer in {"s", "sí", "si", "y", "yes"}


def _chunk_text(content) -> str:
    """Texto de un chunk de streaming (str o bloques de contenido)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") in (None, "text")
        )
    return ""


def _stream_once(agent, payload, config, print_fn=print):
    """Una pasada en streaming. Devuelve (resultado, texto_impreso).

    Combina los modos `messages` (tokens del modelo principal) y
    `values` (estado final, incluidos los interrupts de aprobación).
    Los tokens de subagentes no se imprimen: sin `subgraphs=True`
    solo llega el grafo principal.
    """
    result: dict = {}
    printed: list[str] = []
    for mode, data in agent.stream(
        payload, config, stream_mode=["messages", "values"]
    ):
        if mode == "values" and isinstance(data, dict):
            result = data
        elif mode == "messages":
            chunk, metadata = data
            if isinstance(metadata, dict) and metadata.get("langgraph_node") not in (
                None,
                "model",
            ):
                continue
            text = _chunk_text(getattr(chunk, "content", ""))
            if text:
                if not printed:
                    print_fn("\nMuse: ", end="", flush=True)
                print_fn(text, end="", flush=True)
                printed.append(text)
    if printed:
        print_fn()
    return result, "".join(printed)


def _invoke(agent, payload, config, stream: bool = False, print_fn=print):
    """Invoca el agente resolviendo aprobaciones hasta que termine.

    Con `stream=True` imprime la respuesta token a token si el
    agente lo soporta; si no, cae a la invocación normal. Devuelve
    (resultado, texto_ya_impreso): el llamante solo repinta la
    respuesta si el segundo valor viene vacío.
    """
    use_stream = stream and hasattr(agent, "stream")
    printed = ""
    current = payload
    while True:
        if use_stream:
            result, chunk_printed = _stream_once(
                agent, current, config, print_fn=print_fn
            )
            printed += chunk_printed
        else:
            result = agent.invoke(current, config)
        if not result.get("__interrupt__"):
            break
        decisions = []
        for interrupt in result["__interrupt__"]:
            value = interrupt.value if hasattr(interrupt, "value") else interrupt
            for action in value.get("action_requests", []):
                from mi_muse.activity import log_activity

                approved = _ask_approval(action)
                log_activity(
                    "cli",
                    str(action.get("name", "?")),
                    "aprobada" if approved else "rechazada",
                    str(action.get("args", {})),
                )
                if approved:
                    decisions.append({"type": "approve"})
                else:
                    decisions.append(
                        {"type": "reject", "message": "Javier no lo ha aprobado."}
                    )
        current = Command(resume={"decisions": decisions})
    try:
        content = payload["messages"][-1]["content"]
        user_text = (
            content
            if isinstance(content, str)
            else next(
                (c.get("text", "") for c in content if isinstance(c, dict)),
                "[foto]",
            )
            + " [foto]"
        )
        thread = config["configurable"]["thread_id"]
        record_exchange(thread, str(user_text), str(result["messages"][-1].content))
    except Exception:
        pass
    return result, printed


def _payload(user_text: str) -> dict:
    """Sintaxis extra: '@skill tarea' fija una skill;
    '/rubrica criterios :: tarea' activa autoevaluación."""
    text = user_text.strip()
    payload: dict = {}
    if text.startswith("@") and " " in text:
        skill, text = text[1:].split(None, 1)
        payload["pinned_skills"] = [skill]
    if text.startswith("/rubrica ") and "::" in text:
        rubric, text = text.removeprefix("/rubrica ").split("::", 1)
        payload["rubric"] = rubric.strip()
        text = text.strip()
    payload["messages"] = [{"role": "user", "content": text}]
    return payload


def _handle_intent(user_text: str, thread: str, input_fn=input, print_fn=print) -> bool:
    """Orden explícita («recuerda que…») vía el router de intenciones.

    La detección y el guardado viven en `mi_muse.intents`, compartidos
    con Telegram y la web; aquí solo se aporta la aprobación s/N de la
    terminal. True si el mensaje era una intención y ya está resuelto.
    """
    intent = detect_intent(user_text)
    if intent is None:
        return False

    def approve(intent) -> bool:
        print_fn(f"\n⚠ {intent.describe()}")
        try:
            answer = input_fn("¿Lo apruebas? [s/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            answer = ""
        return answer in {"s", "sí", "si", "y", "yes"}

    message = execute_intent(
        intent, thread=thread, source="cli", approve=approve
    )
    if message == "No lo guardo.":
        print_fn(message)
    else:
        print_fn(f"Muse: {message}\n")
    return True


def _print_history(thread: str, print_fn=print) -> None:
    """Repinta los últimos mensajes del hilo al arrancar.

    MUSE_CLI_HISTORY fija cuántos (por defecto 10; 0 lo apaga).
    """
    try:
        limit = int(os.getenv("MUSE_CLI_HISTORY", "10"))
    except ValueError:
        limit = 10
    messages = recent_messages(thread, limit)
    if not messages:
        return
    print_fn("— conversación anterior —")
    for message in messages:
        who = "Tú" if message["rol"] == "javier" else "Muse"
        text = str(message["texto"]).strip()
        if len(text) > 500:
            text = text[:500] + "…"
        print_fn(f"{who}: {text}")
    print_fn("— fin del historial —\n")


def _scheduler_notices(last_id: int) -> tuple[list[dict], int]:
    """Avisos del scheduler posteriores a `last_id` en actividad."""
    from mi_muse.activity import list_activity

    entries = list_activity(50)
    new_last = max([last_id] + [int(e["id"]) for e in entries])
    notices = [
        e
        for e in reversed(entries)
        if int(e["id"]) > last_id and e["origen"] == "scheduler"
    ]
    return notices, new_last


def _watch_scheduler(stop: threading.Event, print_fn=print) -> None:
    """Hilo que avisa en esta terminal cuando el scheduler termina
    una tarea, aunque corra en otro proceso: la actividad vive en
    el mismo SQLite. MUSE_CLI_SCHEDULER_NOTICES=0 lo apaga."""
    if os.getenv("MUSE_CLI_SCHEDULER_NOTICES", "1") == "0":
        return
    try:
        _, last_id = _scheduler_notices(0)
    except Exception:
        return
    while not stop.wait(5):
        try:
            notices, last_id = _scheduler_notices(last_id)
        except Exception:
            continue
        for notice in notices:
            print_fn(
                f"\n⏰ Scheduler · {notice['accion']} · {notice['resultado']}"
                + (f"\n   {notice['resumen'][:200]}" if notice["resumen"] else "")
                + "\nTú: ",
                end="",
                flush=True,
            )


def _chat(thread: str) -> None:
    agent = build_agent()
    config = {"configurable": {"thread_id": thread}}
    _print_history(thread)
    stop_notices = threading.Event()
    threading.Thread(
        target=_watch_scheduler, args=(stop_notices,), daemon=True
    ).start()
    print("Tu Muse está listo. Comandos: /recuerdos, /olvida <id>, /perfil, /identidad, /personas, /objetivos, /decisiones, /briefing, /ideas, /reglas, /actividad, /skills, /reindexar, salir.\n")
    while True:
        try:
            user_text = input("Tú: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not user_text:
            continue
        if user_text.lower() in {"salir", "exit", "quit"}:
            break
        if _handle_intent(user_text, thread):
            continue
        if user_text == "/recuerdos":
            memories = list_memories()
            print(
                "\n".join(
                    f"#{m['id']} [{m['categoria']}] {m['texto']}" for m in memories
                )
                or "Sin recuerdos guardados."
            )
            continue
        if user_text == "/perfil":
            print(read_profile() or "El perfil aún está vacío.")
            continue
        if user_text == "/identidad":
            from mi_muse.identity import read_identity

            print(read_identity())
            continue
        if user_text == "/personas":
            from mi_muse.people import format_people, list_people

            print(format_people(list_people()))
            continue
        if user_text == "/objetivos":
            from mi_muse.goals import format_goals, list_goals

            print(format_goals(list_goals("todos")))
            continue
        if user_text == "/decisiones" or user_text.startswith("/decisiones "):
            from mi_muse.decisions import (
                format_decisions,
                list_decisions,
                search_decisions,
            )

            query = user_text.removeprefix("/decisiones").strip()
            print(
                format_decisions(
                    search_decisions(query) if query else list_decisions("todas")
                )
            )
            continue
        if user_text == "/briefing":
            from mi_muse.proactive import compose_briefing

            print(compose_briefing())
            continue
        if user_text == "/ideas":
            from mi_muse.proactive import format_ideas, list_ideas

            print(format_ideas(list_ideas()))
            continue
        if user_text.startswith(("/idea_aceptar ", "/idea_descartar ")):
            from mi_muse.proactive import accept_idea, discard_idea

            command, _, arg = user_text.partition(" ")
            try:
                idea_id = int(arg)
            except ValueError:
                print(f"Uso: {command} <id>")
                continue
            print(
                accept_idea(idea_id)
                if command == "/idea_aceptar"
                else discard_idea(idea_id)
            )
            continue
        if user_text == "/reglas":
            from mi_muse.rules import format_rules

            print(format_rules())
            continue
        if user_text == "/actividad":
            from mi_muse.activity import format_activity, list_activity

            print(format_activity(list_activity()))
            continue
        if user_text == "/skills":
            from mi_muse.skills import list_skills

            skills = list_skills()
            print(
                "\n".join(f"- {s['nombre']}: {s['descripcion']}" for s in skills)
                or "Todavía no hay skills guardadas."
            )
            continue
        if user_text == "/reindexar":
            done = reindex_memories()
            print(f"Embeddings calculados para {done} recuerdos.")
            continue
        if user_text.startswith("/olvida "):
            try:
                memory_id = int(user_text.split()[1])
            except (IndexError, ValueError):
                print("Uso: /olvida <id>")
                continue
            print("Borrado." if delete_memory(memory_id) else "No existe ese id.")
            continue

        result, printed = _invoke(
            agent,
            _payload(user_text),
            config,
            stream=os.getenv("MUSE_CLI_STREAM", "1") != "0",
        )
        if not printed:
            print(f"\nMuse: {result['messages'][-1].content}\n")
        else:
            print()


def _voice_chat(
    thread: str,
    speak: bool = True,
    agent=None,
    recorder=None,
    transcriber=None,
    synthesizer=None,
    player=None,
    input_fn=input,
    print_fn=print,
) -> None:
    """Conversación por micrófono: Enter, hablas, Enter, responde."""
    from mi_muse.voice import (
        play_audio,
        record_microphone,
        synthesize_speech,
        transcribe_audio,
    )

    agent = agent or build_agent()
    recorder = recorder or record_microphone
    transcriber = transcriber or transcribe_audio
    synthesizer = synthesizer or synthesize_speech
    player = player or play_audio
    config = {"configurable": {"thread_id": thread}}
    audio_dir = Path.cwd() / "data" / "voz"
    print_fn("Modo voz. Pulsa Enter y habla; Enter otra vez para enviar.")
    print_fn("Escribe 'salir' y Enter para terminar.\n")
    while True:
        try:
            command = input_fn("Enter para hablar: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print_fn()
            break
        if command in {"salir", "exit", "quit"}:
            break
        try:
            audio_path = recorder(
                audio_dir / "grabacion.wav", input_fn=input_fn, print_fn=print_fn
            )
            text = transcriber(audio_path)
        except Exception as exc:
            print_fn(f"Error de voz: {exc}")
            continue
        if not text:
            print_fn("No te entendí, inténtalo otra vez.")
            continue
        print_fn(f"Tú: {text}")
        if _handle_intent(
            text, thread, input_fn=input_fn, print_fn=print_fn
        ):
            continue
        result, _printed = _invoke(
            agent,
            {"messages": [{"role": "user", "content": text}]},
            config,
        )
        answer = str(result["messages"][-1].content).strip()
        print_fn(f"\nMuse: {answer}\n")
        if speak and answer:
            try:
                wav = synthesizer(answer[:1000], audio_dir / "respuesta.wav")
                player(wav)
            except Exception as exc:
                print_fn(f"(No pude reproducir la respuesta: {exc})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Tu agente personal")
    sub = parser.add_subparsers(dest="command")
    chat_parser = sub.add_parser("chat", help="Hablar con el agente (por defecto)")
    chat_parser.add_argument("--thread", default="javier-1")
    sub.add_parser("scheduler", help="Ejecutar las tareas programadas")
    sub.add_parser("tareas", help="Listar las tareas programadas")
    sub.add_parser("telegram", help="Bot de Telegram (móvil)")
    sub.add_parser("google-auth", help="Autorizar Google (Calendar/Gmail/Drive)")
    indexar_parser = sub.add_parser("indexar", help="Indexar documentos")
    indexar_parser.add_argument("ruta", nargs="?", default="")
    sub.add_parser("vigilar", help="Proactividad: correo, calendario y carpetas")
    decisiones_parser = sub.add_parser(
        "decisiones", help="Registro de decisiones (listar/exportar)"
    )
    decisiones_sub = decisiones_parser.add_subparsers(dest="decisiones_command")
    decisiones_sub.add_parser("exportar", help="Exportar a Markdown estilo ADR")
    mcp_memoria_parser = sub.add_parser(
        "mcp-conocimiento",
        help="Servidor MCP de memoria compartida (atajo de mi-muse-memoria)",
    )
    mcp_memoria_parser.add_argument(
        "--http", type=int, nargs="?", const=8766, default=None,
        metavar="PUERTO", help="HTTP en 127.0.0.1 (exige MEMORIA_TOKEN)",
    )
    mcp_memoria_parser.add_argument(
        "--escribir", action="store_true",
        help="Permitir escritura (equivale a MEMORIA_WRITE=1)",
    )
    sub.add_parser("briefing", help="Briefing diario: componer y enviar")
    sub.add_parser("todo", help="Siempre encendido: bot + scheduler + vigilar")
    backup_parser = sub.add_parser("backup", help="Copia de seguridad en zip")
    backup_parser.add_argument("--salida", default="")
    backup_parser.add_argument(
        "--incluir-secretos", action="store_true",
        help="Incluir .env y tokens (¡el zip pasa a ser sensible!)",
    )
    restore_parser = sub.add_parser("restaurar", help="Restaurar una copia")
    restore_parser.add_argument("zip")
    restore_parser.add_argument(
        "--si", action="store_true", help="No pedir confirmación"
    )
    actividad_parser = sub.add_parser(
        "actividad", help="Registro de actividad y aprobaciones"
    )
    actividad_parser.add_argument("--limite", type=int, default=30)
    web_parser = sub.add_parser("web", help="Interfaz web local (chat y paneles)")
    web_parser.add_argument("--puerto", type=int, default=None)
    foto_parser = sub.add_parser("foto", help="Preguntar por una foto (visión)")
    foto_parser.add_argument("ruta")
    foto_parser.add_argument("pregunta", nargs="?", default="Describe esta imagen.")
    voz_parser = sub.add_parser("voz", help="Transcribir un audio con Whisper local")
    voz_parser.add_argument("archivo")
    decir_parser = sub.add_parser(
        "decir", help="Decir texto en voz alta con Piper (y guardar el wav)"
    )
    decir_parser.add_argument("texto")
    decir_parser.add_argument("--salida", default="data/respuesta.wav")
    decir_parser.add_argument(
        "--sin-reproducir", action="store_true",
        help="Solo sintetizar el wav, sin reproducirlo",
    )
    hablar_parser = sub.add_parser(
        "hablar", help="Hablarle por el micrófono del PC"
    )
    hablar_parser.add_argument("--thread", default="javier-voz")
    hablar_parser.add_argument(
        "--sin-voz", action="store_true",
        help="Responder solo por texto, sin reproducir audio",
    )
    parser.add_argument("--thread", default="javier-1", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.command == "decisiones":
        from mi_muse.decisions import (
            export_decisions,
            format_decisions,
            list_decisions,
        )

        if args.decisiones_command == "exportar":
            written = export_decisions()
            print(f"Exportadas {len(written) - 1} decisiones:")
            for path in written:
                print(f"  {path}")
        else:
            print(format_decisions(list_decisions("todas")))
    elif args.command == "mcp-conocimiento":
        from memoria_muse.server import main as memoria_main

        memoria_argv = []
        if args.http is not None:
            memoria_argv += ["--http", str(args.http)]
        if args.escribir:
            memoria_argv.append("--escribir")
        memoria_main(memoria_argv)
    elif args.command == "indexar":
        from mi_muse.documents import indexar_documentos

        print(indexar_documentos.invoke({"ruta": args.ruta}))
    elif args.command == "briefing":
        from dotenv import load_dotenv

        from mi_muse.proactive import compose_briefing
        from mi_muse.watcher import notify

        load_dotenv()
        text = compose_briefing()
        print(text)
        # Pedido a mano: se envía también por Telegram/webhook aunque
        # sea hora de silencio o ya se enviara el programado.
        notify(text, force=True, echo=False)
    elif args.command == "foto":
        from dotenv import load_dotenv

        from mi_muse.vision import (
            model_supports_vision,
            no_vision_message,
            photo_payload,
            vision_model_name,
        )

        load_dotenv()
        if not model_supports_vision(vision_model_name()):
            print(no_vision_message())
        else:
            agent = build_agent(model=vision_model_name())
            config = {"configurable": {"thread_id": "javier-1"}}
            try:
                result, _printed = _invoke(
                    agent, photo_payload(args.ruta, args.pregunta), config
                )
                print(result["messages"][-1].content)
            except (FileNotFoundError, ValueError) as exc:
                print(exc)
    elif args.command == "todo":
        from mi_muse.runall import run_all

        run_all()
    elif args.command == "backup":
        from mi_muse.backup import create_backup, list_backup

        if args.incluir_secretos:
            print(
                "⚠ La copia incluirá .env y tokens: guárdala como "
                "guardarías tus contraseñas."
            )
        path = create_backup(
            args.salida or None, include_secrets=args.incluir_secretos
        )
        print(f"Copia creada: {path}")
        for name in list_backup(path):
            print(f"  {name}")
    elif args.command == "restaurar":
        from mi_muse.backup import list_backup, restore_backup

        print("La copia contiene:")
        for name in list_backup(args.zip):
            print(f"  {name}")
        if not args.si:
            answer = input(
                "Esto sobrescribirá tus datos actuales. ¿Seguro? [s/N] "
            ).strip().lower()
            if answer not in {"s", "sí", "si"}:
                print("Restauración cancelada.")
                return
        restored = restore_backup(args.zip)
        print(f"Restaurados {len(restored)} archivos.")
    elif args.command == "actividad":
        from mi_muse.activity import format_activity, list_activity

        print(format_activity(list_activity(args.limite)))
    elif args.command == "web":
        from mi_muse.webui import run_web

        run_web(port=args.puerto)
    elif args.command == "vigilar":
        from mi_muse.watcher import run_watcher

        run_watcher()
    elif args.command == "google-auth":
        from mi_muse.google_tools import authorize

        print(authorize())
    elif args.command == "hablar":
        _voice_chat(args.thread, speak=not args.sin_voz)
    elif args.command == "voz":
        from mi_muse.voice import transcribe_audio

        print(transcribe_audio(args.archivo))
    elif args.command == "decir":
        from mi_muse.voice import play_audio, synthesize_speech

        wav = synthesize_speech(args.texto, args.salida)
        print(wav)
        if not args.sin_reproducir:
            try:
                play_audio(wav)
            except Exception as exc:
                print(f"(No pude reproducirlo: {exc})")
    elif args.command == "telegram":
        from mi_muse.telegram import run_telegram

        try:
            run_telegram()
        except KeyboardInterrupt:
            print("\nBot parado.")
    elif args.command == "scheduler":
        try:
            run_scheduler()
        except KeyboardInterrupt:
            print("\nScheduler parado.")
    elif args.command == "tareas":
        tasks = list_tasks()
        print(
            "\n".join(
                f"#{t['id']} {'activa' if t['activa'] else 'cancelada'} · "
                f"{t['nombre']} · {t['cron']}"
                for t in tasks
            )
            or "No hay tareas programadas."
        )
    else:
        _chat(getattr(args, "thread", "javier-1"))


if __name__ == "__main__":
    main()
