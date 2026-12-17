"""Automatic updates from GitHub (github.com/crocomiredev/VoxPilot).

How it works:
  1. Ask GitHub for the latest release. If there are no releases yet, read the
     version number on the main branch instead.
  2. If it's newer than this copy, download the zip, back up the current code to
     data/backups/<version>/, and copy the new files in. Your data/ folder
     (profiles, settings, voice clips), models/ and .venv/ are never touched.
  3. If requirements.txt changed, install the new packages, then restart.

PRIVACY: the check is one request to GitHub's public API. Nothing about you,
your commands or your voice is sent.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from . import GITHUB_REPO, __version__
from .profiles import APP_DIR, DATA_DIR
from . import net

API = f"https://api.github.com/repos/{GITHUB_REPO}"
KEEP = {"data", "models", ".venv", ".python", ".git", "__pycache__"}   # never overwritten (.python: the Steam Deck's Python)
UA = {"User-Agent": f"VoxPilot/{__version__}", "Accept": "application/vnd.github+json"}


@dataclass
class UpdateInfo:
    version: str
    notes: str
    url: str          # zip download
    page: str         # human-readable link


def parse_version(v: str) -> tuple:
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums[:4]) or (0,)


def is_newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


def _get(url: str, timeout: float = 10):
    req = urllib.request.Request(url, headers=UA)
    with net.urlopen(req, timeout=timeout) as r:
        return r.read()


def check(timeout: float = 10) -> UpdateInfo | None:
    """Return info about a newer version, or None if this copy is up to date.
    Raises OSError / ValueError if GitHub can't be reached."""
    try:
        rel = json.loads(_get(f"{API}/releases/latest", timeout).decode())
        version = rel.get("tag_name", "")
        url = next((a["browser_download_url"] for a in rel.get("assets", [])
                    if a.get("name", "").lower().endswith(".zip")), rel.get("zipball_url"))
        info = UpdateInfo(version.lstrip("v"), rel.get("body") or "", url,
                          rel.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        info = check_main(timeout)
    return info if is_newer(info.version) else None


def _version_in(src: str) -> str:
    m = re.search(r'__version__\s*=\s*"([^"]+)"', src or "")
    if not m:
        raise ValueError("Couldn't read the version on GitHub.")
    return m.group(1)


def check_main(timeout: float = 10) -> UpdateInfo:
    """No releases: the version on the main branch. GitHub's raw file server caches files for up to 5 minutes
    after a push, so ask the API for the newest commit and read the version (and later download the zip) at
    that exact commit. If the API can't be used (rate limit), fall back to the raw file with a cache buster."""
    import time as _t
    try:
        sha = json.loads(_get(f"{API}/commits/main", timeout).decode())["sha"]
        src = _get(f"https://raw.githubusercontent.com/{GITHUB_REPO}/{sha}/voxpilot/__init__.py", timeout).decode()
        return UpdateInfo(_version_in(src), "", f"https://github.com/{GITHUB_REPO}/archive/{sha}.zip",
                          f"https://github.com/{GITHUB_REPO}")
    except (urllib.error.HTTPError, KeyError, ValueError, TypeError):
        src = _get(f"https://raw.githubusercontent.com/{GITHUB_REPO}/main/voxpilot/__init__.py?t={int(_t.time())}",
                   timeout).decode()
        return UpdateInfo(_version_in(src), "", f"https://github.com/{GITHUB_REPO}/archive/refs/heads/main.zip",
                          f"https://github.com/{GITHUB_REPO}")


def _find_root(extracted: Path) -> Path:
    """The folder inside the zip that holds VoxPilot.pyw."""
    for p in [extracted, *extracted.iterdir()]:
        if p.is_dir() and (p / "VoxPilot.pyw").exists() and (p / "voxpilot").is_dir():
            return p
    for p in extracted.rglob("VoxPilot.pyw"):
        return p.parent
    raise ValueError("The download doesn't look like VoxPilot.")


def backup_current(app_dir: Path = APP_DIR, data_dir: Path = DATA_DIR) -> Path:
    dest = data_dir / "backups" / __version__
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for item in app_dir.iterdir():
        if item.name in KEEP:
            continue
        if item.is_dir():
            shutil.copytree(item, dest / item.name, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(item, dest / item.name)
    return dest


def install_from_zip(zip_path: Path, app_dir: Path = APP_DIR, data_dir: Path = DATA_DIR) -> dict:
    """Copy a downloaded release over this copy. Returns {"requirements_changed": bool, "backup": path}."""
    app_dir, data_dir = Path(app_dir), Path(data_dir)
    old_req = (app_dir / "requirements.txt").read_text(encoding="utf-8") if (app_dir / "requirements.txt").exists() else ""
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(zip_path) as z:
            for name in z.namelist():  # refuse paths that escape the folder
                if name.startswith("/") or ".." in Path(name).parts:
                    raise ValueError(f"Unsafe path in update: {name}")
            z.extractall(tmp)
        root = _find_root(Path(tmp))
        backup = backup_current(app_dir, data_dir)
        for item in root.iterdir():
            if item.name in KEEP:
                continue
            target = app_dir / item.name
            if item.is_dir():
                shutil.copytree(item, target, dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copy2(item, target)
        if sys.platform != "win32":       # zip files don't keep "executable": the Steam Deck scripts need it
            for sh in list((app_dir / "steamdeck").glob("*.sh")) + list((app_dir / "tools").glob("*.sh")):
                try:
                    sh.chmod(0o755)
                except OSError:
                    pass
        # remove code files that the new version no longer ships
        new_files = {p.relative_to(root) for p in (root / "voxpilot").rglob("*.py")}
        for p in (app_dir / "voxpilot").rglob("*.py"):
            rel = p.relative_to(app_dir)
            if rel not in new_files:
                p.unlink()
    new_req = (app_dir / "requirements.txt").read_text(encoding="utf-8") if (app_dir / "requirements.txt").exists() else ""
    return {"requirements_changed": new_req != old_req, "backup": str(backup)}


def download(info: UpdateInfo, progress=None) -> Path:
    fd, path = tempfile.mkstemp(prefix="voxpilot-update-", suffix=".zip")
    os.close(fd)
    req = urllib.request.Request(info.url, headers=UA)
    with net.urlopen(req, timeout=30) as r, open(path, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(65536)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    return Path(path)


def update(info: UpdateInfo, log=None, progress=None) -> dict:
    log = log or (lambda m, lvl="info": None)
    log(f"Downloading VoxPilot {info.version}…")
    zp = download(info, progress)
    try:
        result = install_from_zip(zp)
    finally:
        try:
            zp.unlink()
        except OSError:
            pass
    if result["requirements_changed"]:
        log("Installing updated components…")
        py = sys.executable.replace("pythonw.exe", "python.exe")
        subprocess.run([py, "-m", "pip", "install", "-r", str(APP_DIR / "requirements.txt"), "--quiet"],
                       creationflags=0x08000000 if sys.platform == "win32" else 0, timeout=1800)
    log(f"Updated to {info.version}. Your old version is saved in {result['backup']}.", "good")
    return result


def restart():
    """Start a fresh copy of VoxPilot (the caller then closes this one)."""
    py = sys.executable
    subprocess.Popen([py, str(APP_DIR / "VoxPilot.pyw")], cwd=str(APP_DIR),
                     creationflags=0x00000008 if sys.platform == "win32" else 0,   # DETACHED_PROCESS
                     start_new_session=sys.platform != "win32")
