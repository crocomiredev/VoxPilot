"""Install eSpeak NG: a free, open-source, non-AI text-to-speech voice VoxPilot can use for crew roles.

    python tools/install_espeak.py           # install if needed
    python tools/install_espeak.py --check   # just report whether it's installed

Downloads the latest Windows installer (.msi) from github.com/espeak-ng/espeak-ng/releases and runs it.
Windows asks for permission to install.
"""
import json
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from voxpilot.systemvoice import find_espeak  # noqa: E402

RELEASES = "https://api.github.com/repos/espeak-ng/espeak-ng/releases"


def say(msg=""):
    print("  " + msg, flush=True)


def pick_msi(releases: list) -> tuple[dict, str] | tuple[None, None]:
    """The newest release with a Windows installer: 64-bit if there is one."""
    for rel in releases:
        if rel.get("draft") or rel.get("prerelease"):
            continue
        msis = [a for a in rel.get("assets", []) if a.get("name", "").lower().endswith(".msi")]
        if msis:
            msis.sort(key=lambda a: ("x64" not in a["name"].lower() and "64" not in a["name"]))
            return msis[0], rel.get("tag_name", "")
    return None, None


def main() -> int:
    if "--check" in sys.argv:
        exe = find_espeak()
        say(f"eSpeak NG is installed: {exe}" if exe else "eSpeak NG isn't installed.")
        return 0 if exe else 1
    if find_espeak():
        say("eSpeak NG is already installed.")
        return 0
    if sys.platform != "win32":
        say("This installer is for Windows. On Linux, install the espeak-ng package.")
        return 1
    say("Finding the latest eSpeak NG release…")
    req = urllib.request.Request(RELEASES, headers={"User-Agent": "VoxPilot-setup",
                                                    "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        asset, tag = pick_msi(json.loads(r.read().decode()))
    if not asset:
        say("Couldn't find a Windows installer on eSpeak NG's releases page.")
        return 1
    dest = Path(tempfile.gettempdir()) / asset["name"]
    say(f"Downloading {asset['name']} ({tag})…")
    req = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": "VoxPilot-setup"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        while True:
            chunk = r.read(65536)
            if not chunk:
                break
            f.write(chunk)
    say("Installing (Windows will ask for permission)…")
    ps = (f"$p = Start-Process -FilePath 'msiexec.exe' -ArgumentList '/i \"{dest}\" /passive' -Verb RunAs "
          "-Wait -PassThru; exit $p.ExitCode")
    code = subprocess.run(["powershell", "-NoProfile", "-Command", ps]).returncode
    if find_espeak():
        say("Installed. Pick an eSpeak NG voice for a role under Voices & replies.")
        return 0
    say(f"The installer finished (code {code}) but eSpeak NG wasn't found. Try running it again.")
    return 1


if __name__ == "__main__":
    try:
        rc = main()
    except Exception as e:
        say(f"Install failed: {e}")
        rc = 1
    if "--no-pause" not in sys.argv and sys.stdin and sys.stdin.isatty():
        input("  Press Enter to close…")
    sys.exit(rc)
