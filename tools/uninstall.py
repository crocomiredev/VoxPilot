"""Uninstall VoxPilot (Windows and Steam Deck): everything it added anywhere, then (from uninstall.bat /
steamdeck/uninstall.sh) its whole folder with its own Python, packages, speech models, voice clips, profiles and
settings.

What it puts back or removes outside VoxPilot's folder:
  * Windows: VoxPilot's HUD mod in Elite's game folder (exactly the files it added), and any EDHM / 3DMigoto
    mod it moved aside is put back where it was.
  * Elite's graphics settings: VoxPilot's HUD color, skybox and nebula settings are taken out (anything else
    in that file stays).
  * Elite's controls: the vJoy buttons VoxPilot added to empty slots are taken out (your own bindings stay).
  * vJoy (the virtual joystick setup.bat can install), if you say so: other programs may use it.
  * pip's download cache (the packages VoxPilot downloaded), if you say so: it's shared with other Python
    projects, which would just download again.
  * Steam Deck: the app menu and desktop shortcuts, the Game Mode launch option on Elite in Steam, and the
    system rule that let VoxPilot press keys (needs your password).
  * Leftover temporary files.

    python tools/uninstall.py          ask before each step
    python tools/uninstall.py --yes    no questions (the default answer each time)

Exit code 0: done, the caller can delete the folder. 1: cancelled. 2: VoxPilot still running.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
YES = "--yes" in sys.argv


def say(msg: str = ""):
    print("  " + msg if msg else "", flush=True)


def ask(q: str, default: bool = True) -> bool:
    if YES:
        return default
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        try:
            a = input(f"  {q} {hint} ").strip().lower()
        except EOFError:
            return default
        if not a:
            return default
        if a[0] in "yn":
            return a[0] == "y"


def size_of(path: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def mb(n: int) -> str:
    return f"{n / 1_048_576:,.0f} MB" if n >= 1_048_576 else f"{n / 1024:,.0f} KB"


# ---- is anything still running? ----------------------------------------------------------------
def voxpilot_running() -> bool:
    try:
        from voxpilot import headless
        return headless._alive(headless.GUI_PID) or headless._alive(headless.HEADLESS_PID)
    except Exception:
        return False


def elite_running() -> bool:
    try:
        from voxpilot.binds_import import elite_running as running
        return running()
    except Exception:
        return False


def wait_until_closed():
    for i in range(20):                       # the app closes itself when you uninstall from Settings
        if not voxpilot_running():
            return True
        if i == 0:
            say("Waiting for VoxPilot to close...")
        time.sleep(0.5)
    while voxpilot_running():
        if YES:
            return False
        say("VoxPilot is still open. Close it (and the Game Mode listener: quit Elite), then press Enter.")
        try:
            if input("  (or type Q to stop) ").strip().lower().startswith("q"):
                return False
        except EOFError:
            return False
    return True


# ---- Elite's files -----------------------------------------------------------------------------
def hud_mod() -> list[str]:
    """VoxPilot's HUD mod out of Elite's game folder; EDHM (or another mod it set aside) back in."""
    out = []
    try:
        from voxpilot import hudmod
    except Exception as e:
        return [f"couldn't check the HUD mod ({e})"]
    rec = hudmod._manifest(None)
    game = rec.get("game_dir")
    if game and Path(game).is_dir():
        removed = hudmod.uninstall(game)
        if removed:
            out.append(f"HUD mod removed from {game} ({len(removed)} files and folders)")
    root = hudmod.SET_ASIDE
    for folder in sorted(root.iterdir()) if root.is_dir() else []:
        try:
            src = (folder / "from.txt").read_text(encoding="utf-8").splitlines()
            hudmod.restore_set_aside(src[0], folder)
            out.append(f"{src[1] if len(src) > 1 else 'Your other HUD mod'} put back in {src[0]}")
        except Exception as e:
            out.append(f"couldn't put back the mod saved in {folder} ({e}): copy its files into your game folder "
                       "yourself before this folder is deleted")
            return out + ["STOP"]
    return out


def elite_settings() -> list[str]:
    out = []
    try:
        from voxpilot import hudcolor, binds_import
    except Exception as e:
        return [f"couldn't check Elite's settings ({e})"]
    try:
        undone = hudcolor.undo_voxpilot()
        if undone:
            out.append("Elite's graphics settings: removed VoxPilot's " + ", ".join(undone))
    except Exception as e:
        out.append(f"couldn't change Elite's graphics settings file ({e})")
    try:
        done = binds_import.remove_vjoy_buttons()
        for name, n in done.items():
            out.append(f"Elite's controls ({name}): removed the {n} vJoy button{'s' if n != 1 else ''} VoxPilot added")
    except Exception as e:
        out.append(f"couldn't change Elite's controls ({e})")
    return out


def vjoy() -> list[str]:
    if not IS_WINDOWS:
        return []
    try:
        sys.path.insert(0, str(APP / "tools"))
        import install_vjoy
        d = install_vjoy.vjoy_dir()
    except Exception:
        d = None
    if not d:
        return []
    unins = next((p for base in (d, d.parent) for p in sorted(base.glob("unins*.exe"))), None)
    if not unins or not ask("Also uninstall vJoy, the virtual joystick? (Other programs you use may need it.)",
                            default=False):
        return []
    say("Windows will ask for permission to remove vJoy...")
    try:
        install_vjoy.run_elevated(unins, "/SILENT", wait=True)
        return ["vJoy uninstalled"]
    except Exception as e:
        return [f"vJoy wasn't uninstalled ({e}): remove it from Windows Settings > Apps"]


# ---- downloaded packages ------------------------------------------------------------------------
def pip_cache_dir() -> Path | None:
    if os.environ.get("PIP_CACHE_DIR"):
        return Path(os.environ["PIP_CACHE_DIR"])
    if IS_WINDOWS:
        return Path(os.environ.get("LOCALAPPDATA", "")) / "pip" / "Cache"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "pip"


def pip_cache() -> list[str]:
    d = pip_cache_dir()
    if not d or not d.is_dir():
        return []
    n = size_of(d)
    if not n or not ask(f"Also clear pip's download cache ({mb(n)}: the packages VoxPilot downloaded)? Other "
                        "Python projects share it and would just download again.", default=True):
        return []
    shutil.rmtree(d, ignore_errors=True)
    return [f"pip's download cache cleared ({mb(n)})"]


def temp_files() -> list[str]:
    n = 0
    for p in Path(tempfile.gettempdir()).glob("voxpilot-*"):
        try:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
            n += 1
        except OSError:
            pass
    return [f"{n} temporary file{'s' if n != 1 else ''} removed"] if n else []


# ---- Steam Deck ---------------------------------------------------------------------------------
def deck_shortcuts() -> list[str]:
    out = []
    for p in (Path.home() / ".local/share/applications/voxpilot.desktop", Path.home() / "Desktop/VoxPilot.desktop"):
        if p.exists():
            p.unlink()
            out.append(f"shortcut removed ({p})")
    return out


def steam_running() -> bool:
    try:
        return subprocess.run(["pgrep", "-x", "steam"], capture_output=True).returncode == 0
    except OSError:
        return False


def launch_option_files() -> list[Path]:
    from voxpilot import linux
    out = []
    for root in linux.steam_roots():
        out += list((root / "userdata").glob("*/config/localconfig.vdf"))
        out += list((root / "userdata").glob("*/config/shortcuts.vdf"))
    return [p for p in out if p.is_file()]


def strip_launch_option(data: bytes, binary: bool = False) -> bytes:
    """Take VoxPilot's Game Mode wrapper out of Steam launch options (text localconfig.vdf, or the binary
    shortcuts.vdf of a non-Steam Elite: both keep the option as plain text), leaving the rest of the option and
    the quotes around it as they were."""
    script = rb'/steamdeck/voxpilot-game\.sh'
    data = re.sub(rb'\\"[^"\x00]*?' + script + rb'\\" ?', b"", data)        # \"path\" (quoted, text file)
    if binary:
        data = re.sub(rb'"[^"\x00]*?' + script + rb'" ?', b"", data)          # "path" (binary file)
    return re.sub(rb'(?<=["\x00 \t])[^"\s\x00\\]*' + script + rb' ?', b"", data)   # path


def deck_launch_options() -> list[str]:
    files = [p for p in launch_option_files() if b"voxpilot-game.sh" in p.read_bytes()]
    if not files:
        return []
    manual = ["Remove VoxPilot from Elite's launch options yourself (Steam > Elite Dangerous > Properties > "
              "Launch options: delete the voxpilot-game.sh part), or Elite won't start."]
    if steam_running():
        say("Elite's launch options in Steam still start VoxPilot. Steam has to close for a moment so they can "
            "be changed (it would undo the change otherwise).")
        if not ask("Close Steam now, fix the launch options, and start it again?", default=True):
            return manual
        subprocess.run(["steam", "-shutdown"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            if not steam_running():
                break
            time.sleep(0.5)
        else:
            return ["Steam didn't close."] + manual
        restart = True
    else:
        restart = False
    for p in files:
        p.write_bytes(strip_launch_option(p.read_bytes(), binary=p.name == "shortcuts.vdf"))
    if restart:
        subprocess.Popen(["steam"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return ["VoxPilot taken out of Elite's launch options in Steam" + (" (Steam is starting again)" if restart else "")]


UDEV_RULE = Path("/etc/udev/rules.d/60-voxpilot-uinput.rules")


def deck_key_rule() -> list[str]:
    if not UDEV_RULE.exists():
        return []
    if not ask("Remove the system rule that let VoxPilot press keys? (Needs your Deck password.)", default=True):
        return [f"kept {UDEV_RULE}"]
    r = subprocess.run(["sudo", "rm", "-f", str(UDEV_RULE)])
    if r.returncode == 0 and not UDEV_RULE.exists():
        subprocess.run(["sudo", "udevadm", "control", "--reload-rules"])
        return ["key-press rule removed"]
    return [f"the key-press rule is still there: remove it with  sudo rm {UDEV_RULE}"]


# ---- main --------------------------------------------------------------------------------------
def main() -> int:
    print()
    say("=== Uninstall VoxPilot ===")
    say(f"Folder: {APP}")
    if not wait_until_closed():
        say("VoxPilot is still running, so nothing was removed.")
        return 2
    folder_size = size_of(APP)
    print()
    say("This removes VoxPilot completely:")
    say(f"  - this folder ({mb(folder_size)}): the program, its Python packages, speech models, your profiles,")
    say("    settings, crew voice clips and ElevenLabs key")
    if IS_WINDOWS:
        say("  - VoxPilot's HUD mod in Elite's game folder (any mod it moved aside goes back)")
    say("  - VoxPilot's HUD color, skybox and nebula settings, and the vJoy buttons it added to Elite's controls")
    if IS_LINUX:
        say("  - the app menu and desktop shortcuts, the Game Mode launch option, and the key-press rule")
    say("  and asks about pip's download cache" + (" and vJoy." if IS_WINDOWS else "."))
    print()
    if not ask("Uninstall VoxPilot?", default=True):
        say("Cancelled: nothing was removed.")
        return 1
    while elite_running():
        say("Elite is running. Quit it first (it rewrites its controls and settings files as it closes).")
        if YES or not ask("Has Elite closed now?", default=True):
            say("Cancelled: nothing was removed.")
            return 1
    done: list[str] = []
    steps = [hud_mod, elite_settings, vjoy, pip_cache, temp_files]
    if IS_LINUX:
        steps += [deck_launch_options, deck_shortcuts, deck_key_rule]
    for step in steps:
        try:
            got = step()
        except Exception as e:
            got = [f"{step.__name__}: {e}"]
        if "STOP" in got:
            for line in got[:-1]:
                say("! " + line)
            say("Stopped before deleting anything else, so your other mod's files are safe.")
            return 1
        done += got
    print()
    for line in done:
        say("* " + line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
