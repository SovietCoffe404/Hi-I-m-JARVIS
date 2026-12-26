import asyncio


from core.system_info import IS_WINDOWS, OS_NAME


class NoMicrophone(RuntimeError):
    """Problema con el micrófono, explicado para el usuario."""


class VoiceManager:
    """Micrófono (Whisper, se carga la primera vez que se usa) y voz (Edge TTS)."""

    def __init__(self, model_size: str = "base", download_root: str = None):
        self.model_size = model_size
        self.download_root = download_root
        self.model = None
        self.sample_rate = 16000
        self._recording = []
        self._is_recording = False
        self._stream = None
        self._rate = self.sample_rate
        self.mic_name = ""          # vacío = el predeterminado de Windows

    def configure(self, model_size: str, download_root: str, mic_name: str = ""):
        self.mic_name = mic_name
        if (model_size, download_root) != (self.model_size, self.download_root):
            self.model = None
        self.model_size, self.download_root = model_size, download_root

    def start_recording(self):
        import sounddevice as sd
        errors = []
        for index, info in self._candidates(sd):
            # 16 kHz es lo ideal para Whisper; si el micrófono no lo acepta, se graba a su ritmo y se convierte
            for rate in (self.sample_rate, int(info.get("default_samplerate") or 44100)):
                stream = None
                try:
                    stream = sd.InputStream(device=index, samplerate=rate, channels=1, dtype="float32",
                                            callback=self._callback)
                    self._recording, self._is_recording = [], True
                    stream.start()
                    self._stream, self._rate = stream, rate
                    return
                except Exception as e:
                    self._is_recording = False
                    errors.append(str(e))
                    if stream is not None:
                        stream.close()
        if not errors:
            raise NoMicrophone(f"{OS_NAME} no detecta ningún micrófono. Conecta uno (o unos audífonos con micrófono) "
                               "y vuelve a intentarlo.")
        if not IS_WINDOWS:
            raise NoMicrophone("No pude abrir el micrófono: quizá lo usa otro programa. Revisa Configuración del sistema "
                               "→ Sonido → Entrada, o elige otro en Ajustes → Voz.")
        raise NoMicrophone("Windows no me deja usar el micrófono. Revisa Configuración → Privacidad y seguridad → "
                           "Micrófono, y activa el acceso para aplicaciones de escritorio.")

    def _candidates(self, sd) -> list:
        """Micrófonos por probar: el elegido en Ajustes, el predeterminado y luego los demás."""
        devices = self._inputs(sd)
        try:
            default = sd.default.device[0]
        except Exception:
            default = -1
        order = sorted(devices, key=lambda d: (d[1]["name"] != self.mic_name, d[0] != default))
        return order[:6]

    @staticmethod
    def _inputs(sd) -> list:
        """Vuelve a leer los dispositivos: así aparece un micrófono conectado con JARVIS ya abierto."""
        try:
            sd._terminate()
            sd._initialize()
        except Exception:
            pass
        return [(i, d) for i, d in enumerate(sd.query_devices()) if d.get("max_input_channels", 0) > 0]

    def microphones(self) -> list:
        if self._stream is not None:
            return []
        import sounddevice as sd
        return list(dict.fromkeys(d["name"] for _, d in self._inputs(sd)))

    def _callback(self, indata, frames, time, status):
        if self._is_recording:
            self._recording.append(indata.copy())

    def stop_recording(self):
        """Detiene la grabación y devuelve el audio (numpy) o None."""
        import numpy as np
        self._is_recording = False
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        if not self._recording:
            return None
        audio = np.concatenate(self._recording, axis=0).flatten()
        if self._rate != self.sample_rate:
            size = int(len(audio) * self.sample_rate / self._rate)
            audio = np.interp(np.linspace(0, len(audio) - 1, size), np.arange(len(audio)), audio).astype("float32")
        if audio.size == 0 or float(np.abs(audio).max()) < 0.002:
            raise NoMicrophone("El micrófono está grabando silencio. Revisa que no esté silenciado o elige otro en "
                               "Ajustes → Voz.")
        return audio

    def transcribe(self, audio) -> str:
        """Lento: llamar desde un hilo aparte."""
        if self.model is None:
            import whisper
            self.model = whisper.load_model(self.model_size, download_root=self.download_root)
        result = self.model.transcribe(audio, language="es", fp16=False)
        return result["text"].strip()

    def synthesize(self, text: str, voice: str = "es-MX-JorgeNeural", rate: str = "+0%") -> bytes:
        return asyncio.run(self._synthesize_bytes(text, voice, rate))

    async def _synthesize_bytes(self, text: str, voice: str, rate: str) -> bytes:
        import edge_tts
        communicate = edge_tts.Communicate(text, voice, rate=rate)
        audio = bytearray()
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])
        if not audio:
            raise RuntimeError("Edge TTS no devolvió audio")
        return bytes(audio)
