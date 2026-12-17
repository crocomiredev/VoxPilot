#!/bin/bash
# Open VoxPilot's window (Steam Deck Desktop Mode, or any Linux desktop).
APP="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
if [ ! -x "$APP/.venv/bin/python" ]; then
  command -v konsole >/dev/null && exec konsole -e bash "$APP/steamdeck/install.sh"
  echo "VoxPilot isn't installed yet: run $APP/steamdeck/install.sh"; exit 1
fi
cd "$APP" || exit 1
exec env -u LD_PRELOAD -u PYTHONHOME -u PYTHONPATH "$APP/.venv/bin/python" "$APP/VoxPilot.pyw" "$@"
