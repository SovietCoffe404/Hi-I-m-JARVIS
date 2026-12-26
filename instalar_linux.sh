#!/usr/bin/env bash
# Instala JARVIS en Linux Mint / Ubuntu. Se puede volver a ejecutar para actualizar: no borra chats, ajustes ni modelos.
#   bash instalar_linux.sh            versión para CPU
#   bash instalar_linux.sh --vulkan   motor con GPU AMD/Intel (Vulkan); se compila, tarda más
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
DIR="$PWD"
trap 'echo; echo "*** No terminó. Copia los mensajes de arriba y mándaselos a Claude. ***"' ERR

[ "$(id -u)" -ne 0 ] || { echo "Ejecútalo sin sudo: él mismo pedirá la contraseña cuando haga falta."; trap - ERR; exit 1; }
[ "$(uname -m)" = x86_64 ] || echo "Aviso: solo está pensado para PCs de 64 bits (x86_64)."
VULKAN=0; [ "${1:-}" = "--vulkan" ] && VULKAN=1

echo "JARVIS para Linux: versión EXPERIMENTAL. Puede tener fallas."; echo
echo "[1/5] Paquetes del sistema (pide tu contraseña)…"
PKGS=(python3 python3-venv python3-dev build-essential cmake libportaudio2 libxcb-cursor0 libegl1 libgl1
      libnotify-bin espeak-ng xclip pciutils)
[ $VULKAN = 1 ] && PKGS+=(libvulkan-dev glslc mesa-vulkan-drivers)
# Un repositorio ajeno con problemas (Spotify, Chrome…) no debe detener la instalación
sudo apt-get update -q || echo "Aviso: algún repositorio de tu sistema falló (mira arriba). No es de JARVIS; sigo con los demás."
sudo apt-get install -y "${PKGS[@]}"

python3 - <<'PY' || { echo "Se necesita Python 3.10 o más nuevo (Linux Mint 21 o 22)."; exit 1; }
import sys; sys.exit(sys.version_info < (3, 10))
PY

echo; echo "[2/5] Entorno de Python…"
[ -x .venv/bin/python ] || python3 -m venv .venv
PY=.venv/bin/python
"$PY" -m pip install -q --upgrade pip wheel "setuptools<81"

echo; echo "[3/5] PyTorch (generar imágenes y dictado)…"
if command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1; then
  "$PY" -m pip install torch
else
  # La versión normal para Linux trae varios GB de NVIDIA que aquí no sirven
  "$PY" -m pip install torch --index-url https://download.pytorch.org/whl/cpu || {
    echo "No pude usar el sitio de PyTorch; bajo la versión normal (pesa varios GB más)…"
    "$PY" -m pip install torch
  }
fi

echo; echo "[4/5] Librerías de JARVIS…"
"$PY" -m pip install -r requirements.txt
if [ $VULKAN = 1 ]; then
  echo "Compilando el motor con Vulkan (varios minutos)…"
  CMAKE_ARGS="-DGGML_VULKAN=on" "$PY" -m pip install --force-reinstall --no-deps --no-cache-dir --no-binary llama-cpp-python llama-cpp-python
fi
"$PY" -c "import PySide6.QtWidgets, sounddevice, whisper, edge_tts, keyring, psutil, pypdf, ddgs, bs4, pyperclip, cv2, jinja2, llama_cpp, torch, diffusers; print('Todas las librerías cargan bien')"

echo; echo "[5/5] Acceso en el menú y comando «jarvis»…"
mkdir -p ~/.local/bin ~/.local/share/applications
printf '#!/usr/bin/env bash\ncd %q && exec .venv/bin/python main.py "$@"\n' "$DIR" > ~/.local/bin/jarvis
chmod +x ~/.local/bin/jarvis
cat > ~/.local/share/applications/jarvis.desktop <<EOF
[Desktop Entry]
Type=Application
Name=JARVIS
Comment=Asistente personal
Exec="$HOME/.local/bin/jarvis"
Icon=$DIR/ui/jarvis.svg
Terminal=false
Categories=Utility;
StartupWMClass=JARVIS
EOF

echo
echo "Listo. Abre JARVIS desde el menú, o con:  ~/.local/bin/jarvis"
