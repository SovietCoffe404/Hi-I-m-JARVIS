"""Lo que recibe cualquier cerebro, local o en la nube. Un solo formato = el mismo contexto para todos."""
from dataclasses import dataclass, field
from typing import Callable

MAX_STEPS = 6
TOO_MANY_STEPS = ("Me detuve después de varios pasos con herramientas sin llegar a una respuesta. "
                  "¿Lo intentamos de otra forma?")


@dataclass
class Turn:
    message: str                                   # mensaje final (con documentos o resultados web)
    system: str                                    # personalidad + reglas + memoria + resumen
    executor: object                               # ejecuta las herramientas
    history: list = field(default_factory=list)    # [{"role","content"}]
    images: list = field(default_factory=list)     # [(base64, mime)]
    tools: list = field(default_factory=list)
    user_text: str = ""                            # lo que escribió el usuario, sin añadidos
    on_text: Callable = lambda delta: None         # texto nuevo para mostrar en vivo
    on_reset: Callable = lambda: None              # descartar lo mostrado (se va a reintentar)
    should_stop: Callable = lambda: False
    max_tokens: int = 1536
    truncated: bool = False                        # la respuesta se cortó por longitud

    @property
    def tool_names(self):
        return [t["function"]["name"] for t in self.tools]


class StreamGate:
    """Deja pasar el texto en vivo, pero nunca muestra una llamada a herramienta como si fuera respuesta."""
    TAG = "<tool_call>"

    def __init__(self, emit, has_tools: bool):
        self.emit, self.has_tools = emit, has_tools
        self.pending, self.started, self.closed = "", False, False

    def feed(self, delta: str):
        if not delta or self.closed:
            return
        self.pending += delta
        if not self.has_tools:
            self._flush(self.pending)
            return
        if not self.started:
            head = self.pending.lstrip()
            if not head or self.TAG.startswith(head) or "```json".startswith(head):
                return
            if head.startswith((self.TAG, "{", "```json", "<|python_tag|>")):
                self.closed = True
                return
            self.started = True
        if self.TAG in self.pending:
            self._flush(self.pending.split(self.TAG)[0])
            self.closed = True
            return
        # Lo último podría ser el inicio de "<tool_call>": se retiene
        cut = self.pending.rfind("<")
        if cut >= 0 and self.TAG.startswith(self.pending[cut:]):
            keep = self.pending[cut:]
            self._flush(self.pending[:cut])
            self.pending = keep
        else:
            self._flush(self.pending)

    def _flush(self, text):
        if text:
            self.emit(text)
        self.pending = ""
