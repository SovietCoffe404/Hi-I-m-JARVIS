"""Aplicaciones y recordatorios en Linux (probado con el formato de Linux Mint / Ubuntu)."""
import configparser
import glob
import os
import re
import shlex
import shutil
import subprocess
import unicodedata
from datetime import datetime

ALIASES = {
    "bloc de notas": ["xed", "gedit", "text editor", "editor de textos"], "editor de texto": ["xed", "gedit"],
    "calculadora": ["calculator", "gnome-calculator", "calculadora"],
    "explorador": ["nemo", "nautilus", "files", "archivos"], "archivos": ["nemo", "nautilus", "files"],
    "navegador": ["firefox", "google chrome", "chromium"], "chrome": ["google chrome", "chromium"],
    "paint": ["drawing", "pinta", "dibujo"], "vs code": ["visual studio code", "code"],
    "terminal": ["gnome-terminal", "terminal"],
}


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(c for c in text if not unicodedata.combining(c)).strip()


def _desktop_dirs() -> list:
    home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    system = (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    extra = [os.path.expanduser("~/.local/share/flatpak/exports/share"), "/var/lib/flatpak/exports/share"]
    return [os.path.join(d, "applications") for d in dict.fromkeys([home, *system, *extra]) if d]


def installed_apps() -> list:
    """[{'name', 'id', 'exec', 'terminal', 'names'}] de los accesos del menú."""
    apps = {}
    for folder in _desktop_dirs():
        for path in glob.glob(os.path.join(folder, "*.desktop")):
            app_id = os.path.basename(path)[:-8]
            if app_id in apps:
                continue
            parser = configparser.RawConfigParser(strict=False)
            parser.optionxform = str
            try:
                parser.read(path, encoding="utf-8")
                entry = parser["Desktop Entry"]
            except (configparser.Error, KeyError, UnicodeDecodeError, OSError):
                continue
            if entry.get("Type", "Application") != "Application" or not entry.get("Exec"):
                continue
            if "true" in (entry.get("NoDisplay", "").lower(), entry.get("Hidden", "").lower()):
                continue
            name = entry.get("Name[es]") or entry.get("Name[es_MX]") or entry.get("Name", app_id)
            names = {_norm(n) for n in (name, entry.get("Name", ""), app_id, app_id.split(".")[-1],
                                        entry.get("GenericName[es]", "")) if n}
            apps[app_id] = {"name": name, "id": app_id, "exec": entry["Exec"], "names": names,
                            "terminal": entry.get("Terminal", "").lower() == "true"}
    return sorted(apps.values(), key=lambda a: _norm(a["name"]))


def find_app(wanted: str):
    apps, wanted = installed_apps(), _norm(wanted)
    options = [_norm(o) for o in [wanted, *ALIASES.get(wanted, [])]]
    for test in (lambda o, n: o == n, lambda o, n: n.startswith(o), lambda o, n: len(o) > 2 and o in n):
        for option in options:
            for app in apps:
                if any(test(option, n) for n in app["names"]):
                    return app
    return None


class LinuxController:
    def launch_app(self, app_name: str) -> dict:
        app = find_app(app_name)
        if app is None:
            return {"status": "error", "message": f"No encontré «{app_name}» entre las aplicaciones instaladas"}
        try:
            # Exec trae marcas como %U para archivos: aquí no se usan
            command = [re.sub(r"%%", "%", p) for p in shlex.split(app["exec"]) if not re.fullmatch(r"%[a-zA-Z]", p)]
            if app["terminal"]:
                command = ["x-terminal-emulator", "-e", *command]
            subprocess.Popen(command, start_new_session=True, cwd=os.path.expanduser("~"),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"status": "ok", "message": f"Abrí {app['name']}"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def list_installed_apps(self) -> dict:
        return {"status": "ok", "apps": [a["name"] for a in installed_apps()][:120]}

    def set_reminder(self, text: str, when: str) -> dict:
        """Recordatorio de hoy a una hora (HH:MM) con un temporizador de systemd y una notificación."""
        match = re.match(r"^\s*(\d{1,2}):(\d{2})\s*$", when or "")
        if not match or int(match.group(1)) > 23 or int(match.group(2)) > 59:
            return {"status": "error", "message": "La hora debe tener formato HH:MM (24 h), por ejemplo 18:30"}
        now = datetime.now()
        at = now.replace(hour=int(match.group(1)), minute=int(match.group(2)), second=0, microsecond=0)
        if at <= now:
            return {"status": "error", "message": f"Las {when} ya pasaron hoy; dime una hora futura"}
        if not shutil.which("systemd-run") or not shutil.which("notify-send"):
            return {"status": "error", "message": "Falta notify-send (sudo apt install libnotify-bin)"}
        safe = re.sub(r"[\"'`$;&|<>%\\]", "", text or "Recordatorio").strip()[:80] or "Recordatorio"
        try:
            subprocess.run(
                ["systemd-run", "--user", "--collect", f"--on-calendar={at:%Y-%m-%d %H:%M:%S}",
                 "--timer-property=AccuracySec=1s", "notify-send", "--urgency=critical", "--app-name=JARVIS",
                 "--", "JARVIS", safe],
                check=True, capture_output=True, text=True, timeout=15)
            return {"status": "ok", "message": f"Recordatorio «{safe}» programado para hoy a las {at:%H:%M}. "
                                               "Se pierde si apagas o reinicias la PC antes."}
        except subprocess.CalledProcessError as e:
            return {"status": "error", "message": (e.stderr or str(e)).strip()[:200]}
        except Exception as e:
            return {"status": "error", "message": str(e)}
