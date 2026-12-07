"""Download a free Vosk English speech model into ./models (one-time, during setup).

This is the only part of VoxPilot that uses the internet. The app itself never does.

    python tools/download_model.py            # small model, ~40 MB (fast, good for commands)
    python tools/download_model.py --large    # bigger model, ~130 MB (more accurate, more RAM)
"""
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

MODELS = {
    "small": "vosk-model-small-en-us-0.15",
    "large": "vosk-model-en-us-0.22-lgraph",
}
BASE = "https://alphacephei.com/vosk/models/"
ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "models"


def main():
    which = "large" if "--large" in sys.argv else "small"
    name = MODELS[which]
    target = DEST / name
    if target.is_dir() and (target / "am").exists():
        print(f"  Model already installed: {name}")
        return 0
    DEST.mkdir(exist_ok=True)
    zpath = DEST / f"{name}.zip"
    url = BASE + name + ".zip"
    print(f"  Downloading {url}")

    def progress(blocks, bsize, total):
        if total > 0:
            pct = min(100, blocks * bsize * 100 // total)
            sys.stdout.write(f"\r  {pct:3d}%  ({blocks * bsize // 1_048_576} / {total // 1_048_576} MB)")
            sys.stdout.flush()

    try:
        urllib.request.urlretrieve(url, zpath, progress)
    except Exception as e:
        print(f"\n  Download failed: {e}")
        print(f"  You can download it yourself from {url}")
        print(f"  and unzip it into: {DEST}")
        return 1
    print("\n  Unpacking…")
    with zipfile.ZipFile(zpath) as z:
        z.extractall(DEST)
    zpath.unlink()
    if not target.is_dir():  # zip had an unexpected folder name
        found = [d for d in DEST.iterdir() if d.is_dir() and (d / "am").exists()]
        if found and found[0] != target:
            shutil.move(str(found[0]), str(target))
    print(f"  Installed {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
