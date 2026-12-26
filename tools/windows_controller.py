import re
import subprocess
from datetime import datetime

COMMON_APPS = {
    "bloc de notas": "notepad",
    "notepad": "notepad",
    "calculadora": "calc",
    "chrome": "chrome",
    "explorador": "explorer",
    "paint": "mspaint",
    "kicad": "kicad",
    "vs code": "code",
    "visual studio code": "code",
    "terminal": "wt",
}


class WindowsController:
    def launch_app(self, app_name: str) -> dict:
        target = COMMON_APPS.get(app_name.lower().strip(), app_name)
        try:
            subprocess.Popen(f'start "" "{target}"', shell=True)
            return {"status": "ok", "message": f"{app_name} abierto"}
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def list_installed_apps(self) -> dict:
        return {"status": "ok", "apps": sorted(COMMON_APPS.keys())}

    def set_reminder(self, text: str, when: str) -> dict:
        """Recordatorio de hoy a una hora (HH:MM). Usa el Programador de tareas de Windows y
        muestra un aviso en pantalla (funciona en Windows Home y Pro)."""
        match = re.match(r"^\s*(\d{1,2}):(\d{2})\s*$", when or "")
        if not match:
            return {"status": "error", "message": "La hora debe tener formato HH:MM (24 h), por ejemplo 18:30"}
        hh, mm = int(match.group(1)), int(match.group(2))
        if hh > 23 or mm > 59:
            return {"status": "error", "message": "Hora inválida"}
        now = datetime.now()
        if (hh, mm) <= (now.hour, now.minute):
            return {"status": "error", "message": f"Las {when} ya pasaron hoy; dime una hora futura"}
        safe = re.sub(r"[\"'`$;&|<>%]", "", text or "Recordatorio")[:80]
        ps = f"Add-Type -AssemblyName PresentationFramework;[System.Windows.MessageBox]::Show('{safe}','JARVIS')"
        task = "JARVIS_" + re.sub(r"\W", "_", safe)[:20] + now.strftime("_%H%M%S")
        try:
            subprocess.run(
                ["schtasks", "/create", "/tn", task, "/sc", "once", "/st", f"{hh:02d}:{mm:02d}", "/f",
                 "/tr", f'powershell -NoProfile -WindowStyle Hidden -Command "{ps}"'],
                check=True, capture_output=True, text=True, timeout=15,
            )
            return {"status": "ok", "message": f"Recordatorio «{safe}» programado para hoy a las {hh:02d}:{mm:02d}"}
        except subprocess.CalledProcessError as e:
            return {"status": "error", "message": (e.stderr or e.stdout or str(e)).strip()[:200]}
        except Exception as e:
            return {"status": "error", "message": str(e)}
