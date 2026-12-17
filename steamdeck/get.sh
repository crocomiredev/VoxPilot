#!/bin/bash
# Download VoxPilot into ~/VoxPilot and install it (Steam Deck, Desktop Mode, Konsole):
#     curl -fsSL https://raw.githubusercontent.com/crocomiredev/VoxPilot/main/steamdeck/get.sh | bash
# Already installed? This updates the code and keeps your settings, profiles, voices and models.
set -eu
REPO="crocomiredev/VoxPilot"
DEST="${VOXPILOT_DIR:-$HOME/VoxPilot}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
echo "  Downloading VoxPilot..."
curl -fL --progress-bar "https://github.com/$REPO/archive/refs/heads/main.tar.gz" -o "$TMP/vp.tar.gz"
tar -xzf "$TMP/vp.tar.gz" -C "$TMP"
SRC="$(find "$TMP" -maxdepth 1 -type d -name 'VoxPilot-*' | head -n1)"
mkdir -p "$DEST"
# copy the code over, never touching data/, models/, .venv/ or .python/
( cd "$SRC" && tar --exclude=./data --exclude=./models --exclude=./.venv --exclude=./.python -cf - . ) | ( cd "$DEST" && tar -xf - )
chmod +x "$DEST"/steamdeck/*.sh
exec bash "$DEST/steamdeck/install.sh" </dev/tty
