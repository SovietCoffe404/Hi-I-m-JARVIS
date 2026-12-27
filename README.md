# JARVIS

Asistente personal de escritorio en español, inspirado en el de Tony Stark. Los modelos corren **dentro de la aplicación**
(llama.cpp integrado), sin instalar Ollama ni otros programas. También puede usar Ollama Cloud, Claude u OpenAI si agregas tu API key.

![Chat de JARVIS con código, tabla y un archivo en contexto](docs/img/chat.png)

*Captura de la interfaz con una conversación de demostración.*

## Qué hace

- **Elige un modelo para cada tarea:** chat, programación, imágenes y video, documentos y generación de imágenes.
- **Responde con internet primero** y usa lo que aprendió el modelo cuando no hay conexión. Indica de dónde salió cada respuesta.
- **Actúa en tu PC:** abre aplicaciones, lee y escribe archivos, ejecuta comandos y crea recordatorios. Pide permiso antes de escribir o ejecutar.
- **Escucha y habla:** dictado con Whisper y voz de Edge TTS, con la voz del sistema como respaldo.
- **Recuerda:** todos los modelos comparten el contexto del chat, los archivos y lo que le pediste recordar.

## Estado

| Sistema | Estado |
|---|---|
| Windows 10/11 | Principal |
| Linux Mint 21/22, Ubuntu | Experimental y en pausa; se retoma al cerrar la Fase 4 |

Versión actual: **2.0.2**, la primera pública. Lo que viene está en [docs/PLAN.md](docs/PLAN.md) y los cambios en [CHANGELOG.md](CHANGELOG.md).

## Descargar

```
git clone https://github.com/SovietCoffe404/Hi-I-m-JARVIS.git
cd Hi-I-m-JARVIS
```

Por ahora se ejecuta desde el código: sigue los pasos de [Windows](#desarrollo-en-windows) o [Linux](#linux-mint--ubuntu-experimental).
El `.exe` para Windows se agregará a [Releases](https://github.com/SovietCoffe404/Hi-I-m-JARVIS/releases).
La primera vez, JARVIS ofrece descargar los modelos (más de 10 GB en total).

## Privacidad

Con los modelos locales, tus chats y archivos se quedan en tu PC. Salen de ella las búsquedas web, el texto que lee la voz de Edge TTS
y, si eliges un modelo en la nube, lo que le envías a ese servicio.

## Contexto compartido

Cada mensaje puede responderlo un modelo distinto (chat, programación, visión, documentos o la nube) y todos reciben:

- los últimos mensajes del chat y un resumen de lo anterior;
- los archivos de la conversación cuando la pregunta trata de ellos, sin volver a adjuntarlos;
- los datos que le pediste recordar («recuerda que…»), que valen para todos los chats.

Los archivos que tiene presentes se ven sobre el cuadro de texto: clic para usarlos otra vez, ✕ para que los olvide.

## Atajos

| Tecla | Acción |
|---|---|
| Enter / Shift+Enter | Enviar / salto de línea |
| Esc | Detener la respuesta o salir de Ajustes |
| Ctrl+N | Nueva conversación |
| Ctrl+K | Buscar en los chats |
| Ctrl+B | Mostrar u ocultar la barra lateral |
| Ctrl+, | Ajustes |

Los archivos también se arrastran a la ventana o se pegan con Ctrl+V (incluidas capturas de pantalla).

## Linux Mint / Ubuntu (experimental)

Funciona, pero puede tener fallas. No recibirá mejoras hasta cerrar la Fase 4, cuando se trabajará la compatibilidad oficial.

```bash
bash instalar_linux.sh            # CPU
bash instalar_linux.sh --vulkan   # GPU AMD/Intel, solo Mint 22 (se compila)
```

Después se abre desde el menú o con `~/.local/bin/jarvis`. Repetir el instalador actualiza sin borrar tus datos.
Necesita Mint 21 o 22 de 64 bits. Los recordatorios se pierden si reinicias antes de la hora.

## Desarrollo en Windows

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Opcional, para GPU integrada con Vulkan:

```powershell
pip install --force-reinstall --no-deps llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/vulkan
```

Para empaquetar: `build.bat`. Comparte la carpeta `dist\JARVIS` completa.

## Pruebas

```
python tests/prueba_general.py
```

Simula modelos, internet, micrófono y voz; no toca tus datos.

## Estructura

- `main.py`: une la ventana, las conversaciones y los modelos.
- `core/context.py`: arma el contexto para cualquier modelo. `core/conversations.py`: chats, archivos y memoria.
- `core/worker.py`: un turno completo. `core/router.py`: elige el modelo. `core/brains/`: un archivo por cerebro.
- `core/honesty.py`: verifica lo que el modelo dice haber hecho.
- `ui/`: interfaz. `ui/theme.py` tiene todos los colores.

## Datos

En desarrollo, en la carpeta del proyecto; en el `.exe`, en `%APPDATA%\JARVIS`:
`jarvis_config.json` (ajustes), `jarvis_memory.db` (chats y memoria), `jarvis_projects.db` y `modelos\`.
Las claves API van en el Administrador de credenciales de Windows o en el llavero de Linux, nunca en archivos.
