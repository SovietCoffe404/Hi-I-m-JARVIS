"""Confirmaciones dentro del chat (sin ventanas emergentes).

El hilo de trabajo pregunta y espera; la ventana muestra una tarjeta con Permitir / Cancelar."""
import itertools
import threading

from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot

TIMEOUT_SECONDS = 300


class ConfirmationBridge(QObject):
    request = Signal(int, str, str)   # id, título, detalle

    def __init__(self):
        super().__init__()
        self._pending = {}
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    def ask(self, title: str, detail: str) -> bool:
        if QThread.currentThread() is self.thread():
            # Llamada desde la ventana: no se puede esperar sin congelarla
            from PySide6.QtWidgets import QMessageBox
            return QMessageBox.question(None, title, detail) == QMessageBox.Yes
        request_id = next(self._ids)
        event = threading.Event()
        with self._lock:
            self._pending[request_id] = [event, False]
        self.request.emit(request_id, title, detail)
        answered = event.wait(TIMEOUT_SECONDS)
        with self._lock:
            _, allowed = self._pending.pop(request_id, (None, False))
        return bool(answered and allowed)

    @Slot(int, bool)
    def answer(self, request_id: int, allowed: bool):
        with self._lock:
            entry = self._pending.get(request_id)
            if entry:
                entry[1] = allowed
                entry[0].set()

    def cancel_all(self):
        with self._lock:
            for entry in self._pending.values():
                entry[1] = False
                entry[0].set()

    def connect_view(self, slot):
        self.request.connect(slot, Qt.QueuedConnection)
