"""Router de intenciones explícitas, compartido por las interfaces.

Algunas órdenes no deben depender de que el modelo decida llamar a
una herramienta: si Javier dice «recuerda que…», tiene que guardarse
(y con su aprobación), también con un modelo local pequeño que a
veces responde como si hubiera recordado sin llamar a `recordar`.

Este módulo es la única casa de esas intenciones:

- `detect_intent(text)` reconoce la orden y devuelve un `Intent`,
  o `None` si el mensaje es conversación normal y debe ir al agente.
- `resolve_intent(intent, approved, ...)` ejecuta o descarta la
  intención tras la aprobación humana, registrando actividad e
  historial. Las interfaces con aprobación asíncrona (botones de
  Telegram, web) guardan el `Intent` pendiente y lo resuelven cuando
  llega la decisión.
- `execute_intent(intent, approve=..., ...)` es el atajo para
  interfaces que pueden preguntar en el acto (terminal, voz):
  `approve` es un callable inyectable que recibe el `Intent` y
  devuelve True/False.

Alcance deliberadamente acotado: solo órdenes explícitas en
imperativo al principio del mensaje. No se interceptan preguntas
(«¿recuerdas qué te dije?») ni menciones a mitad de frase. Lo
implícito —un dato duradero dicho de pasada— sigue siendo trabajo
de la herramienta `recordar` del modelo; esta lista no debe crecer
frase a frase.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

# Intención de recordar: formas claras y cerradas, imperativo inicial.
# «recuerda que…», «recuerda: …», «guarda en memoria que…»,
# «apunta que…» y el comando garantizado «/recordar …».
_REMEMBER = re.compile(
    r"^(?:/recordar|recuerda(?:\s+que)?|guarda\s+en\s+(?:tu\s+)?memoria(?:\s+que)?|"
    r"apunta(?:\s+que)?)\s*[:,-]?\s+(.+)$",
    re.IGNORECASE | re.DOTALL,
)

# Registro de intenciones: (tipo, patrón). Añadir una intención nueva
# es añadir una entrada aquí y su rama en `resolve_intent`, no tocar
# cada interfaz.
_PATTERNS: tuple[tuple[str, re.Pattern], ...] = (("recordar", _REMEMBER),)


@dataclass(frozen=True)
class Intent:
    """Orden explícita detectada, aún sin ejecutar."""

    kind: str  # p. ej. "recordar"
    text: str  # carga útil: en «recordar», el texto a guardar
    raw: str  # mensaje original tal como llegó

    def describe(self) -> str:
        """Texto para pedir aprobación, igual en todas las interfaces."""
        if self.kind == "recordar":
            return f"Guardar en memoria: «{self.text}»"
        return f"{self.kind}: «{self.text}»"


def detect_intent(user_text: str) -> Intent | None:
    """Intención explícita del mensaje, o None si va al agente."""
    raw = user_text.strip()
    for kind, pattern in _PATTERNS:
        match = pattern.match(raw)
        if not match:
            continue
        text = match.group(1).strip().rstrip(".")
        if text:
            return Intent(kind=kind, text=text, raw=raw)
    return None


def resolve_intent(
    intent: Intent,
    approved: bool,
    *,
    thread: str,
    source: str,
) -> str:
    """Ejecuta o descarta la intención tras la aprobación humana.

    Registra actividad e historial del hilo y devuelve el mensaje
    para el usuario. `source` identifica la interfaz («cli»,
    «telegram», «web»…) en el registro de actividad.
    """
    from mi_muse.activity import log_activity
    from mi_muse.memory import add_memory, record_exchange

    if intent.kind != "recordar":  # pragma: no cover - registro cerrado
        raise ValueError(f"Intención desconocida: {intent.kind}")
    if not approved:
        log_activity(source, intent.kind, "rechazada", intent.text)
        message = "No lo guardo."
        record_exchange(thread, intent.raw, message)
        return message
    memory_id, is_new = add_memory(intent.text)
    log_activity(source, intent.kind, "aprobada", intent.text)
    message = (
        f"Recuerdo guardado (#{memory_id}): {intent.text}"
        if is_new
        else f"Ese recuerdo ya existía (#{memory_id})."
    )
    record_exchange(thread, intent.raw, message)
    return message


def execute_intent(
    intent: Intent,
    *,
    thread: str,
    source: str,
    approve: Callable[[Intent], bool],
) -> str:
    """Pide aprobación con el callable de la interfaz y resuelve."""
    return resolve_intent(
        intent, bool(approve(intent)), thread=thread, source=source
    )
