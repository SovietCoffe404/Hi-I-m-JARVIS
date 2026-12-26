"""Motor de modelos integrado: llama.cpp corre dentro de JARVIS (sin Ollama ni otros programas).

- Carga modelos GGUF desde la carpeta de modelos.
- Mantiene cargados los últimos 2 modelos usados para responder rápido.
- Usa la GPU si la versión instalada de llama.cpp la soporta (Vulkan/CUDA); si no, la CPU.
"""
import base64
import os
import threading
import time
from collections import OrderedDict

from core.engine.chat_template import STOP_STRINGS, parse_tool_calls, render
from core.engine.errors import Cancelled, EngineError

CHATML = (
    "{% for m in messages %}{{ '<|im_start|>' + m['role'] + '\n' + m['content'] + '<|im_end|>\n' }}{% endfor %}"
    "{% if add_generation_prompt %}{{ '<|im_start|>assistant\n' }}{% endif %}"
)
VISION_HANDLERS = {"qwen2.5-vl": "Qwen25VLChatHandler", "mtmd": "MTMDChatHandler"}
MAX_IMAGE_SIDE = 896   # imágenes más grandes = muchos más tokens = mucho más lento en CPU


def shrink_image(image_b64: str, mime: str, max_side: int = MAX_IMAGE_SIDE):
    try:
        import cv2
        import numpy as np
        img = cv2.imdecode(np.frombuffer(base64.b64decode(image_b64), np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            return image_b64, mime
        h, w = img.shape[:2]
        scale = max_side / max(h, w)
        if scale < 1:
            img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        return (base64.b64encode(buf.tobytes()).decode("ascii"), "image/jpeg") if ok else (image_b64, mime)
    except Exception:
        return image_b64, mime


class LocalEngine:
    def __init__(self):
        self._loaded = OrderedDict()     # ruta -> {"llm", "template", "bos", "eos"}
        self._lock = threading.RLock()
        self.n_ctx = 16384
        self.gpu_layers = -1             # -1 = todo a la GPU si existe; la versión solo-CPU lo ignora
        self.max_loaded = 2
        self.truncated = False           # la última respuesta se cortó por longitud
        self._stale = False              # cambió un ajuste: recargar los modelos la próxima vez

    def configure(self, n_ctx: int = None, gpu_layers: int = None):
        changed = (n_ctx and n_ctx != self.n_ctx) or (gpu_layers is not None and gpu_layers != self.gpu_layers)
        if n_ctx:
            self.n_ctx = int(n_ctx)
        if gpu_layers is not None:
            self.gpu_layers = int(gpu_layers)
        if changed:
            self._stale = True           # sin esperar aquí: la ventana no debe congelarse

    @staticmethod
    def available() -> tuple:
        try:
            import llama_cpp
            return True, getattr(llama_cpp, "__version__", "")
        except Exception as e:
            return False, f"{type(e).__name__}: {e}"

    @staticmethod
    def gpu_enabled() -> bool:
        try:
            import llama_cpp
            return bool(llama_cpp.llama_supports_gpu_offload())
        except Exception:
            return False

    # ---------- carga ----------
    def _evict(self):
        while len(self._loaded) >= self.max_loaded:
            _, entry = self._loaded.popitem(last=False)
            close = getattr(entry["llm"], "close", None)
            if close:
                close()

    def _open(self, path: str, mmproj: str = None, handler: str = None):
        from llama_cpp import Llama
        kwargs = dict(model_path=path, n_ctx=self.n_ctx, verbose=False)
        if mmproj:
            from llama_cpp import llama_chat_format
            cls = getattr(llama_chat_format, VISION_HANDLERS.get(handler or "mtmd", "MTMDChatHandler"))
            kwargs["chat_handler"] = cls(clip_model_path=mmproj, verbose=False)
        try:
            return Llama(n_gpu_layers=self.gpu_layers, **kwargs)
        except Exception:
            if self.gpu_layers == 0:
                raise
            return Llama(n_gpu_layers=0, **kwargs)   # la GPU falló: se reintenta en CPU

    def _get(self, path: str, mmproj: str = None, handler: str = None) -> dict:
        if self._stale:
            self._evict_all()
            self._stale = False
        key = f"{path}|{mmproj or ''}"
        if key in self._loaded:
            self._loaded.move_to_end(key)
            return self._loaded[key]
        if not os.path.exists(path):
            raise EngineError(f"No encuentro el archivo del modelo: {path}")
        self._evict()
        try:
            llm = self._open(path, mmproj, handler)
        except ImportError:
            raise
        except Exception as e:
            raise EngineError(f"No pude cargar el modelo ({type(e).__name__}: {e}). "
                              "Puede faltar memoria RAM o el archivo estar incompleto.") from e
        template = (getattr(llm, "metadata", None) or {}).get("tokenizer.chat_template") or CHATML
        entry = {"llm": llm, "template": template, "bos": self._token_text(llm, "bos"),
                 "eos": self._token_text(llm, "eos")}
        self._loaded[key] = entry
        return entry

    @staticmethod
    def _token_text(llm, which: str) -> str:
        try:
            token = llm.token_bos() if which == "bos" else llm.token_eos()
            return llm.detokenize([token], special=True).decode("utf-8", errors="ignore")
        except Exception:
            return ""

    def unload_all(self):
        with self._lock:
            self._evict_all()

    def _evict_all(self):
        while self._loaded:
            _, entry = self._loaded.popitem()
            close = getattr(entry["llm"], "close", None)
            if close:
                close()

    # ---------- texto con herramientas ----------
    def chat(self, path: str, messages: list, tools=None, max_tokens: int = 1024,
             should_stop=lambda: False, temperature: float = 0.3, on_text=None):
        """Una respuesta del modelo. Devuelve (texto, llamadas_a_herramientas)."""
        tool_names = [t["function"]["name"] for t in tools or []]
        with self._lock:
            entry = self._get(path)
            llm = entry["llm"]
            messages = list(messages)
            self.truncated = False
            while True:
                prompt = render(entry["template"], messages, tools, entry["bos"], entry["eos"])
                tokens = llm.tokenize(prompt.encode("utf-8"), add_bos=False, special=True)
                if len(tokens) + max_tokens <= self.n_ctx:
                    break
                # Demasiado largo: se olvida lo más viejo de la conversación (nunca el sistema ni el último mensaje)
                if len(messages) > 2:
                    messages.pop(1)
                    continue
                raise EngineError(f"El mensaje es demasiado largo para el modelo ({len(tokens)} tokens; "
                                  f"máximo {self.n_ctx - max_tokens}). Sube el contexto en Modelos o acórtalo.")
            text = []
            for chunk in llm.create_completion(tokens, max_tokens=max_tokens, temperature=temperature,
                                               top_p=0.9, repeat_penalty=1.1, stop=STOP_STRINGS, stream=True):
                if should_stop():
                    raise Cancelled()
                delta = chunk["choices"][0].get("text", "")
                text.append(delta)
                self.truncated = chunk["choices"][0].get("finish_reason") == "length"
                if on_text and delta:
                    on_text(delta)
        return parse_tool_calls("".join(text), tool_names)

    def complete(self, path: str, prompt_text: str, max_tokens: int = 400, should_stop=lambda: False) -> str:
        text, _ = self.chat(path, [{"role": "user", "content": prompt_text}], None, max_tokens, should_stop, 0.2)
        return text

    # ---------- visión ----------
    def vision(self, path: str, mmproj: str, handler: str, system: str, prompt: str, images: list,
               max_tokens: int = 1024, should_stop=lambda: False, history=None, on_text=None) -> str:
        """images: [(base64, mime)]. history: conversación reciente, para entender preguntas de seguimiento."""
        content = [{"type": "text", "text": prompt}]
        for b64, mime in images:
            b64, mime = shrink_image(b64, mime or "image/jpeg")
            content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})
        messages = [{"role": "system", "content": system}] + [
            {"role": m["role"], "content": str(m.get("content", ""))[:1500]} for m in (history or [])[-6:]] + [
            {"role": "user", "content": content}]
        with self._lock:
            llm = self._get(path, mmproj, handler)["llm"]
            self.truncated = False
            parts, started = [], False
            for chunk in llm.create_chat_completion(messages=messages, max_tokens=max_tokens,
                                                    temperature=0.2, stream=True):
                if should_stop():
                    raise Cancelled()
                delta = chunk["choices"][0].get("delta", {}).get("content") or ""
                self.truncated = chunk["choices"][0].get("finish_reason") == "length"
                if not started:
                    delta = delta.lstrip(":;,. \n")   # este modelo a veces empieza con ": "
                    started = bool(delta)
                if delta:
                    parts.append(delta)
                    if on_text:
                        on_text(delta)
        return "".join(parts).strip()

    # ---------- diagnóstico ----------
    def benchmark(self, path: str) -> tuple:
        start = time.time()
        with self._lock:
            loaded = time.time()
            llm = self._get(path)["llm"]
            load_s = time.time() - loaded
            t0 = time.time()
            out = llm.create_completion("Cuenta del 1 al 20:", max_tokens=40, temperature=0)
            gen_s = max(time.time() - t0, 1e-6)
        tokens = out.get("usage", {}).get("completion_tokens", 40)
        return time.time() - start, load_s, tokens / gen_s


ENGINE = LocalEngine()
