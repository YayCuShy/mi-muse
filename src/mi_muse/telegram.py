"""Bot de Telegram: hablar con tu Muse desde el móvil.

Sin dependencias nuevas: API de bots de Telegram con httpx y long
polling, así no necesitas servidor público ni webhook.

Configuración en .env:
- TELEGRAM_BOT_TOKEN: el que te da @BotFather al crear el bot.
- TELEGRAM_ALLOWED_USER_IDS: tu id numérico de Telegram (varios
  separados por comas). Sin esto, el bot solo responde diciéndote
  tu id para que lo configures; no obedece a nadie más.

Arranque: `mi-muse telegram` (el ordenador debe estar encendido).

Las aprobaciones llegan como botones: cuando el agente quiere
escribir, enviar, clicar o usar una herramienta MCP, el bot te
enseña la acción y espera tu toque en Aprobar o Rechazar.

Voz local: si le mandas una nota de voz, la transcribe con Whisper
en tu máquina y te enseña la transcripción antes de responder.
Con MUSE_TELEGRAM_VOICE_REPLY=1 también responde con nota de voz
sintetizada con Piper. Ver voice.py.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import httpx
from langgraph.types import Command

from mi_muse.intents import Intent, detect_intent, resolve_intent
from mi_muse.memory import delete_memory, list_memories
from mi_muse.scheduler import list_tasks

MAX_MESSAGE = 4000


def allowed_user_ids() -> set[int]:
    raw = os.getenv("TELEGRAM_ALLOWED_USER_IDS", "")
    ids = set()
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            ids.add(int(part))
    return ids


def split_message(text: str, limit: int = MAX_MESSAGE) -> list[str]:
    if len(text) <= limit:
        return [text]
    chunks = []
    while text:
        cut = text.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = limit
        chunks.append(text[:cut])
        text = text[cut:].lstrip("\n")
    return chunks


class TelegramBot:
    def __init__(
        self, token: str, agent=None, api=None,
        transcriber=None, synthesizer=None, downloader=None,
    ):
        self.token = token
        self._agent = agent
        self._transcriber = transcriber
        self._synthesizer = synthesizer
        self._downloader = downloader
        # api(method, payload) -> dict; inyectable para tests.
        self._api = api or self._http_api
        self._pending: dict[int, dict] = {}  # chat_id -> {config, actions}
        # Intención explícita («recuerda que…») esperando botón.
        self._pending_intent: dict[int, Intent] = {}

    # ------------------------------------------------------------- API
    def _http_api(self, method: str, payload: dict) -> dict:
        url = f"https://api.telegram.org/bot{self.token}/{method}"
        file_path = payload.pop("_file_path", None)
        if file_path:
            field = "voice" if method == "sendVoice" else "audio"
            with open(file_path, "rb") as audio:
                response = httpx.post(
                    url,
                    data=payload,
                    files={field: (Path(file_path).name, audio)},
                    timeout=70,
                )
        else:
            response = httpx.post(url, json=payload, timeout=70)
        response.raise_for_status()
        return response.json()

    def _download(self, file_id: str) -> Path:
        if self._downloader:
            return self._downloader(file_id)
        info = self._api("getFile", {"file_id": file_id})
        file_path = info["result"]["file_path"]
        response = httpx.get(
            f"https://api.telegram.org/file/bot{self.token}/{file_path}",
            timeout=70,
        )
        response.raise_for_status()
        out_dir = Path.cwd() / "data" / "telegram-audio"
        out_dir.mkdir(parents=True, exist_ok=True)
        out = out_dir / Path(file_path).name
        out.write_bytes(response.content)
        return out

    def _send_voice_reply(self, chat_id: int, text: str) -> None:
        try:
            if self._synthesizer:
                audio_path = self._synthesizer(text)
            else:
                from mi_muse.voice import synthesize_speech, to_ogg_opus

                wav = synthesize_speech(
                    text[:1000],
                    Path.cwd() / "data" / "telegram-audio" / "respuesta.wav",
                )
                audio_path = to_ogg_opus(wav) or wav
            method = (
                "sendVoice" if str(audio_path).endswith(".ogg") else "sendAudio"
            )
            self._api(
                method, {"chat_id": chat_id, "_file_path": str(audio_path)}
            )
        except Exception as exc:
            print(f"No pude enviar la respuesta de voz: {exc}")

    def send(self, chat_id: int, text: str, buttons: bool = False) -> None:
        for chunk in split_message(text):
            payload = {"chat_id": chat_id, "text": chunk}
            if buttons:
                payload["reply_markup"] = {
                    "inline_keyboard": [
                        [
                            {"text": "✅ Aprobar", "callback_data": "approve"},
                            {"text": "❌ Rechazar", "callback_data": "reject"},
                        ]
                    ]
                }
            self._api("sendMessage", payload)

    @property
    def agent(self):
        if self._agent is None:
            from mi_muse.agent import build_agent

            self._agent = build_agent()
        return self._agent

    # ---------------------------------------------------------- agente
    def _deliver(self, chat_id: int, result: dict, config: dict) -> None:
        interrupts = result.get("__interrupt__") or []
        if interrupts:
            actions = []
            for interrupt in interrupts:
                value = interrupt.value if hasattr(interrupt, "value") else interrupt
                actions.extend(value.get("action_requests", []))
            self._pending[chat_id] = {"config": config, "actions": actions}
            lines = ["⚠ El agente quiere hacer esto:"]
            for action in actions:
                lines.append(f"• {action.get('name')} con {action.get('args')}")
            lines.append("¿Lo apruebas?")
            self.send(chat_id, "\n".join(lines), buttons=True)
            return
        self._pending.pop(chat_id, None)
        text = str(result["messages"][-1].content).strip() or "(sin respuesta)"
        try:
            from mi_muse.memory import record_message

            record_message(f"telegram-{chat_id}", "muse", text)
        except Exception:
            pass
        self.send(chat_id, text)
        if os.getenv("MUSE_TELEGRAM_VOICE_REPLY") == "1":
            self._send_voice_reply(chat_id, text)

    def _ask_agent(self, chat_id: int, text: str) -> None:
        config = {"configurable": {"thread_id": f"telegram-{chat_id}"}}
        # Orden explícita («recuerda que…»): router de intenciones
        # compartido, con aprobación por botones. No pasa por el
        # modelo; el historial lo registra resolve_intent al decidir.
        intent = detect_intent(text)
        if intent is not None:
            self._pending_intent[chat_id] = intent
            self.send(
                chat_id,
                f"⚠ {intent.describe()}\n¿Lo apruebas?",
                buttons=True,
            )
            return
        try:
            from mi_muse.memory import record_message

            record_message(f"telegram-{chat_id}", "javier", text)
        except Exception:
            pass
        self._api("sendChatAction", {"chat_id": chat_id, "action": "typing"})
        try:
            from mi_muse.cli import _payload

            result = self.agent.invoke(_payload(text), config)
        except Exception as exc:
            self.send(chat_id, f"Error del agente: {exc}")
            return
        self._deliver(chat_id, result, config)

    def _resolve_approval(self, chat_id: int, approved: bool) -> None:
        intent = self._pending_intent.pop(chat_id, None)
        if intent is not None:
            message = resolve_intent(
                intent,
                approved,
                thread=f"telegram-{chat_id}",
                source="telegram",
            )
            self.send(chat_id, message)
            return
        pending = self._pending.get(chat_id)
        if not pending:
            self.send(chat_id, "No hay ninguna acción esperando aprobación.")
            return
        from mi_muse.activity import log_activity

        for action in pending["actions"]:
            log_activity(
                "telegram",
                str(action.get("name", "?")),
                "aprobada" if approved else "rechazada",
                str(action.get("args", {})),
            )
        decisions = [
            {"type": "approve"}
            if approved
            else {"type": "reject", "message": "Javier no lo ha aprobado."}
            for _ in pending["actions"]
        ]
        self._api("sendChatAction", {"chat_id": chat_id, "action": "typing"})
        try:
            result = self.agent.invoke(
                Command(resume={"decisions": decisions}), pending["config"]
            )
        except Exception as exc:
            self.send(chat_id, f"Error del agente: {exc}")
            return
        self._deliver(chat_id, result, pending["config"])

    def _handle_photo(self, chat_id: int, message: dict) -> None:
        from mi_muse.vision import (
            model_supports_vision,
            no_vision_message,
            photo_payload,
            vision_model_name,
        )

        if not model_supports_vision(vision_model_name()):
            self.send(chat_id, no_vision_message())
            return
        caption = (message.get("caption") or "").strip() or "Describe esta imagen."
        self._api("sendChatAction", {"chat_id": chat_id, "action": "typing"})
        try:
            # La foto de mayor tamaño es la última de la lista.
            photo_path = self._download(message["photo"][-1]["file_id"])
            payload = photo_payload(photo_path, caption)
        except Exception as exc:
            self.send(chat_id, f"No pude descargar la foto: {exc}")
            return
        config = {"configurable": {"thread_id": f"telegram-{chat_id}"}}
        try:
            from mi_muse.memory import record_message

            record_message(f"telegram-{chat_id}", "javier", f"[foto] {caption}")
        except Exception:
            pass
        agent = self._agent
        if agent is None:
            from mi_muse.agent import build_agent

            agent = build_agent(model=vision_model_name())
            self._agent = agent
        try:
            result = agent.invoke(payload, config)
        except Exception as exc:
            self.send(chat_id, f"Error del agente: {exc}")
            return
        self._deliver(chat_id, result, config)

    # --------------------------------------------------------- updates
    def handle_update(self, update: dict) -> None:
        callback = update.get("callback_query")
        if callback:
            user_id = callback["from"]["id"]
            chat_id = callback["message"]["chat"]["id"]
            self._api("answerCallbackQuery", {"callback_query_id": callback["id"]})
            if user_id not in allowed_user_ids():
                return
            self._resolve_approval(chat_id, callback.get("data") == "approve")
            return

        message = update.get("message") or {}
        text = (message.get("text") or "").strip()
        voice = message.get("voice") or message.get("audio")
        photo = message.get("photo")
        if not text and not voice and not photo:
            return
        chat_id = message["chat"]["id"]
        user_id = message["from"]["id"]

        if user_id not in allowed_user_ids():
            self.send(
                chat_id,
                "No estás autorizado. Si eres Javier, añade tu id "
                f"({user_id}) a TELEGRAM_ALLOWED_USER_IDS en .env y "
                "reinicia el bot.",
            )
            return

        if photo:
            # Solo tras comprobar autorización: sin ella ni se descarga.
            self._handle_photo(chat_id, message)
        elif voice and not text:
            self._api(
                "sendChatAction", {"chat_id": chat_id, "action": "typing"}
            )
            try:
                audio_path = self._download(voice["file_id"])
                if self._transcriber:
                    text = self._transcriber(audio_path)
                else:
                    from mi_muse.voice import transcribe_audio

                    text = transcribe_audio(audio_path)
            except Exception as exc:
                self.send(chat_id, f"No pude transcribir el audio: {exc}")
                return
            if not text:
                self.send(chat_id, "No entendí el audio, ¿puedes repetirlo?")
                return
            self.send(chat_id, f"🎙 {text}")
            self._ask_agent(chat_id, text)
        elif text in {"/start", "/ayuda"}:
            self.send(
                chat_id,
                "Tu Muse está listo. Escríbeme como en la CLI.\n"
                "Comandos: /recuerdos, /olvida <id>, /perfil, /identidad, "
                "/personas, /objetivos, /decisiones, /briefing, /ideas, /reglas, /actividad, /skills, /tareas",
            )
        elif text == "/recuerdos":
            memories = list_memories()
            self.send(
                chat_id,
                "\n".join(
                    f"#{m['id']} [{m['categoria']}] {m['texto']}" for m in memories
                )
                or "Sin recuerdos guardados.",
            )
        elif text.startswith("/olvida "):
            try:
                memory_id = int(text.split()[1])
            except (IndexError, ValueError):
                self.send(chat_id, "Uso: /olvida <id>")
                return
            self.send(
                chat_id, "Borrado." if delete_memory(memory_id) else "No existe ese id."
            )
        elif text == "/perfil":
            from mi_muse.memory import read_profile

            self.send(chat_id, read_profile() or "El perfil aún está vacío.")
        elif text == "/identidad":
            from mi_muse.identity import read_identity

            self.send(chat_id, read_identity())
        elif text == "/personas":
            from mi_muse.people import format_people, list_people

            self.send(chat_id, format_people(list_people()))
        elif text == "/objetivos":
            from mi_muse.goals import format_goals, list_goals

            self.send(chat_id, format_goals(list_goals("todos")))
        elif text == "/decisiones" or text.startswith("/decisiones "):
            from mi_muse.decisions import (
                format_decisions,
                list_decisions,
                search_decisions,
            )

            query = text.removeprefix("/decisiones").strip()
            self.send(
                chat_id,
                format_decisions(
                    search_decisions(query) if query else list_decisions("todas")
                ),
            )
        elif text == "/briefing":
            from mi_muse.proactive import compose_briefing

            self.send(chat_id, compose_briefing())
        elif text == "/ideas":
            from mi_muse.proactive import format_ideas, list_ideas

            self.send(chat_id, format_ideas(list_ideas()))
        elif text.startswith(("/idea_aceptar ", "/idea_descartar ")):
            from mi_muse.proactive import accept_idea, discard_idea

            command, _, arg = text.partition(" ")
            try:
                idea_id = int(arg)
            except ValueError:
                self.send(chat_id, f"Uso: {command} <id>")
                return
            self.send(
                chat_id,
                accept_idea(idea_id)
                if command == "/idea_aceptar"
                else discard_idea(idea_id),
            )
        elif text == "/reglas":
            from mi_muse.rules import format_rules

            self.send(chat_id, format_rules())
        elif text == "/actividad":
            from mi_muse.activity import format_activity, list_activity

            self.send(chat_id, format_activity(list_activity()))
        elif text == "/skills":
            from mi_muse.skills import list_skills

            skills = list_skills()
            self.send(
                chat_id,
                "\n".join(f"- {s['nombre']}: {s['descripcion']}" for s in skills)
                or "Todavía no hay skills guardadas.",
            )
        elif text == "/tareas":
            tasks = list_tasks()
            self.send(
                chat_id,
                "\n".join(
                    f"#{t['id']} {'activa' if t['activa'] else 'cancelada'} · "
                    f"{t['nombre']} · {t['cron']}"
                    for t in tasks
                )
                or "No hay tareas programadas.",
            )
        else:
            self._ask_agent(chat_id, text)

    # ------------------------------------------------------------ loop
    def run(self) -> None:
        offset_file = Path.cwd() / "data" / "telegram-offset.txt"
        offset_file.parent.mkdir(parents=True, exist_ok=True)
        offset = 0
        if offset_file.exists():
            try:
                offset = int(offset_file.read_text().strip())
            except ValueError:
                offset = 0
        print("Bot de Telegram en marcha. Ctrl+C para parar.")
        if not allowed_user_ids():
            print(
                "Aviso: TELEGRAM_ALLOWED_USER_IDS está vacío; el bot solo "
                "dirá tu id y no obedecerá a nadie."
            )
        while True:
            try:
                response = self._api(
                    "getUpdates", {"offset": offset, "timeout": 50}
                )
                for update in response.get("result", []):
                    offset = update["update_id"] + 1
                    offset_file.write_text(str(offset), encoding="utf-8")
                    self.handle_update(update)
            except KeyboardInterrupt:
                raise
            except Exception as exc:
                print(f"Error en el bot: {exc}. Reintento en 5 s.")
                time.sleep(5)


def run_telegram() -> None:
    from dotenv import load_dotenv

    load_dotenv()
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit(
            "Falta TELEGRAM_BOT_TOKEN en .env. Crea el bot con @BotFather "
            "en Telegram (/newbot) y pega el token que te dé."
        )
    TelegramBot(token).run()


def notify_telegram(text: str) -> bool:
    """Envía un aviso a los usuarios autorizados (para el scheduler)."""
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    ids = allowed_user_ids()
    if not token or not ids:
        return False
    bot = TelegramBot(token)
    for user_id in ids:
        # En chat privado, chat_id == user_id.
        bot.send(user_id, text)
    return True
