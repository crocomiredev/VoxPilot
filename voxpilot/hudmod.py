"""VoxPilot's own HUD colour mod: live ship HUD colours, written from scratch (no EDHM).

How it works
------------
3DMigoto (the open-source DirectX 11 modding engine that EDHM also runs on, github.com/bo3b/3Dmigoto, GPL-3)
sits next to EliteDangerous64.exe as d3d11.dll and reads d3dx.ini. VoxPilot downloads the official 3DMigoto
release from GitHub when you click Install (and only then), copies its x64 d3d11.dll + d3dcompiler_46.dll into
the game folder, and writes its own d3dx.ini. Nothing from EDHM is used.

What's better than EDHM:
  * No copies of the game's shaders. EDHM ships 73 hand-edited copies of Elite's shaders, matched by exact hash,
    so they break when a game update changes them. VoxPilot ships a few lines of pattern ([ShaderRegex]) that
    3DMigoto applies as the game loads its shaders: every HUD shader that scales its final colour by Elite's
    HUD constant (cb1[90].y, the same in all 38 HUD shaders EDHM patches) gets 7 extra instructions that run the
    colour through your 3×3 matrix. Shaders without that code are left exactly as they are.
  * Lighter. 7 instructions on HUD pixels only (EDHM's shaders read up to 500 settings and branch per pixel),
    nothing on the 3D world, no debug or logging, and compiled patches are cached so the game loads as fast
    as before after the first run.
  * Instant theme switches with no hitch. Up to 10 themes (the ones your ships use first) are presets on keys
    that exist on no keyboard (F13–F22). VoxPilot "presses" one and 3DMigoto fades the HUD to it in half a
    second, without reloading anything. Other colours are written to d3dx.ini and loaded with F24 (a quick
    settings reload, not a shader rebuild).
  * Uninstalls cleanly: VoxPilot removes exactly the files it added (checked by fingerprint).

The matrix is the same as Elite's own GraphicsConfigurationOverride.xml: (r, g, b) becomes
r·row0 + g·row1 + b·row2, so every VoxPilot theme looks the same with either method.

Checking coverage: "Shader check" turns on 3DMigoto's shader export for one game session. VoxPilot then reads
the exported pixel shaders locally and reports how many are HUD shaders the pattern recolours and which
look like HUD shaders but use code the pattern doesn't know yet. Nothing is uploaded.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

from .profiles import DATA_DIR

MARK = "; VoxPilot HUD mod"
ENGINE_VERSION = "1.3.16"
ENGINE_URL = f"https://github.com/bo3b/3Dmigoto/releases/download/{ENGINE_VERSION}/3Dmigoto-{ENGINE_VERSION}.zip"
ENGINE_ZIP = DATA_DIR / "hudmod" / f"3Dmigoto-{ENGINE_VERSION}.zip"
ENGINE_FILES = ("d3d11.dll", "d3dcompiler_46.dll")
MANIFEST = DATA_DIR / "hudmod" / "installed.json"
MAX_ZIP = 40 * 1024 * 1024
PRODUCTS = ("elite-dangerous-odyssey-64", "elite-dangerous-64")   # Live (Odyssey/Horizons 4.x), Legacy 3.8

SLOT_KEYS = tuple(f"F{n}" for n in range(13, 23))   # 10 instant theme presets
RELOAD_KEY = "F24"                                   # reload d3dx.ini (new colours / presets)
ROWS = (10, 11, 12)                                  # IniParams rows holding the matrix (x, y, z of each)
FADE_MS = 500
IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))

# ---- the shader patterns (PCRE2, applied by 3DMigoto as shaders load) -----------------------------------
# Elite's HUD pixel shaders declare constant buffer 1 with 91 entries and scale the HUD colour by cb1[90].y
# just before output. We match that line (only in shaders with that declaration), and run the colour through
# the matrix right after it. A marker comment stops the same line being patched twice, and three identical
# groups (3DMigoto applies one match per group, in name order) cover shaders with up to three such lines.
HUD_ANCHOR = r"dcl_constantbuffer CB1\[91\]"
SRC = r"(?P<src>-?[rv]\d+\.[xyzw]{4})"
PATTERN_REG = (HUD_ANCHOR + r"(?P<pre>[\s\S]*?)"
               r"(?P<line>mul (?P<reg>r\d+)\.xyz, " + SRC + r", cb1\[90\]\.yyyy\n)(?!// voxpilot-hud)")
PATTERN_YZW = (HUD_ANCHOR + r"(?P<pre>[\s\S]*?)"
               r"(?P<line>mul (?P<reg>r\d+)\.yzw, " + SRC + r", cb1\[90\]\.yyyy\n)(?!// voxpilot-hud)")
PATTERN_OUT = (HUD_ANCHOR + r"(?P<pre>[\s\S]*?)"
               r"mul o0\.xyz, " + SRC + r", cb1\[90\]\.yyyy\n")
_DCL = "dcl_constantbuffer CB1[91]"


def _matrix_code(colour: str, dest: str, comps: str = "xyz") -> list[str]:
    """Asm: dest = max(0, c1·row0 + c2·row1 + c3·row2), where c1..c3 are the colour's components `comps`
    (xyz, or yzw when the shader keeps the colour there). Uses temps vpA, vpB."""
    ld = "ld_indexable(texture1d)(float,float,float,float) ${vpA}.xyz, l(%d, 0, 0, 0), t120.xyzw\\n"
    a, b, c = comps
    swz = "xyzx" if comps == "xyz" else "xxyz"         # vpB.xyz -> dest's three components
    return [ld % ROWS[0],
            f"mul ${{vpB}}.xyz, ${{vpA}}.xyzx, {colour}.{a * 4}\\n",
            ld % ROWS[1],
            f"mad ${{vpB}}.xyz, ${{vpA}}.xyzx, {colour}.{b * 4}, ${{vpB}}.xyzx\\n",
            ld % ROWS[2],
            f"mad ${{vpB}}.xyz, ${{vpA}}.xyzx, {colour}.{c * 4}, ${{vpB}}.xyzx\\n",
            f"max {dest}.{comps}, ${{vpB}}.{swz}, l(0.000000, 0.000000, 0.000000, 0.000000)\\n"]


_KEEP = ["dcl_constantbuffer CB1[91]${pre}${line}", "// voxpilot-hud\\n"]
REPLACE_REG = _KEEP + _matrix_code("${reg}", "${reg}")
REPLACE_YZW = _KEEP + _matrix_code("${reg}", "${reg}", "yzw")
REPLACE_OUT = (["dcl_constantbuffer CB1[91]${pre}", "// voxpilot-hud\\n",
                "mul ${vpC}.xyz, ${src}, cb1[90].yyyy\\n"] + _matrix_code("${vpC}", "o0"))
REGEX_GROUPS = (("VoxPilotHud1", PATTERN_REG, REPLACE_REG), ("VoxPilotHud2", PATTERN_REG, REPLACE_REG),
                ("VoxPilotHud3", PATTERN_REG, REPLACE_REG), ("VoxPilotHudOut", PATTERN_OUT, REPLACE_OUT),
                ("VoxPilotHudYzw1", PATTERN_YZW, REPLACE_YZW), ("VoxPilotHudYzw2", PATTERN_YZW, REPLACE_YZW))


def patch_preview(asm: str) -> tuple[str, int]:
    """What 3DMigoto will do to one shader's asm (same patterns, run with Python's regex): (new asm, patches)."""
    n = 0
    for _name, pat, rep in REGEX_GROUPS:
        rx = re.compile(pat, re.I | re.M)
        repl = "".join(rep).replace("\\n", "\n")
        repl = re.sub(r"\$\{(vp[A-C])\}", lambda m: {"vpA": "r900", "vpB": "r901", "vpC": "r902"}[m.group(1)], repl)
        repl = re.sub(r"\$\{(\w+)\}", r"\\g<\1>", repl)
        new, k = rx.subn(repl, asm, count=1)
        if k:
            asm, n = new, n + 1
    return asm, n


# ---- finding the game -----------------------------------------------------------------------------------
def _steam_libraries() -> list[Path]:
    roots = []
    if sys.platform == "win32":
        try:
            import winreg
            for hive, sub, name in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
                try:
                    with winreg.OpenKey(hive, sub) as k:
                        roots.append(Path(winreg.QueryValueEx(k, name)[0]))
                except OSError:
                    pass
        except ImportError:
            pass
    roots.append(Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam")
    libs = []
    for root in roots:
        libs.append(root)
        try:
            vdf = (root / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        libs += [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', vdf)]
    out = []
    for p in libs:
        if p not in out:
            out.append(p)
    return out


def candidate_dirs() -> list[Path]:
    """Where Elite's product folders usually are (Steam libraries, Epic, Frontier's own launcher)."""
    bases = [lib / "steamapps" / "common" / "Elite Dangerous" / "Products" for lib in _steam_libraries()]
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    bases += [Path(pf) / "Epic Games" / "EliteDangerous" / "Products", Path(pf86) / "Frontier" / "Products",
              Path(pf86) / "Frontier" / "EDLaunch" / "Products"]
    if os.environ.get("LOCALAPPDATA"):
        bases.append(Path(os.environ["LOCALAPPDATA"]) / "Frontier_Developments" / "Products")
    return [b / prod for b in bases for prod in PRODUCTS]


def is_game_dir(path) -> bool:
    return bool(path) and (Path(path) / "EliteDangerous64.exe").is_file()


def find_game_dir() -> Path | None:
    games = [p for p in candidate_dirs() if is_game_dir(p)]
    for p in games:
        if installed(p):
            return p
    return games[0] if games else None


def configured_game_dir(data: dict) -> Path | None:
    """The game folder saved in the HUD settings, else one found on this PC (saved in `data`; caller saves)."""
    p = data.get("game_dir")
    if p and is_game_dir(p):
        return Path(p)
    found = find_game_dir()
    if found:
        data["game_dir"] = str(found)
    return found


def use_mod(data: dict) -> Path | None:
    """The game folder to colour live, or None to use the Classic method: the mod is the chosen method (the
    default) and it's installed. Otherwise VoxPilot falls back to Elite's own colour file."""
    if data.get("method", "mod") != "mod":
        return None
    g = configured_game_dir(data)
    return g if installed(g) else None


# ---- what's in the game folder --------------------------------------------------------------------------
def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _manifest(manifest: Path | None = None) -> dict:
    try:
        return json.loads(Path(manifest or MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def installed(game_dir) -> bool:
    """VoxPilot's mod is in this game folder (its d3dx.ini and the engine)."""
    if not game_dir:
        return False
    g = Path(game_dir)
    return (g / "d3d11.dll").is_file() and _is_ours(g / "d3dx.ini")


def _is_ours(ini: Path) -> bool:
    try:
        with open(ini, encoding="latin-1") as f:
            return f.readline().startswith(MARK)
    except OSError:
        return False


def other_mod(game_dir) -> str:
    """The name of another mod using the same files (which VoxPilot won't overwrite), or ""."""
    g = Path(game_dir)
    if (g / "d3dx.ini").is_file() and not _is_ours(g / "d3dx.ini"):
        return "EDHM" if (g / "EDHM-ini").is_dir() else "another 3DMigoto mod"
    if (g / "d3d11.dll").is_file() and not (g / "d3dx.ini").is_file():
        return "ReShade" if any(g.glob("ReShade*.ini")) else "another mod (d3d11.dll)"
    return ""


def status(game_dir) -> dict:
    g = Path(game_dir) if game_dir else None
    ok = installed(g)
    return {"game_dir": str(g) if g else "", "game": is_game_dir(g), "installed": ok,
            "other": other_mod(g) if g and is_game_dir(g) and not ok else "",
            "engine": ENGINE_ZIP.is_file(), "checking": ok and "export_shaders=1" in _read(g / "d3dx.ini")}


def _read(path: Path) -> str:
    try:
        with open(path, encoding="latin-1", newline="") as f:
            return f.read()
    except OSError:
        return ""


# ---- the engine (official 3DMigoto release) -------------------------------------------------------------
def _is_x64_dll(data: bytes) -> bool:
    """A Windows x64 DLL: "MZ" header, then the PE header's machine type 0x8664."""
    if len(data) < 0x100 or data[:2] != b"MZ":
        return False
    pe = int.from_bytes(data[0x3C:0x40], "little")
    return data[pe:pe + 4] == b"PE\0\0" and int.from_bytes(data[pe + 4:pe + 6], "little") == 0x8664


def engine_files(zip_bytes: bytes) -> dict:
    """{"d3d11.dll": bytes, "d3dcompiler_46.dll": bytes} from 3DMigoto's release zip (its x64 folder)."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        names = {n.replace("\\", "/"): n for n in z.namelist()}
        out = {}
        for want in ENGINE_FILES:
            hits = sorted((n for n in names if n.lower().endswith("x64/" + want)), key=lambda n: n.count("/"))
            if not hits:
                if want == "d3d11.dll":
                    raise ValueError("the 3DMigoto zip has no x64/d3d11.dll")
                continue                         # the compiler DLL is optional (Windows has its own)
            if len(hits) > 1 and hits[0].count("/") == hits[1].count("/"):
                raise ValueError(f"the 3DMigoto zip has more than one x64/{want}")
            info = z.getinfo(names[hits[0]])
            if info.file_size > 20 * 1024 * 1024:
                raise ValueError(f"{want} in the zip is unexpectedly large")
            data = z.read(info)
            if not _is_x64_dll(data):
                raise ValueError(f"{want} in the zip isn't a 64-bit Windows DLL")
            out[want] = data
    return out


def download_engine(dest: Path | None = None, progress=None) -> Path:
    """Download the official 3DMigoto release zip from GitHub (only when you click Install)."""
    dest = Path(dest or ENGINE_ZIP)
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(ENGINE_URL, headers={"User-Agent": "VoxPilot"})
    buf = io.BytesIO()
    with urllib.request.urlopen(req, timeout=60) as r:
        total = int(r.headers.get("Content-Length") or 0)
        if total > MAX_ZIP:
            raise ValueError("the download is unexpectedly large")
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            buf.write(chunk)
            if buf.tell() > MAX_ZIP:
                raise ValueError("the download is unexpectedly large")
            if progress:
                progress(buf.tell(), total)
    data = buf.getvalue()
    engine_files(data)                    # checks it's the real thing before keeping it
    tmp = dest.with_suffix(".part")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    return dest


# ---- d3dx.ini -------------------------------------------------------------------------------------------
def _num(v) -> str:
    v = round(float(v), 4)
    return str(int(v)) if v == int(v) else f"{v:.4f}".rstrip("0").rstrip(".")


def _matrix_lines(m) -> list[str]:
    out = []
    for row, vals in zip(ROWS, m):
        out += [f"x{row} = {_num(vals[0])}", f"y{row} = {_num(vals[1])}", f"z{row} = {_num(vals[2])}"]
    return out


def config_text(current, slots: list, checking: bool = False, fade_ms: int = FADE_MS) -> str:
    """VoxPilot's whole d3dx.ini. `current` is the matrix shown at start/reload; `slots` is up to 10
    (name, matrix) presets on F13–F22."""
    L = [MARK + f" (3DMigoto {ENGINE_VERSION}). Written by VoxPilot: changes here are replaced.",
         "; Remove it from VoxPilot (Ship HUD colour > VoxPilot mod > Uninstall).",
         "",
         "[Logging]", "calls=0", "input=0", "debug=0", "unbuffered=0", "force_cpu_affinity=0",
         "convergence=0", "separation=0", "debug_locks=0", f"show_warnings={1 if checking else 0}",
         "",
         "[System]", "load_library_redirect=2",
         "; keys are VoxPilot's (F13-F24 aren't on keyboards), so they work while VoxPilot's window has focus",
         "check_foreground_window=0", "allow_check_interface=1", "allow_create_device=1", "allow_platform_update=1",
         "",
         "[Device]", "upscaling=0", "full_screen=0", "force_stereo=0", "get_resolution_from=swap_chain",
         "hide_cursor=0",
         "",
         "[Stereo]", "automatic_mode=0", "unlock_separation=0", "unlock_convergence=0", "create_profile=0",
         "force_no_nvapi=0",
         "",
         "[Rendering]", "shader_hash=3dmigoto", "override_directory=ShaderFixes", "cache_directory=ShaderCache",
         "storage_directory=ShaderFromGame",
         "; patched HUD shaders are cached, so after the first run the game loads as fast as without the mod",
         "cache_shaders=1", "rasterizer_disable_scissor=0", "stereo_params=-1", "ini_params=120",
         "assemble_signature_comments=1", "disassemble_undecipherable_custom_data=1",
         "patch_assembly_cb_offsets=1", "recursive_include=1", "export_fixed=0",
         f"export_shaders={1 if checking else 0}", "export_hlsl=0", "dump_usage=0",
         "",
         "[Hunting]", "hunting=0", "verbose_overlay=0", f"reload_config=no_modifiers VK_{RELOAD_KEY}",
         "",
         "[Constants]", "; the HUD colour matrix: (r, g, b) becomes r*row10 + g*row11 + b*row12"]
    L += _matrix_lines(current)
    for key, (name, m) in zip(SLOT_KEYS, slots):
        L += ["", f"[KeyVoxPilot{key}]", f"; {name}"[:120], f"key=no_modifiers VK_{key}", "type=activate"]
        L += _matrix_lines(m)
        if fade_ms:
            L += [f"transition={int(fade_ms)}", "transition_type=cosine"]
    for name, pat, rep in REGEX_GROUPS:
        temps = "vpA vpB vpC" if "vpC" in "".join(rep) else "vpA vpB"
        L += ["", f"[ShaderRegex{name}]", "shader_model=ps_5_0", f"temps={temps}",
              "", f"[ShaderRegex{name}.Pattern]", pat,
              "", f"[ShaderRegex{name}.Pattern.Replace]"] + rep + \
             ["", f"[ShaderRegex{name}.InsertDeclarations]", "dcl_resource_texture1d (float,float,float,float) t120"]
    return "\r\n".join(L) + "\r\n"


def _write(path: Path, text: str):
    tmp = path.with_name(path.name + ".voxpilot-tmp")
    with open(tmp, "w", encoding="latin-1", newline="") as f:
        f.write(text)
    os.replace(tmp, path)


# ---- install / uninstall --------------------------------------------------------------------------------
def install(game_dir, zip_path: Path | None = None, current=IDENTITY, slots=(), manifest: Path | None = None) -> dict:
    """Copy 3DMigoto's x64 engine into the game folder and write VoxPilot's d3dx.ini. Refuses to touch
    another mod's files."""
    g = Path(game_dir)
    if not is_game_dir(g):
        raise FileNotFoundError(f"no EliteDangerous64.exe in {g}")
    other = other_mod(g)
    if other:
        raise FileExistsError(f"{other} is installed in this folder. Uninstall it first (VoxPilot won't "
                              "overwrite another mod's files).")
    files = engine_files(Path(zip_path or ENGINE_ZIP).read_bytes())
    created = [p for p in ("ShaderCache", "ShaderFixes", "ShaderFromGame") if not (g / p).exists()]
    record = {"game_dir": str(g), "engine": ENGINE_VERSION, "files": {}, "dirs": created,
              "when": time.strftime("%Y-%m-%d %H:%M")}
    for name, data in files.items():
        (g / name).write_bytes(data)
        record["files"][name] = hashlib.sha256(data).hexdigest()
    _write(g / "d3dx.ini", config_text(current, list(slots)))
    mf = Path(manifest or MANIFEST)
    mf.parent.mkdir(parents=True, exist_ok=True)
    mf.write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def uninstall(game_dir, manifest: Path | None = None) -> list[str]:
    """Remove exactly what install() added (files only if they're unchanged). Returns what was removed."""
    g = Path(game_dir)
    rec = _manifest(manifest)
    removed = []
    for name, sha in (rec.get("files") or {}).items():
        p = g / name
        if p.is_file() and _sha(p) == sha:
            p.unlink()
            removed.append(name)
    if _is_ours(g / "d3dx.ini"):
        (g / "d3dx.ini").unlink()
        removed.append("d3dx.ini")
    for d in rec.get("dirs") or []:
        p = g / d
        if p.is_dir() and not _is_link(p) and d in ("ShaderCache", "ShaderFixes", "ShaderFromGame"):
            _remove_tree(p)
            removed.append(d + "\\")
    for log in ("d3d11_log.txt", "d3d11_profile_log.txt", "d3d11_log.txt.bak"):
        if (g / log).is_file() and "files" in rec:
            (g / log).unlink()
            removed.append(log)
    Path(manifest or MANIFEST).unlink(missing_ok=True)
    return removed


# ---- another 3DMigoto mod (EDHM) in the way -------------------------------------------------------------
# What EDHM's own EDHM-Uninstall.bat removes, minus d3dcompiler_47.dll (it may not be EDHM's, and leaving it
# does no harm). Moved to a backup folder, never deleted, so it can be put back.
OTHER_MOD_FILES = ("d3d11.dll", "d3dx.ini", "d3dcompiler_46.dll", "nvapi64.dll", "EDHM-ini", "ShaderFixes",
                   "ShaderCache", "EDHM-Uninstall.bat", "d3d11_log.txt", "d3d11_profile_log.txt",
                   "d3dcompiler_46_log.txt", "nvapi_log.txt", "ShaderUsage.txt")
SET_ASIDE = DATA_DIR / "hudmod" / "set-aside"


def can_set_aside(game_dir) -> bool:
    """The mod in the way is a 3DMigoto mod (EDHM or similar), whose files VoxPilot knows how to move."""
    return other_mod(game_dir) in ("EDHM", "another 3DMigoto mod")


def _is_link(path) -> bool:
    """A symbolic link or a Windows junction (EDHM-UI links EDHM-ini and ShaderFixes into the game folder as
    junctions to its own data folder). These must never be treated as real folders: removing one through
    rmtree would delete the data it points to."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    import stat
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 0x400)  # reparse point


def _remove_link(path):
    """Remove just the link itself; whatever it points to is left alone."""
    if os.name == "nt" and os.path.isdir(path):
        os.rmdir(path)            # removes a junction / directory symlink, not its target
    else:
        os.unlink(path)


def _link_target(path) -> str:
    t = os.readlink(path)
    return t[4:] if t.startswith("\\\\?\\") else t


def _make_dir_link(target: str, link: Path):
    """Recreate a folder link. On Windows a junction, which (unlike a symlink) needs no admin rights."""
    if os.name == "nt":
        try:
            import _winapi
            _winapi.CreateJunction(target, str(link))
            return
        except (ImportError, AttributeError, OSError):
            import subprocess
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), target], check=True,
                           capture_output=True, creationflags=0x08000000)
            return
    os.symlink(target, link, target_is_directory=True)


def _remove_tree(path):
    """Delete a folder VoxPilot made; if it's a link, only the link."""
    if _is_link(path):
        _remove_link(path)
    else:
        shutil.rmtree(path, ignore_errors=True)


def set_aside_other(game_dir, root: Path | None = None) -> Path:
    """Move EDHM's (or another 3DMigoto mod's) files out of the game folder into a backup folder, so
    VoxPilot's mod can be installed. Nothing is deleted. Folders that are links (EDHM-UI's EDHM-ini and
    ShaderFixes point into its own data folder) aren't moved: only the link is removed, and where it pointed
    is noted so restore_set_aside() can recreate it. If anything fails, everything goes back as it was."""
    g = Path(game_dir)
    if not can_set_aside(g):
        raise ValueError("there's no EDHM or other 3DMigoto mod here to move aside")
    name = other_mod(g).split()[0]
    dest = Path(root or SET_ASIDE) / f"{name}-{time.strftime('%Y%m%d-%H%M%S')}"
    dest.mkdir(parents=True, exist_ok=False)
    links: dict = {}
    done = []                                  # (item, "moved" | "dirlink" | "filelink")
    try:
        for item in OTHER_MOD_FILES:
            src = g / item
            if _is_link(src):
                target = _link_target(src)
                if os.path.isdir(src):
                    links[item] = {"dir": target}
                    _remove_link(src)
                    done.append((item, "dirlink"))
                else:                          # a file link: keep a copy of what it pointed to
                    links[item] = {"file": target}
                    shutil.copy2(src, dest / item)
                    _remove_link(src)
                    done.append((item, "filelink"))
            elif src.exists():
                shutil.move(str(src), str(dest / item))
                done.append((item, "moved"))
    except Exception:
        for item, how in reversed(done):
            try:
                if how == "dirlink":
                    _make_dir_link(links[item]["dir"], g / item)
                else:
                    shutil.move(str(dest / item), str(g / item))
            except Exception:
                pass
        if not any((dest / i).exists() for i, how in done if how != "dirlink"):
            shutil.rmtree(dest, ignore_errors=True)      # everything went back: drop the empty backup
        raise
    (dest / "links.json").write_text(json.dumps(links, indent=2), encoding="utf-8")
    (dest / "from.txt").write_text(f"{g}\n{name}\n", encoding="utf-8")
    return dest


def set_aside_folders(game_dir, root: Path | None = None) -> list[Path]:
    """Backups made by set_aside_other() for this game folder, newest first."""
    out = []
    r = Path(root or SET_ASIDE)
    for d in sorted(r.iterdir(), reverse=True) if r.is_dir() else []:
        try:
            if (d / "from.txt").read_text(encoding="utf-8").splitlines()[0] == str(Path(game_dir)):
                out.append(d)
        except (OSError, IndexError):
            pass
    return out


def restore_set_aside(game_dir, folder: Path):
    """Put a moved-aside mod back (only once VoxPilot's mod is gone and nothing else uses those files),
    recreating the folder links EDHM-UI had made."""
    g, folder = Path(game_dir), Path(folder)
    if installed(g) or (g / "d3d11.dll").exists() or (g / "d3dx.ini").exists():
        raise FileExistsError("uninstall VoxPilot's HUD mod first")
    try:
        links = json.loads((folder / "links.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        links = {}
    for item in OTHER_MOD_FILES:
        dst = g / item
        if dst.exists() or _is_link(dst):
            continue
        if "dir" in links.get(item, {}):
            if os.path.isdir(links[item]["dir"]):
                _make_dir_link(links[item]["dir"], dst)
        elif (folder / item).exists():
            shutil.move(str(folder / item), str(dst))
    shutil.rmtree(folder, ignore_errors=True)


# ---- applying themes ------------------------------------------------------------------------------------
def plan_slots(data: dict, wanted: str | None, lookup) -> list:
    """Which themes sit on the 10 instant keys: every theme a ship uses comes first (so switching ships is
    instant), then `wanted`, then whatever was there before. Returns [(name, matrix)]."""
    order = []

    def add(n):
        if n and n not in order and lookup(n) is not None:
            order.append(n)
    for n in (data.get("ships") or {}).values():
        add(n)
    add(wanted)
    for n in data.get("mod_slots") or []:
        add(n)
    keep = order[:len(SLOT_KEYS)]
    old = [n for n in (data.get("mod_slots") or []) if n in keep]
    # keep themes on the same key as before where possible, so a key always means the same theme
    slots = [None] * len(SLOT_KEYS)
    for i, n in enumerate(data.get("mod_slots") or []):
        if i < len(slots) and n in old:
            slots[i] = n
    for n in keep:
        if n not in slots:
            slots[slots.index(None)] = n
    return [(n, lookup(n)) for n in slots if n]


def apply_theme(data: dict, game_dir, matrix, name: str | None, lookup, checking: bool | None = None) -> dict:
    """Show a theme live. Returns {"key": key VoxPilot should press (or None), "written": bool}.

    If the theme is already on a preset key and the presets haven't changed, the key alone switches it
    (with a fade, no reload). Otherwise d3dx.ini is rewritten and F24 reloads it. d3dx.ini's starting colour
    is always kept as the current theme, so it's also what you see next time Elite starts."""
    g = Path(game_dir)
    if not installed(g):
        raise FileNotFoundError(f"VoxPilot's HUD mod isn't installed in {g}")
    old_text = _read(g / "d3dx.ini")
    if checking is None:
        checking = "export_shaders=1" in old_text
    slots = plan_slots(data, name, lookup)
    data["mod_slots"] = [n for n, _ in slots]
    fade = int(data.get("mod_fade_ms", FADE_MS))
    text = config_text(matrix, slots, checking=checking, fade_ms=fade)
    same_presets = _presets(text) == _presets(old_text)
    written = text != old_text
    if written:
        _write(g / "d3dx.ini", text)
    names = [n for n, _ in slots]
    if name in names and same_presets:
        key = SLOT_KEYS[names.index(name)]
    else:
        key = RELOAD_KEY if written else None
    return {"key": key, "written": written}


def _presets(text: str) -> str:
    """Everything except the [Constants] starting colour (changing that alone needs no reload to switch)."""
    return re.sub(r"\[Constants\][\s\S]*?(?=\r?\n\[)", "", text)


def read_current(game_dir):
    """The starting colour in d3dx.ini (what the HUD shows after a start or reload)."""
    return read_current_text(_read(Path(game_dir) / "d3dx.ini"))


def read_current_text(text: str):
    vals = {}
    for m in re.finditer(r"^([xyz])(\d+) = (-?[\d.]+)", text, re.M):
        vals.setdefault(m.group(1) + m.group(2), float(m.group(3)))
    try:
        return tuple(tuple(vals[f"{c}{r}"] for c in "xyz") for r in ROWS)
    except KeyError:
        return None


# ---- shader check ---------------------------------------------------------------------------------------
def set_checking(game_dir, on: bool) -> bool:
    """Turn 3DMigoto's shader export on/off (on: next game start writes every shader's asm to ShaderCache).
    Takes effect next time Elite starts."""
    g = Path(game_dir)
    text = _read(g / "d3dx.ini")
    if not _is_ours(g / "d3dx.ini"):
        return False
    new = text.replace("export_shaders=1" if not on else "export_shaders=0",
                       "export_shaders=0" if not on else "export_shaders=1")
    new = new.replace("show_warnings=1" if not on else "show_warnings=0",
                      "show_warnings=0" if not on else "show_warnings=1")
    if new != text:
        _write(g / "d3dx.ini", new)
    if not on:
        for p in (g / "ShaderCache").glob("*-*.txt"):
            p.unlink()                          # the exported dumps (the patched-shader cache stays)
    return True


def check_shaders(game_dir) -> dict:
    """Read the pixel shaders 3DMigoto exported and sort them: HUD shaders the pattern recolours, ones that
    look like HUD shaders (same constant buffer) but use code it doesn't know, and everything else."""
    folder = Path(game_dir) / "ShaderCache"
    res = {"total": 0, "patched": [], "missed": [], "patches": 0}
    for p in sorted(folder.glob("*-ps.txt")) if folder.is_dir() else []:
        asm = _read(p)
        res["total"] += 1
        if _DCL.lower() not in asm.lower():
            continue
        _new, n = patch_preview(asm)
        if n:
            res["patched"].append(p.name[:16])
            res["patches"] += n
        else:
            res["missed"].append(p.name[:16])
    return res


def check_report(game_dir, res: dict) -> str:
    """A plain-text report of the shader check (kept on this PC) with the code around Elite's HUD constant
    for shaders the pattern missed, so the pattern can be extended."""
    g = Path(game_dir)
    lines = [f"VoxPilot HUD mod shader check, {time.strftime('%Y-%m-%d %H:%M')}",
             f"Pixel shaders seen: {res['total']}",
             f"HUD shaders recoloured: {len(res['patched'])} ({res['patches']} places)",
             f"HUD-like shaders not recoloured: {len(res['missed'])}", ""]
    for h in res["missed"]:
        asm = _read(g / "ShaderCache" / f"{h}-ps.txt").splitlines()
        hits = [i for i, l in enumerate(asm) if "cb1[90]" in l.lower()]
        lines.append(f"--- {h}-ps: lines using cb1[90]: {len(hits)}")
        for i in hits[:4]:
            lines += asm[max(0, i - 2):i + 3] + ["..."]
        lines.append("")
    lines.append("Recoloured: " + " ".join(res["patched"]))
    return "\n".join(lines)


# ---- pressing the mod's keys ----------------------------------------------------------------------------
def press(key: str | None, kb=None):
    """Press one of the mod's keys (F13–F24) in the background, the way voice commands press keys.
    3DMigoto reads them even while VoxPilot's window has focus (check_foreground_window=0)."""
    if not key:
        return
    import threading
    from . import keys

    def go():
        try:
            (kb or keys.KeyboardBackend()).press(key, [], 120)
        except Exception:
            pass
    threading.Thread(target=go, daemon=True, name="hudmod-key").start()
