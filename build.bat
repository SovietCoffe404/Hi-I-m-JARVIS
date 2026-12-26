@echo off
setlocal
cd /d "%~dp0"
REM Empaqueta JARVIS en dist\JARVIS (ejecutable: dist\JARVIS\JARVIS.exe).
REM Usa SIEMPRE el Python del proyecto (venv), aunque se abra con doble clic.

set "PY="
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY if exist "venv\Scripts\python.exe" set "PY=venv\Scripts\python.exe"
if not defined PY (
  echo No encontre el entorno virtual del proyecto ^(.venv o venv^).
  echo Crea uno con:  python -m venv .venv   y luego vuelve a ejecutar este archivo.
  pause
  exit /b 1
)
echo Usando: %PY%

echo.
echo [1/3] Instalando dependencias...
"%PY%" -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto :error

echo.
echo [2/3] Revisando que esten todas las librerias...
"%PY%" -c "import PySide6, requests, numpy, sounddevice, whisper, edge_tts, keyring, psutil, pypdf, ddgs, bs4, pyperclip, cv2, jinja2, llama_cpp, torch, diffusers, transformers, anthropic, openai; print('Todas las librerias estan instaladas')"
if errorlevel 1 (
  echo.
  echo Falta una libreria ^(mira el nombre arriba^). Instalala con:
  echo   "%PY%" -m pip install NOMBRE
  goto :error
)

echo.
echo [3/3] Empaquetando ^(tarda varios minutos^)...
"%PY%" -m PyInstaller --noconfirm --clean --noconsole --onedir --name JARVIS ^
  --collect-all llama_cpp ^
  --collect-all ddgs ^
  --collect-data whisper ^
  --collect-submodules edge_tts ^
  --collect-all diffusers ^
  --collect-all transformers ^
  --collect-all tokenizers ^
  --collect-all safetensors ^
  --copy-metadata torch ^
  --copy-metadata huggingface_hub ^
  --copy-metadata accelerate ^
  --copy-metadata tqdm ^
  --copy-metadata regex ^
  --copy-metadata requests ^
  --copy-metadata packaging ^
  --copy-metadata filelock ^
  --copy-metadata numpy ^
  --copy-metadata pyyaml ^
  --copy-metadata Pillow ^
  main.py
if errorlevel 1 goto :error

echo.
echo ============================================================
echo  Listo: %CD%\dist\JARVIS\JARVIS.exe
echo  Para compartir, comprime la carpeta dist\JARVIS completa.
echo ============================================================
pause
exit /b 0

:error
echo.
echo *** El empaquetado NO termino. Revisa el mensaje de arriba y mandale captura a Claude. ***
pause
exit /b 1
