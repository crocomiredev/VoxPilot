"""VoxPilot without a window: for Steam Deck Game Mode, where only the game is on screen.

Started by steamdeck/voxpilot-game.sh, which Elite's launch options run (… voxpilot-game.sh %command%). It
loads your profile and settings (the ones you set up in Desktop Mode), checks GitHub for an update, starts
listening, beeps once when it's ready, and stops when the game closes. Commands, replies, the crew's voices,
station searches and journal tracking all work as usual; the windows and the in-game overlay don't (Game Mode
can't show a second app).

Nothing is written to disk except what the windowed app saves too (settings, profiles, earnings). Lines go to
the console only, never to a file, and the microphone audio only ever goes to the speech engine.
"""
from __future__ import annotations

import os
import signal
import sys
import time
from pathlib import Path

from . import __version__
from .profiles import DATA_DIR

GUI_PID = DATA_DIR / "gui.pid"            # the windowed app writes this while it's open
HEADLESS_PID = DATA_DIR / "headless.pid"


def _alive(pidfile: Path) -> bool:
    try:
        pid = int(pidfile.read_text().strip())
    except (OSError, ValueError):
        return False
    if pid == os.getpid():
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:                                   # a leftover marker whose number now belongs to another program
        return b"VoxPilot" in Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return True                        # no /proc (not Linux): trust the process id


def mark_running(pidfile: Path):
    try:
        pidfile.parent.mkdir(parents=True, exist_ok=True)
        pidfile.write_text(str(os.getpid()))
    except OSError:
        pass


def clear_mark(pidfile: Path):
    try:
        if pidfile.read_text().strip() == str(os.getpid()):
            pidfile.unlink()
    except (OSError, ValueError):
        pass


def say(msg: str):
    print(time.strftime("%H:%M:%S"), msg, file=sys.stderr, flush=True)


def update_first(ctl) -> bool:
    """Install a newer version from GitHub before starting (Game Mode has no window to ask in, and you may
    never open Desktop Mode). True if it updated (the caller restarts)."""
    if not ctl.settings.get("check_updates", True):
        return False
    from . import updater
    try:
        info = updater.check(timeout=8)
    except Exception as e:
        say(f"Couldn't check for updates: {e}")
        return False
    if not info or ctl.settings.get("skip_version") == info.version:
        return False
    say(f"Updating VoxPilot {__version__} → {info.version}…")
    try:
        updater.update(info, log=lambda m, lvl="info": say(m))
        return True
    except Exception as e:
        say(f"Update failed, carrying on with {__version__}: {e}")
        return False


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if _alive(GUI_PID):
        say("VoxPilot is already open in Desktop Mode, so the Game Mode listener isn't started.")
        return 0
    if _alive(HEADLESS_PID):
        say("VoxPilot is already listening.")
        return 0
    mark_running(HEADLESS_PID)
    stop = {"now": False}

    def _stop(*_a):
        stop["now"] = True
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    try:
        from .controller import Controller
        ctl = Controller()
        if "--no-update" not in argv and update_first(ctl):
            clear_mark(HEADLESS_PID)
            say("Restarting with the new version.")
            os.execv(sys.executable, [sys.executable, str(Path(__file__).resolve().parent.parent / "VoxPilot.pyw"),
                                      *[a for a in sys.argv[1:] if a != "--no-update"], "--no-update"])
        ctl.kb.prepare()
        if not ctl.start_listening():
            for _t, _lvl, msg in list(ctl.log_lines)[-3:]:
                say(msg)
            try:                           # you can't see VoxPilot in Game Mode: say it
                from . import systemvoice
                systemvoice.speak("VoxPilot couldn't start listening. Open VoxPilot in Desktop Mode to see why.")
            except Exception:
                pass
            return 1
        from . import actions
        ready = False
        seen_game = False
        quiet_since = None
        while not stop["now"]:
            for kind, data in ctl.poll():
                if kind == "log" and data[1] in ("error", "warn", "good"):
                    say(data[2])
                if kind == "log" and not ready and "Listening on" in data[2]:
                    ready = True
                    actions.beep()                          # you can't see VoxPilot in Game Mode: hear it
            if "--with-game" in argv:                       # the launch wrapper ends us; this is a safety net
                from . import linux
                if linux.elite_running():
                    seen_game, quiet_since = True, None
                elif seen_game:
                    quiet_since = quiet_since or time.monotonic()
                    if time.monotonic() - quiet_since > 20:
                        say("Elite has closed: stopping.")
                        break
            time.sleep(0.05)
        ctl.shutdown()
        return 0
    finally:
        clear_mark(HEADLESS_PID)
