from PySide6.QtCore import QThread, Signal


class TranscribeWorker(QThread):
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, voice_manager, audio):
        super().__init__()
        self.voice_manager = voice_manager
        self.audio = audio

    def run(self):
        try:
            self.finished_ok.emit(self.voice_manager.transcribe(self.audio))
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")
