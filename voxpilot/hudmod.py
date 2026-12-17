"""VoxPilot's own HUD color mod: live ship HUD colors, written from scratch (no EDHM).

How it works
------------
3DMigoto (the open-source DirectX 11 modding engine that EDHM also runs on, github.com/bo3b/3Dmigoto, GPL-3)
sits next to EliteDangerous64.exe as d3d11.dll and reads d3dx.ini. VoxPilot downloads the official 3DMigoto
release from GitHub when you click Install (and only then), copies its x64 d3d11.dll + d3dcompiler_46.dll into
the game folder, and writes its own d3dx.ini. Nothing from EDHM is used.

What's better than EDHM:
  * No copies of the game's shaders. EDHM ships 73 hand-edited copies of Elite's shaders, matched by exact hash,
    so they break when a game update changes them. VoxPilot ships a few lines of pattern ([ShaderRegex]) that
    3DMigoto applies as the game loads its shaders: every HUD shader that scales its final color by Elite's
    HUD constant (cb1[90].y, the same in all 38 HUD shaders EDHM patches) gets 7 extra instructions that run the
    color through your 3×3 matrix. Shaders without that code are left exactly as they are.
  * Lighter. 7 instructions on HUD pixels only (EDHM's shaders read up to 500 settings and branch per pixel),
    nothing on the 3D world, no debug or logging, and compiled patches are cached so the game loads as fast
    as before after the first run.
  * Instant theme switches with no hitch. Up to 10 themes (the ones your ships use first) are presets on keys
    that exist on no keyboard (F13–F22). VoxPilot "presses" one and 3DMigoto fades the HUD to it in half a
    second, without reloading anything. Other colors are written to d3dx.ini and loaded with F24 (a quick
    settings reload, not a shader rebuild).
  * Uninstalls cleanly: VoxPilot removes exactly the files it added (checked by fingerprint).

The matrix is the same as Elite's own GraphicsConfigurationOverride.xml: (r, g, b) becomes
r·row0 + g·row1 + b·row2, so every VoxPilot theme looks the same with either method.

Checking coverage: "Shader check" turns on 3DMigoto's shader export for one game session. VoxPilot then reads
the exported pixel shaders locally and reports how many are HUD shaders the pattern recolors and which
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
import threading
import zipfile
from pathlib import Path

from .profiles import DATA_DIR
from . import net

MARK = "; VoxPilot HUD mod"
ENGINE_VERSION = "1.3.16"
ENGINE_URL = f"https://github.com/bo3b/3Dmigoto/releases/download/{ENGINE_VERSION}/3Dmigoto-{ENGINE_VERSION}.zip"
ENGINE_ZIP = DATA_DIR / "hudmod" / f"3Dmigoto-{ENGINE_VERSION}.zip"
ENGINE_FILES = ("d3d11.dll", "d3dcompiler_46.dll")
MANIFEST = DATA_DIR / "hudmod" / "installed.json"
MAX_ZIP = 40 * 1024 * 1024
PRODUCTS = ("elite-dangerous-odyssey-64", "elite-dangerous-64")   # Live (Odyssey/Horizons 4.x), Legacy 3.8

SLOT_KEYS = tuple(f"F{n}" for n in range(13, 23))   # 10 instant theme presets
RELOAD_KEY = "F24"                                   # reload d3dx.ini (new colors / presets)
ROWS = (10, 11, 12)                                  # IniParams rows holding the matrix (x, y, z of each)
FADE_MS = 500
IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))

# ---- the shader patterns (PCRE2, applied by 3DMigoto as shaders load) -----------------------------------
# Elite's flat HUD pixel shaders declare constant buffer 1 with exactly 91 entries and scale the HUD color by
# cb1[90].y just before output. We match that line (only in shaders with that declaration) and run the color
# through the matrix right after it. A marker comment stops the same line being patched twice, and three
# identical groups (3DMigoto applies one match per group, in name order) cover shaders with up to three lines.
#
# The ship/target holograms are drawn by big shared 3D shaders (CB1 with 205-333 entries) that also draw the
# world: stars, lights, ships. Recoloring by color alone catches those too, so in these shaders the patch
# does nothing unless 3DMigoto says this draw is a hologram: a [ShaderOverride] for each known hologram shader
# (by hash, HOLO_SHADERS) sets IniParams x15 to a mode for that draw only and back to 0 after it:
#   1  HUD red: red > 0, blue exactly 0, green under 1% of red (the hull of your own ship's hologram)
#   2  hologram orange: green < red, blue < red/5, red < 50x green (the target hologram)
#   3  everything that shader draws (the hologram's outline)
# A game update that changes a hologram shader's hash only stops that hologram recoloring.
HOLO = 15
HOLO_SHADERS = {
    # December 2026 game update (from a shader check). The hull shaders draw only holograms, in the colors
    # the HUD uses, so all of it goes through the theme (as Elite's own color setting does)
    "b8091a679addbe1b": 3, "c99fe0e26fb7d976": 3, "96734f22312d1645": 3,
    # before it (EDHM's shader set)
    "c4f04894e3f6ae79": 1, "29cb4ffbc78ebdfe": 1, "9798f7cba8194a6c": 2, "9c8893e01f362425": 3,
}
HOLO_LEARNED = DATA_DIR / "hudmod" / "holograms.json"     # hologram shaders a shader check found on this PC


def holo_mode(asm: str) -> int:
    """Recognize a hologram shader by its structure (so a game update that changes its hash is caught by the
    next shader check): the outline (edge glow lerping between two material colors) or the hull family
    (7 textures, 23-entry material buffer, identity matrix table). 0 if it's neither."""
    low = asm.lower()
    if "cb1[90].yyyy" not in low or not _SHARED_RE.search(asm):
        return 0
    if "dcl_constantbuffer cb2[5]," in low and re.search(r"-cb2\[4\]\.xyzx, r\d+\.xxxx, cb2\[3\]\.xyzx", low):
        return 3
    if ("dcl_constantbuffer cb2[23]," in low and "dcl_immediateconstantbuffer" in low
            and low.count("dcl_resource_texture2d") == 7):
        return 3
    return 0


def holo_shaders() -> dict:
    """The known hologram shaders plus the ones shader checks found on this PC."""
    out = {}
    try:
        learned = json.loads(_read(HOLO_LEARNED) or "{}")
        out.update({h: int(m) for h, m in learned.items() if re.fullmatch(r"[0-9a-f]{16}", h) and int(m) in (1, 2, 3)})
    except (ValueError, AttributeError):
        pass
    out.update(HOLO_SHADERS)          # the built-in list wins: it's updated with what's been tried in game
    return out
# Shaders that read a 3D texture are never HUD: the nebulae are drawn by stepping through one (and end with the
# same "* cb1[90].y" as the HUD, which once made them recolored and blocky). The anchor refuses them by looking
# ahead through the declarations that follow it.
_NO_VOLUME = r"(?![^\n]*\n(?:dcl_[^\n]*\n)*dcl_resource_texture3d)"
# Plenty of world shaders end the same way as the HUD too: particles and dust (structured buffers, sprite
# arrays), sky and reflections (cube maps), refraction over the scene (cb1[90].z), planets (cb1[72]). None of
# EDHM's HUD shaders use any of these, so a flat-HUD shader that does is left alone (and never reassembled).
_NOT_WORLD = (r"(?![\s\S]*?(?:dcl_resource_texture3d|dcl_resource_texturecube|dcl_resource_texture2darray|"
              r"dcl_resource_structured|cb1\[90\]\.zzzz|cb1\[72\]\.))")
# The big shared 3D shaders are only ever patched where they draw a hologram (the same two structures
# holo_mode() recognizes): the outline, or the hull family (23-entry material buffer, exactly 7 textures).
# Without this the hologram patch went into ~60 world shaders that never needed it.
_HOLO_ONLY = (r"(?=[\s\S]*?(?:"
              r"dcl_constantbuffer CB2\[5\],[\s\S]*-cb2\[4\]\.xyzx, r\d+\.xxxx, cb2\[3\]\.xyzx"
              r"|dcl_constantbuffer CB2\[23\],[^\n]*\n(?:dcl_(?!resource_texture2d)[^\n]*\n)*"
              r"(?:dcl_resource_texture2d[^\n]*\n(?:dcl_(?!resource_texture2d)[^\n]*\n)*){7}(?!dcl_)))")
HUD_ANCHOR = r"(?P<dcl>dcl_constantbuffer CB1\[91\])" + _NOT_WORLD
# (the shared anchor starts at the shader model line, so the test sees every declaration whatever the order)
SHARED_ANCHOR = (r"(?P<dcl>ps_5_0\n" + _HOLO_ONLY + r"(?![\s\S]*?dcl_resource_texture3d)[\s\S]*?"
                 r"dcl_constantbuffer CB1\[(?:9[2-9]|[1-9]\d\d+)\])")
SRC = r"(?P<src>-?[rv]\d+\.[xyzw]{4})"
_REG_TAIL = r"(?P<line>mul (?P<reg>r\d+)\.xyz, " + SRC + r", cb1\[90\]\.yyyy\n)(?!// voxpilot-hud)"
_YZW_TAIL = r"(?P<line>mul (?P<reg>r\d+)\.yzw, " + SRC + r", cb1\[90\]\.yyyy\n)(?!// voxpilot-hud)"
_OUT_TAIL = r"mul o0\.xyz, " + SRC + r", cb1\[90\]\.yyyy\n"
PATTERN_REG = HUD_ANCHOR + r"(?P<pre>[\s\S]*?)" + _REG_TAIL
PATTERN_YZW = HUD_ANCHOR + r"(?P<pre>[\s\S]*?)" + _YZW_TAIL
PATTERN_OUT = HUD_ANCHOR + r"(?P<pre>[\s\S]*?)" + _OUT_TAIL
PATTERN_SHARED_REG = SHARED_ANCHOR + r"(?P<pre>[\s\S]*?)" + _REG_TAIL
PATTERN_SHARED_OUT = SHARED_ANCHOR + r"(?P<pre>[\s\S]*?)" + _OUT_TAIL
_DCL_RE = re.compile(r"dcl_constantbuffer CB1\[(?:9[1-9]|[1-9]\d\d+)\]", re.I)


def _matrix_code(colour: str, dest: str, comps: str = "xyz", gated: bool = False) -> list[str]:
    """Asm: dest = max(0, c1·row0 + c2·row1 + c3·row2), where c1..c3 are the color's components `comps`
    (xyz, or yzw when the shader keeps the color there). Uses temps vpA, vpB (and vpP when gated: then only
    a HUD color is changed: Elite draws those in pure "HUD red" (first component > 0, the other two exactly 0)
    before its color matrix; anything else keeps its color)."""
    ld = "ld_indexable(texture1d)(float,float,float,float) ${vpA}.xyz, l(%d, 0, 0, 0), t120.xyzw\\n"
    a, b, c = comps
    swz = "xyzx" if comps == "xyz" else "xxyz"         # vpB.xyz -> dest's three components
    code = [ld % ROWS[0],
            f"mul ${{vpB}}.xyz, ${{vpA}}.xyzx, {colour}.{a * 4}\\n",
            ld % ROWS[1],
            f"mad ${{vpB}}.xyz, ${{vpA}}.xyzx, {colour}.{b * 4}, ${{vpB}}.xyzx\\n",
            ld % ROWS[2],
            f"mad ${{vpB}}.xyz, ${{vpA}}.xyzx, {colour}.{c * 4}, ${{vpB}}.xyzx\\n"]
    if not gated:
        return code + [f"max {dest}.{comps}, ${{vpB}}.{swz}, l(0.000000, 0.000000, 0.000000, 0.000000)\\n"]
    # hologram shaders: only when 3DMigoto flags the draw (x15 = mode), and only pixels that pass that mode's
    # color test; a uniform branch, so the rest of the world these shaders draw costs nothing extra
    keep = colour + "." + ("xyzx" if comps == "xyz" else "xxyz")
    r, g, bl = f"{colour}.{a}", f"{colour}.{b}", f"{colour}.{c}"
    head = [f"ld_indexable(texture1d)(float,float,float,float) ${{vpP}}.w, l({HOLO}, 0, 0, 0), t120.xxxx\\n",
            "if_nz ${vpP}.w\\n"]
    test = ["max ${vpB}.xyz, ${vpB}.xyzx, l(0.000000, 0.000000, 0.000000, 0.000000)\\n",
            # mode 1: HUD red
            f"lt ${{vpP}}.x, l(0.000000), {r}\\n",
            f"eq ${{vpP}}.y, {bl}, l(0.000000)\\n",
            "and ${vpP}.x, ${vpP}.y, ${vpP}.x\\n",
            f"mul ${{vpP}}.y, {g}, l(100.000000)\\n",
            f"lt ${{vpP}}.y, ${{vpP}}.y, {r}\\n",
            "and ${vpP}.x, ${vpP}.y, ${vpP}.x\\n",
            "eq ${vpP}.y, ${vpP}.w, l(1.000000)\\n",
            "and ${vpP}.x, ${vpP}.y, ${vpP}.x\\n",
            # mode 2: hologram orange
            f"lt ${{vpP}}.y, {g}, {r}\\n",
            f"mul ${{vpP}}.z, {bl}, l(5.000000)\\n",
            f"lt ${{vpP}}.z, ${{vpP}}.z, {r}\\n",
            "and ${vpP}.y, ${vpP}.z, ${vpP}.y\\n",
            f"mul ${{vpP}}.z, {g}, l(50.000000)\\n",
            f"lt ${{vpP}}.z, {r}, ${{vpP}}.z\\n",
            "and ${vpP}.y, ${vpP}.z, ${vpP}.y\\n",
            "eq ${vpP}.z, ${vpP}.w, l(2.000000)\\n",
            "and ${vpP}.y, ${vpP}.z, ${vpP}.y\\n",
            "or ${vpP}.x, ${vpP}.y, ${vpP}.x\\n",
            # mode 3: all of it
            "eq ${vpP}.z, ${vpP}.w, l(3.000000)\\n",
            "or ${vpP}.x, ${vpP}.z, ${vpP}.x\\n",
            f"movc {dest}.{comps}, ${{vpP}}.xxxx, ${{vpB}}.{swz}, {keep}\\n"]
    tail = ["endif\\n"]
    if dest.startswith("o"):                # writing the output: it needs a value when the branch is skipped
        head = [f"mov {dest}.{comps}, {keep}\\n"] + head
    return head + code + test + tail


_KEEP = ["${dcl}${pre}${line}", "// voxpilot-hud\\n"]
REPLACE_REG = _KEEP + _matrix_code("${reg}", "${reg}")
REPLACE_YZW = _KEEP + _matrix_code("${reg}", "${reg}", "yzw")
REPLACE_OUT = (["${dcl}${pre}", "// voxpilot-hud\\n",
                "mul ${vpC}.xyz, ${src}, cb1[90].yyyy\\n"] + _matrix_code("${vpC}", "o0"))
REPLACE_SHARED_REG = _KEEP + _matrix_code("${reg}", "${reg}", gated=True)
REPLACE_SHARED_OUT = (["${dcl}${pre}", "// voxpilot-hud\\n",
                       "mul ${vpC}.xyz, ${src}, cb1[90].yyyy\\n"] + _matrix_code("${vpC}", "o0", gated=True))
# The light the HUD casts in the cockpit: Elite's light shader unpacks each light's color (10 bits per channel in
# v1.x) and scales it by its intensity. Like EDHM ("XML" cabin lighting), every light right by the camera (v2.z
# under 2.6: your cockpit) goes through the theme's matrix; lights further away are left alone.
PATTERN_LIGHT = (r"(?P<pre>ubfe r\d+\.xy, l\(10, 10, 0, 0\), l\(10, 20, 0, 0\), v1\.xxxx\n(?:[^\n]*\n){1,4}?)"
                 r"(?P<line>mul (?P<k>r\d+)\.w, v1\.y, cb2\[46\]\.z\nmul (?P<c>r\d+)\.xyz, (?P=k)\.wwww, "
                 r"(?P=c)\.xyzx\n)(?!// voxpilot-light)")


def _orangeness(c: str, out: str = "${vpP}.w", sat=(0.4, 0.65)) -> list[str]:
    """Asm: how much color ${c} looks like Elite's HUD orange (0..1) into `out`: saturated (from sat[0], fully
    at sat[1]), red the brightest, green part-way to red. Uses vpP.xyz and vpT.yz."""
    k = 1.0 / (sat[1] - sat[0])
    return ["max ${vpP}.x, %s.y, %s.x\\n" % (c, c), "max ${vpP}.x, ${vpP}.x, %s.z\\n" % c,
            "min ${vpP}.y, %s.y, %s.x\\n" % (c, c), "min ${vpP}.y, ${vpP}.y, %s.z\\n" % c,
            "add ${vpP}.z, ${vpP}.x, -${vpP}.y\\n",
            "max ${vpT}.z, ${vpP}.x, l(0.000100)\\n", f"div {out}, ${{vpP}}.z, ${{vpT}}.z\\n",
            f"mad_sat {out}, {out}, l({k:.6f}), l({-sat[0] * k:.6f})\\n",
            "add ${vpT}.y, %s.y, -${vpP}.y\\n" % c, "max ${vpT}.z, ${vpP}.z, l(0.000100)\\n",
            "div ${vpT}.y, ${vpT}.y, ${vpT}.z\\n", "add ${vpT}.y, ${vpT}.y, l(-0.420000)\\n",
            "mad_sat ${vpT}.y, -|${vpT}.y|, l(3.300000), l(1.000000)\\n",
            "eq ${vpT}.z, ${vpP}.x, %s.x\\n" % c, "and ${vpT}.y, ${vpT}.z, ${vpT}.y\\n",
            f"mul {out}, {out}, ${{vpT}}.y\\n"]


REPLACE_LIGHT = (["${pre}${line}", "// voxpilot-light\\n",
                  "lt ${vpT}.x, v2.z, l(2.600000)\\n", "and ${vpP}.w, ${vpT}.x, l(1.000000)\\n"] +
                 _matrix_code("${c}", "${vpC}") +
                 ["add ${vpC}.xyz, ${vpC}.xyzx, -${c}.xyzx\\n", "mad ${c}.xyz, ${vpP}.wwww, ${vpC}.xyzx, ${c}.xyzx\\n"])
# Cockpit pieces EDHM recolors by texture rather than by shader (its [TextureOverride] filter_index list). The
# side panels' main lines are emissive geometry in the cockpit's G-buffer pass: the emissive output (o3) of
# those flat-HUD-declared shaders goes through the matrix only while the side panel's own line texture
# (EDHM's filter 214) is bound in t2. The group's command list puts that texture's filter into x16.
TEX = 16
TEX_FILTERS = {"7dc8b228": 214}        # texture hash (as EDHM lists it) -> filter_index
PATTERN_PANEL_LINES = (HUD_ANCHOR + r"(?P<pre>[\s\S]*?)mul o3\.xyz, " + SRC + r", cb1\[90\]\.yyyy\n"
                       r"(?!// voxpilot-panel)")
REPLACE_PANEL_LINES = (["${dcl}${pre}", "mul ${vpC}.xyz, ${src}, cb1[90].yyyy\\n", "// voxpilot-hud (panel lines)\\n",
                        "mov o3.xyz, ${vpC}.xyzx\\n",
                        "ld_indexable(texture1d)(float,float,float,float) ${vpP}.w, l(%d, 0, 0, 0), t120.xxxx\\n" % TEX,
                        "eq ${vpP}.w, ${vpP}.w, l(214.000000)\\n", "if_nz ${vpP}.w\\n"] +
                       _matrix_code("${vpC}", "o3") + ["endif\\n"])
GROUP_COMMANDS = {"VoxPilotHudPanelLines": [f"x{TEX} = ps-t2", f"post x{TEX} = 0"]}
HUD_GROUPS = (("VoxPilotHud1", PATTERN_REG, REPLACE_REG), ("VoxPilotHud2", PATTERN_REG, REPLACE_REG),
              ("VoxPilotHud3", PATTERN_REG, REPLACE_REG),
              ("VoxPilotHudHolo1", PATTERN_SHARED_REG, REPLACE_SHARED_REG),
              ("VoxPilotHudHolo2", PATTERN_SHARED_REG, REPLACE_SHARED_REG),
              ("VoxPilotHudHoloOut", PATTERN_SHARED_OUT, REPLACE_SHARED_OUT),
              ("VoxPilotHudLight", PATTERN_LIGHT, REPLACE_LIGHT),
              ("VoxPilotHudOut", PATTERN_OUT, REPLACE_OUT),
              ("VoxPilotHudPanelLines", PATTERN_PANEL_LINES, REPLACE_PANEL_LINES),
              ("VoxPilotHudYzw1", PATTERN_YZW, REPLACE_YZW), ("VoxPilotHudYzw2", PATTERN_YZW, REPLACE_YZW))

# ---- panels and menus (starport services, ship panels, galaxy map...) -----------------------------------
# Elite's 2D UI is drawn by a small family of shaders that all end the same way: the source color (a flat
# fill, text, or a picture's pixels, picked by feature flags in cb2[2]) times a tint (v1) plus an offset (v2):
#     mad rC.xyzw, rC.xyzw, v1.xyzw, v2.xyzw
# Right after that line the color goes through the theme matrix, by an amount that keeps pictures as they
# are: flat fills, text and lines are recolored fully; a picture (a portrait, a photo) only if it's tinted
# with a HUD color (a white icon tinted orange), never when its tint is neutral (white/gray). The amount is
# also multiplied by x13 in d3dx.ini, so panels can be switched on and off live. Each pattern is anchored on
# the flags line that identifies that shader's family.
PANELS = 13                                          # IniParams x13: 1 = recolor panels and menus, 0 = don't
ACCENT = 14                                          # IniParams x14, y14, z14: the theme's accent color (menu text)
_CX = r"(?P<cx>mad (?P<c>r\d+)\.xyzw, r\d+\.xyzw, v1\.xyzw, v2\.xyzw\n)(?!// voxpilot-ui)"
_ZERO4 = r"l\(0\.000000, 0\.000000, 0\.000000, 0\.000000\)"
# the main UI shader: source = lerp(fill color v3, picture, flag4 · v0.z), or the picture alone (no flags
# 4/64), or white (flag 1). How much of the color is the picture is worked out again at the tint line from
# the flags in cb2[2] and v0.z, so it doesn't depend on how Elite's code around it is compiled.
PATTERN_UI_MAIN = r"(?P<pre>and r\d+\.xyzw, cb2\[2\]\.xxxx, l\(4, 64, 68, 1\)\n[\s\S]*?)" + _CX
# text and vector shapes: the color is always the fill color (only the glyph's alpha comes from a texture)
PATTERN_UI_TEXT = r"(?P<pre>and r\d+\.xyzw, cb2\[2\]\.xxxx, l\(64, 68, 1, 128\)\n[\s\S]*?)" + _CX
# two-texture fills (gradients, pictures): the color is the textures', unless flag 1 makes it white
PATTERN_UI_FILL = (r"(?P<pre>and (?P<f>r\d+)\.xyzw, cb2\[2\]\.xxxx, l\(1, 128, 0x00010000, 0x00020000\)\n"
                   r"[\s\S]*?)" + _CX)


def _ui_recolour(keep_lines: list | None, accent: bool = False) -> list[str]:
    """Asm run on the tinted color ${c}: amount = x13 · max(not-a-picture, tint is a HUD color, the pixel
    itself is strong HUD orange), then
    ${c}.rgb = lerp(${c}.rgb, new, amount), where new = matrix · color, or for text in Elite's orange
    (`accent`) the theme's accent color at the text's brightness. `keep_lines` set ${vpP}.y = how much of
    the color is NOT a picture (None: always 1)."""
    ld = "ld_indexable(texture1d)(float,float,float,float) ${vpA}.xyz, l(%d, 0, 0, 0), t120.xyzw\\n"
    code = ["// voxpilot-ui\\n"]
    if keep_lines is None:
        code += ["mov ${vpT}.x, l(1.000000)\\n"]
    else:
        code += list(keep_lines) + [
            # how colored the tint is: (max - min) / max of v1.rgb, 0.15 -> 0, 0.35 -> 1
            "max ${vpT}.x, v1.y, v1.x\\n", "max ${vpT}.x, ${vpT}.x, v1.z\\n",
            "min ${vpT}.y, v1.y, v1.x\\n", "min ${vpT}.y, ${vpT}.y, v1.z\\n",
            "add ${vpT}.y, ${vpT}.x, -${vpT}.y\\n", "max ${vpT}.x, ${vpT}.x, l(0.000100)\\n",
            "div ${vpT}.x, ${vpT}.y, ${vpT}.x\\n",
            "mad_sat ${vpT}.x, ${vpT}.x, l(5.000000), l(-0.750000)\\n",
            "max ${vpT}.x, ${vpT}.x, ${vpP}.y\\n"]
        # pictures that are themselves drawn in strong HUD orange (icons, the ship image): those pixels too.
        # Photos and portraits aren't that saturated (skin, rooms), so they keep their colors.
        code += _orangeness("${c}", sat=(0.7, 0.9)) + ["max ${vpT}.x, ${vpT}.x, ${vpP}.w\\n"]
    code += ["ld_indexable(texture1d)(float,float,float,float) ${vpA}.x, l(%d, 0, 0, 0), t120.xyzw\\n" % PANELS,
             "mul ${vpT}.x, ${vpT}.x, ${vpA}.x\\n",
             ld % ROWS[0], "mul ${vpB}.xyz, ${vpA}.xyzx, ${c}.xxxx\\n",
             ld % ROWS[1], "mad ${vpB}.xyz, ${vpA}.xyzx, ${c}.yyyy, ${vpB}.xyzx\\n",
             ld % ROWS[2], "mad ${vpB}.xyz, ${vpA}.xyzx, ${c}.zzzz, ${vpB}.xyzx\\n"]
    if accent:
        code += [
            # how "Elite orange" the text is: red the brightest, saturated, green between (~0.42 of the way)
            "max ${vpP}.x, ${c}.y, ${c}.x\\n", "max ${vpP}.x, ${vpP}.x, ${c}.z\\n",          # max
            "min ${vpP}.y, ${c}.y, ${c}.x\\n", "min ${vpP}.y, ${vpP}.y, ${c}.z\\n",          # min
            "add ${vpP}.z, ${vpP}.x, -${vpP}.y\\n",                                           # chroma
            "max ${vpP}.w, ${vpP}.x, l(0.000100)\\n", "div ${vpP}.w, ${vpP}.z, ${vpP}.w\\n",    # saturation
            "mad_sat ${vpP}.w, ${vpP}.w, l(4.000000), l(-1.600000)\\n",                       # 0.4 -> 0, 0.65 -> 1
            "add ${vpT}.y, ${c}.y, -${vpP}.y\\n", "max ${vpT}.z, ${vpP}.z, l(0.000100)\\n",
            "div ${vpT}.y, ${vpT}.y, ${vpT}.z\\n",                                            # (g - min) / chroma
            "add ${vpT}.y, ${vpT}.y, l(-0.420000)\\n",
            "mad_sat ${vpT}.y, -|${vpT}.y|, l(3.300000), l(1.000000)\\n",                     # 1 at 0.42, 0 at +-0.3
            "eq ${vpT}.z, ${vpP}.x, ${c}.x\\n", "and ${vpT}.y, ${vpT}.z, ${vpT}.y\\n",       # red is the brightest
            "mul ${vpP}.w, ${vpP}.w, ${vpT}.y\\n",                                            # orangeness
            ld % ACCENT, "mul ${vpA}.xyz, ${vpA}.xyzx, ${vpP}.xxxx\\n",                       # accent, same brightness
            "add ${vpA}.xyz, ${vpA}.xyzx, -${vpB}.xyzx\\n",
            "mad ${vpB}.xyz, ${vpP}.wwww, ${vpA}.xyzx, ${vpB}.xyzx\\n"]
    code += ["add ${vpB}.xyz, ${vpB}.xyzx, -${c}.xyzx\\n",
             "mad ${c}.xyz, ${vpT}.xxxx, ${vpB}.xyzx, ${c}.xyzx\\n"]
    return code


REPLACE_UI_MAIN = ["${pre}${cx}"] + _ui_recolour([
    # p = flag1 ? 0 : (flags 4/64 ? (flag4 ? v0.z : 0) : 1), from cb2[2] and v0.z; vpP.y = 1 - p
    "and ${vpP}.xyz, cb2[2].xxxx, l(4, 68, 1, 0)\\n",
    "ine ${vpP}.xyz, ${vpP}.xyzx, l(0, 0, 0, 0)\\n",
    "movc ${vpT}.y, ${vpP}.x, v0.z, l(0.000000)\\n",
    "movc ${vpT}.y, ${vpP}.y, ${vpT}.y, l(1.000000)\\n",
    "movc ${vpT}.y, ${vpP}.z, l(0.000000), ${vpT}.y\\n",
    "add ${vpP}.y, -${vpT}.y, l(1.000000)\\n"])
REPLACE_UI_TEXT = ["${pre}${cx}"] + _ui_recolour(None, accent=True)
REPLACE_UI_FILL = (["${pre}${cx}"] +
                   _ui_recolour(["movc ${vpP}.y, ${f}.x, l(1.000000), l(0.000000)\\n"]))
# flat shapes (panel backgrounds, highlight bars, lines): one color, from the tint (flag 1) or the vertex
# color, with tint v0 and offset v1. Never a picture, so all of it takes the theme.
PATTERN_UI_FLAT = (r"(?P<pre>and r\d+\.xyzw, cb2\[2\]\.xxxx, l\(1, 128, 0x00010000, 0x00020000\)\n[\s\S]*?)"
                   r"(?P<cx>mad (?P<c>r\d+)\.xyzw, r\d+\.xyzw, v0\.xyzw, v1\.xyzw\n)(?!// voxpilot-ui)")
REPLACE_UI_FLAT = ["${pre}${cx}"] + _ui_recolour(None)
# Not patched (1.20.1): some of its shapes are layers Elite tints again when it puts a window together, so
# recoloring them here and again there left the window's main color almost black.
UI_GROUPS = (("VoxPilotUiFill", PATTERN_UI_FILL, REPLACE_UI_FILL),
             ("VoxPilotUiMain", PATTERN_UI_MAIN, REPLACE_UI_MAIN),
             ("VoxPilotUiText", PATTERN_UI_TEXT, REPLACE_UI_TEXT))
REGEX_GROUPS = HUD_GROUPS + UI_GROUPS
# Parts of the mod, which can be switched off one by one (Troubleshoot on the mod tab) to find the cause if
# something in the game looks wrong. Switching a part off removes its patterns, so 3DMigoto leaves those shaders
# exactly as the game made them.
PARTS = {"hud": "The HUD", "holo": "Holograms", "panels": "Panels and menus"}


def group_part(name: str) -> str:
    return "holo" if "Holo" in name else "panels" if name.startswith("VoxPilotUi") else "hud"


def parts_on(parts) -> set:
    return set(PARTS) if parts is None else {p for p in parts if p in PARTS}
_TEMP_REGS = {"vpA": "r900", "vpB": "r901", "vpC": "r902", "vpP": "r903", "vpT": "r904"}


def group_temps(rep) -> str:
    """The temporary registers a replacement uses, for its [ShaderRegex] temps= line."""
    return " ".join(t for t in _TEMP_REGS if "${" + t + "}" in "".join(rep))


def patch_groups(asm: str) -> tuple[str, list]:
    """What 3DMigoto will do to one shader's asm (same patterns, run with Python's regex):
    (new asm, names of the groups that patched it)."""
    hit = []
    for name, pat, rep in REGEX_GROUPS:
        rx = re.compile(pat, re.I | re.M)
        repl = "".join(rep).replace("\\n", "\n")
        repl = re.sub(r"\$\{(vp[A-Z])\}", lambda m: _TEMP_REGS[m.group(1)], repl)
        repl = re.sub(r"\$\{(\w+)\}", r"\\g<\1>", repl)
        new, k = rx.subn(repl, asm, count=1)
        if k:
            asm = new
            hit.append(name)
    return asm, hit


def patch_preview(asm: str) -> tuple[str, int]:
    """(new asm, number of places patched)."""
    new, hit = patch_groups(asm)
    return new, len(hit)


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


# the live mod hooks DirectX 11 in Windows; Proton (Steam Deck) draws Elite through Vulkan, so it's Windows only
SUPPORTED = sys.platform == "win32"


def use_mod(data: dict) -> Path | None:
    """The game folder to color live, or None to use the Classic method: the mod is the chosen method (the
    default) and it's installed. Otherwise VoxPilot falls back to Elite's own color file. Windows only: the mod
    hooks DirectX 11, which Proton (Steam Deck) runs through Vulkan instead."""
    if not SUPPORTED or data.get("method", "mod") != "mod":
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
    with net.urlopen(req, timeout=60) as r:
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


def default_accent(matrix) -> tuple:
    """The accent (menu text) color when you haven't picked one: the theme's main color, lightened, so
    text stands out on the main-colored window. Elite's own orange stays orange."""
    main = tuple(max(0.0, min(1.0, 1.0 * matrix[0][i] + 0.45 * matrix[1][i])) for i in range(3))
    if all(abs(matrix[r][c] - IDENTITY[r][c]) < 1e-6 for r in range(3) for c in range(3)):
        return main
    return tuple(round(0.55 * v + 0.45, 3) for v in main)


def _accent_lines(a) -> list[str]:
    return [f"x{ACCENT} = {_num(a[0])}", f"y{ACCENT} = {_num(a[1])}", f"z{ACCENT} = {_num(a[2])}"]


def _matrix_lines(m) -> list[str]:
    out = []
    for row, vals in zip(ROWS, m):
        out += [f"x{row} = {_num(vals[0])}", f"y{row} = {_num(vals[1])}", f"z{row} = {_num(vals[2])}"]
    return out


def _holo_lines() -> list[str]:
    L = []
    for h, mode in holo_shaders().items():
        L += ["", f"[ShaderOverrideVoxPilotHolo-{h}]", f"hash={h}", f"x{HOLO} = {mode}", f"post x{HOLO} = 0"]
    return L


def learn_holograms(game_dir, hashes) -> list[str]:
    """Remember hologram shaders found by a check and add them to the installed d3dx.ini straight away.
    Returns the newly learned hashes."""
    folder = Path(game_dir) / "ShaderCache"
    known = holo_shaders()
    new = {}
    for h in hashes:
        if h not in known:
            mode = holo_mode(_read(folder / f"{h}-ps.txt"))
            if mode:
                new[h] = mode
    if not new:
        return []
    try:
        learned = json.loads(_read(HOLO_LEARNED) or "{}")
    except ValueError:
        learned = {}
    learned.update(new)
    HOLO_LEARNED.parent.mkdir(parents=True, exist_ok=True)
    _write(HOLO_LEARNED, json.dumps(learned, indent=1))
    ini = Path(game_dir) / "d3dx.ini"
    text = _read(ini)
    if _is_ours(ini) and "[ShaderRegex" in text and not re.search(r"switched off \(Troubleshoot\):.*holograms", text):
        text = re.sub(r"\r?\n\[ShaderOverrideVoxPilotHolo-[0-9a-f]{16}\]\r?\n(?:[^\[\r\n][^\r\n]*\r?\n)*", "\r\n",
                      text)
        i = text.index("[ShaderRegex")
        text = text[:i].rstrip("\r\n") + "\r\n" + "\r\n".join(_holo_lines()) + "\r\n\r\n" + text[i:]
        _write(ini, text)
    return list(new)


def config_text(current, slots: list, checking: bool = False, fade_ms: int = FADE_MS, panels: bool = True,
                accent=None, parts=None) -> str:
    """VoxPilot's whole d3dx.ini. `current` is the matrix shown at start/reload (with `accent`, the menu
    text color); `slots` is up to 10 (name, matrix[, accent]) presets on F13–F22; `panels` recolors panels
    and menus too (starport services etc.)."""
    L = [MARK + f" (3DMigoto {ENGINE_VERSION}). Written by VoxPilot: changes here are replaced.",
         "; Remove it from VoxPilot (Ship HUD color > VoxPilot mod > Uninstall).",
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
         "[Constants]", "; the HUD color matrix: (r, g, b) becomes r*row10 + g*row11 + b*row12"]
    L += _matrix_lines(current)
    L += ["; the accent color: menu text in Elite's orange becomes this"] + \
        _accent_lines(accent or default_accent(current))
    L += ["; panels and menus (starport services, ship panels): 1 = recolor, 0 = leave (pictures never change)",
          f"x{PANELS} = {1 if panels else 0}",
          "; hologram mode: set only while a hologram shader draws (see the [ShaderOverride] sections)",
          f"x{HOLO} = 0"]
    for key, slot in zip(SLOT_KEYS, slots):
        name, m = slot[0], slot[1]
        acc = slot[2] if len(slot) > 2 and slot[2] else default_accent(m)
        L += ["", f"[KeyVoxPilot{key}]", f"; {name}"[:120], f"key=no_modifiers VK_{key}", "type=activate"]
        L += _matrix_lines(m) + _accent_lines(acc)
        if fade_ms:
            L += [f"transition={int(fade_ms)}", "transition_type=cosine"]
    on = parts_on(parts)
    if on != set(PARTS):
        L += ["", "; switched off (Troubleshoot): " + ", ".join(PARTS[p].lower() for p in PARTS if p not in on)]
    if "holo" in on:
        L += _holo_lines()
    if "hud" in on:
        for h, f in TEX_FILTERS.items():
            L += ["", f"[TextureOverrideVoxPilot-{h}]", f"hash = {h}", f"filter_index = {f}"]
    for name, pat, rep in REGEX_GROUPS:
        if group_part(name) not in on:
            continue
        L += ["", f"[ShaderRegex{name}]", "shader_model=ps_5_0", f"temps={group_temps(rep)}"] + \
            GROUP_COMMANDS.get(name, []) + ["", f"[ShaderRegex{name}.Pattern]", pat,
              "", f"[ShaderRegex{name}.Pattern.Replace]"] + rep + \
             ["", f"[ShaderRegex{name}.InsertDeclarations]", "dcl_resource_texture1d (float,float,float,float) t120"]
    return "\r\n".join(L) + "\r\n"


def _write(path: Path, text: str):
    tmp = path.with_name(path.name + ".voxpilot-tmp")
    with open(tmp, "w", encoding="latin-1", newline="") as f:
        f.write(text)
    os.replace(tmp, path)


# ---- install / uninstall --------------------------------------------------------------------------------
def install(game_dir, zip_path: Path | None = None, current=IDENTITY, slots=(), manifest: Path | None = None,
            panels: bool = True, accent=None) -> dict:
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
    _write(g / "d3dx.ini", config_text(current, list(slots), panels=panels, accent=accent))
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
    instant), then `wanted`, then whatever was there before. Returns [(name, matrix, accent)]."""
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
    return [(n, lookup(n), accent_of(data, n, lookup(n))) for n in slots if n]


def accent_of(data: dict, name: str | None, matrix) -> tuple:
    """A theme's accent (menu text) color: the one you picked for it, else a lighter shade of its color."""
    a = (data.get("accents") or {}).get(name or "")
    if isinstance(a, (list, tuple)) and len(a) == 3:
        return tuple(float(v) for v in a)
    return default_accent(matrix)


def apply_theme(data: dict, game_dir, matrix, name: str | None, lookup, checking: bool | None = None,
                accent=None) -> dict:
    """Show a theme live. Returns {"key": key VoxPilot should press (or None), "written": bool}.

    If the theme is already on a preset key and the presets haven't changed, the key alone switches it
    (with a fade, no reload). Otherwise d3dx.ini is rewritten and F24 reloads it. d3dx.ini's starting color
    is always kept as the current theme, so it's also what you see next time Elite starts."""
    g = Path(game_dir)
    if not installed(g):
        raise FileNotFoundError(f"VoxPilot's HUD mod isn't installed in {g}")
    old_text = _read(g / "d3dx.ini")
    if checking is None:
        checking = "export_shaders=1" in old_text
    slots = plan_slots(data, name, lookup)
    data["mod_slots"] = [sl[0] for sl in slots]
    fade = int(data.get("mod_fade_ms", FADE_MS))
    if accent is None:
        accent = accent_of(data, name, matrix) if name else data.get("accent_current") or default_accent(matrix)
    text = config_text(matrix, slots, checking=checking, fade_ms=fade, panels=bool(data.get("mod_panels", True)),
                       accent=tuple(accent), parts=data.get("mod_parts"))
    same_presets = _presets(text) == _presets(old_text)
    written = text != old_text
    if written:
        _write(g / "d3dx.ini", text)
    names = [sl[0] for sl in slots]
    if name in names and same_presets:
        key = SLOT_KEYS[names.index(name)]
    else:
        key = RELOAD_KEY if written else None
    return {"key": key, "written": written}


def _presets(text: str) -> str:
    """Everything except the starting colors in [Constants] (changing those alone needs no reload: a preset
    key switches them). The presets' own colors and other settings, such as the panels switch, do."""
    rows = "|".join(str(r) for r in ROWS + (ACCENT,))
    m = re.search(r"\[Constants\][\s\S]*?(?=\r?\n\[|\Z)", text)
    if not m:
        return text
    block = re.sub(r"^[xyz](?:%s) = .*$" % rows, "", m.group(0), flags=re.M)
    return text[:m.start()] + block + text[m.end():]


def read_current(game_dir):
    """The starting color in d3dx.ini (what the HUD shows after a start or reload)."""
    return read_current_text(_read(Path(game_dir) / "d3dx.ini"))


def read_current_text(text: str):
    vals = {}
    for m in re.finditer(r"^([xyz])(\d+) = (-?[\d.]+)", text, re.M):
        vals.setdefault(m.group(1) + m.group(2), float(m.group(3)))
    try:
        return tuple(tuple(vals[f"{c}{r}"] for c in "xyz") for r in ROWS)
    except KeyError:
        return None


_reload_lock = threading.Lock()


# ---- shader check ---------------------------------------------------------------------------------------
# Exporting shaders slows the game down (every shader is written to disk as it loads), so a check only runs
# for one game session: when Elite closes, VoxPilot saves the results and turns the export off.
CHECK_REPORT = DATA_DIR / "hudmod" / "shader-check.txt"
CHECK_SUMMARY = DATA_DIR / "hudmod" / "shader-check.json"
CHECK_KEEP = DATA_DIR / "hudmod" / "check-shaders"
_UI_TINT = re.compile(r"mad r\d+\.xyzw, r\d+\.xyzw, v\d\.xyzw, v\d\.xyzw")   # 2D UI: color * tint + offset      # copies of the hologram candidates, kept after a check
_SHARED_RE = re.compile(r"dcl_constantbuffer CB1\[(?:9[2-9]|[1-9]\d\d+)\]", re.I)


def light_candidates(game_dir) -> list[str]:
    """Hashes of exported shaders that could be the cockpit's ambient (cabin) lighting: a lighting pass with
    a 47-entry material buffer writing a color and a single brightness value (as EDHM's cabin-light shader)."""
    folder = Path(game_dir) / "ShaderCache"
    out = []
    for p in sorted(folder.glob("*-ps.txt")) if folder.is_dir() else []:
        low = _read(p).lower()
        if "dcl_output o1.x\n" in low and re.search(r"dcl_constantbuffer cb2\[4\d\]", low):
            out.append(p.name[:16])
    return out


def holo_candidates(game_dir) -> list[str]:
    """Hashes of exported shaders that could draw a hologram: the big shared 3D shaders that scale their color
    by cb1[90].y (the known hologram shaders all do). Marked * when it's already a known hologram shader."""
    folder = Path(game_dir) / "ShaderCache"
    out = []
    for p in sorted(folder.glob("*-ps.txt")) if folder.is_dir() else []:
        asm = _read(p)
        if _SHARED_RE.search(asm) and "cb1[90].yyyy" in asm.lower():
            out.append(p.name[:16])
    return out


def has_exports(game_dir) -> bool:
    folder = Path(game_dir) / "ShaderCache"
    return folder.is_dir() and next(folder.glob("*-ps.txt"), None) is not None


def save_check(game_dir, res: dict):
    """Keep the check's report and summary in VoxPilot's data (the exported shaders are deleted after).
    Returns the report's path, or None if it couldn't be written."""
    try:
        CHECK_REPORT.parent.mkdir(parents=True, exist_ok=True)
        cands = holo_candidates(game_dir)
        res = dict(res, holo=cands, learned=learn_holograms(game_dir, cands))
        # keep copies of the hologram candidates and of every shader the mod patches (a hundred or so, small):
        # the rest of the export is deleted when the check stops, and these show what the mod touched
        keep = list(dict.fromkeys(cands + light_candidates(game_dir)
                                  + list(res.get("patched", [])) + list(res.get("ui_patched", []))
                                  + list(res.get("missed", [])) + list(res.get("ui_missed", []))))[:600]
        if keep:
            CHECK_KEEP.mkdir(parents=True, exist_ok=True)
            for old in CHECK_KEEP.glob("*-ps.txt"):
                old.unlink()
            for h in keep:
                src = Path(game_dir) / "ShaderCache" / f"{h}-ps.txt"
                if src.is_file():
                    _write(CHECK_KEEP / f"{h}-ps.txt", _read(src))
        _write(CHECK_REPORT, check_report(game_dir, res))
        _write(CHECK_SUMMARY, json.dumps(dict(res, when=time.strftime("%Y-%m-%d %H:%M"))))
        return CHECK_REPORT
    except OSError:
        return None


def last_check() -> dict | None:
    """The summary of the last saved check, or None."""
    try:
        return json.loads(_read(CHECK_SUMMARY)) or None
    except ValueError:
        return None


def finish_check(game_dir) -> dict | None:
    """If a check ran (it's on and shaders were exported), save its results and turn it off.
    Returns the results, or None if there was nothing to finish."""
    g = Path(game_dir) if game_dir else None
    if not (g and installed(g) and status(g)["checking"] and has_exports(g)):
        return None
    res = check_shaders(g)
    save_check(g, res)
    set_checking(g, False)
    return res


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
    """Read the pixel shaders 3DMigoto exported and sort them: HUD and panel/menu shaders the patterns recolor,
    and ones that look like them (same constant buffer / UI flags) but use code they don't know."""
    folder = Path(game_dir) / "ShaderCache"
    res = {"total": 0, "patched": [], "missed": [], "patches": 0, "ui_patched": [], "ui_missed": []}
    for p in sorted(folder.glob("*-ps.txt")) if folder.is_dir() else []:
        asm = _read(p)
        res["total"] += 1
        low = asm.lower()
        hud = bool(_DCL_RE.search(asm)) and "cb1[90]" in low
        ui = "cb2[2].xxxx, l(" in low or bool(_UI_TINT.search(low))
        if not (hud or ui):
            continue
        _new, hit = patch_groups(asm)
        h = p.name[:16]
        if hud:
            n = sum(1 for g in hit if g.startswith("VoxPilotHud"))
            res["patches"] += n
            res["patched" if n else "missed"].append(h)
        if ui:
            res["ui_patched" if any(g.startswith("VoxPilotUi") for g in hit) else "ui_missed"].append(h)
    return res


def check_report(game_dir, res: dict) -> str:
    """A plain-text report of the shader check (kept on this PC) with the code around the color for shaders
    the patterns missed, so the patterns can be extended."""
    g = Path(game_dir)
    lines = [f"VoxPilot HUD mod shader check, {time.strftime('%Y-%m-%d %H:%M')}",
             f"Pixel shaders seen: {res['total']}",
             f"HUD shaders recolored: {len(res['patched'])} ({res['patches']} places)",
             f"HUD-like shaders not recolored: {len(res['missed'])}",
             f"Panel/menu shaders recolored: {len(res.get('ui_patched', []))}",
             f"Panel/menu-like shaders not recolored: {len(res.get('ui_missed', []))}", ""]
    for kind, hashes, marker in (("HUD", res["missed"], "cb1[90]"),
                                 ("panel/menu", res.get("ui_missed", []), "cb2[2].xxxx")):
        for h in hashes:
            asm = _read(g / "ShaderCache" / f"{h}-ps.txt").splitlines()
            hits = [i for i, l in enumerate(asm) if marker in l.lower() or "v1.xyzw, v2.xyzw" in l.lower()]
            lines.append(f"--- {kind} {h}-ps: lines of interest: {len(hits)}")
            for i in hits[:4]:
                lines += asm[max(0, i - 2):i + 3] + ["..."]
            lines.append("")
    holo = res.get("holo", [])
    lines.append(f"Possible hologram shaders: {len(holo)} (copies kept in {CHECK_KEEP})")
    known = holo_shaders()
    lines.append("  " + " ".join(h + ("*" if h in known else "") for h in holo))
    lines.append("  * = a hologram shader the mod recolors" + (f" (new this check: {' '.join(res['learned'])})"
                                                                 if res.get("learned") else ""))
    lines.append("HUD recolored: " + " ".join(res["patched"]))
    lines.append("Panels recolored: " + " ".join(res.get("ui_patched", [])))
    return "\n".join(lines)


# ---- pressing the mod's keys ----------------------------------------------------------------------------
# A settings reload (F24) makes 3DMigoto re-read d3dx.ini and look up every shader in its cache again, which
# costs a short hitch in game. Reloads asked for close together (several settings changed in a row) are
# merged into one, sent RELOAD_GAP seconds after the last; it reads the newest d3dx.ini anyway.
RELOAD_GAP = 1.5
_reload = {"last": 0.0, "queued": False}


def press(key: str | None, kb=None):
    """Press one of the mod's keys (F13–F24) in the background, the way voice commands press keys.
    3DMigoto reads them even while VoxPilot's window has focus (check_foreground_window=0)."""
    if not key:
        return
    import threading
    from . import keys

    delay = 0.0
    if key == RELOAD_KEY:
        with _reload_lock:
            if _reload["queued"]:
                return                              # one is already on its way
            now = time.monotonic()
            delay = max(0.0, _reload["last"] + RELOAD_GAP - now)
            _reload["last"] = now + delay
            _reload["queued"] = delay > 0

    def go():
        if delay:
            time.sleep(delay)
            with _reload_lock:
                _reload["queued"] = False
        try:
            (kb or keys.KeyboardBackend()).press(key, [], 120)
        except Exception:
            pass
    threading.Thread(target=go, daemon=True, name="hudmod-key").start()
