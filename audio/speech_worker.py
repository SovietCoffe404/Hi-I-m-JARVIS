from PySide6.QtCore import QThread, Signal
from audio.fallback_tts import synthesize_local


class SpeechWorker(QThread):
    audio_ready = Signal(bytes, str)   # datos de audio y extensión (".mp3" o ".wav")
    failed = Signal(str)
    notice = Signal(str)               # aviso informativo (por ejemplo, que se usó la voz local)

    def __init__(self, voice_manager, text: str, voice: str, rate: str):
        super().__init__()
        self.voice_manager = voice_manager
        self.text = text
        self.voice = voice
        self.rate = rate

    def run(self):
        edge_error = None
        try:
            data = self.voice_manager.synthesize(self.text, voice=self.voice, rate=self.rate)
            if data:
                self.audio_ready.emit(data, ".mp3")
                return
            edge_error = "Edge TTS no devolvió audio"
        except Exception as e:
            edge_error = f"{type(e).__name__}: {e}"

        try:
            data = synthesize_local(self.text)
            self.notice.emit("No pude usar la voz en línea; sigo con la voz del sistema.")
            self.audio_ready.emit(data, ".wav")
        except Exception as e:
            self.failed.emit(f"falló la voz en línea ({edge_error}) y también la del sistema ({type(e).__name__}: {e}).")
