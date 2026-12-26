from core.system_info import OS_NAME, SHELL_NAME

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "launch_app",
            "description": "Abre una aplicación instalada en el PC",
            "parameters": {
                "type": "object",
                "properties": {
                    "app_name": {"type": "string", "description": "Nombre o ruta del ejecutable, ej. 'notepad', 'chrome'"}
                },
                "required": ["app_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_installed_apps",
            "description": "Lista aplicaciones comunes que se pueden abrir por nombre",
            "parameters": {"type": "object", "properties": {}}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "set_reminder",
            "description": "Programa un recordatorio del sistema a una hora específica",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Texto del recordatorio"},
                    "when": {"type": "string", "description": "Hora en formato HH:MM (24h), ej. '15:30'"}
                },
                "required": ["text", "when"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "smart_home_control",
            "description": "Enciende, apaga o alterna un dispositivo de casa inteligente vía Home Assistant",
            "parameters": {
                "type": "object",
                "properties": {
                    "entity": {"type": "string", "description": "entity_id de Home Assistant, ej. 'light.sala'"},
                    "action": {"type": "string", "enum": ["turn_on", "turn_off", "toggle"]}
                },
                "required": ["entity", "action"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_smart_home_devices",
            "description": "Lista los dispositivos disponibles en Home Assistant",
            "parameters": {"type": "object", "properties": {}}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "run_shell_command",
            "description": f"Ejecuta un comando de {SHELL_NAME} en el PC ({OS_NAME}). SIEMPRE requiere confirmación del usuario.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": f"Comando de {SHELL_NAME} a ejecutar"}
                },
                "required": ["command"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Crea o sobreescribe un archivo de texto/código. SIEMPRE requiere confirmación del usuario.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Ruta completa del archivo (usa las carpetas reales del prompt) o atajos como 'escritorio/notas.txt' o 'documentos/informe.md'"},
                    "content": {"type": "string", "description": "Contenido completo del archivo"}
                },
                "required": ["path", "content"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Lee el contenido de un archivo de texto existente",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"}
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_directory",
            "description": "Lista los archivos y carpetas dentro de una ruta",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"}
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "generate_image",
            "description": "Genera una imagen a partir de una descripción y la guarda en disco",
            "parameters": {
                "type": "object",
                "properties": {
                    "prompt": {"type": "string", "description": "Descripción de la imagen a generar, en inglés funciona mejor"},
                    "filename": {"type": "string", "description": "Nombre del archivo de salida, ej. 'gato_astronauta.png' (opcional)"}
                },
                "required": ["prompt"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Edita una parte específica de un archivo existente, reemplazando un texto exacto por otro (sin reescribir todo el archivo). SIEMPRE requiere confirmación del usuario.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Ruta completa del archivo a editar"},
                    "old_str": {"type": "string", "description": "Texto exacto a buscar (debe aparecer una sola vez en el archivo)"},
                    "new_str": {"type": "string", "description": "Texto que reemplazará al anterior"}
                },
                "required": ["path", "old_str", "new_str"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_project",
            "description": "Crea un nuevo proyecto para llevar seguimiento a largo plazo",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Nombre único del proyecto"},
                    "description": {"type": "string", "description": "Breve descripción de qué trata"}
                },
                "required": ["name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_projects",
            "description": "Lista todos los proyectos guardados y su estado actual",
            "parameters": {"type": "object", "properties": {}}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "update_project_status",
            "description": "Actualiza el estado de un proyecto existente (ej. 'activo', 'pausado', 'terminado')",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Nombre del proyecto a actualizar"},
                    "status": {"type": "string", "description": "Nuevo estado, ej. 'activo', 'pausado', 'terminado'"}
                },
                "required": ["name", "status"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_recent_actions",
            "description": "Lista las últimas acciones/herramientas que JARVIS ha ejecutado, para auditoría",
            "parameters": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "description": "Cuántas acciones mostrar (por defecto 10)"}
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "remember_fact",
            "description": "Guarda un dato que el usuario pidió recordar para todas las conversaciones futuras",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string", "description": "El dato en una frase corta, ej. 'Mi impresora es una Ender 3'"}},
                "required": ["text"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "forget_fact",
            "description": "Borra un dato recordado cuando el usuario pide olvidarlo",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string", "description": "Parte del dato que hay que olvidar"}},
                "required": ["text"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Busca en internet información actual: noticias, precios, versiones de software, datos recientes o cualquier cosa que tu entrenamiento pueda tener desactualizada. Devuelve títulos, URLs y fragmentos.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Texto a buscar"},
                    "max_results": {"type": "integer", "description": "Cuántos resultados traer (por defecto 5, máximo 10)"}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_page",
            "description": "Lee el texto de una página web pública (URL http/https), normalmente una de las que devolvió web_search, para obtener más detalle que el fragmento.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "URL completa de la página"}
                },
                "required": ["url"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_system_status",
            "description": "Devuelve el uso actual de CPU, RAM, disco y batería del PC",
            "parameters": {"type": "object", "properties": {}}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_clipboard",
            "description": "Lee el texto que el usuario tiene copiado en el portapapeles",
            "parameters": {"type": "object", "properties": {}}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "set_clipboard",
            "description": "Copia un texto al portapapeles del usuario",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Texto a copiar"}
                },
                "required": ["text"]
            }
        }
    },
]
