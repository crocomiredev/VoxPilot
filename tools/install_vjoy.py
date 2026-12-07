"""Install and set up vJoy (free virtual joystick) so VoxPilot can press joystick buttons.

    python tools/install_vjoy.py            # install if needed, then set up device 1
    python tools/install_vjoy.py --check    # just report the current state

Steps:
  1. If vJoy isn't installed, download the latest signed installer from
     github.com/BrunnerInnovation/vJoy/releases and run it. Windows asks for
     permission, and you click through the installer.
  2. Set up vJoy device 1 with 128 buttons (Windows asks for permission again).
  3. Check the result by asking the vJoy driver directly.
If step 2 can't be done automatically, "Configure vJoy" opens with instructions.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from voxpilot.joystick import VJoy, _dll_candidates  # noqa: E402

RELEASES = "https://api.github.com/repos/BrunnerInnovation/vJoy/releases/latest"
WANT_BUTTONS = 128
NEED_BUTTONS = 64


def say(msg=""):
    print("  " + msg, flush=True)


def vjoy_dir() -> Path | None:
    for dll in _dll_candidates():
        if dll.exists():
            return dll.parent          # ...\vJoy\x64
    return None


def state() -> tuple[bool, int, str]:
    vj = VJoy(1)
    return vj.installed(), vj.buttons() if vj.installed() else 0, vj.describe()


def download_installer() -> Path:
    say("Finding the latest vJoy release…")
    req = urllib.request.Request(RELEASES, headers={"User-Agent": "VoxPilot-setup",
                                                    "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        rel = json.loads(r.read().decode())
    exes = [a for a in rel.get("assets", []) if a.get("name", "").lower().endswith(".exe")]
    if not exes:
        raise RuntimeError("The latest vJoy release has no installer attached.")
    exes.sort(key=lambda a: (("setup" not in a["name"].lower()), ("vjoy" not in a["name"].lower())))
    asset = exes[0]
    say(f"Downloading {asset['name']} ({rel.get('tag_name', '')}, {asset.get('size', 0) // 1_048_576} MB)…")
    dest = Path(tempfile.gettempdir()) / asset["name"]
    req = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": "VoxPilot-setup"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        while True:
            chunk = r.read(65536)
            if not chunk:
                break
            f.write(chunk)
    return dest


def run_elevated(exe: Path, args: str, wait=True) -> int:
    """Run a program as administrator (Windows shows its permission prompt)."""
    arglist = f" -ArgumentList '{args}'" if args else ""   # an empty -ArgumentList is an error in PowerShell
    ps = (f"$p = Start-Process -FilePath '{exe}'{arglist} -Verb RunAs "
          f"{'-Wait -PassThru' if wait else ''}; " + ("exit $p.ExitCode" if wait else ""))
    return subprocess.run(["powershell", "-NoProfile", "-Command", ps]).returncode


def configure(d: Path) -> bool:
    cfg = d / "vJoyConfig.exe"
    if not cfg.exists():
        say("vJoyConfig.exe wasn't found, so device 1 can't be set up automatically.")
        return False
    say(f"Setting up vJoy device 1 with {WANT_BUTTONS} buttons (Windows will ask for permission)…")
    # vJoyConfig's argument order differs between versions: try both, checking the driver after each
    for args in (f"1 -f -a x y z rx ry rz -b {WANT_BUTTONS}", f"-f 1 -a x y z rx ry rz -b {WANT_BUTTONS}",
                 f"1 -f -b {WANT_BUTTONS}"):
        run_elevated(cfg, args)
        time.sleep(2)
        installed, buttons, _ = state()
        if buttons >= NEED_BUTTONS:
            return True
    return False


def main():
    if sys.platform != "win32":
        say("vJoy is Windows only.")
        return 1
    installed, buttons, desc = state()
    say(desc)
    if "--check" in sys.argv:
        return 0 if buttons >= NEED_BUTTONS else 1
    if installed and buttons >= NEED_BUTTONS:
        say("vJoy is already set up. Nothing to do.")
        return 0
    if not installed:
        try:
            exe = download_installer()
        except Exception as e:
            say(f"Couldn't download vJoy: {e}")
            say("Download it yourself from https://github.com/BrunnerInnovation/vJoy/releases and run this again.")
            return 1
        say("Running the vJoy installer. Windows will ask for permission; click through the installer.")
        try:
            run_elevated(exe, "", wait=True)
        except Exception as e:
            say(f"The installer didn't run: {e}")
            return 1
        time.sleep(3)
        installed, buttons, desc = state()
        if not installed:
            say("vJoy doesn't seem to be installed. If the installer asked to restart Windows, restart and "
                "run setup again.")
            return 1
        say("vJoy installed.")
    d = vjoy_dir()
    if d and configure(d):
        say(state()[2])
        say("vJoy is ready. In VoxPilot, use Import Elite keybinds and tick \"Give vJoy buttons…\".")
        return 0
    say("")
    say("Almost done: set up vJoy device 1 by hand.")
    say(f"  In the Configure vJoy window that opens: select tab 1, tick Enable vJoy, set Number of Buttons "
        f"to {WANT_BUTTONS}, click Apply.")
    conf = (d / "vJoyConf.exe") if d else None
    if conf and conf.exists():
        try:
            run_elevated(conf, "", wait=False)
        except Exception:
            pass
    return 1


if __name__ == "__main__":
    code = main()
    if "--no-pause" not in sys.argv and "--check" not in sys.argv:
        try:
            input("\n  Press Enter to close…")
        except EOFError:
            pass
    sys.exit(code)
