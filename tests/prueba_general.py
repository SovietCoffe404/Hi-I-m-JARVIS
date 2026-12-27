"""Prueba general de JARVIS con modelos, internet, micrófono y voz simulados. No toca tus chats ni ajustes.

Uso, desde la carpeta del proyecto:  python tests/prueba_general.py
Por ahora solo se ha ejecutado en Linux."""
import base64
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import types
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import MagicMock

os.environ["QT_QPA_PLATFORM"] = "offscreen"
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DST = os.path.join(tempfile.mkdtemp(), "jarvis")
shutil.copytree(SRC, DST, ignore=shutil.ignore_patterns(
    ".git", ".venv", "venv", "modelos", "build", "dist", "*.db", "jarvis_config.json*", "__pycache__"))
HOME = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["USERPROFILE"] = HOME
os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = os.path.join(HOME, "AppData")
for d in ("Desktop", "Documents", "Downloads", "Pictures"):
    os.makedirs(os.path.join(HOME, d))
sys.path.insert(0, DST)
os.chdir(DST)

# En Windows, el Escritorio y las demás carpetas se piden al sistema: aquí deben ser siempre las temporales
import core.app_paths
core.app_paths._known_folder = lambda guid: None
FOLDERS = core.app_paths.user_folders()
if any(not os.path.abspath(p).startswith(os.path.abspath(HOME)) for p in FOLDERS.values()):
    sys.exit(f"Prueba detenida para no tocar tus carpetas reales: {FOLDERS}")

for name in ["whisper", "sounddevice", "edge_tts", "torch", "diffusers", "anthropic", "openai",
             "ddgs", "duckduckgo_search", "pyperclip", "pypdf", "bs4", "huggingface_hub"]:
    sys.modules[name] = MagicMock()
fake_psutil = MagicMock()
fake_psutil.virtual_memory.return_value.total = 32 * 1024 ** 3
fake_psutil.cpu_count.return_value = 16
fake_psutil.cpu_percent.return_value = 12.5
sys.modules["psutil"] = fake_psutil
store = {}
kr = types.ModuleType("keyring")
kr.get_password = lambda s, k: store.get((s, k))
kr.set_password = lambda s, k, v: store.__setitem__((s, k), v)
sys.modules["keyring"] = kr
stub = types.ModuleType("audio.player")
stub.AudioPlayer = MagicMock
sys.modules["audio.player"] = stub


# ---------------- llama.cpp simulado (con la plantilla real de Qwen2.5) ----------------
QWEN = open(os.path.join(DST, "tests", "qwen2.5.jinja"), encoding="utf-8").read()


class FakeLlama:
    script = []
    prompts = []
    vision_msgs = []
    loads = []
    delay = 0.0
    chunks_sent = 0
    fail_gpu = False
    vision_reply = None

    def __init__(self, model_path, n_ctx=4096, verbose=False, n_gpu_layers=0, chat_handler=None):
        if FakeLlama.fail_gpu and n_gpu_layers != 0:
            raise RuntimeError("GPU no soportada")
        FakeLlama.loads.append((os.path.basename(os.path.dirname(model_path)), n_gpu_layers, chat_handler))
        self.metadata = {"tokenizer.chat_template": QWEN}

    def tokenize(self, b, add_bos=False, special=True):
        FakeLlama.prompts.append(b.decode())
        return list(range(len(b) // 3))

    def token_bos(self):
        return 1

    def token_eos(self):
        return 2

    def detokenize(self, toks, special=True):
        return b"<|endoftext|>" if toks == [2] else b""

    def create_completion(self, prompt, max_tokens=16, stream=False, **kw):
        if not stream:
            return {"choices": [{"text": "1 2 3"}], "usage": {"completion_tokens": 20}}
        text = FakeLlama.script.pop(0) if FakeLlama.script else "Respuesta de prueba."
        return self._gen(text)

    def _gen(self, text):
        for i in range(0, len(text), 4):
            time.sleep(FakeLlama.delay)
            FakeLlama.chunks_sent += 1
            yield {"choices": [{"text": text[i:i + 4]}]}

    def create_chat_completion(self, messages, stream=False, **kw):
        FakeLlama.vision_msgs.append(messages)
        return iter([{"choices": [{"delta": {"content": FakeLlama.vision_reply or "Veo una imagen de prueba."}}]}])

    def close(self):
        pass


llama_cpp = types.ModuleType("llama_cpp")
llama_cpp.__version__ = "0.3.38-test"
llama_cpp.Llama = FakeLlama
llama_cpp.llama_supports_gpu_offload = lambda: False
chat_fmt = types.ModuleType("llama_cpp.llama_chat_format")


class FakeHandler:
    def __init__(self, clip_model_path, verbose=False):
        self.clip = clip_model_path


chat_fmt.Qwen25VLChatHandler = FakeHandler
chat_fmt.MTMDChatHandler = FakeHandler
llama_cpp.llama_chat_format = chat_fmt
sys.modules["llama_cpp"] = llama_cpp
sys.modules["llama_cpp.llama_chat_format"] = chat_fmt


def text(t):
    return t


def tool(name, args):
    return "<tool_call>\n" + json.dumps({"name": name, "arguments": args}) + "\n</tool_call>"


# ---------------- Hugging Face simulado ----------------
class HF:
    requests = []


class HFHandler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        HF.requests.append((self.path, self.headers.get("Range")))
        if self.path.startswith("/api/models/"):
            body = json.dumps({"siblings": [{"rfilename": "Model-Q8_0.gguf"}, {"rfilename": "Model-Q4_K_M.gguf"},
                                            {"rfilename": "mmproj-Model-f16.gguf"}]}).encode()
            self.send_response(200)
        else:
            data = b"G" * 4000
            rng = self.headers.get("Range")
            if rng:
                start = int(rng.split("=")[1].split("-")[0])
                data = data[start:]
                self.send_response(206)
            else:
                self.send_response(200)
            body = data
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


hf_server = ThreadingHTTPServer(("127.0.0.1", 18765), HFHandler)
threading.Thread(target=hf_server.serve_forever, daemon=True).start()

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication, QPushButton

app = QApplication([])
results = []


def pump(seconds=1.0):
    end = time.time() + seconds
    while time.time() < end:
        QCoreApplication.processEvents()
        time.sleep(0.01)


def check(label, cond):
    print(("OK   " if cond else "FALLA"), label)
    results.append(bool(cond))



import sqlite3
from PySide6.QtWidgets import QLabel, QTextBrowser
from PySide6.QtCore import QThread, QMimeData, QUrl
from core import context as cx, documents, model_registry as reg, honesty
from core.brains.base import StreamGate, Turn
from core.conversations import ConversationStore, make_title
from core.engine.llm_engine import ENGINE
from core.tasks import pick_role
from core.tool_selector import select_tools

# ============ A) contexto ============
img = {"id": 1, "kind": "image", "filename": "foto.png", "base64": "eA==", "mime": "image/png"}
pdf = {"id": 2, "kind": "text", "filename": "manual_lm7805.pdf", "content": "El regulador LM7805 soporta un voltaje maximo de entrada de 35 V. " * 5}
shelf = [img, pdf]
P = lambda t, last=(), sh=shelf: [f["filename"] for f in cx.pick_files(t, [], sh, last)]
check("Imagen: '¿qué ves en la imagen?' la reutiliza", P("¿qué ves en la imagen?") == ["foto.png"])
check("Imagen: '¿de qué color es?' justo después la reutiliza", P("¿de qué color es?", [1]) == ["foto.png"])
check("Imagen: '¿y el fondo?' justo después la reutiliza", P("¿y el fondo?", [1]) == ["foto.png"])
check("Imagen: otro tema no la arrastra", P("¿quién inventó el transistor?", [1]) == [])
check("Imagen: 'genera una imagen de un casco' NO manda la foto anterior", P("genera una imagen de un casco", [1]) == [])
check("Documento: 'resúmelo' justo después lo reutiliza", P("resúmelo", [2]) == ["manual_lm7805.pdf"])
check("Documento: 'según el documento…' varios turnos después", P("según el documento, ¿qué soporta?") == ["manual_lm7805.pdf"])
check("Documento: pregunta relacionada sin nombrarlo", P("¿cuál es el voltaje máximo de entrada?", [2]) == ["manual_lm7805.pdf"])
check("Documento: otro tema no lo arrastra", P("¿quién inventó el transistor?", [2]) == [])
check("Se puede nombrar el archivo", P("compara con manual_lm7805") == ["manual_lm7805.pdf"])
check("'crea un archivo notas.txt' no arrastra documentos", P("crea un archivo notas.txt en el escritorio", [2]) == [])
check("Seguimiento de código sigue en programación", pick_role("ahora agrégale comentarios", [], "code") == "code")

def M(i, role, text, **meta): return {"id": i, "role": role, "content": text, "meta": meta}
msgs = []
for i in range(30):
    msgs += [M(i * 2 + 1, "user", f"pregunta {i} " + "a" * 300), M(i * 2 + 2, "assistant", f"respuesta {i} " + "b" * 700)]
c = cx.build(msgs, {"summary": "", "summary_upto": 0}, [{"text": "Mi impresora es una Ender 3"}], True)
size = sum(len(m["content"]) for m in c.history)
check("Historial local acotado y con lo más reciente", size <= cx.LOCAL_HISTORY and "respuesta 29" in c.history[-1]["content"])
check("Lo viejo queda apuntado aunque aún no haya resumen", "Resumen de lo que ya hablaron" in c.system_block() and "pregunta" in c.summary)
check("Los datos recordados van en el sistema", "Ender 3" in c.system_block())
c2 = cx.build(msgs, {"summary": "", "summary_upto": 0}, [], False)
check("En la nube cabe todo el historial", len(c2.history) == 60 and not c2.summary)
pend = cx.pending_summary(msgs, {"summary_upto": 0})
check("Detecta qué falta resumir", pend and pend[1] < 60)
check("Lo ya resumido no se resume otra vez", cx.pending_summary(msgs, {"summary_upto": pend[1]}) is None)
bad = [M(1, "user", "crea x"), M(2, "assistant", "mentira", trusted=False), M(3, "user", "hola"), M(4, "assistant", "falló", error=True), M(5, "user", "b"), M(6, "assistant", "ok")]
check("Errores y respuestas desmentidas no llegan a ningún modelo", [m["content"] for m in cx.build(bad, {}, [], True).history] == ["b", "ok"])

def gate(chunks, tools=True):
    out = []; g = StreamGate(out.append, tools)
    for ch in chunks: g.feed(ch)
    return "".join(out)
check("En vivo: texto normal pasa", gate(["Ho", "la ", "mundo"]) == "Hola mundo")
check("En vivo: una llamada a herramienta nunca se muestra", gate(["<to", "ol_call>\n{\"name\"", ": \"x\"}"]) == "" and gate(['{"name": "x"}']) == "")
check("En vivo: texto y luego llamada muestra solo el texto", gate(["Va. ", "<tool", "_call>{}"]) == "Va. ")
check("En vivo: un '<' normal no se pierde", gate(["a <", " b"]) == "a < b")
names = lambda t: {x["function"]["name"] for x in select_tools(t)}
check("Memoria: solo si el usuario lo pide", "remember_fact" in names("recuerda que mi impresora es una Ender") and "remember_fact" not in names("busca noticias de hoy"))

# ============ B) base de datos ============
dbp = os.path.join(HOME, "viejo.db")
db = sqlite3.connect(dbp)
db.execute("CREATE TABLE conversation (id INTEGER PRIMARY KEY, role TEXT, content TEXT, timestamp TEXT, notes TEXT)")
db.executemany("INSERT INTO conversation (role, content, timestamp, notes) VALUES (?,?,?,?)",
    [("user", "hola viejo", "2026-12-20T10:00:00", None), ("assistant", "respuesta vieja", "2026-12-20T10:00:05", '["📚 nota"]')])
db.commit(); db.close()
st = ConversationStore(dbp); ConversationStore(dbp)
ch = st.list_chats()
check("La conversación de la 1.0 se conserva, una sola vez", len(ch) == 1 and [m["content"] for m in st.messages(ch[0]["id"])] == ["hola viejo", "respuesta vieja"])
check("Búsqueda dentro de los mensajes", len(st.list_chats("respuesta vie")) == 1 and st.list_chats("100%") == [])
st.delete_chat(ch[0]["id"]); check("Eliminar se puede deshacer", st.list_chats() == [])
st.restore_chat(ch[0]["id"]); check("…y vuelve completa", len(st.messages(ch[0]["id"])) == 2)
check("Título legible", make_title("¿cuál es la mejor forma de soldar un ESP32 con cautín barato en casa?").startswith("¿Cuál es"))

# ============ C) app completa ============
import settings_store
import main as jm
from core.app_paths import get_models_dir
from ui.message import AssistantMessage, UserMessage
from ui.widgets import FileChip
MD = get_models_dir(settings_store.get_config())
def install(name, vision=False):
    d = reg.llm_dir(MD, name); os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "m.gguf"), "w").close()
    data = {"repo": "x/y", "model_file": "m.gguf", "mmproj_file": None, "handler": None}
    if vision:
        open(os.path.join(d, "mm.gguf"), "w").close(); data.update(mmproj_file="mm.gguf", handler="qwen2.5-vl")
    json.dump(data, open(os.path.join(d, "manifest.json"), "w"))

settings_store.save_config({"voice_enabled": False, "theme": "green", "user_name": "Santi", "web_mode": "needed"})
j = jm.JarvisApp(); w = j.window; j.show(); pump(1.5)
check("Sin modelos: aparece la tarjeta de preparación con tamaño", j.chat.setup.isVisible() and "GB" in j.chat.setup.text.text())
from core.engine import downloader
downloader.HF = "http://127.0.0.1:18765"
reg.download_hf = lambda repo, d, progress=None: os.makedirs(os.path.join(reg.hf_cache_dir(d), "models--" + repo.replace("/", "--"), "snapshots", "x"), exist_ok=True)
reg.download_whisper = lambda size, d, progress=None: (os.makedirs(reg.whisper_dir(d), exist_ok=True), open(os.path.join(reg.whisper_dir(d), f"{size}.pt"), "w").close())
j.chat.setup.btn.click()
end = time.time() + 20
while time.time() < end and j.settings.models._download is not None: pump(0.1)
pump(0.3)
check("Un clic descarga todo y la tarjeta desaparece", not j.settings.models.missing() and not j.chat.setup.isVisible())
check("Saludo con nombre", "Santi" in j.chat.hello.text())

def widgets(cls): return [x for x in (j.chat.msgs.itemAt(i).widget() for i in range(j.chat.msgs.count())) if isinstance(x, cls)]
def texts(wd): return " ".join([l.text() for l in wd.findChildren(QLabel)] + [t.toPlainText() for t in wd.findChildren(QTextBrowser)])
def last(): return texts(widgets(AssistantMessage)[-1])
def idle(t=15):
    end = time.time() + t
    while time.time() < end and j.worker is not None: pump(0.03)
    pump(0.15)
def send(t, files=None):
    n = len(FakeLlama.prompts)
    if files: j.composer.pending = list(files)
    j.composer.set_text(t); j.composer.submit(); idle()
    return FakeLlama.prompts[n:]

threads = []
orig = AssistantMessage.add_text
AssistantMessage.add_text = lambda self, d: (threads.append(QThread.currentThread() is app.thread()), orig(self, d))[1]
FakeLlama.delay = 0.01
FakeLlama.script = ["El transistor se inventó en **1947**.\n\n```python\nprint('hola')\n```\nListo."]
p = send("¿quién inventó el transistor?")
FakeLlama.delay = 0
check("Escribe en vivo y siempre desde el hilo de la ventana", len(threads) > 5 and all(threads))
m = widgets(AssistantMessage)[-1]
from ui.markdown_view import CodeBlock
check("Formato: negritas y bloque de código aparte", "1947" in last() and "**" not in last() and m.findChildren(CodeBlock)[0].code() == "print('hola')")
check("Avisa que viene del entrenamiento y qué modelo fue", "entrenamiento" in m.details.text() and "qwen2.5-7b" in m.details.text())
check("El chat aparece en la barra con título", list(j.side.rows.values())[0].title.full() == "¿Quién inventó el transistor?")
check("El prompt lleva sistema, herramientas y fecha", "<tools>" in p[0] and "Fecha del PC" in p[0] and "Carpetas del usuario" in p[0])

# contexto entre modelos distintos
FakeLlama.vision_reply = "Veo un escudo redondo rojo y azul."
send("¿qué ves?", [dict(img, id=None)])
vm = FakeLlama.vision_msgs[-1]
check("Visión recibe lo hablado antes con el modelo de chat", any("transistor" in str(x["content"]) for x in vm[1:-1]))
check("La imagen queda en contexto", j.composer.shelf.isVisible())
p = send("cuéntame un dato de historia de México")   # otro tema en medio
n = len(FakeLlama.vision_msgs)
send("¿de qué color es?")
check("Seguimiento sin adjuntar: vuelve a mirar la imagen", len(FakeLlama.vision_msgs) == n + 1 and "Seguí usando foto.png" in widgets(AssistantMessage)[-1].details.text())
p = send("dame ideas de regalo relacionadas con Capitán América")
check("El modelo de chat sabe lo que vio el de visión", "Veo un escudo redondo" in p[0] and "[Adjuntó: foto.png]" in p[0])
FakeLlama.script = ["```python\ndef suma(a, b):\n    return a + b\n```"]
send("escribe una función en python que sume")
check("Código va al modelo de programación", FakeLlama.loads[-1][0] == "qwen2.5-coder-7b")
p = send("ahora agrégale comentarios")
check("'ahora agrégale…' sigue en programación y ve el código", "def suma" in p[0] and "qwen2.5-coder-7b" in widgets(AssistantMessage)[-1].details.text())
send("resúmelo", [dict(pdf, id=None)])
p = send("¿cuál es el voltaje máximo de entrada?")
check("Pregunta sobre el documento sin adjuntarlo otra vez", "35 V" in p[-1].split("voltaje máximo de entrada?")[-1] and "manual_lm7805.pdf" in widgets(AssistantMessage)[-1].details.text())

# búsqueda con tema
seen = []
j.web_tools.search = lambda q, max_results=5: seen.append(q) or {"status": "ok", "results": [{"title": "t", "url": "https://www.python.org/", "snippet": "3.15"}]}
send("háblame de Python 3")
seen.clear(); send("¿y cuál es la última versión de eso?")
check("La búsqueda entiende de qué venían hablando", seen and "Python 3" in seen[0])
check("Fuentes de internet a la vista", "python.org" in widgets(AssistantMessage)[-1].details.text())
del j.web_tools.search

# caso real: «investígale en internet»
seen.clear()
j.web_tools.search = lambda q, max_results=5: seen.append(q) or {"status": "ok", "results": [{"title": "Avengers: Doomsday", "url": "https://ejemplo.org/doomsday", "snippet": "Película de Marvel"}]}
j.web_tools.fetch_page = lambda u, n=6000: {"status": "ok", "url": u, "content": "Relleno. " * 900 + "La trama de Avengers Doomsday reúne a los héroes contra Doom. " + "Otro. " * 900}
p = send("Dime la trama de Avenger Doom Day completa")
check("Una película se busca sola, sin pedirlo", seen == ["trama de Avenger Doom Day"])
check("Lee la página y entrega la parte útil", "contra Doom" in p[-1] and len(p[-1]) < 40000)
seen.clear(); p = send("investigale en internet")
check("«investigale en internet» busca el tema, no la frase", seen == ["trama de Avenger Doom Day"])
check("Se le ordena corregirse y se ve qué buscó", "corrígete" in p[-1] and "Busqué: trama de Avenger" in widgets(AssistantMessage)[-1].details.text())
del j.web_tools.search, j.web_tools.fetch_page

# internet primero
j._quick(web_mode="always"); hits = []
j.web_tools.fetch_page = lambda u, n=6000: {"status": "error"}
j.web_tools.search = lambda q, max_results=5: hits.append(q) or {"status": "ok", "results": [{"title": "t", "url": "https://a.org/", "snippet": "dato"}]}
send("¿cómo funciona un regulador buck?"); d1 = widgets(AssistantMessage)[-1].details.text()
check("Internet primero: busca y cita, sin usar el entrenamiento", len(hits) == 1 and "a.org" in d1 and "entrenamiento" not in d1)
send("gracias"); check("Un saludo no se busca", len(hits) == 1)
j.web_tools.search = lambda q, max_results=5: {"status": "error", "message": "no hay conexión a internet"}
p = send("¿cómo funciona un regulador boost?")
check("Sin conexión: responde con su entrenamiento y avisa", "Responde con lo que sabes" in p[-1] and "No pude consultar internet" in last() and "entrenamiento" in widgets(AssistantMessage)[-1].details.text())
del j.web_tools.search, j.web_tools.fetch_page; j._quick(web_mode="needed")

# memoria
FakeLlama.script = [tool("remember_fact", {"text": "Mi impresora es una Ender 3"}), "Anotado."]
send("recuerda que mi impresora es una Ender 3")
check("'Recuerda que…' guarda el dato", [f["text"] for f in j.store.facts()] == ["Mi impresora es una Ender 3"])
j.new_chat()
p = send("hola")
check("Otro chat: recuerda el dato pero no mezcla la conversación", "Ender 3" in p[0] and "escudo" not in p[0])

# acciones y honestidad
FakeLlama.script = ["Listo, he creado el archivo notas.txt.", "Ya quedó creado el archivo notas.txt."]
p = send("crea un archivo notas.txt en el escritorio que diga hola")
check("Mentira detectada y avisada", "no se ejecutó ninguna acción" in last() and not os.path.exists(os.path.join(HOME, "Desktop", "notas.txt")))
p = send("gracias")
check("La mentira no contamina el contexto", "he creado el archivo" not in p[0] and "quedó creado" not in p[0])
def ask(script, text_, allow):
    FakeLlama.script = script
    j.composer.set_text(text_); j.composer.submit()
    end = time.time() + 8
    while time.time() < end and not j.chat.cards: pump(0.03)
    card = j.chat.cards[0]; detail = card.detail.code()
    (card.allow if allow else card.deny).click(); idle(); return detail
d = ask([tool("write_file", {"path": "escritorio/notas.txt", "content": "hola"}), "Listo, creé el archivo notas.txt."], "crea notas.txt en el escritorio", True)
check("Permiso en el chat con la ruta real; el archivo existe", os.path.join(HOME, "Desktop", "notas.txt") in d and open(os.path.join(HOME, "Desktop", "notas.txt")).read() == "hola")
check("Ofrece ver el archivo creado", any("notas.txt" in texts(ch) for ch in widgets(AssistantMessage)[-1].findChildren(FileChip)))
ask([tool("write_file", {"path": "escritorio/otro.txt", "content": "x"}), "No lo creé."], "crea otro.txt en el escritorio", False)
check("Cancelar no escribe nada", not os.path.exists(os.path.join(HOME, "Desktop", "otro.txt")) and "cancelado por ti" in last())

# imagen generada entra al contexto
from PySide6.QtGui import QImage
gen = os.path.join(HOME, "Pictures", "casco.png"); qi = QImage(64, 64, QImage.Format_RGB32); qi.fill(0xff0000); qi.save(gen)
j.image_generator.generate = lambda prompt, filename=None: {"status": "ok", "path": gen}
FakeLlama.script = [tool("generate_image", {"prompt": "casco"}), "Aquí tienes la imagen."]
send("genera una imagen de un casco")
check("La imagen generada se muestra y queda en contexto", any(l.pixmap() and l.pixmap().width() > 40 for l in widgets(AssistantMessage)[-1].findChildren(QLabel)) and any(a["filename"] == "casco.png" for a in j.store.attachments(j.chat_id)))
n = len(FakeLlama.vision_msgs); send("describe la imagen")
check("Se puede preguntar por la imagen generada", len(FakeLlama.vision_msgs) == n + 1)

# detener
FakeLlama.delay = 0.05; FakeLlama.script = ["palabra " * 200]
j.composer.set_text("cuéntame algo largo"); j.composer.submit(); pump(0.9)
j.composer.send_btn.click(); sent = FakeLlama.chunks_sent; pump(0.5)
check("Detener corta de verdad y conserva lo escrito", j.worker is None and FakeLlama.chunks_sent - sent <= 1 and "palabra" in last() and "Detenida" in last())
FakeLlama.delay = 0; FakeLlama.script = []

# reintentar / editar
count = len(j.store.messages(j.chat_id))
FakeLlama.script = ["Otra respuesta mejor."]
widgets(AssistantMessage)[-1].on_retry(); idle()
check("Volver a intentar reemplaza la respuesta", len(j.store.messages(j.chat_id)) == count and "Otra respuesta mejor" in last())
uid = [x for x in j.store.messages(j.chat_id) if x["role"] == "user"][-1]["id"]
j.edit_message(uid); pump(0.1)
check("Editar regresa el texto al cuadro", j.composer.input.toPlainText() == "cuéntame algo largo" and len(j.store.messages(j.chat_id)) == count - 2)
j.composer.clear()

# nube con el mismo contexto
import core.brains.ollama_cloud_brain as oc
class Resp:
    status_code = 200
    def __init__(s, lines): s.lines = lines
    def __enter__(s): return s
    def __exit__(s, *a): pass
    def iter_lines(s): return iter(json.dumps(l).encode() for l in s.lines)
sentp = []
oc.requests = types.SimpleNamespace(post=lambda url, json=None, **k: sentp.append(json) or Resp([{"message": {"content": "Hola "}}, {"message": {"content": "nube"}, "done_reason": "stop"}]), ConnectionError=ConnectionError)
settings_store.save_api_key("ollama_cloud", "k"); j._choose_model("ollama_cloud", "")
send("¿seguimos con lo mismo?")
check("Cambiar a la nube a mitad del chat conserva contexto y memoria", "Hola nube" in last() and any("casco" in str(m["content"]) for m in sentp[-1]["messages"]) and "Ender 3" in sentp[-1]["messages"][0]["content"])
j._choose_model("claude", "")
check("Sin API key lo dice y ofrece agregarla", w.toast.isVisible() and "Claude" in w.toast.text.text())
class S:
    def __init__(s, **k): S.k = k
    def __enter__(s): return s
    def __exit__(s, *a): pass
    text_stream = ["Hola ", "Claude"]
    def get_final_message(s): return types.SimpleNamespace(stop_reason="end_turn", content=[types.SimpleNamespace(type="text", text="Hola Claude")])
sys.modules["anthropic"].Anthropic = lambda api_key: types.SimpleNamespace(messages=types.SimpleNamespace(stream=lambda **k: S(**k)))
settings_store.save_api_key("claude", "k"); j._choose_model("claude", ""); send("¿y tú qué opinas?")
check("Claude recibe historial y memoria", "Hola Claude" in last() and len(S.k["messages"]) > 4 and "Ender 3" in S.k["system"])
def chunk(content=None, calls=None, fin=None): return types.SimpleNamespace(choices=[types.SimpleNamespace(delta=types.SimpleNamespace(content=content, tool_calls=calls), finish_reason=fin)])
fn = lambda n, a: [types.SimpleNamespace(index=0, id="c1", function=types.SimpleNamespace(name=n, arguments=a))]
oai = [[chunk(calls=fn("get_system_status", "{")), chunk(calls=fn("", "}")), chunk(fin="tool_calls")], [chunk("Todo "), chunk("bien", fin="stop")]]
okw = []
sys.modules["openai"].OpenAI = lambda api_key: types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=lambda **k: okw.append(k) or iter(oai.pop(0)))))
import core.brains.openai_brain as ob; ob.OpenAI = sys.modules["openai"].OpenAI
settings_store.save_api_key("openai", "k"); j._choose_model("openai", ""); send("¿cuánta ram uso?")
check("OpenAI: herramientas en vivo y mismo contexto", "Todo bien" in last() and okw[-1]["messages"][-1]["role"] == "tool" and "Ender 3" in okw[0]["messages"][0]["content"])
j._choose_model("local", "")

# resumen en segundo plano
for i in range(10):
    j.store.add_message(j.chat_id, "user", f"tema {i} " + "x" * 600); j.store.add_message(j.chat_id, "assistant", f"dato {i} " + "y" * 900)
FakeLlama.script = ["- Hablaron de muchos temas"]
j._maybe_summarize(); end = time.time() + 5
while time.time() < end and j.summarizer: pump(0.05)
pump(0.1)
check("Lo viejo se resume en segundo plano", "muchos temas" in j.store.get_chat(j.chat_id)["summary"])
p = send("¿recuerdas de qué hablamos?")
check("El resumen llega al modelo", "muchos temas" in p[0])

# varios archivos, pegar y arrastrar
f1, f2 = os.path.join(HOME, "a.txt"), os.path.join(HOME, "b.docx")
open(f1, "w").write("clave uno")
with zipfile.ZipFile(f2, "w") as z: z.writestr("word/document.xml", "<w:p><w:t>clave dos</w:t></w:p>")
mime = QMimeData(); mime.setUrls([QUrl.fromLocalFile(f1), QUrl.fromLocalFile(f2)])
j.composer.input.insertFromMimeData(mime)
end = time.time() + 5
while time.time() < end and len(j.composer.pending) < 2: pump(0.05)
pump(0.1); j.composer.set_text("compáralos"); n = len(FakeLlama.prompts); j.composer.submit(); idle()
check("Varios archivos a la vez", "clave uno" in FakeLlama.prompts[-1] and "clave dos" in FakeLlama.prompts[-1])
mime = QMimeData(); mime.setImageData(qi); j.composer.input.insertFromMimeData(mime)
end = time.time() + 5
while time.time() < end and not j.composer.pending: pump(0.05)
check("Pegar una captura la adjunta", j.composer.pending and j.composer.pending[0]["kind"] == "image"); pump(0.2); j.composer.clear()
aid = j.store.attachments(j.chat_id)[-1]["id"]; j._drop_context(aid)
check("Quitar un archivo del contexto", all(a["id"] != aid for a in j.store.attachments(j.chat_id)))

# navegación
cid = j.chat_id; j.new_chat(); check("Nueva conversación muestra la bienvenida", j.chat.welcome.isVisible() and not j.chat.scroll.isVisible())
j.open_chat(cid); pump(0.2); check("Reabrir un chat lo muestra completo", len(widgets(UserMessage)) > 8)
j.side.search.setText("Ender"); pump(0.4); check("Buscar filtra los chats", len(j.side.rows) >= 1)
j.side.search.setText("zzzz"); pump(0.4); check("Buscar sin resultados", len(j.side.rows) == 0); j.side.search.clear(); pump(0.4)
total = len(j.side.rows); j.delete_chat(cid); check("Eliminar con deshacer", len(j.side.rows) == total - 1); w.toast._act(); check("Deshacer", len(j.side.rows) == total)
check("Exportar a Markdown", "Ender 3" in j.store.export_markdown(j.store.list_chats("impresora")[0]["id"]))
j.window.show_settings("general"); j.settings.fields["web_search_enabled"].click(); pump(0.1)
check("Ajustes se guardan solos y se aplican", settings_store.get_config()["web_search_enabled"] is False and not j.composer.web_btn.isChecked())
j.composer.web_btn.click(); check("El globo enciende internet", settings_store.get_config()["web_search_enabled"] is True)
j.settings.fields["appearance"].setCurrentIndex(1); j.settings.fields["appearance"].activated.emit(1); from ui.theme import THEME
check("Tema claro al instante", THEME.dark is False)
install("modelo-viejo"); j.settings.models.refresh(); pump(0.5); j.settings.models._free_space(); a_ = os.path.exists(reg.llm_dir(MD, "modelo-viejo")); j.settings.models._free_space()
check("Borrar modelos sin usar pide confirmar y solo borra los que sobran", a_ and not os.path.exists(reg.llm_dir(MD, "modelo-viejo")) and not j.settings.models.missing())
j.settings.open("check"); j.settings.run_diagnostics(); end = time.time() + 10
while time.time() < end and j.settings._diag: pump(0.1)
check("Diagnóstico completo", "tokens/s" in j.settings.diag_output.toPlainText() and "terminado" in j.settings.diag_output.toPlainText())

# reabrir la app
k = jm.JarvisApp(); pump(0.3)
check("Al reabrir siguen los chats", len(k.side.rows) == total)
j.shutdown(); check("Al salir libera la memoria", not ENGINE._loaded)
print(f"\nRESULTADO: {sum(results)} de {len(results)} pruebas OK")
sys.stdout.flush(); os._exit(0 if all(results) else 1)
