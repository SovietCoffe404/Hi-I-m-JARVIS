import os

from core.system_info import SHELL_NAME
from tools.dev_tools import resolve_path

SENSITIVE_TOOLS = {"read_clipboard", "set_clipboard", "fetch_page"}


def _shorten(data: dict, limit: int = 500) -> dict:
    short = {}
    for key, value in data.items():
        if isinstance(value, str) and len(value) > limit:
            short[key] = value[:limit] + "…"
        else:
            short[key] = value
    return short


class ToolExecutor:
    def __init__(self, windows_controller, smart_home_client, dev_tools, image_generator,
                 project_manager, confirmation_bridge, audit_logger, store,
                 web_tools, system_tools):
        self.windows_controller = windows_controller
        self.smart_home_client = smart_home_client
        self.dev_tools = dev_tools
        self.image_generator = image_generator
        self.project_manager = project_manager
        self.confirmation = confirmation_bridge
        self.audit_logger = audit_logger
        self.store = store
        self.web_tools = web_tools
        self.system_tools = system_tools

    def execute(self, tool_name: str, tool_input: dict) -> dict:
        tool_input = tool_input or {}
        try:
            result = self._dispatch(tool_name, tool_input)
        except KeyError as e:
            result = {"status": "error", "message": f"Falta el argumento {e} para {tool_name}"}
        except Exception as e:
            result = {"status": "error", "message": f"{type(e).__name__}: {e}"}

        if tool_name in SENSITIVE_TOOLS:
            logged_input = {k: "(omitido)" for k in tool_input} if tool_name == "set_clipboard" else tool_input
            logged_result = {"status": result.get("status"), "detalle": "contenido omitido del log"}
        else:
            logged_input = _shorten(tool_input)
            logged_result = _shorten(result)

        self.audit_logger.log(tool_name, logged_input, logged_result)
        return result

    def _dispatch(self, tool_name: str, tool_input: dict) -> dict:
        if tool_name == "launch_app":
            return self.windows_controller.launch_app(tool_input["app_name"])
        elif tool_name == "list_installed_apps":
            return self.windows_controller.list_installed_apps()
        elif tool_name == "set_reminder":
            return self.windows_controller.set_reminder(tool_input["text"], tool_input["when"])
        elif tool_name == "smart_home_control":
            return self.smart_home_client.control(tool_input["entity"], tool_input["action"])
        elif tool_name == "list_smart_home_devices":
            return self.smart_home_client.list_devices()

        elif tool_name == "run_shell_command":
            command = tool_input["command"]
            allowed = self.confirmation.ask(f"JARVIS quiere ejecutar un comando de {SHELL_NAME}", command)
            if not allowed:
                return {"status": "cancelled", "message": "El usuario canceló la ejecución del comando"}
            return self.dev_tools.run_shell_command(command)

        elif tool_name == "write_file":
            path = resolve_path(tool_input["path"])
            content = str(tool_input.get("content", ""))
            preview = content[:600] + ("\n…" if len(content) > 600 else "")
            exists = " (ya existe: se reemplazará)" if os.path.exists(path) else ""
            allowed = self.confirmation.ask(
                "JARVIS quiere escribir un archivo",
                f"{path}{exists}\n{len(content)} caracteres\n\n{preview}",
            )
            if not allowed:
                return {"status": "cancelled", "message": "El usuario canceló la escritura del archivo"}
            return self.dev_tools.write_file(path, content)

        elif tool_name == "edit_file":
            path = resolve_path(tool_input["path"])
            allowed = self.confirmation.ask(
                "JARVIS quiere editar un archivo",
                f"{path}\n\nCambiar:\n{tool_input['old_str'][:300]}\n\nPor:\n{tool_input['new_str'][:300]}",
            )
            if not allowed:
                return {"status": "cancelled", "message": "El usuario canceló la edición del archivo"}
            return self.dev_tools.edit_file(path, tool_input["old_str"], tool_input["new_str"])

        elif tool_name == "read_file":
            return self.dev_tools.read_file(tool_input["path"])
        elif tool_name == "list_directory":
            return self.dev_tools.list_directory(tool_input["path"])
        elif tool_name == "generate_image":
            return self.image_generator.generate(tool_input["prompt"], tool_input.get("filename"))

        elif tool_name == "create_project":
            return self.project_manager.create_project(tool_input["name"], tool_input.get("description", ""))
        elif tool_name == "list_projects":
            return self.project_manager.list_projects()
        elif tool_name == "update_project_status":
            return self.project_manager.update_project_status(tool_input["name"], tool_input["status"])

        elif tool_name == "list_recent_actions":
            entries = self.audit_logger.get_recent(tool_input.get("limit", 10))
            return {"status": "ok", "actions": entries}

        elif tool_name == "remember_fact":
            return self.store.remember(tool_input["text"])
        elif tool_name == "forget_fact":
            return self.store.forget(tool_input["text"])

        elif tool_name == "web_search":
            return self.web_tools.search(tool_input["query"], tool_input.get("max_results", 5))
        elif tool_name == "fetch_page":
            return self.web_tools.fetch_page(tool_input["url"])

        elif tool_name == "get_system_status":
            return self.system_tools.get_system_status()
        elif tool_name == "read_clipboard":
            return self.system_tools.read_clipboard()
        elif tool_name == "set_clipboard":
            return self.system_tools.set_clipboard(tool_input["text"])

        else:
            return {"status": "error", "message": f"Herramienta desconocida: {tool_name}"}
