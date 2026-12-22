"""The in-game overlay in VR: a floating screen in the cockpit (SteamVR).

The same lines as the desktop overlay's HUD text (who's listening, the last command and reply, the Overlay info
lines) are drawn into a picture and handed to SteamVR as an overlay, so they float where you put them in the
cockpit, in front of the game, in both eyes.

- Works whenever Elite runs through SteamVR (Windows, or Linux with SteamVR). When Elite runs straight on the
  Oculus/Meta runtime, SteamVR overlays can't show.
- Placed in Elite's seated space: it sits relative to where your head was when you last re-centered the view,
  so it stays put in the cockpit and moves with a re-center like the cockpit does.
- Placing it: "Computer, move the screen" (or the button / Ctrl+Shift+F11). It follows your gaze; look where you want
  it and hold still for a moment and it locks there. "Closer", "further", "bigger", "smaller" fine-tune it.
- SteamVR is never started by VoxPilot: it only connects while SteamVR is already running.

Nothing is written to disk but where the screen goes (in settings)."""
from __future__ import annotations

import math
import os
import queue
import sys
import threading
import time
from pathlib import Path

SETTING = "vr_overlay"
DEFAULTS = {"on": True, "pos": None, "width": 0.36, "opacity": 0.95, "backdrop": 0.6, "elite_only": True}
DEFAULT_POS = (0.30, -0.26, -0.62)     # metres: right, down, forward of your head when the view was centered
TEX_W = 512                            # the picture's width in pixels (height follows the lines, at most TEX_MAX_H)
TEX_MAX_H = 512
PLACE_DISTANCE = 0.62                  # how far in front of your eyes the screen goes while you place it
PLACE_SECONDS = 12.0                   # placing stops by itself after this long (locks where it is)
STEADY_SECONDS = 1.3                   # hold your gaze this long and it locks
STEADY_DEGREES = 3.0
MIN_DIST, MAX_DIST = 0.25, 2.5
MIN_WIDTH, MAX_WIDTH = 0.12, 1.4
ELITE_APP_KEYS = ("359320", "elitedangerous")       # Steam app id, or the exe name for Frontier/Epic installs
STEAMVR_PROCESS = "vrserver"
COMMANDS = ("place", "closer", "further", "bigger", "smaller", "show", "hide", "reset")


def settings(all_settings: dict) -> dict:
    out = dict(DEFAULTS)
    out.update({k: v for k, v in (all_settings.get(SETTING) or {}).items() if k in DEFAULTS})
    return out


def update_setting(ctl, **changes):
    o = dict(ctl.settings.get(SETTING) or {})
    o.update(changes)
    ctl.settings[SETTING] = o
    save = getattr(ctl, "save_settings", None)
    if save:
        try:
            save()
        except Exception:
            pass


# ---- maths (unit-tested) ---------------------------------------------------------------------------
def _norm(v):
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / n for c in v)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def facing(pos, eye=(0.0, 0.0, 0.0)) -> list[list[float]]:
    """3x4 transform (rows) for a screen at pos turned to face eye, kept upright. SteamVR: +x right, +y up,
    -z forward; an overlay's front is its +z side."""
    z = _norm(tuple(e - p for e, p in zip(eye, pos)))
    up = (0.0, 1.0, 0.0)
    if abs(z[1]) > 0.98:                       # straight above or below you: any upright will do
        up = (0.0, 0.0, -1.0)
    x = _norm(_cross(up, z))
    y = _cross(z, x)
    return [[x[0], y[0], z[0], pos[0]],
            [x[1], y[1], z[1], pos[1]],
            [x[2], y[2], z[2], pos[2]]]


def gaze(m) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """(eye position, looking direction) from a head pose's 3x4 matrix (rows)."""
    eye = (m[0][3], m[1][3], m[2][3])
    fwd = _norm((-m[0][2], -m[1][2], -m[2][2]))
    return eye, fwd


def gaze_point(m, distance: float = PLACE_DISTANCE) -> tuple[float, float, float]:
    eye, fwd = gaze(m)
    return tuple(e + f * distance for e, f in zip(eye, fwd))


def angle_between(a, b) -> float:
    a, b = _norm(a), _norm(b)
    d = max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b))))
    return math.degrees(math.acos(d))


def nudge(pos, width: float, how: str) -> tuple[tuple[float, float, float], float]:
    """Closer / further keep the direction from your head; bigger / smaller keep the place."""
    pos = tuple(pos)
    if how in ("closer", "further"):
        d = math.sqrt(sum(c * c for c in pos)) or 0.6
        nd = max(MIN_DIST, min(MAX_DIST, d * (0.82 if how == "closer" else 1.22)))
        pos = tuple(c * nd / d for c in pos)
    elif how in ("bigger", "smaller"):
        width = max(MIN_WIDTH, min(MAX_WIDTH, width * (1.2 if how == "bigger" else 1 / 1.2)))
    return pos, width


# ---- the picture (unit-tested) ---------------------------------------------------------------------
_FONTS: dict = {}
FONT_FILES = {
    False: ["bahnschrift.ttf", "segoeui.ttf", "DejaVuSans.ttf", "NotoSans-Regular.ttf", "LiberationSans-Regular.ttf"],
    True: ["segoeuib.ttf", "bahnschrift.ttf", "DejaVuSans-Bold.ttf", "NotoSans-Bold.ttf", "LiberationSans-Bold.ttf"],
}


def _font_dirs() -> list[str]:
    if sys.platform == "win32":
        return [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")]
    return ["/usr/share/fonts/TTF", "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu",
            "/usr/share/fonts/noto", "/usr/share/fonts/truetype/noto", "/usr/share/fonts/liberation",
            "/usr/share/fonts/truetype/liberation", "/usr/share/fonts"]


def font(size: int, bold: bool = False):
    key = (size, bold)
    if key in _FONTS:
        return _FONTS[key]
    from PIL import ImageFont
    f = None
    for name in FONT_FILES[bold]:
        for d in _font_dirs():
            path = os.path.join(d, name)
            if os.path.isfile(path):
                try:
                    f = ImageFont.truetype(path, size)
                    if name == "bahnschrift.ttf":
                        try:
                            f.set_variation_by_name("Bold" if bold else "SemiCondensed")
                        except Exception:
                            pass
                    break
                except OSError:
                    f = None
        if f is not None:
            break
    if f is None:
        try:
            f = ImageFont.load_default(size=size)
        except TypeError:                       # Pillow before 10.1
            f = ImageFont.load_default()
    _FONTS[key] = f
    return f


def _wrap(draw, text: str, fnt, width: int) -> list[str]:
    out, line = [], ""
    for word in text.split(" "):
        test = f"{line} {word}".strip()
        if line and draw.textlength(test, font=fnt) > width:
            out.append(line)
            line = word
        else:
            line = test
    if line:
        out.append(line)
    return out or [""]


def _rgb(hex_colour: str) -> tuple[int, int, int]:
    h = hex_colour.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


ED_FALLBACK = {"orange": "#ff7100", "bright": "#ff9a3c", "mid": "#c45700", "dim": "#7a3a0a"}


def palette(match_hud: bool = True) -> dict:
    try:
        from .crewboard import ED               # Elite's HUD orange (needs Tk, which Game Mode may not have)
    except Exception:
        ED = ED_FALLBACK
    try:
        from . import shipcolours as sc
        primary = sc.CURRENT["primary"] if match_hud else None
        return {k: sc.recolour(sc.RECOLOURER.original(v), primary) for k, v in ED.items()}
    except Exception:
        return dict(ED)


def render(rows, backdrop: float = 0.6, colours: dict | None = None, placing: bool = False):
    """The screen's picture: an RGBA Pillow image TEX_W wide. rows are overlay.lines() rows."""
    from PIL import Image, ImageDraw
    ED = colours or palette()
    pad, gap = 18, 8
    probe = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    laid = []
    for kind, text, fade in rows:
        big = kind in ("status", "status_lit")
        bold = big or kind in ("command", "sample_ok", "sample_near", "info_warn")
        size = 26 if big or kind in ("info", "info_warn") else 28
        fnt = font(size, bold)
        colour = {"status": ED["mid"], "status_lit": ED["bright"], "command": ED["orange"], "reply": ED["bright"],
                  "sample_ok": ED["bright"], "sample_near": "#ff4a3d", "info": ED["bright"],
                  "info_warn": "#ff4a3d", "hint": ED["orange"]}.get(kind, ED["bright"])
        if big:
            text = "● " + text
        for ln in _wrap(probe, text, fnt, TEX_W - 2 * pad):
            box = probe.textbbox((0, 0), ln, font=fnt)
            laid.append((ln, fnt, colour, max(0.0, min(1.0, fade)), box[3] + 2))
    h = pad + sum(x[4] + gap for x in laid) - gap + pad if laid else 2 * pad
    h = max(48, min(TEX_MAX_H, int(h)))
    img = Image.new("RGBA", (TEX_W, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    a = int(255 * max(0.0, min(1.0, backdrop)))
    if a:
        d.rounded_rectangle((0, 0, TEX_W - 1, h - 1), radius=16, fill=(6, 3, 1, a))
    edge = _rgb(ED["orange"]) + (255,) if placing else _rgb(ED["dim"]) + (max(a, 90),)
    d.rounded_rectangle((1, 1, TEX_W - 2, h - 2), radius=16, outline=edge, width=4 if placing else 2)
    y = pad
    for ln, fnt, colour, fade, lh in laid:
        if y + lh > h - 4:
            break
        r, g, b = _rgb(colour)
        d.text((pad, y), ln, font=fnt, fill=(r, g, b, int(255 * fade)))
        y += lh + gap
    return img


# ---- is SteamVR / Elite running? --------------------------------------------------------------------
def _process_running(name: str) -> bool:
    name = name.lower()
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class PE(ctypes.Structure):
                _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                            ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                            ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                            ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                            ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]
            k = ctypes.windll.kernel32
            k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
            snap = k.CreateToolhelp32Snapshot(0x2, 0)
            if not snap or snap == wintypes.HANDLE(-1).value:
                return False
            try:
                e = PE()
                e.dwSize = ctypes.sizeof(PE)
                ok = k.Process32FirstW(snap, ctypes.byref(e))
                while ok:
                    if e.szExeFile.lower().startswith(name):
                        return True
                    ok = k.Process32NextW(snap, ctypes.byref(e))
            finally:
                k.CloseHandle(snap)
        except Exception:
            return False
        return False
    try:
        for p in os.listdir("/proc"):
            if p.isdigit():
                try:
                    if Path(f"/proc/{p}/comm").read_bytes().strip().lower().startswith(name.encode()):
                        return True
                except OSError:
                    continue
    except OSError:
        pass
    return False


def steamvr_running() -> bool:
    return _process_running(STEAMVR_PROCESS)


def is_elite_key(app_key: str) -> bool:
    k = (app_key or "").lower()
    return any(x in k for x in ELITE_APP_KEYS)


# ---- the screen ------------------------------------------------------------------------------------
class VROverlay:
    """Runs on its own thread. command(name) from anywhere; status() for the Settings page."""

    RETRY = 5.0            # seconds between looks for SteamVR while it isn't running
    TICK = 0.1

    def __init__(self, ctl, notes=None, vr=None, steamvr_check=steamvr_running):
        self.ctl = ctl
        self.notes = notes if notes is not None else getattr(ctl, "overlay_notes", None)
        self._vr = vr                          # the openvr module (tests pass a stand-in)
        self._steamvr_check = steamvr_check
        self.cmds: queue.Queue = queue.Queue()
        self.thread = None
        self.stopping = threading.Event()
        self.handle = None
        self.overlay = None
        self.system = None
        self.connected = False
        self.visible = False
        self.state = "off"                     # off | no_openvr | waiting | waiting_elite | showing | placing
        self.placing_until = 0.0
        self._steady = None                    # (direction, since)
        self._last_pic = None
        self._last_look = None
        self._next_try = 0.0
        self._raw_failed = False

    # -- public
    def start(self):
        if self.thread is None or not self.thread.is_alive():
            self.stopping.clear()
            self.thread = threading.Thread(target=self._run, daemon=True, name="vr-overlay")
            self.thread.start()

    def stop(self):
        self.stopping.set()
        if self.thread is not None:
            self.thread.join(timeout=2)
        self._disconnect()

    def command(self, name: str):
        if name in COMMANDS:
            self.cmds.put(name)

    def status(self) -> str:
        return {"off": "Off.",
                "no_openvr": "The VR part isn't installed yet: it's installed with the next update (openvr).",
                "waiting": "Waiting for SteamVR (VoxPilot never starts it).",
                "waiting_elite": "SteamVR is running. The screen shows once Elite is running in VR.",
                "showing": "Showing in your headset.",
                "placing": "Placing: look where you want it and hold still."}.get(self.state, self.state)

    # -- loop
    def _openvr(self):
        if self._vr is None:
            try:
                import openvr
                self._vr = openvr
            except Exception:
                return None
        return self._vr

    def _run(self):
        while not self.stopping.is_set():
            try:
                self.step()
            except Exception as e:                  # never take VoxPilot down; try again later
                self._log(f"VR overlay error: {e}")
                self._disconnect()
                self._next_try = time.monotonic() + 15
            self.stopping.wait(self.TICK if self.connected else 0.5)

    def step(self, now: float | None = None):
        now = time.monotonic() if now is None else now
        opts = settings(self.ctl.settings)
        placing_cmd = False
        while True:
            try:
                c = self.cmds.get_nowait()
            except queue.Empty:
                break
            placing_cmd = self._apply(c, opts, now) or placing_cmd
            opts = settings(self.ctl.settings)
        if not opts["on"] and not self.placing_until:
            if self.connected:
                self._disconnect()
            self.state = "off"
            return
        vr = self._openvr()
        if vr is None:
            self.state = "no_openvr"
            return
        if not self.connected:
            if self.placing_until and now > self.placing_until:
                self.placing_until = 0.0              # asked to place it while SteamVR wasn't running: drop it
            if placing_cmd and not self._steamvr_check():
                self._log("VR screen: SteamVR isn't running, so there's nothing to place yet.")
            if now < self._next_try:
                return
            self._next_try = now + self.RETRY
            if not self._steamvr_check():
                self.state = "waiting"
                return
            self._connect(vr)
            if not self.connected:
                return
        if not self._events(vr):
            return
        elite = self._elite_in_vr(vr)
        if self.placing_until and now > self.placing_until:
            self._lock(now)
        show = bool(self.placing_until) or (opts["on"] and (elite or not opts["elite_only"]))
        if not show:
            self._show(False)
            self.state = "waiting_elite"
            return
        self.state = "placing" if self.placing_until else "showing"
        if self.placing_until:
            self._follow_gaze(now)
        else:
            self._place(tuple(opts["pos"] or DEFAULT_POS))
        self._draw(opts)
        self.overlay.setOverlayWidthInMeters(self.handle, float(max(MIN_WIDTH, min(MAX_WIDTH, opts["width"]))))
        self.overlay.setOverlayAlpha(self.handle, float(max(0.2, min(1.0, opts["opacity"]))))
        self._show(True)

    def _apply(self, c: str, opts: dict, now: float) -> bool:
        pos = tuple(opts["pos"] or DEFAULT_POS)
        if c == "place":
            self.placing_until = now + PLACE_SECONDS
            self._steady = None
            if not opts["on"]:
                update_setting(self.ctl, on=True)
            return True
        if c == "reset":
            self.placing_until = 0.0
            update_setting(self.ctl, pos=None, width=DEFAULTS["width"])
        elif c in ("closer", "further", "bigger", "smaller"):
            p, w = nudge(pos, float(opts["width"]), c)
            update_setting(self.ctl, pos=list(p), width=w)
        elif c == "show":
            update_setting(self.ctl, on=True)
        elif c == "hide":
            self.placing_until = 0.0
            update_setting(self.ctl, on=False)
        self._last_pic = None
        return False

    # -- SteamVR
    def _connect(self, vr):
        try:
            vr.init(vr.VRApplication_Overlay)
        except Exception as e:
            self._log(f"VR overlay: couldn't connect to SteamVR ({e}).")
            self.state = "waiting"
            return
        try:
            self.overlay = vr.VROverlay()
            self.system = vr.VRSystem()
            self.handle = self.overlay.createOverlay("voxpilot.hud", "VoxPilot")
            try:
                self.overlay.setOverlaySortOrder(self.handle, 10)
            except Exception:
                pass
        except Exception as e:
            self._log(f"VR overlay: SteamVR wouldn't make the screen ({e}).")
            try:
                vr.shutdown()
            except Exception:
                pass
            self.overlay = self.system = self.handle = None
            return
        self.connected = True
        self.visible = False
        self._last_pic = None
        self._last_look = None
        self._log("VR overlay: connected to SteamVR.")

    def _disconnect(self):
        if not self.connected:
            return
        self.connected = False
        vr = self._vr
        try:
            if self.overlay is not None and self.handle is not None:
                self.overlay.destroyOverlay(self.handle)
        except Exception:
            pass
        try:
            vr.shutdown()
        except Exception:
            pass
        self.overlay = self.system = self.handle = None
        self.visible = False

    def _events(self, vr) -> bool:
        """False if SteamVR is closing (we let go of it)."""
        ev = vr.VREvent_t()
        while self.system.pollNextEvent(ev):
            if ev.eventType == vr.VREvent_Quit:
                try:
                    self.system.acknowledgeQuit_Exiting()
                except Exception:
                    pass
                self._disconnect()
                self.state = "waiting"
                self.placing_until = 0.0
                self._next_try = time.monotonic() + self.RETRY * 2
                self._log("VR overlay: SteamVR closed.")
                return False
        return True

    def _elite_in_vr(self, vr) -> bool:
        try:
            apps = vr.VRApplications()
            pid = apps.getCurrentSceneProcessId()
            if not pid:
                return False
            return is_elite_key(apps.getApplicationKeyByProcessId(pid))
        except Exception:
            return False

    def _head(self):
        vr = self._vr
        poses = self.system.getDeviceToAbsoluteTrackingPose(vr.TrackingUniverseSeated, 0,
                                                            vr.k_unMaxTrackedDeviceCount)
        p = poses[vr.k_unTrackedDeviceIndex_Hmd]
        if not p.bPoseIsValid:
            return None
        m = p.mDeviceToAbsoluteTracking
        m = getattr(m, "m", m)                   # HmdMatrix34_t: its numbers are in .m[row][col]
        return [[float(m[r][c]) for c in range(4)] for r in range(3)]

    def _place(self, pos, eye=(0.0, 0.0, 0.0)):
        look = (tuple(round(c, 4) for c in pos), tuple(round(c, 4) for c in eye))
        if look == self._last_look:
            return
        self._last_look = look
        vr = self._vr
        t = vr.HmdMatrix34_t()
        for r, row in enumerate(facing(pos, eye)):
            for c, v in enumerate(row):
                t.m[r][c] = v
        self.overlay.setOverlayTransformAbsolute(self.handle, vr.TrackingUniverseSeated, t)

    def _follow_gaze(self, now: float):
        head = self._head()
        if head is None:
            return
        eye, fwd = gaze(head)
        pos = gaze_point(head)
        self._place(pos, eye)
        if self._steady is None or angle_between(self._steady[0], fwd) > STEADY_DEGREES:
            self._steady = (fwd, now)
        elif now - self._steady[1] >= STEADY_SECONDS and now - (self.placing_until - PLACE_SECONDS) > 2.0:
            self._lock(now, pos)

    def _lock(self, now: float, pos=None):
        if pos is None and self.connected:
            head = self._head()
            pos = gaze_point(head) if head is not None else None
        self.placing_until = 0.0
        self._steady = None
        self._last_look = None
        self._last_pic = None
        if pos is not None:
            update_setting(self.ctl, pos=[round(c, 4) for c in pos], on=True)
            self._log("VR overlay: screen placed.")

    def _draw(self, opts: dict):
        from . import overlay as ov
        ov_opts = ov.settings(self.ctl.settings)
        rows = ov.lines(self.ctl, self.notes, ov_opts) if self.notes is not None else []
        if self.placing_until:
            rows = [("hint", "LOOK WHERE YOU WANT THIS SCREEN AND HOLD STILL", 1.0)] + rows
        if not rows:
            rows = [("status", "VOXPILOT", 1.0)]
        key = (tuple((k, t, round(f, 1)) for k, t, f in rows), round(float(opts["backdrop"]), 2),
               bool(self.placing_until), ov_opts.get("match_hud", True))
        if key == self._last_pic:
            return
        self._last_pic = key
        img = render(rows, float(opts["backdrop"]), palette(ov_opts.get("match_hud", True)),
                     placing=bool(self.placing_until))
        self._upload(img)

    def _upload(self, img):
        import ctypes
        if self._raw_failed:
            img = img.resize((img.width // 2, max(1, img.height // 2)))
        data = img.tobytes()
        buf = (ctypes.c_char * len(data)).from_buffer_copy(data)
        try:
            self.overlay.setOverlayRaw(self.handle, buf, img.width, img.height, 4)
        except Exception:
            if self._raw_failed:
                raise
            self._raw_failed = True                 # too big for this SteamVR: half the resolution
            self._upload(img)

    def _show(self, on: bool):
        if on == self.visible or self.overlay is None:
            return
        (self.overlay.showOverlay if on else self.overlay.hideOverlay)(self.handle)
        self.visible = on

    def _log(self, msg: str):
        log = getattr(self.ctl, "log", None)
        if log:
            try:
                log(msg, "dim")
            except Exception:
                pass
