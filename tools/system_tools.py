import os
import psutil
import pyperclip

MAX_CLIPBOARD_CHARS = 4000


class SystemTools:
    def get_system_status(self) -> dict:
        try:
            mem = psutil.virtual_memory()
            disk = psutil.disk_usage(os.path.abspath(os.sep))
            battery = psutil.sensors_battery()
            return {
                "status": "ok",
                "cpu_percent": psutil.cpu_percent(interval=0.5),
                "ram_percent": mem.percent,
                "ram_used_gb": round(mem.used / 1024 ** 3, 1),
                "ram_total_gb": round(mem.total / 1024 ** 3, 1),
                "disk_free_gb": round(disk.free / 1024 ** 3, 1),
                "disk_total_gb": round(disk.total / 1024 ** 3, 1),
                "battery_percent": battery.percent if battery else None,
                "plugged_in": battery.power_plugged if battery else None,
            }
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def read_clipboard(self) -> dict:
        try:
            text = pyperclip.paste() or ""
            return {
                "status": "ok",
                "content": text[:MAX_CLIPBOARD_CHARS],
                "truncated": len(text) > MAX_CLIPBOARD_CHARS,
            }
        except Exception as e:
            return {"status": "error", "message": str(e)}

    def set_clipboard(self, text: str) -> dict:
        try:
            pyperclip.copy(text)
            return {"status": "ok", "message": "Texto copiado al portapapeles"}
        except Exception as e:
            return {"status": "error", "message": str(e)}
