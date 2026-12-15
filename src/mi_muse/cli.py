"""Interfaz de terminal: chat con aprobaciones, memoria y scheduler."""

from __future__ import annotations

import argparse
from pathlib import Path

from langgraph.types import Command

from mi_muse.agent import build_agent
from mi_muse.memory import (
    delete_memory,
    list_memories,
    read_profile,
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


def _invoke(agent, payload, config):
    """Invoca el agente resolviendo aprobaciones hasta que termine."""
    result = agent.invoke(payload, config)
    while result.get("__interrupt__"):
        decisions = []
        for interrupt in result["__interrupt__"]:
            value = interrupt.value if hasattr(interrupt, "value") else interrupt
            for action in value.get("action_requests", []):
                if _ask_approval(action):
                    decisions.append({"type": "approve"})
                else:
                    decisions.append(
                        {"type": "reject", "message": "Javier no lo ha aprobado."}
                    )
        result = agent.invoke(Command(resume={"decisions": decisions}), config)
    try:
        user_text = payload["messages"][-1]["content"]
        thread = config["configurable"]["thread_id"]
        record_exchange(thread, str(user_text), str(result["messages"][-1].content))
    except Exception:
        pass
    return result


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


def _chat(thread: str) -> None:
    agent = build_agent()
    config = {"configurable": {"thread_id": thread}}
    print("Tu Muse está listo. Comandos: /recuerdos, /olvida <id>, /perfil, /skills, /reindexar, salir.\n")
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

        result = _invoke(agent, _payload(user_text), config)
        print(f"\nMuse: {result['messages'][-1].content}\n")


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
        result = _invoke(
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
    voz_parser = sub.add_parser("voz", help="Transcribir un audio con Whisper local")
    voz_parser.add_argument("archivo")
    decir_parser = sub.add_parser("decir", help="Sintetizar texto a wav con Piper")
    decir_parser.add_argument("texto")
    decir_parser.add_argument("--salida", default="data/respuesta.wav")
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

    if args.command == "google-auth":
        from mi_muse.google_tools import authorize

        print(authorize())
    elif args.command == "hablar":
        _voice_chat(args.thread, speak=not args.sin_voz)
    elif args.command == "voz":
        from mi_muse.voice import transcribe_audio

        print(transcribe_audio(args.archivo))
    elif args.command == "decir":
        from mi_muse.voice import synthesize_speech

        print(synthesize_speech(args.texto, args.salida))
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
