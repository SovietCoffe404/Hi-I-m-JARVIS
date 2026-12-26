import os
import tempfile
from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput


class AudioPlayer(QObject):
    finished = Signal()
    failed = Signal(str)

    def __init__(self):
        super().__init__()
        self.audio_output = QAudioOutput()
        self.audio_output.setVolume(1.0)
        self.player = QMediaPlayer()
        self.player.setAudioOutput(self.audio_output)
        self.player.mediaStatusChanged.connect(self._on_status)
        self.player.errorOccurred.connect(self._on_error)
        self._current_path = None

    def play_bytes(self, audio_bytes: bytes, extension: str = ".mp3"):
        # Un archivo temporal es lo más confiable entre versiones de Qt (no se abre ningún reproductor externo)
        fd, path = tempfile.mkstemp(suffix=extension, prefix="jarvis_voice_")
        with os.fdopen(fd, "wb") as f:
            f.write(audio_bytes)

        previous = self._current_path
        self._current_path = path
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.play()

        if previous:
            try:
                os.remove(previous)
            except OSError:
                pass  # puede seguir en uso; es un archivo temporal pequeño

    def stop(self):
        self.player.stop()

    def _on_status(self, status):
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self.finished.emit()
        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            self.failed.emit("el audio generado no es válido")

    def _on_error(self, error, message=""):
        self.failed.emit(message or str(error))
