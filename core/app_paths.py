import os
import sys
import uuid


def get_data_dir() -> str:
    """Carpeta persistente para bases de datos, ajustes y modelos.
    Empaquetada (.exe) usa %APPDATA%\\JARVIS; en desarrollo, la carpeta del proyecto."""
    if getattr(sys, "frozen", False):
        home = os.environ.get("APPDATA") if os.name == "nt" else os.environ.get("XDG_DATA_HOME", "~/.local/share")
        base = os.path.join(os.path.expanduser(home or "~"), "JARVIS")
    else:
        base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    os.makedirs(base, exist_ok=True)
    return os.path.abspath(base)


def get_models_dir(cfg: dict = None) -> str:
    """El 'rincón' donde JARVIS guarda sus modelos (generador de imágenes, reconocimiento de voz)."""
    path = (cfg or {}).get("models_dir") or os.path.join(get_data_dir(), "modelos")
    os.makedirs(path, exist_ok=True)
    return os.path.abspath(path)


# Carpetas conocidas de Windows (respetan OneDrive y cambios de ubicación)
_KNOWN = {
    "desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
    "documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "downloads": "374DE290-123F-4565-9164-39C4925E467B",
    "pictures": "33E28130-4E1E-4676-835A-98395C3BC3BB",
}
_FALLBACK = {"desktop": "Desktop", "documents": "Documents", "downloads": "Downloads", "pictures": "Pictures"}


_XDG = {"desktop": "DESKTOP", "documents": "DOCUMENTS", "downloads": "DOWNLOAD", "pictures": "PICTURES"}


def _xdg_folder(key: str):
    """Carpetas de Linux en su idioma: ~/Escritorio, ~/Documentos… según user-dirs.dirs."""
    config = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "user-dirs.dirs")
    try:
        with open(config, encoding="utf-8") as f:
            for line in f:
                name, _, value = line.strip().partition("=")
                if name == f"XDG_{_XDG[key]}_DIR":
                    return value.strip('"').replace("$HOME", os.path.expanduser("~")) or None
    except OSError:
        pass
    return None


def _known_folder(guid_text: str):
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                        ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

        u = uuid.UUID(guid_text)
        guid = GUID(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))
        out = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) != 0:
            return None
        path = out.value
        ctypes.windll.ole32.CoTaskMemFree(out)
        return path
    except Exception:
        return None


def user_folders() -> dict:
    home = os.path.expanduser("~")
    folders = {}
    for key, guid in _KNOWN.items():
        folders[key] = _known_folder(guid) or (_xdg_folder(key) if os.name != "nt" else None) or os.path.join(home, _FALLBACK[key])
    return folders
