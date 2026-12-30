"""Interfaz web local mínima: chat y paneles, sin dependencias.

`mi-muse web` levanta un servidor de la librería estándar en
127.0.0.1 (puerto MUSE_WEB_PORT, 8765 por defecto). Solo escucha en
local salvo que cambies MUSE_WEB_HOST expresamente: no tiene
contraseña, así que no lo expongas a internet.

- Chat con tu Muse, con aprobaciones en la propia página.
- Paneles de solo lectura: recuerdos, personas, objetivos, tareas,
  ideas y actividad.
"""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from langgraph.types import Command

from mi_muse.identity import agent_name, user_name
from mi_muse.intents import Intent, detect_intent, resolve_intent

PAGE = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__AGENT__ · tu Muse</title>
<style>
body{font-family:system-ui,sans-serif;margin:0;background:#111827;color:#e5e7eb}
header{padding:1rem 1.5rem;background:#1f2937}
main{display:grid;grid-template-columns:2fr 1fr;gap:1rem;padding:1rem;max-width:1200px;margin:auto}
@media(max-width:800px){main{grid-template-columns:1fr}}
.card{background:#1f2937;border-radius:12px;padding:1rem;margin-bottom:1rem}
#chat{height:50vh;overflow:auto;white-space:pre-wrap}
.msg{margin:.5rem 0}.yo{color:#93c5fd}.muse{color:#e5e7eb}
input,button{font:inherit;padding:.6rem;border-radius:8px;border:1px solid #374151}
input{width:75%;background:#111827;color:#e5e7eb}
button{background:#2563eb;color:white;cursor:pointer}
pre{white-space:pre-wrap;font-size:.9rem}
.aprobacion{background:#78350f;padding:.8rem;border-radius:8px;margin:.5rem 0}
</style></head><body>
<header><h1>__AGENT__</h1><p>Tu agente personal, __USER__. Todo local.</p></header>
<main>
<section class="card"><h2>Chat</h2><div id="chat"></div>
<div id="aprobacion"></div>
<input id="texto" placeholder="Escríbele…" onkeydown="if(event.key==='Enter')enviar()">
<button onclick="enviar()">Enviar</button></section>
<aside id="paneles"></aside>
</main>
<script>
const chat=document.getElementById('chat');
function pinta(quien,texto){const d=document.createElement('div');
 d.className='msg '+(quien==='Tú'?'yo':'muse');
 d.textContent=quien+': '+texto;chat.appendChild(d);chat.scrollTop=chat.scrollHeight;}
async function enviar(){const i=document.getElementById('texto');
 const mensaje=i.value.trim();if(!mensaje)return;i.value='';
 pinta('Tú',mensaje);
 const r=await fetch('/api/chat',{method:'POST',
  headers:{'Content-Type':'application/json'},
  body:JSON.stringify({mensaje})});
 muestra(await r.json());}
function muestra(d){if(d.respuesta)pinta('__AGENT__',d.respuesta);
 const a=document.getElementById('aprobacion');a.innerHTML='';
 if(d.aprobacion){const div=document.createElement('div');
  div.className='aprobacion';
  div.textContent='⚠ Quiere hacer: '+JSON.stringify(d.aprobacion.acciones);
  const si=document.createElement('button');si.textContent='✅ Aprobar';
  si.onclick=()=>decide(true);
  const no=document.createElement('button');no.textContent='❌ Rechazar';
  no.onclick=()=>decide(false);
  div.append(si,no);a.appendChild(div);}}
async function decide(aprobado){const r=await fetch('/api/aprobar',
 {method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({aprobado})});muestra(await r.json());}
async function paneles(){const r=await fetch('/api/estado');
 const d=await r.json();const aside=document.getElementById('paneles');
 aside.innerHTML='';
 for(const [titulo,texto] of Object.entries(d)){
  const s=document.createElement('section');s.className='card';
  const h=document.createElement('h2');h.textContent=titulo;
  const pre=document.createElement('pre');pre.textContent=texto;
  s.append(h,pre);aside.appendChild(s);}}
paneles();
</script></body></html>
"""


def estado() -> dict:
    """Paneles de solo lectura para la web."""
    from mi_muse.activity import format_activity, list_activity
    from mi_muse.goals import format_goals, list_goals
    from mi_muse.memory import list_memories
    from mi_muse.people import format_people, list_people
    from mi_muse.proactive import format_ideas, list_ideas
    from mi_muse.scheduler import list_tasks

    memories = list_memories()
    tasks = list_tasks()
    return {
        "Recuerdos": "\n".join(
            f"#{m['id']} [{m['categoria']}] {m['texto']}" for m in memories
        )
        or "Sin recuerdos guardados.",
        "Personas": format_people(list_people()),
        "Objetivos": format_goals(list_goals("todos")),
        "Tareas": "\n".join(
            f"#{t['id']} {'activa' if t['activa'] else 'cancelada'} · "
            f"{t['nombre']} · {t['cron']}"
            for t in tasks
        )
        or "No hay tareas programadas.",
        "Ideas": format_ideas(list_ideas()),
        "Actividad": format_activity(list_activity(15)),
    }


class WebApp:
    """Estado de la web: agente y aprobación pendiente del chat."""

    def __init__(self, agent=None):
        self._agent = agent
        self.pending_actions: list[dict] = []
        # Intención explícita («recuerda que…») esperando decisión.
        self.pending_intent: Intent | None = None

    @property
    def agent(self):
        if self._agent is None:
            from mi_muse.agent import build_agent

            self._agent = build_agent()
        return self._agent

    def _deliver(self, result: dict) -> dict:
        interrupts = result.get("__interrupt__") or []
        if interrupts:
            actions = []
            for interrupt in interrupts:
                value = interrupt.value if hasattr(interrupt, "value") else interrupt
                actions.extend(value.get("action_requests", []))
            self.pending_actions = actions
            return {
                "aprobacion": {
                    "acciones": [
                        {"nombre": a.get("name"), "args": a.get("args", {})}
                        for a in actions
                    ]
                }
            }
        self.pending_actions = []
        return {"respuesta": str(result["messages"][-1].content)}

    def chat(self, mensaje: str) -> dict:
        # Orden explícita («recuerda que…»): router de intenciones
        # compartido, con la aprobación de la propia página. No pasa
        # por el modelo.
        intent = detect_intent(mensaje)
        if intent is not None:
            self.pending_intent = intent
            return {
                "aprobacion": {
                    "acciones": [
                        {"nombre": intent.kind, "args": {"texto": intent.text}}
                    ]
                }
            }
        from mi_muse.cli import _payload

        config = {"configurable": {"thread_id": "web-1"}}
        result = self.agent.invoke(_payload(mensaje), config)
        return self._deliver(result)

    def approve(self, aprobado: bool) -> dict:
        if self.pending_intent is not None:
            intent, self.pending_intent = self.pending_intent, None
            message = resolve_intent(
                intent, aprobado, thread="web-1", source="web"
            )
            return {"respuesta": message}
        if not self.pending_actions:
            return {"respuesta": "No hay ninguna acción esperando aprobación."}
        from mi_muse.activity import log_activity

        for action in self.pending_actions:
            log_activity(
                "web",
                str(action.get("name", "?")),
                "aprobada" if aprobado else "rechazada",
                str(action.get("args", {})),
            )
        decisions = [
            {"type": "approve"}
            if aprobado
            else {"type": "reject", "message": "No aprobado en la web."}
            for _ in self.pending_actions
        ]
        config = {"configurable": {"thread_id": "web-1"}}
        result = self.agent.invoke(
            Command(resume={"decisions": decisions}), config
        )
        return self._deliver(result)


def make_handler(app: WebApp):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # silencio en consola
            pass

        def _send(self, code: int, body: bytes, content_type: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data: dict, code: int = 200) -> None:
            self._send(
                code,
                json.dumps(data, ensure_ascii=False).encode("utf-8"),
                "application/json; charset=utf-8",
            )

        def do_GET(self):
            if self.path == "/":
                page = PAGE.replace("__AGENT__", agent_name()).replace(
                    "__USER__", user_name()
                )
                self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            elif self.path == "/api/estado":
                self._json(estado())
            else:
                self._json({"error": "no encontrado"}, 404)

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length", 0))
                data = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, json.JSONDecodeError):
                self._json({"error": "JSON no válido"}, 400)
                return
            try:
                if self.path == "/api/chat":
                    mensaje = str(data.get("mensaje", "")).strip()
                    if not mensaje:
                        self._json({"error": "mensaje vacío"}, 400)
                        return
                    self._json(app.chat(mensaje))
                elif self.path == "/api/aprobar":
                    self._json(app.approve(bool(data.get("aprobado"))))
                else:
                    self._json({"error": "no encontrado"}, 404)
            except Exception as exc:
                self._json({"error": f"Error del agente: {exc}"}, 500)

    return Handler


def make_server(host: str | None = None, port: int | None = None, agent=None):
    host = host or os.getenv("MUSE_WEB_HOST", "127.0.0.1")
    port = port if port is not None else int(os.getenv("MUSE_WEB_PORT", "8765"))
    return ThreadingHTTPServer((host, port), make_handler(WebApp(agent)))


def run_web(host: str | None = None, port: int | None = None) -> None:
    from dotenv import load_dotenv

    load_dotenv()
    server = make_server(host, port)
    bound_host, bound_port = server.server_address[:2]
    print(f"Tu Muse en http://{bound_host}:{bound_port}  (Ctrl+C para parar)")
    if bound_host not in {"127.0.0.1", "localhost", "::1"}:
        print(
            "⚠ Escuchando fuera de local y sin contraseña: cualquiera "
            "en la red puede hablar con tu Muse. Úsalo solo en redes "
            "de confianza."
        )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nWeb parada.")
    finally:
        server.server_close()
