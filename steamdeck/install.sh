#!/bin/bash
# VoxPilot for Steam Deck: installer. Run it in Desktop Mode, in Konsole:
#     bash ~/VoxPilot/steamdeck/install.sh
# (or get and install in one go:  curl -fsSL https://raw.githubusercontent.com/crocomiredev/VoxPilot/main/steamdeck/get.sh | bash)
#
# Everything goes in the VoxPilot folder (its own Python, packages and the speech model): nothing is installed
# on SteamOS itself, so system updates never break it. Run it again any time to repair or finish an install.
# The only system change is optional: a rule that lets VoxPilot press keys (it asks first).
set -u
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
APP="$(pwd)"
say() { printf '\n  %s\n' "$*"; }
fail() { printf '\n  !! %s\n\n' "$*"; exit 1; }

echo
echo "  === VoxPilot for Steam Deck: setup ==="
echo "  Folder: $APP"

# ---- 1. Python (VoxPilot's own copy, with Tk for the windows) ------------------------------------
PY=""
if [ -x "$APP/.python/bin/python3" ]; then
  PY="$APP/.python/bin/python3"
else
  ARCH="$(uname -m)"
  say "Getting Python for VoxPilot (about 30 MB, once)..."
  # python-build-standalone: a self-contained Python with Tk. Its newest release and the Python 3.12 in it,
  # read from the project's own files (no GitHub API, so no rate limit); a known-good pair if those fail.
  PBS="https://raw.githubusercontent.com/astral-sh/python-build-standalone"
  TAG="$(curl -fsSL "$PBS/latest-release/latest-release.json" 2>/dev/null | grep -oE '"tag": *"[0-9]+"' | grep -oE '[0-9]+')"
  VER=""
  [ -n "$TAG" ] && VER="$(curl -fsSL "$PBS/$TAG/pythonbuild/downloads.json" 2>/dev/null | grep -oE '"version": *"3\.12\.[0-9]+"' | head -n1 | grep -oE '3\.12\.[0-9]+')"
  if [ -z "$TAG" ] || [ -z "$VER" ]; then TAG=20261215; VER=3.12.16; fi
  URL="https://github.com/astral-sh/python-build-standalone/releases/download/$TAG/cpython-$VER%2B$TAG-$ARCH-unknown-linux-gnu-install_only.tar.gz"
  if [ -n "$URL" ]; then
    TMP="$(mktemp -d)"
    if curl -fL --progress-bar "$URL" -o "$TMP/python.tar.gz" && tar -xzf "$TMP/python.tar.gz" -C "$TMP"; then
      rm -rf "$APP/.python" && mv "$TMP/python" "$APP/.python" && PY="$APP/.python/bin/python3"
    fi
    rm -rf "$TMP"
  fi
  if [ -z "$PY" ]; then          # no download: the system's Python, if it has what VoxPilot needs
    if command -v python3 >/dev/null && python3 -c "import venv, tkinter" 2>/dev/null; then
      PY="$(command -v python3)"
      say "Using the system's Python ($PY)."
    else
      fail "Couldn't download Python. Check the Deck is online and run this again."
    fi
  fi
fi
"$PY" -c "import tkinter" 2>/dev/null || say "Note: this Python has no Tk, so only Game Mode (no windows) will work."

# ---- 2. VoxPilot's packages -------------------------------------------------------------------
if [ ! -x "$APP/.venv/bin/python" ]; then
  say "Creating VoxPilot's private Python environment..."
  "$PY" -m venv "$APP/.venv" || fail "Couldn't create the environment."
fi
say "Installing components (speech engine, voice, ...)..."
"$APP/.venv/bin/python" -m pip install --upgrade pip --quiet || true
"$APP/.venv/bin/python" -m pip install -r "$APP/requirements.txt" --quiet || fail "Installing components failed (scroll up for why)."

# ---- 3. The speech model ----------------------------------------------------------------------
say "Getting the speech model..."
"$APP/.venv/bin/python" "$APP/tools/download_model.py" "$@" || fail "The speech model didn't download."

# ---- 4. Scripts and shortcuts -----------------------------------------------------------------
chmod +x "$APP"/steamdeck/*.sh 2>/dev/null
mkdir -p "$HOME/.local/share/applications"
DESKTOP="$HOME/.local/share/applications/voxpilot.desktop"
cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=VoxPilot
Comment=Voice commands for Elite Dangerous
Exec="$APP/steamdeck/voxpilot.sh"
Icon=$APP/assets/voxpilot.png
Terminal=false
Categories=Game;Utility;
EOF
chmod +x "$DESKTOP"
if [ -d "$HOME/Desktop" ]; then cp "$DESKTOP" "$HOME/Desktop/VoxPilot.desktop" && chmod +x "$HOME/Desktop/VoxPilot.desktop"; fi
command -v update-desktop-database >/dev/null && update-desktop-database "$HOME/.local/share/applications" 2>/dev/null

# ---- 5. Letting VoxPilot press keys (/dev/uinput) ---------------------------------------------
RULE=/etc/udev/rules.d/60-voxpilot-uinput.rules
if [ -w /dev/uinput ]; then
  say "VoxPilot can press keys: OK."
else
  echo
  echo "  VoxPilot presses keys in Elite through a virtual keyboard (/dev/uinput), and SteamOS doesn't let"
  echo "  apps make one without a small rule. Adding it needs your Deck's password (sudo) once. If you've"
  echo "  never set one, press N, run 'passwd' in Konsole to set one, then run this again."
  read -r -p "  Let VoxPilot press keys? [Y/N] " ans
  if [[ "$ans" =~ ^[Yy] ]]; then
    echo 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"' | sudo tee "$RULE" >/dev/null \
      && sudo udevadm control --reload-rules && sudo udevadm trigger --name-match=uinput \
      && say "Done. If commands still can't press keys, restart the Deck once." \
      || say "That didn't work. Commands will still be heard and answered, but won't press keys."
  else
    say "Skipped. Commands will be heard and answered, but won't press keys until you run this again."
  fi
fi

# ---- done -------------------------------------------------------------------------------------
echo
echo "  ================================================================================"
echo "  All set."
echo
echo "  Desktop Mode: open VoxPilot from the app menu (or the desktop icon) to set up your"
echo "  commands, crew and voices, exactly like on Windows."
echo
echo "  Game Mode: in Steam, open Elite Dangerous > Properties > Launch options and paste:"
echo
echo "      $APP/steamdeck/voxpilot-game.sh %command%"
echo
echo "  VoxPilot then starts with the game (no window), beeps when it's listening, updates"
echo "  itself, and stops when you quit. Settings > Steam Deck in VoxPilot has a Copy button."
echo "  ================================================================================"
echo
