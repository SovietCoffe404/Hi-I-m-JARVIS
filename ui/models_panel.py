"""Ajustes → Modelos: qué modelo usa cada tarea, descargas y espacio en disco."""
import os
import shutil

from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QProgressBar, QVBoxLayout, QWidget)

from core import model_registry as reg
from core.app_paths import get_models_dir
from core.hardware_check import describe_profile, get_system_profile
from settings_store import get_config, update_config
from ui.widgets import button, label, separator


# ---------------- hilos ----------------
class InfoWorker(QThread):
    done = Signal(dict)

    def run(self):
        self.done.emit(get_system_profile())


class DownloadWorker(QThread):
    progress = Signal(str, float)          # texto, fracción (-1 = indeterminado)
    item_done = Signal(str, str, bool, str)
    all_done = Signal()

    def __init__(self, items, models_dir):
        super().__init__()
        self.items = items
        self.models_dir = models_dir
        self.stop = False

    def run(self):
        for role, name in self.items:
            if self.stop:
                break
            try:
                reg.download(role, name, self.models_dir,
                             progress=lambda t, f: self.progress.emit(t, -1.0 if f is None else f),
                             should_stop=lambda: self.stop)
                self.item_done.emit(role, name, True, "")
            except Exception as e:
                self.item_done.emit(role, name, False, f"{type(e).__name__}: {e}")
        self.all_done.emit()


class DiagnosticsWorker(QThread):
    line = Signal(str)
    done = Signal()

    def __init__(self, cfg, web_tools, voice_manager):
        super().__init__()
        self.cfg, self.web_tools, self.voice = cfg, web_tools, voice_manager

    def run(self):
        from core.engine.llm_engine import ENGINE
        out = self.line.emit
        models_dir = get_models_dir(self.cfg)

        ok, version = ENGINE.available()
        if ok:
            gpu = "con GPU" if ENGINE.gpu_enabled() and self.cfg.get("use_gpu", True) else "en CPU"
            out(f"✅ Motor integrado llama.cpp {version} ({gpu})")
        else:
            out(f"❌ Motor integrado no disponible: {version}")

        for role in reg.ROLES:
            name = self.cfg["roles"].get(role["key"], "")
            status = reg.role_status(role["key"], name, models_dir)
            out(f"{'✅' if status == 'ok' else '⬇'} {role['label']}: {name} "
                f"({'listo' if status == 'ok' else 'falta descargar'})")

        general = self.cfg["roles"].get("general")
        files = reg.local_files("general", general, models_dir)
        if ok and files:
            out(f"… Probando la velocidad de {general} (la primera vez carga el modelo)")
            try:
                total, load_s, speed = ENGINE.benchmark(files[0])
                out(f"✅ {general}: cargó en {load_s:.1f} s y genera ~{speed:.1f} tokens/s")
            except Exception as e:
                out(f"❌ {general} no respondió: {e}")

        if self.cfg.get("web_search_enabled", True):
            r = self.web_tools.search("python", max_results=1)
            out("✅ Internet: la búsqueda funciona" if r.get("status") == "ok" and r.get("results")
                else f"❌ Internet: {r.get('message', 'sin resultados')}")
        else:
            out("🔌 Internet: apagado")

        try:
            self.voice.synthesize("prueba", self.cfg.get("voice_name", "es-MX-JorgeNeural"))
            out("✅ Voz Edge TTS funcionando")
        except Exception as e:
            out(f"⚠ Voz Edge TTS falló ({type(e).__name__}); se usará la voz del sistema")

        try:
            mics = self.voice.microphones()
            out(f"✅ Micrófono: {', '.join(mics[:3])}" if mics else "❌ No se detecta ningún micrófono")
        except Exception as e:
            out(f"❌ Micrófono: {e}")

        for module, feature in (("llama_cpp", "modelos locales (llama-cpp-python)"), ("cv2", "videos (opencv-python)"), ("pypdf", "PDFs (pypdf)"),
                                ("diffusers", "generar imágenes (diffusers)"), ("whisper", "micrófono (openai-whisper)")):
            try:
                __import__(module)
                out(f"✅ Librería para {feature}")
            except Exception as e:
                out(f"❌ Falla la librería para {feature}: {type(e).__name__}: {str(e)[:200]}")
        out("— Diagnóstico terminado —")
        self.done.emit()


# ---------------- espacio en disco ----------------
def _size(path) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            full = os.path.join(root, f)
            if not os.path.islink(full):
                total += os.path.getsize(full)
    return total


def unused_models(cfg) -> list:
    """[(nombre, ruta, bytes)] de modelos descargados que ninguna tarea usa, y descargas a medias."""
    models_dir, roles, out = get_models_dir(cfg), cfg["roles"], []
    used = {os.path.normcase(reg.llm_dir(models_dir, n)) for n in roles.values()}
    llm_root = os.path.join(models_dir, "llm")
    for d in sorted(os.listdir(llm_root)) if os.path.isdir(llm_root) else []:
        path = os.path.join(llm_root, d)
        if os.path.isdir(path) and os.path.normcase(path) not in used:
            out.append((d.replace("__", "/"), path, _size(path)))
    hf, keep = reg.hf_cache_dir(models_dir), "models--" + roles.get("image_gen", "").replace("/", "--")
    for d in sorted(os.listdir(hf)) if os.path.isdir(hf) else []:
        if d.startswith("models--") and d != keep:
            out.append((d[8:].replace("--", "/"), os.path.join(hf, d), _size(os.path.join(hf, d))))
    wh = reg.whisper_dir(models_dir)
    for f in sorted(os.listdir(wh)) if os.path.isdir(wh) else []:
        if f.endswith(".pt") and f != f"{roles.get('speech')}.pt":
            out.append((f"voz {f[:-3]}", os.path.join(wh, f), os.path.getsize(os.path.join(wh, f))))
    return out


# ---------------- panel ----------------
class ModelsPanel(QWidget):
    saved = Signal()
    progress_changed = Signal(str, float)
    downloads_finished = Signal(bool, str)      # todo bien, último error

    def __init__(self):
        super().__init__()
        self.cfg = get_config()
        self.profile = {}
        self.rows = {}
        self._workers, self._errors = [], []
        self._download = None
        self._after_info = None
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(12)

        self.hw_label = label("Analizando tu equipo…", "muted", True)
        col.addWidget(self.hw_label)
        row = QHBoxLayout()
        self.recommend_btn = button("Usar lo recomendado para mi PC", None, self.recommend)
        self.download_btn = button("Descargar lo que falta", "primary", self.download_missing)
        row.addWidget(self.recommend_btn)
        row.addWidget(self.download_btn)
        row.addStretch()
        col.addLayout(row)
        self.progress = QProgressBar()
        self.progress.hide()
        self.progress_label = label("", "muted", True)
        self.progress_label.hide()
        self.cancel_btn = button("Cancelar descarga", None, self.cancel)
        self.cancel_btn.hide()
        for w in (self.progress, self.progress_label):
            col.addWidget(w)
        col.addWidget(self.cancel_btn, alignment=Qt.AlignLeft)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(3)
        grid.setColumnStretch(0, 1)
        for i, role in enumerate(reg.ROLES):
            key, r = role["key"], i * 3
            combo = QComboBox()
            combo.setEditable(role["engine"] in ("llm", "vlm"))
            combo.setMinimumWidth(230)
            combo.setAccessibleName(role["label"])
            if combo.isEditable():
                combo.setToolTip("Elige uno o escribe un repo de Hugging Face: usuario/modelo-GGUF")
                combo.lineEdit().editingFinished.connect(self.save)
            combo.activated.connect(lambda _: self.save())
            combo.currentTextChanged.connect(lambda _t, k=key: self._refresh_row(k))
            state = label("", "small")
            state.setMinimumWidth(110)
            btn = button("Descargar", None, lambda k=key: self.download_roles([k]))
            desc = label("", "small", True)
            grid.addWidget(label(role["label"], "h3"), r, 0)
            grid.addWidget(combo, r, 1)
            grid.addWidget(state, r, 2)
            grid.addWidget(btn, r, 3)
            grid.addWidget(desc, r + 1, 0, 1, 4)
            grid.setRowMinimumHeight(r + 2, 10)
            self.rows[key] = {"combo": combo, "status": state, "btn": btn, "desc": desc}
        col.addLayout(grid)

        col.addWidget(separator())
        col.addWidget(label("Espacio en disco", "h3"))
        self.folder_label = label("", "small", True)
        self.folder_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        col.addWidget(self.folder_label)
        row = QHBoxLayout()
        row.addWidget(button("Cambiar carpeta…", None, self._change_folder))
        row.addWidget(button("Abrir carpeta", None, lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(get_models_dir(self.cfg)))))
        self.free_btn = button("Borrar modelos sin usar", None, self._free_space)
        row.addWidget(self.free_btn)
        row.addStretch()
        col.addLayout(row)
        self._confirm_free = False
        self._confirm_timer = QTimer(self)
        self._confirm_timer.setSingleShot(True)
        self._confirm_timer.timeout.connect(self._reset_free)

        self._fill_combos()
        self._update_folder()

    # ---------- estado ----------
    def _start(self, worker):
        self._workers.append(worker)
        worker.finished.connect(lambda: self._workers.remove(worker) if worker in self._workers else None)
        worker.start()

    def refresh(self, then=None):
        self._after_info = then or self._after_info
        self.cfg = get_config()
        self._update_folder()
        if self._download is None:
            self._say("")
        worker = InfoWorker()
        worker.done.connect(self._on_info)
        self._start(worker)

    def _on_info(self, profile):
        self.profile = profile
        self.hw_label.setText(f"Tu equipo: {describe_profile(profile)}")
        self._fill_combos()
        then, self._after_info = self._after_info, None
        if then:
            then()

    def _fill_combos(self):
        for role in reg.ROLES:
            key, combo = role["key"], self.rows[role["key"]]["combo"]
            current = self.cfg["roles"].get(key, "")
            names = [e["name"] for e in reg.CATALOG[key]]
            if role["engine"] == "llm":
                names += [n for n in reg.installed_llms(get_models_dir(self.cfg)) if n not in names]
            if current and current not in names:
                names.append(current)
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(names)
            combo.setCurrentText(current)
            combo.blockSignals(False)
            self._refresh_row(key)

    def _refresh_row(self, key):
        row, name = self.rows[key], self.name_of(key)
        entry = reg.catalog_entry(key, name)
        ok = reg.role_status(key, name, get_models_dir(self.cfg)) == "ok"
        row["status"].setText("Listo" if ok else f"Falta ({entry['size_gb']} GB)" if entry else "Falta")
        row["btn"].setVisible(not ok)
        row["btn"].setEnabled(self._download is None)
        row["desc"].setText(reg.ROLE_BY_KEY[key]["desc"] + (f" {entry['note']}" if entry else ""))

    def name_of(self, key) -> str:
        return self.rows[key]["combo"].currentText().strip()

    def missing(self) -> list:
        return [k for k in self.rows if reg.role_status(k, self.name_of(k), get_models_dir(self.cfg)) != "ok"]

    def missing_size(self) -> float:
        """GB por descargar (un modelo que sirve para dos tareas cuenta una vez)."""
        sizes = {}
        for k in self.missing():
            entry = reg.catalog_entry(k, self.name_of(k))
            sizes[self.name_of(k)] = entry["size_gb"] if entry else 0
        return round(sum(sizes.values()), 1)

    def _say(self, text):
        self.progress_label.setText(text)
        self.progress_label.setVisible(bool(text))

    # ---------- acciones ----------
    def recommend(self):
        if not self.profile:
            self._say("Un momento: todavía estoy analizando tu equipo.")
            return
        for key, name in reg.recommend(self.profile).items():
            self.rows[key]["combo"].setCurrentText(name)
        self.save()
        size = self.missing_size()
        self._say(f"Listo. Faltan por descargar unos {size} GB." if size else "Listo. Ya tienes todo descargado.")

    def save(self):
        roles = {k: self.name_of(k) for k in self.rows}
        if all(roles.values()) and roles != get_config()["roles"]:
            self.cfg = update_config(roles=roles)
            self.saved.emit()

    def download_missing(self):
        keys = self.missing()
        if keys:
            self.download_roles(keys)
        else:
            self._say("No falta nada: todos los modelos están listos.")

    def download_roles(self, keys):
        if self._download is not None:
            return
        self.save()
        self._errors = []
        items = list(dict.fromkeys((k, self.name_of(k)) for k in keys))
        self._download = DownloadWorker(items, get_models_dir(self.cfg))
        self._download.progress.connect(self._on_progress)
        self._download.item_done.connect(self._on_item_done)
        self._download.all_done.connect(self._on_downloads_done)
        self.progress.show()
        self.cancel_btn.show()
        for b in (self.download_btn, self.recommend_btn, self.free_btn):
            b.setEnabled(False)
        self._on_progress("Preparando la descarga…", -1.0)
        self._start(self._download)
        for k in self.rows:
            self._refresh_row(k)

    def _on_progress(self, text, fraction):
        self._say(text)
        self.progress.setRange(0, 0 if fraction < 0 else 1000)
        if fraction >= 0:
            self.progress.setValue(int(fraction * 1000))
        self.progress_changed.emit(text, fraction)

    def _on_item_done(self, role, name, ok, error):
        if not ok:
            self._errors.append(f"{name}: {error}")
        self._refresh_row(role)

    def _on_downloads_done(self):
        cancelled = self._download is not None and self._download.stop
        self._download = None
        self.progress.hide()
        self.cancel_btn.hide()
        for b in (self.download_btn, self.recommend_btn, self.free_btn):
            b.setEnabled(True)
        for k in self.rows:
            self._refresh_row(k)
        if cancelled:
            text = "Descarga detenida. Cuando la retomes, sigue donde quedó."
        elif self._errors:
            text = "No se pudo descargar " + "; ".join(self._errors)
        else:
            text = "Todo listo."
        self._say(text)
        self.downloads_finished.emit(not cancelled and not self._errors, text)

    def cancel(self):
        if self._download is not None:
            self._download.stop = True
            self._say("Deteniendo la descarga…")

    # ---------- carpeta ----------
    def _update_folder(self):
        self.folder_label.setText(get_models_dir(self.cfg))

    def _change_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Carpeta para los modelos de JARVIS", get_models_dir(self.cfg))
        if path:
            self.cfg = update_config(models_dir=path)
            self._update_folder()
            self._fill_combos()
            self.saved.emit()

    def _free_space(self):
        """Primer clic: dice qué borraría. Segundo clic: lo borra."""
        self.cfg = get_config()
        items = unused_models(self.cfg)
        if not items:
            self._say("No hay modelos sin usar.")
            return
        gb = sum(size for _, _, size in items) / 1024 ** 3
        if not self._confirm_free:
            self._confirm_free = True
            self._say("Se borrarían: " + ", ".join(name for name, _, _ in items))
            self.free_btn.setText(f"Confirmar: liberar {gb:.1f} GB")
            self._confirm_timer.start(8000)
            return
        self._reset_free()
        failed = []
        for name, path, _ in items:
            try:
                shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
            except OSError:
                failed.append(name)
        self._say(f"No pude borrar {', '.join(failed)}: cierra JARVIS y vuelve a intentarlo." if failed
                  else f"Liberé {gb:.1f} GB.")
        self._fill_combos()

    def _reset_free(self):
        self._confirm_free = False
        self._confirm_timer.stop()
        self.free_btn.setText("Borrar modelos sin usar")
