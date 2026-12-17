#!/bin/bash
# Run Elite with VoxPilot listening (Steam Deck Game Mode). In Steam: Elite Dangerous > Properties >
# Launch options:
#     /home/deck/VoxPilot/steamdeck/voxpilot-game.sh %command%
# (use your own path: VoxPilot's Settings > Steam Deck shows it, with a Copy button)
#
# VoxPilot starts without a window, beeps when it's listening, and stops after the game closes. If anything
# goes wrong with VoxPilot, the game still starts normally.
APP="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
VP=""
if [ -x "$APP/.venv/bin/python" ]; then
  # Steam's game environment (its overlay library and runtime paths) isn't for VoxPilot's own Python
  ( cd "$APP" && exec env -u LD_PRELOAD -u LD_LIBRARY_PATH -u PYTHONHOME -u PYTHONPATH \
      "$APP/.venv/bin/python" "$APP/VoxPilot.pyw" --headless --with-game ) &
  VP=$!
fi

"$@"
RC=$?

# the launcher can finish before the game does: wait for the game itself to close
while pgrep -f 'EliteDangerous(64)?\.exe' >/dev/null 2>&1; do sleep 5; done

if [ -n "$VP" ]; then
  kill "$VP" 2>/dev/null
  for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$VP" 2>/dev/null || break; sleep 0.5; done
  kill -9 "$VP" 2>/dev/null
fi
exit $RC
