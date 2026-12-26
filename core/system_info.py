"""En qué sistema corre JARVIS y cómo nombrarlo en los mensajes."""
import os

IS_WINDOWS = os.name == "nt"
OS_NAME = "Windows" if IS_WINDOWS else "Linux"
SHELL_NAME = "PowerShell" if IS_WINDOWS else "Bash"
