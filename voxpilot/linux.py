"""Linux / Steam Deck (SteamOS) support: everything VoxPilot does through Windows, done the Linux way.

  * Key presses: a virtual keyboard and mouse made with the kernel's uinput (/dev/uinput). Elite runs in
    Proton, which reads it like a real keyboard, in Desktop Mode and in Game Mode (gamescope).
  * Elite's folders: inside its Proton prefix (steamapps/compatdata/<id>/pfx/drive_c/users/steamuser), in any
    Steam library (internal drive or SD card), for the Steam version (app 359320) and Frontier-store
    installs added as a non-Steam game (any id).
  * Microphone: PortAudio (sounddevice) when it's installed, else PipeWire/PulseAudio (parec / pw-record),
    which SteamOS always has.
  * Sounds and voice clips: pw-play / paplay / aplay.
  * The free voice: eSpeak NG, bundled with VoxPilot (the espeakng-loader package), so nothing has to be
    installed on SteamOS's read-only system.
  * Clipboard: wl-copy / xclip / xsel, or KDE's clipboard (Desktop Mode).

Nothing here sends anything anywhere, and the microphone audio only ever goes to the speech engine.
"""
from __future__ import annotations

import ctypes
import os
import shutil
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

IS_LINUX = sys.platform.startswith("linux")
ELITE_APP_ID = "359320"


def is_steam_deck() -> bool:
    """A Steam Deck (or another SteamOS machine)."""
    try:
        osr = Path("/etc/os-release").read_text(errors="ignore").lower()
    except OSError:
        osr = ""
    if "steamos" in osr:
        return True
    try:
        return "jupiter" in Path("/sys/devices/virtual/dmi/id/board_name").read_text().lower() or \
               "galileo" in Path("/sys/devices/virtual/dmi/id/board_name").read_text().lower()
    except OSError:
        return False


def game_mode() -> bool:
    """Running in Steam's Game Mode (gamescope) rather than the desktop."""
    return bool(os.environ.get("GAMESCOPE_WAYLAND_DISPLAY")) or os.environ.get("XDG_CURRENT_DESKTOP", "") == "gamescope"


# ---- virtual keyboard (uinput) -------------------------------------------------------------
# Linux key codes for VoxPilot's key names. For the main block they're the same numbers as the PC scan codes;
# the "extended" keys (arrows, Home, right Ctrl…) have their own codes.
KEYCODES: dict[str, int] = {}


def _build_keycodes():
    from . import keys
    for name, (scan, ext) in keys.SCAN.items():
        if not ext and scan <= 0x58:
            KEYCODES[name] = scan
    KEYCODES.update({
        "NumpadEnter": 96, "RightCtrl": 97, "NumpadDivide": 98, "RightAlt": 100, "Home": 102, "Up": 103,
        "PageUp": 104, "Left": 105, "Right": 106, "End": 107, "Down": 108, "PageDown": 109, "Insert": 110,
        "Delete": 111,
        **{f"F{n}": 183 + n - 13 for n in range(13, 25)},
        "MouseLeft": 0x110, "MouseRight": 0x111, "MouseMiddle": 0x112, "Mouse4": 0x113, "Mouse5": 0x114,
    })


EV_SYN, EV_KEY, EV_REL, SYN_REPORT = 0, 1, 2, 0
UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_RELBIT = 0x40045564, 0x40045565, 0x40045566
UI_DEV_CREATE, UI_DEV_DESTROY = 0x5501, 0x5502
_EVENT = struct.Struct("llHHi")              # struct input_event on 64-bit Linux


class UInput:
    """A virtual keyboard + mouse buttons. Made once; Elite sees it like a USB keyboard."""

    NAME = b"VoxPilot virtual keyboard"

    def __init__(self, path: str = "/dev/uinput"):
        import fcntl
        if not KEYCODES:
            _build_keycodes()
        self.fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
        try:
            fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_KEY)
            fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_SYN)
            fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_REL)       # so it also counts as a mouse (for its buttons)
            fcntl.ioctl(self.fd, UI_SET_RELBIT, 0)            # REL_X
            fcntl.ioctl(self.fd, UI_SET_RELBIT, 1)            # REL_Y
            for code in set(KEYCODES.values()):
                fcntl.ioctl(self.fd, UI_SET_KEYBIT, code)
            # struct uinput_user_dev: name[80], input_id{bustype, vendor, product, version}, ff_effects_max,
            # absmax/absmin/absfuzz/absflat[64]
            dev = self.NAME.ljust(80, b"\0") + struct.pack("HHHHi", 0x03, 0x1209, 0x5650, 1, 0) + b"\0" * (64 * 4 * 4)
            os.write(self.fd, dev)
            fcntl.ioctl(self.fd, UI_DEV_CREATE)
        except Exception:
            os.close(self.fd)
            raise
        time.sleep(0.4)                       # let the desktop / gamescope pick the new device up
        self.lock = threading.Lock()

    def _emit(self, typ: int, code: int, value: int):
        t = time.time()
        os.write(self.fd, _EVENT.pack(int(t), int((t % 1) * 1e6), typ, code, value))

    def key(self, name: str, down: bool):
        code = KEYCODES.get(name)
        if code is None:
            raise ValueError(f"Unknown key: {name}")
        with self.lock:
            self._emit(EV_KEY, code, 1 if down else 0)
            self._emit(EV_SYN, SYN_REPORT, 0)

    def close(self):
        try:
            import fcntl
            fcntl.ioctl(self.fd, UI_DEV_DESTROY)
        except Exception:
            pass
        try:
            os.close(self.fd)
        except OSError:
            pass


UINPUT_FIX = ("VoxPilot can't make its virtual keyboard (no access to /dev/uinput), so commands can't press "
              "keys in Elite. Run steamdeck/install.sh again and say yes to \"let VoxPilot press keys\" (it needs "
              "your Deck password once), then restart the Deck.")


def make_uinput(log=None):
    """The virtual keyboard, or None (with one log line saying how to fix it)."""
    try:
        return UInput()
    except OSError as e:
        if log:
            log(UINPUT_FIX + f" ({e.strerror or e})", "warn")
    except Exception as e:
        if log:
            log(f"Couldn't make VoxPilot's virtual keyboard: {e}", "warn")
    return None


# ---- Elite's folders inside Proton -----------------------------------------------------------
def steam_roots() -> list[Path]:
    home = Path.home()
    out = []
    for p in (home / ".local/share/Steam", home / ".steam/steam", home / ".steam/root",
              home / ".var/app/com.valvesoftware.Steam/.local/share/Steam"):
        try:
            r = p.resolve()
        except OSError:
            continue
        if r.is_dir() and r not in out:
            out.append(r)
    return out


def steam_libraries() -> list[Path]:
    """Every Steam library folder (the internal drive, SD cards, other drives)."""
    import re
    libs: list[Path] = []
    for root in steam_roots():
        libs.append(root)
        for vdf in (root / "steamapps/libraryfolders.vdf", root / "config/libraryfolders.vdf"):
            try:
                txt = vdf.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
                libs.append(Path(m.group(1).replace("\\\\", "\\")))
    media = Path("/run/media")
    if media.is_dir():                     # SD cards and USB drives that aren't registered yet
        for p in list(media.glob("*")) + list(media.glob("*/*")):
            if (p / "steamapps").is_dir():
                libs.append(p)
    seen, out = set(), []
    for p in libs:
        try:
            r = p.resolve()
        except OSError:
            continue
        if r not in seen and (r / "steamapps").is_dir():
            seen.add(r)
            out.append(r)
    return out


_USER_CACHE: dict = {}


def elite_users() -> list[Path]:
    """Each Proton prefix's Windows user folder that has Elite in it (journals or options), newest first."""
    found = []
    for lib in steam_libraries():
        cd = lib / "steamapps/compatdata"
        if not cd.is_dir():
            continue
        for pfx in cd.iterdir():
            user = pfx / "pfx/drive_c/users/steamuser"
            journals = user / "Saved Games/Frontier Developments/Elite Dangerous"
            options = user / "AppData/Local/Frontier Developments/Elite Dangerous"
            if journals.is_dir() or options.is_dir():
                try:
                    newest = max((f.stat().st_mtime for f in journals.glob("Journal.*.log")), default=0.0)
                except OSError:
                    newest = 0.0
                found.append((pfx.name == ELITE_APP_ID, newest, user))
    found.sort(key=lambda t: (t[1], t[0]), reverse=True)
    return [u for _a, _n, u in found]


def elite_user(refresh: bool = False) -> Path | None:
    """The Windows user folder of the Proton prefix you play Elite in (the one with the newest journal).
    Rechecked at most every 30 s."""
    now = time.monotonic()
    if refresh or now - _USER_CACHE.get("at", -99) > 30:
        users = elite_users()
        _USER_CACHE.update(at=now, user=users[0] if users else None)
    return _USER_CACHE.get("user")


def default_user() -> Path:
    """Where Elite's folders will be once you've run it (the Steam version on the internal drive)."""
    roots = steam_roots() or [Path.home() / ".local/share/Steam"]
    return roots[0] / "steamapps/compatdata" / ELITE_APP_ID / "pfx/drive_c/users/steamuser"


def journal_dir() -> Path:
    return (elite_user() or default_user()) / "Saved Games/Frontier Developments/Elite Dangerous"


def local_appdata() -> Path:
    """%LOCALAPPDATA% in Elite's Proton prefix (Elite's options and keybinds live under it)."""
    return (elite_user() or default_user()) / "AppData/Local"


def pictures_dir() -> Path:
    return (elite_user() or default_user()) / "Pictures"


def elite_running() -> bool:
    """Elite's game client is running (in Proton)."""
    try:
        for p in Path("/proc").iterdir():
            if not p.name.isdigit():
                continue
            try:
                cmd = (p / "cmdline").read_bytes()
            except OSError:
                continue
            if b"EliteDangerous64.exe" in cmd or b"EliteDangerous.exe" in cmd:
                return True
    except OSError:
        pass
    return False


# ---- microphone without PortAudio ------------------------------------------------------------
def _recorder(rate: int) -> list | None:
    if shutil.which("parec"):
        return ["parec", "--raw", "--format=s16le", f"--rate={rate}", "--channels=1", "--latency-msec=50"]
    if shutil.which("pw-record"):
        return ["pw-record", "--rate", str(rate), "--channels", "1", "--format", "s16", "--raw", "-"]
    if shutil.which("arecord"):
        return ["arecord", "-q", "-t", "raw", "-f", "S16_LE", "-r", str(rate), "-c", "1"]
    return None


class _PipeStream:
    """Like sounddevice's RawInputStream / InputStream, reading the default mic through PipeWire."""

    def __init__(self, samplerate=16000, blocksize=1600, device=None, dtype="int16", channels=1, callback=None,
                 float_out=False):
        self.rate, self.block, self.cb, self.float_out = int(samplerate), int(blocksize), callback, float_out
        self.proc = None
        self._stop = threading.Event()

    def __enter__(self):
        cmd = _recorder(self.rate)
        if not cmd:
            raise OSError("no microphone recorder (parec, pw-record or arecord) found")
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
        threading.Thread(target=self._pump, daemon=True, name="mic").start()
        return self

    def _pump(self):
        import numpy as np
        n = self.block * 2
        buf = b""
        while not self._stop.is_set() and self.proc and self.proc.stdout:
            chunk = self.proc.stdout.read(n - len(buf))
            if not chunk:
                break
            buf += chunk
            if buf[:4] == b"RIFF" and len(buf) >= 44:        # a recorder that writes a WAV header first
                buf = buf[44:]
            if len(buf) < n:
                continue
            data, buf = buf[:n], b""
            if self.float_out:
                a = (np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0).reshape(-1, 1)
                self.cb(a, len(a), None, None)
            else:
                self.cb(data, len(data) // 2, None, None)

    def __exit__(self, *exc):
        self._stop.set()
        if self.proc:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=2)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
        return False


class PipeSoundDevice:
    """The few sounddevice functions VoxPilot's speech engines use, done with PipeWire."""

    NAME = "Default microphone (PipeWire)"

    def query_devices(self, device=None, kind=None):
        d = {"name": self.NAME, "default_samplerate": 16000.0, "max_input_channels": 1, "hostapi": 0}
        return d if (device is not None or kind) else [d]

    def query_hostapis(self, i=None):
        return {"name": "PipeWire"}

    def RawInputStream(self, **kw):
        return _PipeStream(**kw)

    def InputStream(self, **kw):
        return _PipeStream(float_out=True, **kw)


# ---- playing sounds --------------------------------------------------------------------------
def player() -> list | None:
    for exe, args in (("pw-play", []), ("paplay", []), ("aplay", ["-q"])):
        if shutil.which(exe):
            return [exe, *args]
    return None


def play_file(path: str, wait: bool = False, log=None) -> bool:
    cmd = player()
    if not cmd:
        if log:
            log(f"[sound] {path}")
        return False
    try:
        p = subprocess.Popen(cmd + [str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if wait:
            p.wait(timeout=120)
        return True
    except Exception as e:
        if log:
            log(f"Could not play {path}: {e}", "warn")
        return False


def raw_player(rate: int) -> list | None:
    """A command that plays 16-bit mono sound given on its input (so speech is never written to disk)."""
    if shutil.which("paplay"):
        return ["paplay", "--raw", f"--rate={rate}", "--format=s16le", "--channels=1"]
    if shutil.which("pw-play"):
        return ["pw-play", "--raw", "--rate", str(rate), "--channels", "1", "--format", "s16", "-"]
    if shutil.which("aplay"):
        return ["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-r", str(rate), "-c", "1"]
    return None


def play_pcm(pcm: bytes, rate: int, wait: bool = True) -> bool:
    """Play 16-bit mono samples straight from memory."""
    cmd = raw_player(rate)
    if not cmd or not pcm:
        return False
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return False

    def feed():
        try:
            p.stdin.write(pcm)
            p.stdin.close()
            p.wait(timeout=120)
        except Exception:
            pass
    if wait:
        feed()
        return p.returncode == 0
    threading.Thread(target=feed, daemon=True).start()
    return True


_BEEP = None


def beep():
    global _BEEP
    if _BEEP is None:
        import math
        rate = 22050
        n = int(rate * 0.09)
        _BEEP = b"".join(struct.pack("<h", int(9000 * math.sin(2 * math.pi * 880 * i / rate) * min(1, (n - i) / 400)))
                         for i in range(n))
    play_pcm(_BEEP, 22050, wait=False)


# ---- the free voice: eSpeak NG (bundled) ----------------------------------------------------
class _ESpeak:
    def __init__(self):
        self.lib = None
        self.rate = 22050
        self.lock = threading.Lock()
        self.err = ""
        self._chunks: list = []

    def load(self) -> bool:
        if self.lib is not None:
            return True
        try:
            import espeakng_loader as el            # bundled library + voice data (pip install espeakng-loader)
            lib = ctypes.CDLL(el.get_library_path())
            data = el.get_data_path()
        except Exception as e:
            self.err = f"eSpeak NG isn't installed ({e}). Run steamdeck/install.sh again."
            return False
        CB = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_int, ctypes.c_void_p)

        def collect(wav, n, events):
            if n > 0 and wav:
                self._chunks.append(ctypes.string_at(wav, n * 2))
            return 0
        self._cb = CB(collect)                      # kept so it isn't garbage collected
        lib.espeak_Initialize.restype = ctypes.c_int
        lib.espeak_Initialize.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        rate = lib.espeak_Initialize(2, 0, data.encode(), 0)    # AUDIO_OUTPUT_SYNCHRONOUS
        if rate <= 0:
            self.err = "eSpeak NG couldn't start."
            return False
        self.rate = rate
        lib.espeak_SetSynthCallback(self._cb)
        lib.espeak_SetVoiceByName.argtypes = [ctypes.c_char_p]
        lib.espeak_SetParameter.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
        lib.espeak_Synth.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint, ctypes.c_int, ctypes.c_uint,
                                     ctypes.c_uint, ctypes.POINTER(ctypes.c_uint), ctypes.c_void_p]
        self.lib = lib
        return True

    def synth(self, text: str, voice: str = "en-us", wpm: int = 175) -> bytes | None:
        with self.lock:
            if not self.load():
                return None
            self._chunks = []
            self.lib.espeak_SetVoiceByName((voice or "en-us").encode())
            self.lib.espeak_SetParameter(1, int(wpm), 0)                 # espeakRATE
            b = text.encode("utf-8") + b"\0"
            self.lib.espeak_Synth(b, len(b), 0, 0, 0, 0x1, None, None)  # POS_CHARACTER, espeakCHARS_UTF8
            return b"".join(self._chunks)

    def speak(self, text: str, voice: str = "en-us", wpm: int = 175) -> bool:
        pcm = self.synth(text, voice, wpm)
        if not pcm:
            return False
        return play_pcm(pcm, self.rate, wait=True)


espeak = _ESpeak()


def has_espeak() -> bool:
    try:
        import espeakng_loader  # noqa: F401
        return True
    except Exception:
        return False


# ---- clipboard -------------------------------------------------------------------------------
def set_clipboard(text: str) -> bool:
    """Put text on the desktop's clipboard (Desktop Mode). False in Game Mode, where there's none to use."""
    tries = []
    if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
        tries.append(["wl-copy", text])
    if shutil.which("xclip"):
        tries.append(["xclip", "-selection", "clipboard"])
    if shutil.which("xsel"):
        tries.append(["xsel", "--clipboard", "--input"])
    if shutil.which("gdbus"):
        tries.append(["gdbus", "call", "--session", "--dest", "org.kde.klipper", "--object-path", "/klipper",
                      "--method", "org.kde.klipper.klipper.setClipboardContents", text])
    for cmd in tries:
        try:
            r = subprocess.run(cmd, input=text.encode() if cmd[0] in ("xclip", "xsel") else None,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
            if r.returncode == 0:
                return True
        except Exception:
            continue
    return False
