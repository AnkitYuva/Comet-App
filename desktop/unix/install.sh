#!/bin/sh
# Adds Comet to the applications menu, for you only (nothing is written outside your home folder).
set -e
here="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
if [ ! -x "$here/Comet" ]; then
  echo "Comet's executable is missing from $here. Run this from the extracted Comet folder." >&2
  exit 1
fi
if [ ! -f "$here/comet.png" ]; then
  echo "Comet's icon is missing from $here." >&2
  exit 1
fi
if ! command -v python3 >/dev/null 2>&1; then
  echo "Comet needs Python 3.10 or newer, which is not installed: sudo apt install python3" >&2
  exit 1
fi
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
  echo "Comet needs Python 3.10 or newer; this system has $(python3 --version)." >&2
  exit 1
fi
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$apps"
cat > "$apps/comet.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Comet
Comment=AI coding assistant that runs on your own computer
Exec="$here/start.sh" %U
Icon=$here/comet.png
Terminal=false
Categories=Development;
StartupWMClass=Comet
EOF
chmod +x "$apps/comet.desktop"
echo "Comet is now in your applications menu (under Programming / Development)."
