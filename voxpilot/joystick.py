"""Virtual joystick buttons through vJoy (free virtual joystick driver).

Windows can't fake *your* HOTAS, but vJoy adds a virtual joystick that games see
as a real one. VoxPilot presses its buttons, and Elite reacts to whatever you bound
those buttons to. The import can add vJoy buttons to empty slots in your Elite
controls for you.

Setup: install vJoy (https://github.com/BrunnerInnovation/vJoy/releases), then in
"Configure vJoy" give device 1 plenty of buttons (e.g. 64 or 128).

The interface DLL that came with your vJoy driver is used, because a DLL from a
different vJoy version silently ignores button presses.
"""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
STATUS_TEXT = {0: "in use by VoxPilot", 1: "free", 2: "busy (another program owns it)", 3: "missing"}


def _dll_candidates() -> list[Path]:
    out = []
    for base in filter(None, [os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432"),
                              r"C:\Program Files"]):
        out += [Path(base) / "vJoy" / "x64" / "vJoyInterface.dll"]
    for base in filter(None, [os.environ.get("ProgramFiles(x86)")]):
        out += [Path(base) / "vJoy" / "x64" / "vJoyInterface.dll"]
    return list(dict.fromkeys(out))


class VJoy:
    def __init__(self, device: int = 1, log=None):
        self.device = int(device or 1)
        self.log = log or (lambda m, lvl="info": None)
        self.dll = None
        self.acquired = False
        self.error = ""
        self._lock = threading.Lock()
        self._load()

    def _load(self):
        if not IS_WINDOWS:
            self.error = "vJoy only works on Windows"
            return
        import ctypes
        for p in _dll_candidates():
            if p.exists():
                try:
                    self.dll = ctypes.CDLL(str(p))
                    break
                except OSError as e:
                    self.error = f"Couldn't load {p.name}: {e}"
        if self.dll is None and not self.error:
            self.error = "vJoy isn't installed"

    # --- info
    def installed(self) -> bool:
        return self.dll is not None

    def enabled(self) -> bool:
        try:
            return bool(self.dll and self.dll.vJoyEnabled())
        except Exception:
            return False

    def status(self) -> int:
        try:
            return int(self.dll.GetVJDStatus(self.device)) if self.dll else 3
        except Exception:
            return 3

    def buttons(self) -> int:
        try:
            return int(self.dll.GetVJDButtonNumber(self.device)) if self.dll else 0
        except Exception:
            return 0

    def describe(self) -> str:
        if not self.installed():
            return self.error or "vJoy isn't installed"
        if not self.enabled():
            return "vJoy is installed but no device is enabled (open Configure vJoy)"
        st = self.status()
        if st == 3:
            return f"vJoy device {self.device} doesn't exist (create it in Configure vJoy)"
        return f"vJoy device {self.device}: {self.buttons()} buttons, {STATUS_TEXT.get(st, '?')}"

    def ready(self) -> bool:
        return self.installed() and self.enabled() and self.status() in (0, 1)

    # --- pressing
    def _acquire(self) -> bool:
        if self.acquired:
            return True
        if not self.ready():
            raise RuntimeError(self.describe())
        if self.status() == 0 or self.dll.AcquireVJD(self.device):
            self.acquired = True
            return True
        raise RuntimeError(f"Couldn't take control of vJoy device {self.device}")

    def set(self, button: int, down: bool):
        with self._lock:
            self._acquire()
            if not self.dll.SetBtn(bool(down), self.device, int(button)):
                raise RuntimeError(f"vJoy button {button} didn't respond (does device {self.device} have "
                                   f"{button} buttons? Check Configure vJoy)")

    def press(self, button: int, hold_ms: int = 80):
        self.set(button, True)
        time.sleep(max(hold_ms, 30) / 1000)
        self.set(button, False)

    def release(self):
        if self.acquired and self.dll:
            try:
                self.dll.RelinquishVJD(self.device)
            except Exception:
                pass
            self.acquired = False


class JoystickBackend:
    """Lazy wrapper used by the action executor (loads vJoy on first use; dry-run off Windows)."""

    def __init__(self, settings: dict, log=None):
        self.settings = settings
        self.log = log or (lambda m, lvl="info": None)
        self._vj: VJoy | None = None

    @property
    def vjoy(self) -> VJoy:
        dev = int(self.settings.get("vjoy_device", 1) or 1)
        if self._vj is None or self._vj.device != dev:
            if self._vj:
                self._vj.release()
            self._vj = VJoy(dev, self.log)
        return self._vj

    def down(self, button: int):
        if not IS_WINDOWS:
            self.log(f"[dry-run] down vJoy {button}")
            return
        self.vjoy.set(button, True)

    def up(self, button: int):
        if not IS_WINDOWS:
            self.log(f"[dry-run] up   vJoy {button}")
            return
        self.vjoy.set(button, False)

    def close(self):
        if self._vj:
            self._vj.release()
