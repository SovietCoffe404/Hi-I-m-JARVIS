import os
import shutil
import subprocess
import tempfile

# Voz local de Windows (SAPI): sin internet y sin depender de ningún servicio externo.
# Suena menos natural que Edge TTS, pero JARVIS sigue hablando si Edge falla.

PS_SCRIPT = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$es = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'es*' } | Select-Object -First 1
if ($es) { $s.SelectVoice($es.VoiceInfo.Name) }
$s.SetOutputToWaveFile($env:JARVIS_WAV)
$s.Speak((Get-Content -Raw -Encoding UTF8 $env:JARVIS_TXT))
$s.Dispose()
"""


def synthesize_local(text: str) -> bytes:
    """Voz del propio sistema, sin internet."""
    return _windows(text) if os.name == "nt" else _linux(text)


def _linux(text: str) -> bytes:
    exe = shutil.which("espeak-ng") or shutil.which("espeak")
    if not exe:
        raise RuntimeError("falta espeak-ng (sudo apt install espeak-ng)")
    fd, path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        for voice in ("es-419", "es"):
            result = subprocess.run([exe, "-v", voice, "-s", "160", "-w", path, "--stdin"], input=text,
                                    capture_output=True, text=True, timeout=60)
            if result.returncode == 0 and os.path.getsize(path) > 44:
                with open(path, "rb") as f:
                    return f.read()
        raise RuntimeError(result.stderr.strip() or "espeak-ng no generó audio")
    finally:
        os.remove(path)


def _windows(text: str) -> bytes:

    fd_txt, txt_path = tempfile.mkstemp(suffix=".txt")
    fd_wav, wav_path = tempfile.mkstemp(suffix=".wav")
    os.close(fd_txt)
    os.close(fd_wav)
    try:
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(text)
        env = dict(os.environ, JARVIS_TXT=txt_path, JARVIS_WAV=wav_path)
        result = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", PS_SCRIPT],
            env=env, capture_output=True, text=True, timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "PowerShell devolvió un error")
        with open(wav_path, "rb") as f:
            data = f.read()
        if not data:
            raise RuntimeError("no se generó audio")
        return data
    finally:
        for path in (txt_path, wav_path):
            try:
                os.remove(path)
            except OSError:
                pass
