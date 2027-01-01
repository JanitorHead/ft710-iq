#!/usr/bin/env bash
# On the PC next to the radio (Linux): copies the viewer to ~/.local/share/ft710-lab and adds it to the applications menu.
set -euo pipefail
to="$HOME/.local/share/ft710-lab"
install -Dm755 -t "$to" "$(dirname "$0")"/{viewer.py,stream.py,screen.py,sdcard.py,reader.py,panel.py,remote.py,catport.py,bridge.py,tci.py,arrow.svg}
mkdir -p "$HOME/.local/share/applications"
cat >"$HOME/.local/share/applications/ft710-viewer.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=FT-710 Viewer
Comment=Spectrum and waterfall of the FT-710 over USB
Exec=${PYTHON:-/usr/bin/python3} $to/viewer.py
Icon=utilities-system-monitor
Terminal=false
Categories=HamRadio;Network;
EOF
echo "installed in $to"
