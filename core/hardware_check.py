import os
import subprocess

import psutil


def get_gpu_vram_gb() -> float:
    """VRAM de una GPU NVIDIA en GB, o 0. Las GPU integradas (Radeon 780M, Intel) no aceleran
    Ollama en Windows de forma fiable, así que se cuentan como 'sin GPU'."""
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5,
        )
        mb = int(result.stdout.strip().split("\n")[0])
        return round(mb / 1024, 1)
    except Exception:
        return 0.0


def get_gpu_name() -> str:
    if os.name != "nt":
        try:
            out = subprocess.run(["lspci"], capture_output=True, text=True, timeout=5).stdout
            line = next(x for x in out.splitlines() if "VGA" in x or "Display" in x or "3D controller" in x)
            return line.split(": ", 1)[1].split(" (rev")[0]
        except Exception:
            return ""
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_VideoController | Select-Object -First 1).Name"],
            capture_output=True, text=True, timeout=8,
        )
        return result.stdout.strip()
    except Exception:
        return ""


def get_ram_gb() -> float:
    return round(psutil.virtual_memory().total / (1024 ** 3), 1)


def get_system_profile() -> dict:
    vram = get_gpu_vram_gb()
    return {
        "vram_gb": vram,
        "ram_gb": get_ram_gb(),
        "has_gpu": vram > 0,
        "gpu_name": get_gpu_name(),
        "cpu_threads": psutil.cpu_count() or 0,
    }


def describe_profile(profile: dict) -> str:
    if profile.get("has_gpu"):
        gpu = f"GPU NVIDIA con {profile['vram_gb']} GB"
    else:
        name = profile.get("gpu_name") or "GPU integrada"
        gpu = f"{name} (los modelos corren en CPU)"
    return f"RAM {profile.get('ram_gb', 0)} GB · {profile.get('cpu_threads', 0)} hilos · {gpu}"
