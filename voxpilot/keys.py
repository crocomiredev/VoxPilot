"""Key names, DirectInput scan codes and the Windows SendInput backend.

Games like Elite Dangerous read the keyboard through DirectInput, which ignores
virtual-key events sent by most automation libraries. We send hardware *scan
codes* through SendInput instead, which games see as a real key press.
"""
from __future__ import annotations

import sys
import time

IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")      # the Steam Deck edition (and other Linux PCs)

# name -> (scan code, extended?)
SCAN = {
    "Escape": (0x01, False), "1": (0x02, False), "2": (0x03, False), "3": (0x04, False),
    "4": (0x05, False), "5": (0x06, False), "6": (0x07, False), "7": (0x08, False),
    "8": (0x09, False), "9": (0x0A, False), "0": (0x0B, False), "Minus": (0x0C, False),
    "Equals": (0x0D, False), "Backspace": (0x0E, False), "Tab": (0x0F, False),
    "Q": (0x10, False), "W": (0x11, False), "E": (0x12, False), "R": (0x13, False),
    "T": (0x14, False), "Y": (0x15, False), "U": (0x16, False), "I": (0x17, False),
    "O": (0x18, False), "P": (0x19, False), "LeftBracket": (0x1A, False),
    "RightBracket": (0x1B, False), "Enter": (0x1C, False), "LeftCtrl": (0x1D, False),
    "A": (0x1E, False), "S": (0x1F, False), "D": (0x20, False), "F": (0x21, False),
    "G": (0x22, False), "H": (0x23, False), "J": (0x24, False), "K": (0x25, False),
    "L": (0x26, False), "Semicolon": (0x27, False), "Apostrophe": (0x28, False),
    "Grave": (0x29, False), "LeftShift": (0x2A, False), "Backslash": (0x2B, False),
    "Z": (0x2C, False), "X": (0x2D, False), "C": (0x2E, False), "V": (0x2F, False),
    "B": (0x30, False), "N": (0x31, False), "M": (0x32, False), "Comma": (0x33, False),
    "Period": (0x34, False), "Slash": (0x35, False), "RightShift": (0x36, False),
    "NumpadMultiply": (0x37, False), "LeftAlt": (0x38, False), "Space": (0x39, False),
    "CapsLock": (0x3A, False), "F1": (0x3B, False), "F2": (0x3C, False),
    "F3": (0x3D, False), "F4": (0x3E, False), "F5": (0x3F, False), "F6": (0x40, False),
    "F7": (0x41, False), "F8": (0x42, False), "F9": (0x43, False), "F10": (0x44, False),
    "NumLock": (0x45, False), "ScrollLock": (0x46, False), "Numpad7": (0x47, False),
    "Numpad8": (0x48, False), "Numpad9": (0x49, False), "NumpadSubtract": (0x4A, False),
    "Numpad4": (0x4B, False), "Numpad5": (0x4C, False), "Numpad6": (0x4D, False),
    "NumpadAdd": (0x4E, False), "Numpad1": (0x4F, False), "Numpad2": (0x50, False),
    "Numpad3": (0x51, False), "Numpad0": (0x52, False), "NumpadDecimal": (0x53, False),
    "F11": (0x57, False), "F12": (0x58, False),
    # F13-F24: on no keyboard; VoxPilot's HUD mod uses them to switch themes
    **{f"F{n}": (0x64 + n - 13, False) for n in range(13, 24)}, "F24": (0x76, False),
    # extended keys (0xE0 prefix)
    "NumpadEnter": (0x1C, True), "RightCtrl": (0x1D, True), "NumpadDivide": (0x35, True),
    "RightAlt": (0x38, True), "Home": (0x47, True), "Up": (0x48, True),
    "PageUp": (0x49, True), "Left": (0x4B, True), "Right": (0x4D, True),
    "End": (0x4F, True), "Down": (0x50, True), "PageDown": (0x51, True),
    "Insert": (0x52, True), "Delete": (0x53, True),
}

# name -> Windows virtual-key code (used for push-to-talk polling and key capture)
VK = {
    **{chr(c): c for c in range(ord("A"), ord("Z") + 1)},
    **{str(d): 0x30 + d for d in range(10)},
    **{f"F{i}": 0x6F + i for i in range(1, 25)},
    **{f"Numpad{d}": 0x60 + d for d in range(10)},
    "NumpadMultiply": 0x6A, "NumpadAdd": 0x6B, "NumpadSubtract": 0x6D,
    "NumpadDecimal": 0x6E, "NumpadDivide": 0x6F, "NumpadEnter": 0x0D,
    "LeftShift": 0xA0, "RightShift": 0xA1, "LeftCtrl": 0xA2, "RightCtrl": 0xA3,
    "LeftAlt": 0xA4, "RightAlt": 0xA5, "Space": 0x20, "Enter": 0x0D,
    "Backspace": 0x08, "Tab": 0x09, "Escape": 0x1B, "CapsLock": 0x14,
    "Insert": 0x2D, "Delete": 0x2E, "Home": 0x24, "End": 0x23, "PageUp": 0x21,
    "PageDown": 0x22, "Left": 0x25, "Up": 0x26, "Right": 0x27, "Down": 0x28,
    "Minus": 0xBD, "Equals": 0xBB, "LeftBracket": 0xDB, "RightBracket": 0xDD,
    "Backslash": 0xDC, "Semicolon": 0xBA, "Apostrophe": 0xDE, "Comma": 0xBC,
    "Period": 0xBE, "Slash": 0xBF, "Grave": 0xC0, "NumLock": 0x90, "ScrollLock": 0x91,
    # mouse buttons: push-to-talk only
    "MouseMiddle": 0x04, "Mouse4": 0x05, "Mouse5": 0x06,
}

# mouse buttons VoxPilot can press (name -> down flag, up flag, xbutton data)
MOUSE_BUTTONS = {
    "MouseLeft": (0x0002, 0x0004, 0), "MouseRight": (0x0008, 0x0010, 0),
    "MouseMiddle": (0x0020, 0x0040, 0), "Mouse4": (0x0080, 0x0100, 1), "Mouse5": (0x0080, 0x0100, 2),
}
VK.update({"MouseLeft": 0x01, "MouseRight": 0x02})

KEY_NAMES = list(SCAN.keys())
ACTION_KEY_NAMES = KEY_NAMES + list(MOUSE_BUTTONS)      # what an action can press
PTT_KEY_NAMES = KEY_NAMES + ["MouseMiddle", "Mouse4", "Mouse5"]
MODIFIERS = ["LeftShift", "RightShift", "LeftCtrl", "RightCtrl", "LeftAlt", "RightAlt"]

# Friendly labels shown in the UI
LABELS = {
    "LeftShift": "L-Shift", "RightShift": "R-Shift", "LeftCtrl": "L-Ctrl",
    "RightCtrl": "R-Ctrl", "LeftAlt": "L-Alt", "RightAlt": "R-Alt",
    "Mouse4": "Mouse Back (X1)", "Mouse5": "Mouse Forward (X2)",
    "MouseMiddle": "Mouse Middle", "MouseLeft": "Mouse Left", "MouseRight": "Mouse Right",
}


def label(name: str) -> str:
    return LABELS.get(name, name)


def combo_label(key: str, mods: list[str] | None) -> str:
    parts = [label(m) for m in (mods or [])] + [label(key)]
    return " + ".join(parts)


# ---- Tk key capture -------------------------------------------------------
_TK_KEYSYM = {
    "Shift_L": "LeftShift", "Shift_R": "RightShift", "Control_L": "LeftCtrl",
    "Control_R": "RightCtrl", "Alt_L": "LeftAlt", "Alt_R": "RightAlt",
    "Return": "Enter", "KP_Enter": "NumpadEnter", "BackSpace": "Backspace",
    "Escape": "Escape", "Tab": "Tab", "space": "Space", "Caps_Lock": "CapsLock",
    "Prior": "PageUp", "Next": "PageDown", "Insert": "Insert", "Delete": "Delete",
    "Home": "Home", "End": "End", "Up": "Up", "Down": "Down", "Left": "Left",
    "Right": "Right", "minus": "Minus", "equal": "Equals", "bracketleft": "LeftBracket",
    "bracketright": "RightBracket", "semicolon": "Semicolon", "apostrophe": "Apostrophe",
    "comma": "Comma", "period": "Period", "slash": "Slash", "backslash": "Backslash",
    "grave": "Grave", "KP_Add": "NumpadAdd", "KP_Subtract": "NumpadSubtract",
    "KP_Multiply": "NumpadMultiply", "KP_Divide": "NumpadDivide",
    "KP_Decimal": "NumpadDecimal", "KP_Delete": "NumpadDecimal",
    "KP_Insert": "Numpad0", "KP_End": "Numpad1", "KP_Down": "Numpad2",
    "KP_Next": "Numpad3", "KP_Left": "Numpad4", "KP_Begin": "Numpad5",
    "KP_Right": "Numpad6", "KP_Home": "Numpad7", "KP_Up": "Numpad8", "KP_Prior": "Numpad9",
    "Num_Lock": "NumLock", "Scroll_Lock": "ScrollLock",
    **{f"KP_{d}": f"Numpad{d}" for d in range(10)},
    **{f"F{i}": f"F{i}" for i in range(1, 13)},
}
_VK_REVERSE = {}
for _n, _v in VK.items():
    _VK_REVERSE.setdefault(_v, _n)


def from_tk_event(keysym: str, keycode: int) -> str | None:
    """Translate a Tk key event to one of our key names."""
    if keysym in _TK_KEYSYM:
        return _TK_KEYSYM[keysym]
    if len(keysym) == 1 and keysym.isalnum():
        return keysym.upper()
    if IS_WINDOWS:  # on Windows Tk's keycode is the virtual-key code
        name = _VK_REVERSE.get(keycode)
        if name and name not in ("Enter",):
            return name
    return None


# ---- Output backend -------------------------------------------------------
class KeyboardBackend:
    """Presses keys. Uses SendInput on Windows and a uinput virtual keyboard on Linux (Steam Deck); logs only
    elsewhere."""

    def __init__(self, log=None):
        self.log = log or (lambda msg, *a: None)
        self._send = self._mouse = None
        self._uinput = None
        self._uinput_tried = False
        if IS_WINDOWS:
            self._send, self._mouse = _make_sendinput()

    def prepare(self) -> bool:
        """Linux: make the virtual keyboard now (so a permission problem shows when you start listening, not
        at your first command). True if keys can be pressed."""
        if IS_WINDOWS:
            return True
        if not IS_LINUX:
            return False
        if not self._uinput_tried:
            self._uinput_tried = True
            from . import linux
            self._uinput = linux.make_uinput(self.log)
        return self._uinput is not None

    def _event(self, name: str, up: bool):
        if IS_LINUX and self.prepare():
            self._uinput.key(name, not up)
            return
        if name in MOUSE_BUTTONS:
            down_f, up_f, data = MOUSE_BUTTONS[name]
            if self._mouse:
                self._mouse(up_f if up else down_f, data)
            else:
                self.log(f"[dry-run] {'up  ' if up else 'down'} {name}")
            return
        if name not in SCAN:
            raise ValueError(f"Unknown key: {name}")
        scan, ext = SCAN[name]
        if self._send:
            self._send(scan, ext, up)
        else:
            self.log(f"[dry-run] {'up  ' if up else 'down'} {name}")

    def down(self, name: str):
        self._event(name, False)

    def up(self, name: str):
        self._event(name, True)

    def press(self, key: str, mods: list[str] | None = None, hold_ms: int = 60):
        mods = mods or []
        for m in mods:
            self.down(m)
            time.sleep(0.02)
        self.down(key)
        time.sleep(max(hold_ms, 20) / 1000)
        self.up(key)
        for m in reversed(mods):
            time.sleep(0.02)
            self.up(m)


_SENDINPUT = None


def _make_sendinput():
    """(send, mouse), made once per process. ctypes shares windll.user32.SendInput between callers, so making a
    second set re-declared its argument type with a new INPUT class and broke every earlier sender ("expected
    LP_INPUT instance instead of pointer to INPUT"). One set, on VoxPilot's own handle to user32, avoids that."""
    global _SENDINPUT
    if _SENDINPUT is None:
        _SENDINPUT = _build_sendinput()
    return _SENDINPUT


def _build_sendinput():
    import ctypes
    from ctypes import wintypes

    ULONG_PTR = ctypes.c_size_t

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ULONG_PTR)]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                    ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]

    SendInput = ctypes.WinDLL("user32").SendInput       # our own function object: nobody else's argtypes
    SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
    SendInput.restype = wintypes.UINT
    KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_SCANCODE = 0x1, 0x2, 0x8

    def send(scan: int, ext: bool, up: bool):
        flags = KEYEVENTF_SCANCODE
        if ext:
            flags |= KEYEVENTF_EXTENDEDKEY
        if up:
            flags |= KEYEVENTF_KEYUP
        inp = INPUT(type=1, ki=KEYBDINPUT(0, scan, flags, 0, 0))
        SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

    def mouse(flags: int, data: int):
        inp = INPUT(type=0, mi=MOUSEINPUT(0, 0, data, flags, 0, 0))
        SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

    return send, mouse


def is_key_down(name: str) -> bool:
    """True while the named key / mouse button is physically held (Windows only)."""
    if not IS_WINDOWS or name not in VK:
        return False
    import ctypes
    return bool(ctypes.windll.user32.GetAsyncKeyState(VK[name]) & 0x8000)


def foreground_window_title() -> str:
    if not IS_WINDOWS:
        return "Elite - Dangerous (CLIENT)" if IS_LINUX and _elite_running() else ""
    import ctypes
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def set_clipboard(text: str) -> bool:
    """Put text on the clipboard (used to paste a system name into the galaxy map)."""
    if IS_LINUX:
        from . import linux
        return linux.set_clipboard(text)
    if not IS_WINDOWS:
        return False
    import ctypes
    from ctypes import wintypes
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    k.GlobalAlloc.restype = wintypes.HGLOBAL
    k.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k.GlobalLock.restype = wintypes.LPVOID
    k.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    u.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    data = (text + "\0").encode("utf-16-le")
    for _ in range(10):          # another app may have the clipboard open for a moment
        if u.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return False
    try:
        u.EmptyClipboard()
        h = k.GlobalAlloc(0x0002, len(data))   # GMEM_MOVEABLE
        p = k.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        k.GlobalUnlock(h)
        return bool(u.SetClipboardData(13, h))  # CF_UNICODETEXT
    finally:
        u.CloseClipboard()


ELITE_WINDOW_CLASS = "FrontierDevelopmentsAppWinClass"


def focus_elite() -> bool:
    """Bring Elite's window to the front (works when VoxPilot is the active app, e.g. after a click)."""
    if not IS_WINDOWS:
        return False
    import ctypes
    u = ctypes.windll.user32
    hwnd = u.FindWindowW(ELITE_WINDOW_CLASS, None)
    if not hwnd:
        return False
    u.ShowWindow(hwnd, 9)          # SW_RESTORE if minimized
    return bool(u.SetForegroundWindow(hwnd))


def bring_to_front(hwnd) -> bool:
    """Make one of VoxPilot's windows the active one even while a game has the focus (Windows only lets the
    app you're using take the focus, so this borrows the game's input queue for a moment). Own user32 handle:
    nobody else's ctypes declarations get in the way."""
    if not IS_WINDOWS or not hwnd:
        return False
    import ctypes
    u = ctypes.WinDLL("user32")
    k = ctypes.WinDLL("kernel32")
    fg = u.GetForegroundWindow()
    if fg == hwnd:
        return True
    them = u.GetWindowThreadProcessId(fg, None)
    me = k.GetCurrentThreadId()
    attached = bool(them and them != me and u.AttachThreadInput(me, them, True))
    try:
        u.ShowWindow(hwnd, 5)                       # SW_SHOW
        u.BringWindowToTop(hwnd)
        ok = bool(u.SetForegroundWindow(hwnd))
        u.SetFocus(hwnd)
    finally:
        if attached:
            u.AttachThreadInput(me, them, False)
    return ok


def _elite_running() -> bool:
    from . import linux
    return linux.elite_running()


def elite_is_active() -> bool:
    """Elite is the window you're using. On Linux VoxPilot can't see other windows, so: Elite is running."""
    if IS_LINUX:
        return _elite_running()
    if not IS_WINDOWS:
        return False
    import ctypes
    u = ctypes.windll.user32
    buf = ctypes.create_unicode_buffer(64)
    u.GetClassNameW(u.GetForegroundWindow(), buf, 64)
    return buf.value == ELITE_WINDOW_CLASS
