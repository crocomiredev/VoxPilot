#!/bin/bash
# Uninstall VoxPilot from the Steam Deck (or another Linux PC) completely: everything it added (the Game Mode
# launch option in Steam, shortcuts, the key-press rule, its changes to Elite; tools/uninstall.py), then its
# whole folder with its own Python, packages and speech models. Add --yes to answer every question with its
# default. Run it in Desktop Mode (Konsole), or from VoxPilot's Settings > Uninstall.
if [ "${1:-}" != "--from-temp" ]; then
  APP="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
  T="$(mktemp /tmp/vp-uninstall.XXXXXX)"
  cp "$0" "$T" || { echo "  Couldn't start the uninstaller."; exit 1; }
  exec bash "$T" --from-temp "$APP" "$@"
fi
APP="$2"
shift 2
cd /tmp || exit 1
if [ ! -t 0 ] && { : </dev/tty; } 2>/dev/null; then exec 0</dev/tty; fi    # answers come from the keyboard
finish() { echo; [ -t 0 ] && read -r -p "  Press Enter to close. " _; rm -f "$0"; exit "${1:-0}"; }
if [ ! -f "$APP/VoxPilot.pyw" ] || [ ! -d "$APP/voxpilot" ]; then
  echo "  \"$APP\" doesn't look like a VoxPilot folder, so nothing was removed."
  finish 1
fi
PY=""
for p in "$APP/.venv/bin/python" "$APP/.python/bin/python3" "$(command -v python3 2>/dev/null)"; do
  if [ -n "$p" ] && [ -x "$p" ]; then PY="$p"; break; fi
done
if [ -n "$PY" ]; then
  env -u LD_PRELOAD -u PYTHONHOME -u PYTHONPATH "$PY" "$APP/tools/uninstall.py" "$@" || {
    echo; echo "  VoxPilot's folder was kept."; finish 1; }
else
  echo "  Python wasn't found, so only the folder and shortcuts can be removed. If you added VoxPilot to Elite's"
  echo "  launch options, take it out there too (Steam > Elite Dangerous > Properties), or Elite won't start."
  read -r -p "  Delete VoxPilot? [y/N] " a
  [[ "$a" =~ ^[Yy] ]] || finish 1
  rm -f "$HOME/.local/share/applications/voxpilot.desktop" "$HOME/Desktop/VoxPilot.desktop"
fi
echo
echo "  Deleting $APP ..."
rm -rf "$APP"
if [ -e "$APP" ]; then
  echo "  Part of the folder couldn't be removed: delete \"$APP\" yourself."
else
  echo "  VoxPilot is uninstalled."
fi
finish 0
