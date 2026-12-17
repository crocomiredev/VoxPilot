"""Ship HUD color for Elite Dangerous.

Elite recolors its HUD with a 3×3 color matrix in
    %LOCALAPPDATA%\\Frontier Developments\\Elite Dangerous\\Options\\Graphics\\GraphicsConfigurationOverride.xml

    <GraphicsConfig><GUIColour><Default>
      <LocalisationName>Standard</LocalisationName>
      <MatrixRed>   1, 0, 0 </MatrixRed>     where the red   part of each HUD color goes (R, G, B)
      <MatrixGreen> 0, 1, 0 </MatrixGreen>   where the green part goes
      <MatrixBlue>  0, 0, 1 </MatrixBlue>    where the blue  part goes
    </Default></GUIColour></GraphicsConfig>

So a HUD color (r, g, b) becomes  r·MatrixRed + g·MatrixGreen + b·MatrixBlue.
Elite reads it when the game starts. VoxPilot backs up the file before changing it,
and keeps anything else in the file.
"""
from __future__ import annotations

import os
import shutil
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from .profiles import DATA_DIR

IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))

# colors of typical HUD elements before recoloring (approximate), for the preview
SAMPLES = {
    "hud": (1.0, 0.45, 0.0),        # the orange HUD itself
    "shield": (0.25, 0.6, 1.0),     # shields / blue elements
    "hostile": (1.0, 0.12, 0.05),   # hostiles, warnings
    "friendly": (0.25, 1.0, 0.25),  # friendlies, wing
    "white": (1.0, 1.0, 1.0),       # highlights
}

PRESETS = {
    "Standard orange": IDENTITY,
    # community favorites (Elite forums / Arkku's HUD editor)
    "Ice blue": ((0.0, 0.17, 0.75), (0.37, 1.0, 0.0), (1.0, 0.0, 0.0)),
    "Blue, red enemies, green friends": ((0.0, 0.2, 1.0), (0.0, 1.0, 0.0), (0.5, 0.0, 0.0)),
    "Deep blue, green friends": ((0.2, 0.05, 2.0), (-0.15, 2.0, -0.5), (1.75, -1.0, -0.3)),
    "Dark purple": ((0.07, 0.0, 1.0), (1.0, 1.0, 0.0), (1.0, 0.24, 0.0)),
    "Pastel": ((0.4, 0.05, 0.06), (0.15, 0.85, 0.1), (0.1, 0.3, 0.65)),
    # VoxPilot's own
    "Military green": ((0.15, 0.85, 0.1), (0.0, 0.6, 0.0), (0.3, 0.3, 1.0)),
    "Gold": ((1.0, 0.78, 0.15), (0.0, 0.3, 0.0), (0.0, 0.0, 1.0)),
    "Crimson": ((1.0, 0.05, 0.12), (0.0, 0.25, 0.0), (0.2, 0.4, 1.0)),
    "Arctic white": ((0.85, 0.9, 1.0), (0.0, 0.3, 0.0), (0.0, 0.0, 1.0)),
}


def _from(target):
    return matrix_for_colour(target)


def _add_generated():
    PRESETS.update({
        "Cyan": _from((0.1, 0.9, 1.0)),
        "Teal": _from((0.05, 0.75, 0.65)),
        "Hot pink": _from((1.0, 0.25, 0.7)),
        "Lime": _from((0.65, 1.0, 0.1)),
        "Night amber (dim)": ((0.55, 0.28, 0.0), (0.0, 0.45, 0.0), (0.0, 0.0, 0.6)),
        "Greyscale": ((0.33, 0.33, 0.33), (0.33, 0.33, 0.33), (0.33, 0.33, 0.33)),
    })


DEFAULT_THEME = "Standard orange"
THEMES_FILE = DATA_DIR / "hud_themes.json"


class ThemeStore:
    """Your saved HUD themes and which ship uses which theme (data/hud_themes.json)."""

    def __init__(self, path: Path = THEMES_FILE):
        self.path = Path(path)
        self.data = {"themes": {}, "ships": {}, "ship_labels": {}, "auto": True, "fallback": DEFAULT_THEME,
                     "applied": None}
        try:
            import json
            self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass

    def save(self):
        import json
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    # themes
    def all_themes(self) -> dict:
        out = dict(PRESETS)
        out.update({k: tuple(tuple(r) for r in v) for k, v in self.data["themes"].items()})
        return out

    def is_user(self, name: str) -> bool:
        return name in self.data["themes"]

    def save_theme(self, name: str, matrix):
        if name in PRESETS:
            raise ValueError(f'"{name}" is a built-in theme. Choose another name.')
        self.data["themes"][name] = [list(r) for r in matrix]
        self.save()

    def delete_theme(self, name: str):
        self.data["themes"].pop(name, None)
        for k, v in list(self.data["ships"].items()):
            if v == name:
                del self.data["ships"][k]
        self.save()

    def theme(self, name: str):
        return self.all_themes().get(name)

    # ships
    def assign(self, ship_key: str, theme: str | None, label: str = ""):
        if theme:
            self.data["ships"][ship_key] = theme
        else:
            self.data["ships"].pop(ship_key, None)
        if label:
            self.data["ship_labels"][ship_key] = label
        self.save()

    def theme_for(self, ship) -> str | None:
        """The theme for this ship: set for this exact ship, else for its type, else the fallback (or None)."""
        ships = self.data["ships"]
        return ships.get(ship.key) or ships.get(f"type:{ship.kind}") or self.data.get("fallback") or None



def override_path() -> Path:
    from .binds_import import local_appdata
    return (local_appdata() / "Frontier Developments" / "Elite Dangerous" / "Options"
            / "Graphics" / "GraphicsConfigurationOverride.xml")


def transform(rgb, m) -> tuple:
    """Apply a HUD color matrix to an (r, g, b) color (0–1); result is clamped to 0–1."""
    r, g, b = rgb
    out = [r * m[0][i] + g * m[1][i] + b * m[2][i] for i in range(3)]
    return tuple(max(0.0, min(1.0, v)) for v in out)


def to_hex(rgb) -> str:
    return "#" + "".join(f"{round(max(0, min(1, v)) * 255):02x}" for v in rgb)


def from_hex(h: str) -> tuple:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def matrix_for_colour(target, keep_shields=True) -> tuple:
    """A matrix that turns the orange HUD into `target` (r, g, b in 0–1).

    The HUD orange is mostly red with some green, so the red row is chosen so that
    red + 0.45·green lands exactly on the target. Green stays mostly green and blue
    stays blue, so shields and friendly markers remain readable."""
    hr, hg, _ = SAMPLES["hud"]
    green_row = (0.0, 0.3, 0.0)
    red_row = tuple((target[i] - hg * green_row[i]) / hr for i in range(3))
    blue_row = (0.0, 0.0, 1.0) if keep_shields else (0.0, 0.0, 0.0)
    return tuple(tuple(round(v, 3) for v in row) for row in (red_row, green_row, blue_row))


def _parse_row(text: str) -> tuple:
    vals = [float(v) for v in (text or "").replace(";", ",").split(",") if v.strip()]
    if len(vals) != 3:
        raise ValueError(f"expected three numbers, got {text!r}")
    return tuple(vals)


def read_matrix(path: Path | None = None) -> tuple:
    """The matrix Elite currently uses (identity if there's no override)."""
    path = path or override_path()
    if not path.exists():
        return IDENTITY
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return IDENTITY
    d = root.find("GUIColour/Default")
    if d is None:
        return IDENTITY
    try:
        return tuple(_parse_row(d.findtext(tag)) for tag in ("MatrixRed", "MatrixGreen", "MatrixBlue"))
    except (ValueError, TypeError):
        return IDENTITY


def _fmt(row) -> str:
    return " " + ", ".join(f"{v:g}" for v in row) + " "


def write_matrix(matrix, path: Path | None = None, backup_dir: Path | None = None) -> dict:
    """Save the HUD color. Backs up the existing file and keeps everything else in it."""
    path = path or override_path()
    tree, root, backup = _open_override(path, backup_dir)
    gui = root.find("GUIColour")
    if gui is None:
        gui = ET.SubElement(root, "GUIColour")
    d = gui.find("Default")
    if d is None:
        d = ET.SubElement(gui, "Default")
    name = d.find("LocalisationName")
    if name is None:
        name = ET.SubElement(d, "LocalisationName")
    name.text = "Standard"
    for tag, row in zip(("MatrixRed", "MatrixGreen", "MatrixBlue"), matrix):
        el = d.find(tag)
        if el is None:
            el = ET.SubElement(d, tag)
        el.text = _fmt(row)
    ET.indent(tree, space="  ")
    tree.write(path, encoding="UTF-8", xml_declaration=True)
    return {"path": str(path), "backup": str(backup) if backup else None}


# ---- skybox detail (the same settings file) --------------------------------------------------------------
# Elite builds the skybox (the Milky Way, background nebulae and dust) into a texture whose size comes from the
# "Galaxy background" quality preset: 2048 on High. Overriding High's size makes it sharper (more video memory).
SKYBOX_SIZES = {0: "Elite's default (2048)", 4096: "Sharp (4096)", 8192: "Very sharp (8192, needs 8 GB+ video memory)"}


def _open_override(path: Path, backup_dir: Path | None):
    """(tree, root, backup path) for the override file, backed up first; a new tree if it's missing or broken."""
    backup = None
    if path.exists():
        backup_dir = backup_dir or (DATA_DIR / "backups" / "elite_graphics")
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup = backup_dir / f"{path.stem}.{time.strftime('%Y%m%d-%H%M%S')}{path.suffix}"
        shutil.copy2(path, backup)
        try:
            tree = ET.parse(path)
            return tree, tree.getroot(), backup
        except ET.ParseError:
            pass
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
    root = ET.Element("GraphicsConfig")
    return ET.ElementTree(root), root, backup


def _set_values(path: Path, section: str, preset: str, values: dict, backup_dir: Path | None) -> dict:
    """Set (value) or remove (None) <section><preset><tag> entries, keeping everything else in the file and
    dropping elements that end up empty."""
    if all(v is None for v in values.values()) and not path.exists():
        return {"path": str(path), "backup": None}
    tree, root, backup = _open_override(path, backup_dir)
    sec = root.find(section)
    if sec is None:
        sec = ET.SubElement(root, section)
    pre = sec.find(preset)
    if pre is None:
        pre = ET.SubElement(sec, preset)
    for tag, val in values.items():
        el = pre.find(tag)
        if val is None:
            if el is not None:
                pre.remove(el)
            continue
        if el is None:
            el = ET.SubElement(pre, tag)
        el.text = str(val)
    if not list(pre):
        sec.remove(pre)
    if not list(sec):
        root.remove(sec)
    ET.indent(tree, space="  ")
    tree.write(path, encoding="UTF-8", xml_declaration=True)
    return {"path": str(path), "backup": str(backup) if backup else None}


def _get_values(path: Path, section: str, preset: str, tags) -> dict:
    try:
        pre = ET.parse(path).getroot().find(f"{section}/{preset}")
    except (OSError, ET.ParseError):
        return {t: None for t in tags}
    out = {}
    for t in tags:
        el = pre.find(t) if pre is not None else None
        out[t] = el.text.strip() if el is not None and el.text else None
    return out


def read_skybox(path: Path | None = None) -> int:
    """The skybox texture size set in the override file for the High preset, or 0 for Elite's default."""
    v = _get_values(path or override_path(), "GalaxyBackground", "High", ["TextureSize"])["TextureSize"]
    try:
        return int(v) if v else 0
    except ValueError:
        return 0


def write_skybox(size: int, path: Path | None = None, backup_dir: Path | None = None) -> dict:
    """Set the skybox texture size for the High "Galaxy background" preset (0 = remove it: Elite's default).
    Backs up the file and keeps everything else in it."""
    return _set_values(path or override_path(), "GalaxyBackground", "High",
                       {"TextureSize": int(size) if size else None}, backup_dir)


# Nebulae are 3D volumes. Elite renders the one you're nearest at high resolution (HighResNebulasCount = 1,
# 256 per side) and every other one at 64 per side, which is what looks blocky until you get close.
# These are set on the galaxy map's High preset, which also drives the nebulae you see in flight.
NEBULA_TAGS = ("LowResNebulaDimensions", "HighResNebulasCount", "HighResNebulaDimensions")
NEBULA_LEVELS = {
    0: ("Elite's default", {t: None for t in NEBULA_TAGS}),
    1: ("Sharp: distant nebulae 4x sharper, 3 in full detail",
        {"LowResNebulaDimensions": 256, "HighResNebulasCount": 3, "HighResNebulaDimensions": None}),
    2: ("Very sharp: as Sharp, and the nearest ones twice as detailed (more video memory)",
        {"LowResNebulaDimensions": 256, "HighResNebulasCount": 3, "HighResNebulaDimensions": 512}),
}


def read_nebula(path: Path | None = None) -> int:
    """Which NEBULA_LEVELS entry the file matches (0 when it's Elite's default; -1 for other custom values)."""
    have = _get_values(path or override_path(), "GalaxyMap", "High", NEBULA_TAGS)
    for level, (_label, vals) in NEBULA_LEVELS.items():
        if all((have[t] is None and v is None) or (have[t] is not None and v is not None and have[t] == str(v))
               for t, v in vals.items()):
            return level
    return -1


def write_nebula(level: int, path: Path | None = None, backup_dir: Path | None = None) -> dict:
    return _set_values(path or override_path(), "GalaxyMap", "High", dict(NEBULA_LEVELS[level][1]), backup_dir)


def preset_name(matrix) -> str | None:
    for name, m in PRESETS.items():
        if all(abs(a - b) < 1e-3 for ra, rb in zip(m, matrix) for a, b in zip(ra, rb)):
            return name
    return None


_add_generated()


# ---- uninstalling --------------------------------------------------------------------------------------
def undo_voxpilot(path: Path | None = None) -> list[str]:
    """Take out everything VoxPilot can set in Elite's graphics settings file (the HUD color, skybox and nebula
    detail), keeping anything else in it, and delete the file if nothing else is left (Elite then uses its own
    defaults). For uninstalling. Returns what was undone."""
    path = path or override_path()
    try:
        tree = ET.parse(path)
    except (OSError, ET.ParseError):
        return []
    root = tree.getroot()
    undone = []

    def drop(parent_path: tuple, tags) -> bool:
        el = root
        for t in parent_path:
            el = el.find(t) if el is not None else None
        hit = False
        for t in tags if el is not None else ():
            for c in el.findall(t):
                el.remove(c)
                hit = True
        return hit
    if drop(("GUIColour", "Default"), ("MatrixRed", "MatrixGreen", "MatrixBlue", "LocalisationName")):
        undone.append("HUD color (back to Elite's orange)")
    if drop(("GalaxyBackground", "High"), ("TextureSize",)):
        undone.append("skybox detail")
    if drop(("GalaxyMap", "High"), NEBULA_TAGS):
        undone.append("nebula detail")

    def prune(el) -> bool:                       # drop elements left empty
        for c in list(el):
            if prune(c):
                el.remove(c)
        return len(el) == 0 and not (el.text or "").strip()
    for c in list(root):
        if prune(c):
            root.remove(c)
    if not undone:
        return []
    if len(root) == 0:
        path.unlink()
        undone.append("the settings file was only VoxPilot's, so it's removed")
    else:
        ET.indent(tree, space="  ")
        tree.write(path, encoding="UTF-8", xml_declaration=True)
    return undone


# ---- previewing on your own screenshot --------------------------------------
def screenshots_dir() -> Path:
    import sys
    if sys.platform.startswith("linux"):
        from . import linux
        return linux.pictures_dir() / "Frontier Developments" / "Elite Dangerous"
    return Path(os.path.expanduser("~")) / "Pictures" / "Frontier Developments" / "Elite Dangerous"


def latest_screenshot() -> Path | None:
    d = screenshots_dir()
    if not d.is_dir():
        return None
    shots = [p for p in d.iterdir() if p.suffix.lower() in (".bmp", ".png", ".jpg", ".jpeg")]
    return max(shots, key=lambda p: p.stat().st_mtime) if shots else None


def _hue(rgb) -> float:
    import colorsys
    return colorsys.rgb_to_hsv(*rgb)[0]


def recolour_image(img, new_matrix, current_matrix=IDENTITY):
    """Recolor the HUD in a screenshot the way Elite would.

    HUD pixels are found by color (near the current HUD hue, saturated and bright).
    Their original colors are recovered with the inverse of the matrix the screenshot
    was taken with, then the new matrix is applied. Space, planets and the cockpit stay
    as they are. Needs Pillow + numpy; returns a new PIL image."""
    import numpy as np
    from PIL import Image
    a = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    mx, mn = a.max(axis=2), a.min(axis=2)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    d = np.maximum(mx - mn, 1e-6)
    hue = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) / 6.0
    # HUD elements come in a few colors (main HUD, shields, hostiles, friendlies): find each one's hue
    # as the screenshot shows it, and weight pixels near any of them
    w = np.zeros(hue.shape, dtype=np.float32)
    seen = []
    for key in ("hud", "shield", "hostile", "friendly"):
        rgb = transform(SAMPLES[key], current_matrix)
        cmx, cmn = max(rgb), min(rgb)
        if cmx <= 0 or (cmx - cmn) / cmx < 0.35:
            continue                  # a gray-ish element can't be told apart from the scene
        target = _hue(rgb)
        if any(min(abs(target - t), 1 - abs(target - t)) < 0.02 for t in seen):
            continue
        seen.append(target)
        dh = np.abs(hue - target)
        dh = np.minimum(dh, 1 - dh)
        tol = 0.09 if key == "hud" else 0.06
        w = np.maximum(w, np.clip((tol - dh) / 0.04, 0, 1))
    # weight: 1 for clear HUD pixels, fading out at the edges (anti-aliasing, glow)
    w = w * np.clip((sat - 0.35) / 0.2, 0, 1) * np.clip((mx - 0.18) / 0.12, 0, 1)
    cur = np.array(current_matrix, dtype=np.float32)
    new = np.array(new_matrix, dtype=np.float32)
    try:
        inv = np.linalg.inv(cur)
    except np.linalg.LinAlgError:
        inv = np.eye(3, dtype=np.float32)   # can't undo this matrix: treat the screenshot as standard
    original = np.clip(a @ inv, 0, None)
    out = np.clip(original @ new, 0, 1)
    res = a * (1 - w[..., None]) + out * w[..., None]
    return Image.fromarray((res * 255 + 0.5).astype(np.uint8))
