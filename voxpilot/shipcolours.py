"""VoxPilot in your ship's colours: the app's HUD orange follows the HUD colour you see in game.

Where the colour comes from, in the order Elite applies it:
  1. Elite's own HUD colour setting (the Classic method, GraphicsConfigurationOverride.xml), and then
  2. the theme VoxPilot's HUD mod uses for the ship you're flying (Ship HUD colour > per-ship themes).
The HUD orange goes through both, and the colour that comes out is VoxPilot's new accent.

Only VoxPilot's own orange family is recoloured (accents, panel tints, borders, warm text). Colours that mean
something stay as they are: green for good, yellow for warnings, red for errors and hostiles, blue for
listening. Brightness is kept, and an accent that would get hard to read on the dark background (deep blue,
say) is lightened, so every page stays as readable as in orange.

The palette dicts (theme.C, crewboard.ED and any registered with register()) are changed in place, so
widgets made afterwards use the new colours. Widgets already on screen are recoloured by walking the window
tree, and ttk styles are set again from a log of every style colour set so far.
"""
from __future__ import annotations

import colorsys

from . import hudcolor as hc

# colours that mean something: never recoloured
KEEP = {"#ffc24d", "#7fd37a", "#ff5a4a", "#59b8ff", "#ff4a3d", "#010101", "#000000", "#ffffff", "#2a3348",
        "#06140c"}
BASE = hc.SAMPLES["hud"]                        # the HUD orange before any recolouring
_BH, _BS, _BV = colorsys.rgb_to_hsv(*BASE)
WARM = (15 / 360, 40 / 360)                     # hue range of VoxPilot's orange family

WIDGET_OPTS = ("background", "foreground", "activebackground", "activeforeground", "highlightbackground",
               "highlightcolor", "insertbackground", "selectbackground", "selectforeground", "disabledforeground",
               "troughcolor", "selectcolor", "readonlybackground", "disabledbackground")
ITEM_OPTS = ("fill", "outline", "activefill", "activeoutline", "disabledfill", "disabledoutline")


def norm(c) -> str | None:
    """#rrggbb in lower case, or None for anything else (colour names, empty)."""
    if not isinstance(c, str) or not c.startswith("#"):
        return None
    c = c.strip().lower()
    if len(c) == 4:
        c = "#" + "".join(ch * 2 for ch in c[1:])
    if len(c) != 7:
        return None
    try:
        int(c[1:], 16)
    except ValueError:
        return None
    return c


def _rgb(h: str) -> tuple:
    return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _hex(rgb) -> str:
    return "#" + "".join(f"{round(max(0.0, min(1.0, v)) * 255):02x}" for v in rgb)


def _lum(rgb) -> float:
    def ch(v):
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def is_theme_colour(c) -> bool:
    """One of VoxPilot's orange family (HUD orange, its tints and shades, warm text), not a colour that means
    something."""
    c = norm(c)
    if c is None or c in KEEP:
        return False
    h, s, v = colorsys.rgb_to_hsv(*_rgb(c))
    return s >= 0.08 and v > 0 and WARM[0] <= h <= WARM[1]


def hud_colour(matrices) -> tuple:
    """The HUD orange after each colour matrix in turn (r, g, b in 0–1)."""
    c = BASE
    for m in matrices:
        c = hc.transform(c, m)
    return c


def is_standard(primary) -> bool:
    return primary is None or all(abs(a - b) < 0.012 for a, b in zip(primary, BASE))


def recolour(c, primary) -> str:
    """This colour in the HUD colour `primary`: an orange-family colour gets the primary's hue and (relative)
    saturation, keeping its own brightness, and is lightened where needed to stay as readable. Anything else,
    or with the standard HUD, comes back as it was."""
    n = norm(c)
    if n is None or is_standard(primary) or not is_theme_colour(n):
        return c
    ph, ps, _pv = colorsys.rgb_to_hsv(*primary)
    h, s, v = colorsys.rgb_to_hsv(*_rgb(n))
    nh = (h + ph - _BH) % 1.0
    ns = max(0.0, min(1.0, s * ps / _BS))
    out = colorsys.hsv_to_rgb(nh, ns, v)
    target = _lum(_rgb(n)) * 0.8
    while _lum(out) < target and ns > 0:
        ns = max(0.0, ns - 0.04)
        out = colorsys.hsv_to_rgb(nh, ns, v)
    return _hex(out)


def describe(primary) -> str:
    """A rough name for a HUD colour: "blue", "green", "orange (standard)"…"""
    if is_standard(primary):
        return "orange (standard)"
    h, s, v = colorsys.rgb_to_hsv(*primary)
    if v < 0.2:
        return "very dark"
    if s < 0.18:
        return "white" if v > 0.7 else "grey"
    names = [(15, "red"), (45, "orange"), (70, "yellow"), (160, "green"), (200, "cyan"), (255, "blue"),
             (290, "purple"), (335, "pink"), (361, "red")]
    deg = h * 360
    return next(n for top, n in names if deg < top)


# ---- where the colour comes from -------------------------------------------------------------------------
def hud_sources(ship=None, store=None, classic=None, mod_game="?") -> tuple[list, list[str]]:
    """The colour matrices your HUD goes through, in order, with a line describing each: Elite's own setting
    (Classic), then VoxPilot's mod theme for this ship. `classic` and `mod_game` are for tests (mod_game: the
    game folder the mod is in, None for no mod)."""
    store = store or hc.ThemeStore()
    mats, parts = [], []
    m = hc.read_matrix() if classic is None else classic
    if any(abs(a - b) > 1e-6 for r1, r2 in zip(m, hc.IDENTITY) for a, b in zip(r1, r2)):
        mats.append(m)
        name = hc.preset_name(m)
        parts.append(f'Elite\'s own HUD colour (Classic){f": {name}" if name else ""}')
    if mod_game == "?":
        from . import hudmod
        try:
            mod_game = hudmod.use_mod(store.data)
        except Exception:
            mod_game = None
    if mod_game:
        auto = store.data.get("auto", True)
        name = store.theme_for(ship) if (auto and ship is not None) else store.data.get("applied_mod")
        tm = store.theme(name) if name else None
        if tm and name != hc.DEFAULT_THEME:
            mats.append(tm)
            whose = f"your {ship.label}" if ship is not None and auto else "your ship"
            parts.append(f'"{name}" on {whose} (VoxPilot HUD mod)')
    return mats, parts


# ---- applying it ---------------------------------------------------------------------------------------
class Recolourer:
    """Keeps the palettes, ttk styles and widgets on screen in the current HUD colour."""

    def __init__(self):
        self.primary = None
        self.palettes: list = []          # (dict or list, {key: original colour})
        self.back: dict = {}              # colour we produced -> the original it came from
        self.styles: dict = {}            # (method, style, option) -> original value

    def register(self, palette):
        """A dict (or list) of colours to keep in the HUD colour: recoloured in place from its originals."""
        if any(p is palette for p, _o in self.palettes):
            return palette
        items = palette.items() if isinstance(palette, dict) else enumerate(palette)
        orig = {k: self.back.get(norm(v), v) if norm(v) else v for k, v in items}
        self.palettes.append((palette, orig))
        if not is_standard(self.primary):
            self._fill(palette, orig)
        return palette

    def original(self, v):
        n = norm(v)
        return self.back.get(n, v) if n else v

    def colour(self, v):
        """The colour to use now for a value seen on screen (it may already be one we produced)."""
        new = recolour(self.original(v), self.primary)
        n = norm(new)
        if n:
            self.back.setdefault(n, norm(self.original(v)) or self.original(v))
        return new

    def _fill(self, palette, orig):
        for k, v in orig.items():
            new = recolour(v, self.primary)
            n = norm(new)
            if n and n != norm(v):
                self.back[n] = norm(v)
            palette[k] = new

    def set_primary(self, primary) -> bool:
        """Change the HUD colour. True if anything changed (the caller restyles what's on screen)."""
        if is_standard(primary):
            primary = None
        if primary == self.primary or (primary is not None and self.primary is not None
                                       and all(abs(a - b) < 0.004 for a, b in zip(primary, self.primary))):
            return False
        self.primary = primary
        for palette, orig in self.palettes:
            self._fill(palette, orig)
        return True

    # ttk styles
    def log_style(self, method, style, kw):
        for opt, val in kw.items():
            if method == "configure" and norm(val):
                self.styles.setdefault((method, style, opt), self.original(val))
            elif method == "map" and isinstance(val, (list, tuple)) and any(
                    isinstance(t, (list, tuple)) and t and norm(t[-1]) for t in val):
                self.styles.setdefault((method, style, opt),
                                       [tuple(t[:-1]) + (self.original(t[-1]),) for t in val])

    def restyle(self, style):
        for (method, name, opt), orig in list(self.styles.items()):
            try:
                if method == "configure":
                    style.configure(name, **{opt: recolour(orig, self.primary)})
                else:
                    style.map(name, **{opt: [tuple(t[:-1]) + (recolour(t[-1], self.primary),) for t in orig]})
            except Exception:
                pass

    # widgets on screen
    def walk(self, root) -> int:
        """Recolour every widget under root (tk options, canvas items, text and tree tags). Widgets with
        `_vp_keep = True` (previews of game colours) are left alone, with everything inside them."""
        n = 0
        stack = [root]
        while stack:
            w = stack.pop()
            if getattr(w, "_vp_keep", False):
                continue
            try:
                stack.extend(w.winfo_children())
            except Exception:
                pass
            try:
                n += self._widget(w)
            except Exception:
                pass
        return n

    def _set(self, get, put) -> int:
        try:
            v = get()
        except Exception:
            return 0
        if not norm(v):
            return 0
        new = self.colour(v)
        if norm(new) == norm(v):
            return 0
        try:
            put(new)
            return 1
        except Exception:
            return 0

    def _widget(self, w) -> int:
        n = 0
        try:
            keys = set(w.keys())
        except Exception:
            keys = set()
        for opt in WIDGET_OPTS:
            if opt in keys:
                n += self._set(lambda o=opt: w.cget(o), lambda v, o=opt: w.configure(**{o: v}))
        cls = ""
        try:
            cls = w.winfo_class()
        except Exception:
            pass
        if cls == "Canvas":
            for item in w.find_all():
                for opt in ITEM_OPTS:
                    n += self._set(lambda i=item, o=opt: w.itemcget(i, o),
                                   lambda v, i=item, o=opt: w.itemconfigure(i, **{o: v}))
        elif cls == "Text":
            for tag in w.tag_names():
                for opt in ("foreground", "background"):
                    n += self._set(lambda t=tag, o=opt: w.tag_cget(t, o),
                                   lambda v, t=tag, o=opt: w.tag_configure(t, **{o: v}))
        elif cls == "Treeview":
            try:
                tags = w.tk.splitlist(w.tk.call(w._w, "tag", "names"))
            except Exception:
                tags = ()
            for tag in tags:
                for opt in ("foreground", "background"):
                    n += self._set(lambda t=tag, o=opt: w.tag_configure(t, o),
                                   lambda v, t=tag, o=opt: w.tag_configure(t, **{o: v}))
        return n


RECOLOURER = Recolourer()


def install_style_log():
    """Log every colour set on a ttk style, so styles can be set again in a new HUD colour. Once."""
    from tkinter import ttk
    if getattr(ttk.Style, "_vp_logged", False):
        return
    conf, mp = ttk.Style.configure, ttk.Style.map

    def configure(self, style, query_opt=None, **kw):
        if query_opt is None and kw:
            RECOLOURER.log_style("configure", style, kw)
        return conf(self, style, query_opt, **kw)

    def map_(self, style, query_opt=None, **kw):
        if query_opt is None and kw:
            RECOLOURER.log_style("map", style, kw)
        return mp(self, style, query_opt, **kw)
    ttk.Style.configure, ttk.Style.map = configure, map_
    ttk.Style._vp_logged = True


def register_palettes():
    from . import theme, crewboard
    RECOLOURER.register(theme.C)
    RECOLOURER.register(crewboard.ED)
    RECOLOURER.register(crewboard.EXTRA_COLORS)


# ---- following the game -----------------------------------------------------------------------------------
CURRENT = {"primary": None, "sources": [], "key": None, "checked": 0.0}


def _mtime(p) -> float | None:
    try:
        return p.stat().st_mtime
    except (OSError, AttributeError, TypeError):
        return None


def detect(ship, force: bool = False, recheck: float = 30.0) -> bool:
    """Work out your HUD colour again if anything it depends on changed (the ship you fly, the HUD themes,
    Elite's colour file), or every `recheck` seconds. True if the colour changed."""
    import time
    key = (getattr(ship, "key", None), _mtime(hc.THEMES_FILE), _mtime(hc.override_path()))
    now = time.monotonic()
    if not force and key == CURRENT["key"] and now - CURRENT["checked"] < recheck:
        return False
    CURRENT["key"], CURRENT["checked"] = key, now
    try:
        mats, parts = hud_sources(ship)
    except Exception:
        mats, parts = [], []
    primary = hud_colour(mats) if mats else None
    if is_standard(primary):
        primary = None
    old = CURRENT["primary"]
    CURRENT["primary"], CURRENT["sources"] = primary, parts
    return primary != old


def summary() -> str:
    """What the colour is now and where it comes from, for Settings."""
    p = CURRENT["primary"]
    if p is None:
        return "Your HUD is standard orange, so VoxPilot is too."
    return f"Your HUD is {describe(p)} ({_hex(p)}), from " + " then ".join(CURRENT["sources"]) + "."
