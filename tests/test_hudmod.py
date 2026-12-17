"""VoxPilot's own HUD mod: config, shader patterns, install/uninstall, instant theme keys, shader check."""
import io
import os
import json
import re
import zipfile
from pathlib import Path

import pytest

from voxpilot import hudcolor as hc
from voxpilot import hudmod as hm
from voxpilot import keys

ROOT = Path(__file__).resolve().parents[1]

# A made-up pixel shader in the shape of Elite's HUD shaders (constant buffer 1 with 91 entries, HUD colour
# scaled by cb1[90].y): two places in an if/else, so both must be patched.
HUD_PS = """ps_5_0
dcl_globalFlags refactoringAllowed
dcl_constantbuffer CB1[91], immediateIndexed
dcl_constantbuffer CB2[13], immediateIndexed
dcl_input_ps linear v0.xyzw
dcl_output o0.xyzw
dcl_temps 2
if_nz cb2[1].x
  mul r0.xyz, v0.xyzx, cb2[3].xyzx
  mul r0.xyz, r0.xyzx, cb1[90].yyyy
else
  mul r1.xyz, -r0.zxyz, cb1[90].yyyy
  mov r0.xyz, r1.xyzx
endif
mov o0.xyz, r0.xyzx
mov o0.w, l(1.000000)
ret
"""
OUT_PS = """ps_5_0
dcl_constantbuffer CB1[91], immediateIndexed
dcl_input_ps linear v1.xyzw
dcl_output o0.xyzw
dcl_temps 1
mul o0.xyz, v1.xyzx, cb1[90].yyyy
mov o0.w, v1.w
ret
"""
YZW_PS = """ps_5_0
dcl_constantbuffer CB1[91], immediateIndexed
dcl_temps 2
mul r0.yzw, r0.yyzw, cb1[90].yyyy
and r0.xyz, r0.yzwy, r0.xxxx
ret
"""
WORLD_PS = """ps_5_0
dcl_constantbuffer CB0[12], immediateIndexed
dcl_temps 1
mul r0.xyz, r0.xyzx, cb0[3].yyyy
ret
"""



@pytest.fixture(autouse=True)
def _windows_mod(monkeypatch):
    """These test the live mod's Windows logic, whatever machine runs them."""
    monkeypatch.setattr(hm, "SUPPORTED", True)

def dll(machine=0x8664) -> bytes:
    b = bytearray(0x200)
    b[:2] = b"MZ"
    b[0x3C:0x40] = (0x80).to_bytes(4, "little")
    b[0x80:0x84] = b"PE\0\0"
    b[0x84:0x86] = machine.to_bytes(2, "little")
    return bytes(b)


def engine_zip(tmp_path, machine=0x8664, with_x64=True) -> Path:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("x32/d3d11.dll", dll(0x14C))
        if with_x64:
            z.writestr("x64/d3d11.dll", dll(machine))
            z.writestr("x64/d3dcompiler_46.dll", dll(machine))
        z.writestr("x64/d3dx.ini", "; 3DMigoto's own template")
    p = tmp_path / "3Dmigoto.zip"
    p.write_bytes(buf.getvalue())
    return p


def make_game(tmp_path) -> Path:
    g = tmp_path / "Products" / "elite-dangerous-odyssey-64"
    g.mkdir(parents=True)
    (g / "EliteDangerous64.exe").write_bytes(b"exe")
    return g


def test_patterns_patch_hud_shaders_only():
    new, n = hm.patch_preview(HUD_PS)
    assert n == 2 and new.count("// voxpilot-hud") == 2
    # each colour is run through rows 10-12 of the settings, right after Elite's HUD scale
    assert re.search(r"mul r0\.xyz, r0\.xyzx, cb1\[90\]\.yyyy\n// voxpilot-hud\nld_indexable\(texture1d\)"
                     r"\(float,float,float,float\) r900\.xyz, l\(10, 0, 0, 0\), t120\.xyzw\n", new)
    assert "max r1.xyz, r901.xyzx, l(0.000000, 0.000000, 0.000000, 0.000000)" in new
    assert hm.patch_preview(new)[1] == 0                       # never patched twice
    out, n = hm.patch_preview(OUT_PS)
    assert n == 1 and "mul r902.xyz, v1.xyzx, cb1[90].yyyy" in out and "max o0.xyz, r901.xyzx" in out
    assert "mul o0.xyz, v1.xyzx" not in out
    yzw, n = hm.patch_preview(YZW_PS)
    assert n == 1 and "mul r901.xyz, r900.xyzx, r0.yyyy" in yzw and "max r0.yzw, r901.xxyz" in yzw
    assert hm.patch_preview(WORLD_PS) == (WORLD_PS, 0)


def test_config_is_lean_and_parseable():
    slots = [("Ice blue", hc.PRESETS["Ice blue"]), ("Gold", hc.PRESETS["Gold"])]
    text = hm.config_text(hc.PRESETS["Crimson"], slots)
    lines = text.split("\r\n")
    assert lines[0].startswith(hm.MARK)
    for must in ("calls=0", "debug=0", "hunting=0", "export_shaders=0", "dump_usage=0", "cache_shaders=1",
                 "check_foreground_window=0", "stereo_params=-1", "ini_params=120", "show_warnings=0", "x13 = 1",
                 "reload_config=no_modifiers VK_F24", "[KeyVoxPilotF13]", "key=no_modifiers VK_F14",
                 "transition=500", "transition_type=cosine", "shader_model=ps_5_0",
                 "dcl_resource_texture1d (float,float,float,float) t120"):
        assert must in lines, must
    assert "[KeyVoxPilotF15]" not in text
    assert hm.read_current_text(text) == hc.PRESETS["Crimson"]
    # pattern and replacement lines must not look like ini sections or comments, and every replacement line
    # ends in an explicit newline (3DMigoto joins the lines of these sections)
    section = None
    for line in lines:
        if re.match(r"^\[[^\]]+\]$", line):
            section = line
            continue
        if section and ".Pattern" in section and line:
            assert not line.startswith((";", "[")), line
            if section.endswith(".Replace]"):
                assert line.endswith(("\\n", "${pre}", "${line}", "${cx}", "${a}")), line
    groups = re.findall(r"^\[ShaderRegex(\w+)\]\r?$", text, re.M)
    assert groups == sorted(groups) and len(groups) == len(hm.REGEX_GROUPS)
    assert "transition" not in hm.config_text(hc.IDENTITY, slots, fade_ms=0)
    assert "export_shaders=1" in hm.config_text(hc.IDENTITY, [], checking=True)


def test_engine_zip_checks(tmp_path):
    files = hm.engine_files(engine_zip(tmp_path).read_bytes())
    assert set(files) == {"d3d11.dll", "d3dcompiler_46.dll"} and files["d3d11.dll"] == dll()
    with pytest.raises(ValueError):
        hm.engine_files(engine_zip(tmp_path, machine=0x14C).read_bytes())     # 32-bit only
    with pytest.raises(ValueError):
        hm.engine_files(engine_zip(tmp_path, with_x64=False).read_bytes())


def test_download_checks_before_keeping(tmp_path, monkeypatch):
    good = engine_zip(tmp_path).read_bytes()

    class Resp(io.BytesIO):
        headers = {"Content-Length": str(len(good))}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass
    seen = []
    monkeypatch.setattr(hm.urllib.request, "urlopen",
                        lambda req, timeout=0, **k: seen.append(req.full_url) or Resp(good))
    dest = hm.download_engine(tmp_path / "dl" / "engine.zip")
    assert dest.read_bytes() == good and seen == [hm.ENGINE_URL]
    assert hm.ENGINE_URL.startswith("https://github.com/bo3b/3Dmigoto/releases/download/")
    monkeypatch.setattr(hm.urllib.request, "urlopen", lambda req, timeout=0, **k: Resp(b"not a zip"))
    with pytest.raises(Exception):
        hm.download_engine(tmp_path / "dl" / "bad.zip")
    assert not (tmp_path / "dl" / "bad.zip").exists()


def test_install_uninstall_and_other_mods(tmp_path):
    g = make_game(tmp_path)
    mf = tmp_path / "installed.json"
    z = engine_zip(tmp_path)
    (g / "keep-me.txt").write_text("game file")
    hm.install(g, z, current=hc.PRESETS["Gold"], manifest=mf)
    assert hm.installed(g) and hm.read_current(g) == hc.PRESETS["Gold"]
    assert (g / "d3d11.dll").read_bytes() == dll() and json.loads(mf.read_text())["dirs"]
    (g / "ShaderCache").mkdir()
    (g / "ShaderCache" / "abc-ps_replace.bin").write_bytes(b"cache")
    removed = hm.uninstall(g, manifest=mf)
    assert set(removed) >= {"d3d11.dll", "d3dcompiler_46.dll", "d3dx.ini", "ShaderCache\\"}
    assert sorted(p.name for p in g.iterdir()) == ["EliteDangerous64.exe", "keep-me.txt"]
    # a file you replaced since is left alone
    hm.install(g, z, manifest=mf)
    (g / "d3d11.dll").write_bytes(b"someone else's dll")
    hm.uninstall(g, manifest=mf)
    assert (g / "d3d11.dll").read_bytes() == b"someone else's dll"
    # never overwrites another mod
    (g / "d3dx.ini").write_text("; EDHM's settings")
    (g / "EDHM-ini").mkdir()
    assert hm.other_mod(g) == "EDHM"
    with pytest.raises(FileExistsError):
        hm.install(g, z, manifest=mf)
    assert (g / "d3dx.ini").read_text() == "; EDHM's settings"


def test_instant_theme_keys(tmp_path):
    g = make_game(tmp_path)
    hm.install(g, engine_zip(tmp_path), manifest=tmp_path / "m.json")
    lookup = lambda n: hc.PRESETS.get(n)
    data = {"ships": {"7:krait": "Ice blue", "3:cobra": "Gold"}}
    r = hm.apply_theme(data, g, hc.PRESETS["Ice blue"], "Ice blue", lookup)
    assert r == {"key": "F24", "written": True}            # presets were new: one settings reload
    assert data["mod_slots"][:2] == ["Ice blue", "Gold"]
    # switching between ships' themes is a preset key: no reload, d3dx.ini keeps the current theme for next start
    r = hm.apply_theme(data, g, hc.PRESETS["Gold"], "Gold", lookup)
    assert r["key"] == "F14" and hm.read_current(g) == hc.PRESETS["Gold"]
    assert hm.apply_theme(data, g, hc.PRESETS["Gold"], "Gold", lookup) == {"key": "F14", "written": False}
    # a theme no ship uses gets a free preset (reload once), ships' themes keep their keys
    r = hm.apply_theme(data, g, hc.PRESETS["Dark purple"], "Dark purple", lookup)
    assert r["key"] == "F24" and data["mod_slots"][:3] == ["Ice blue", "Gold", "Dark purple"]
    # custom colours: written and reloaded
    r = hm.apply_theme(data, g, ((0.2, 0.3, 0.4),) * 3, None, lookup)
    assert r["key"] == "F24" and hm.read_current(g)[0] == (0.2, 0.3, 0.4)
    # more than 10 ship themes: the first 10 get keys
    data = {"ships": {f"{i}:s": n for i, n in enumerate(list(hc.PRESETS)[:12])}}
    slots = hm.plan_slots(data, None, lookup)
    assert len(slots) == len(hm.SLOT_KEYS) == 10


def test_shader_check(tmp_path):
    g = make_game(tmp_path)
    hm.install(g, engine_zip(tmp_path), manifest=tmp_path / "m.json")
    assert hm.set_checking(g, True) and hm.status(g)["checking"]
    cache = g / "ShaderCache"
    cache.mkdir(exist_ok=True)
    (cache / "aaaaaaaaaaaaaaaa-ps.txt").write_text(HUD_PS)
    (cache / "bbbbbbbbbbbbbbbb-ps.txt").write_text(WORLD_PS)
    odd = HUD_PS.replace("cb1[90].yyyy", "cb1[90].xxxx")
    (cache / "cccccccccccccccc-ps.txt").write_text(odd)
    (cache / "dddddddddddddddd-ps_replace.bin").write_bytes(b"cache")
    res = hm.check_shaders(g)
    assert res["total"] == 3 and res["patched"] == ["aaaaaaaaaaaaaaaa"] and res["patches"] == 2
    assert res["missed"] == ["cccccccccccccccc"]
    rep = hm.check_report(g, res)
    assert "HUD shaders recolored: 1" in rep and "cb1[90].xxxx" in rep
    hm.set_checking(g, False)
    assert not hm.status(g)["checking"] and not list(cache.glob("*.txt")) and list(cache.glob("*.bin"))


def test_method_falls_back_to_classic(tmp_path):
    g = make_game(tmp_path)
    assert hm.use_mod({"game_dir": str(g)}) is None              # not installed yet
    hm.install(g, engine_zip(tmp_path), manifest=tmp_path / "m.json")
    assert hm.use_mod({"game_dir": str(g)}) == g
    assert hm.use_mod({"game_dir": str(g), "method": "classic"}) is None


def test_keys_and_safety():
    assert keys.SCAN["F13"] == (0x64, False) and keys.SCAN["F24"] == (0x76, False) and keys.VK["F24"] == 0x87
    assert all(k in keys.SCAN for k in hm.SLOT_KEYS + (hm.RELOAD_KEY,))
    src = (ROOT / "voxpilot" / "hudmod.py").read_text(encoding="utf-8")
    # one download only, from 3DMigoto's official GitHub release; no EDHM files or copies of game shaders
    assert src.count("urlopen(") == 1 and "EDHM-ini/" not in src and "ShaderFixes/" not in src


def test_move_edhm_aside_and_back(tmp_path):
    g = make_game(tmp_path)
    for f in ("d3d11.dll", "d3dcompiler_47.dll", "EDHM-Uninstall.bat"):
        (g / f).write_bytes(b"edhm " + f.encode())
    (g / "d3dx.ini").write_text("; EDHM's settings")
    (g / "EDHM-ini").mkdir()
    (g / "EDHM-ini" / "Startup-Profile.ini").write_text("[Constants]")
    (g / "ShaderFixes").mkdir()
    (g / "ShaderFixes" / "abc-ps.txt").write_text("edhm shader")
    before = {p.relative_to(g): p.read_bytes() for p in g.rglob("*") if p.is_file()}
    assert hm.can_set_aside(g)
    aside = hm.set_aside_other(g, root=tmp_path / "aside")
    left = sorted(p.name for p in g.iterdir())
    assert left == ["EliteDangerous64.exe", "d3dcompiler_47.dll"]          # only what isn't EDHM's for sure
    assert (aside / "EDHM-ini" / "Startup-Profile.ini").is_file()
    assert hm.set_aside_folders(g, root=tmp_path / "aside") == [aside]
    hm.install(g, engine_zip(tmp_path), manifest=tmp_path / "m.json")
    with pytest.raises(FileExistsError):
        hm.restore_set_aside(g, aside)                                   # not while VoxPilot's mod is in
    hm.uninstall(g, manifest=tmp_path / "m.json")
    hm.restore_set_aside(g, aside)
    assert {p.relative_to(g): p.read_bytes() for p in g.rglob("*") if p.is_file()} == before
    assert not aside.exists()
    # ReShade's d3d11.dll isn't something VoxPilot knows how to move
    (g / "d3dx.ini").unlink()
    (g / "ReShade.ini").write_text("")
    assert hm.other_mod(g) == "ReShade" and not hm.can_set_aside(g)


def test_edhm_ui_folder_links_are_not_followed(tmp_path):
    """EDHM-UI links EDHM-ini and ShaderFixes into the game folder (junctions to its own data folder). Moving
    EDHM aside must remove only the links, never what they point to, and restore must recreate them."""
    g = make_game(tmp_path)
    data = tmp_path / "EDHM_UI" / "ODYSS" / "EDHM"
    for d in ("EDHM-Ini", "ShaderFixes"):
        (data / d).mkdir(parents=True)
        (data / d / "keep.ini").write_text("EDHM-UI's data")
    (g / "EDHM-ini").symlink_to(data / "EDHM-Ini", target_is_directory=True)
    (g / "ShaderFixes").symlink_to(data / "ShaderFixes", target_is_directory=True)
    (g / "d3d11.dll").write_bytes(b"edhm dll")
    (g / "d3dx.ini").write_text("; EDHM")
    aside = hm.set_aside_other(g, root=tmp_path / "aside")
    assert not (g / "EDHM-ini").exists() and not (g / "ShaderFixes").exists()
    assert (data / "EDHM-Ini" / "keep.ini").read_text() == "EDHM-UI's data"          # untouched
    assert json.loads((aside / "links.json").read_text())["EDHM-ini"]["dir"] == str(data / "EDHM-Ini")
    hm.install(g, engine_zip(tmp_path), manifest=tmp_path / "m.json")
    (g / "ShaderFixes").mkdir()                       # 3DMigoto may make its own
    hm.uninstall(g, manifest=tmp_path / "m.json")
    hm.restore_set_aside(g, aside)
    assert os.path.islink(g / "EDHM-ini") and (g / "EDHM-ini" / "keep.ini").read_text() == "EDHM-UI's data"
    assert os.path.islink(g / "ShaderFixes") and (g / "d3dx.ini").read_text() == "; EDHM"
    assert (data / "ShaderFixes" / "keep.ini").is_file()


def test_failed_move_puts_everything_back(tmp_path, monkeypatch):
    g = make_game(tmp_path)
    (g / "d3d11.dll").write_bytes(b"edhm dll")
    (g / "d3dx.ini").write_text("; EDHM")
    (g / "EDHM-ini").mkdir()
    real_move = hm.shutil.move

    def failing_move(src, dst):
        if src.endswith("EDHM-ini"):
            raise PermissionError("A required privilege is not held by the client")
        return real_move(src, dst)
    monkeypatch.setattr(hm.shutil, "move", failing_move)
    with pytest.raises(PermissionError):
        hm.set_aside_other(g, root=tmp_path / "aside")
    assert sorted(p.name for p in g.iterdir()) == ["EDHM-ini", "EliteDangerous64.exe", "d3d11.dll", "d3dx.ini"]
    assert not any((tmp_path / "aside").iterdir())


# Elite's 2D UI shaders (panels, starport services), in their shape: flags in cb2[2] pick the source colour,
# then "mad colour, colour, v1 (tint), v2 (offset)".
UI_MAIN_PS = """ps_5_0
dcl_constantbuffer CB2[3], immediateIndexed
dcl_input_ps linear v0.xyzw
dcl_input_ps linear v1.xyzw
dcl_input_ps linear v2.xyzw
dcl_input_ps linear v3.xyzw
dcl_output o0.xyzw
dcl_temps 4
sample_indexable(texture2d)(float,float,float,float) r0.xyzw, v0.xyxx, t1.xyzw, s0
add r1.xyzw, r0.xyzw, -v3.xyzw
and r2.xyzw, cb2[2].xxxx, l(4, 64, 68, 1)
itof r2.xyzw, r2.xyzw
ne r2.xyzw, l(0.000000, 0.000000, 0.000000, 0.000000), r2.xyzw
and r2.x, r2.x, v0.z
mad r1.xyzw, r2.xxxx, r1.xyzw, v3.xyzw
movc r2.x, r2.y, r0.w, l(1.000000)
mul r1.w, r1.w, r2.x
movc r1.xyzw, r2.zzzz, r1.xyzw, r0.xyzw
movc r1.xyzw, r2.wwww, l(1.000000,1.000000,1.000000,1.000000), r1.xyzw
mad r1.xyzw, r1.xyzw, v1.xyzw, v2.xyzw
max r1.xyzw, r1.xyzw, l(0.000000, 0.000000, 0.000000, 0.000000)
mov o0.xyzw, r1.xyzw
ret
"""
UI_TEXT_PS = """ps_5_0
dcl_constantbuffer CB2[3], immediateIndexed
dcl_temps 2
sample_indexable(texture2d)(float,float,float,float) r0.x, v0.xyxx, t1.wxyz, s0
and r1.xyzw, cb2[2].xxxx, l(64, 68, 1, 128)
mov r0.xyz, v3.xyzx
mad r0.xyzw, r0.xyzw, v1.xyzw, v2.xyzw
mov o0.xyzw, r0.xyzw
ret
"""


def run_ui(asm, tex, v0z, flags, v1, v2=(0, 0, 0, 0), v3=(1, 0.45, 0, 1), matrix=((0, 0, 1), (0, 1, 0), (1, 0, 0)),
           panels=1.0, accent=(0.2, 1.0, 0.4), holo=0, v0=None):
    """A tiny interpreter for the patched shaders: the colour they output for one pixel."""
    import numpy as np
    new, hit = hm.patch_groups(asm)
    assert hit
    R = {}
    ini = {10: (*matrix[0], 0), 11: (*matrix[1], 0), 12: (*matrix[2], 0), 13: (panels, 0, 0, 0),
           14: (*accent, 0), 15: (holo, 0, 0, 0)}
    V = {"v0": (0.5, 0.5, v0z, 1) if v0 is None else v0, "v1": v1, "v2": v2, "v3": v3}
    F = {"cb2[2]": [flags] * 4, "cb1[90]": (0, 1.0, 0, 0), "cb2[46]": (0, 0, 1.0, 0)}

    def comp(x):
        return "xyzw".index(x)

    def src(tok):
        neg = tok.startswith("-")
        tok = tok.lstrip("-")
        if tok.startswith("|"):
            out = np.array([abs(v) for v in src(tok.strip("|"))], dtype=object)
            return -out if neg else out
        if tok.startswith("l("):
            vals = [int(v, 16) if "x" in v else float(v) if "." in v else int(v) for v in tok[2:-1].split(",")]
            vals = (vals * 4)[:4]
            return np.array(vals, dtype=object) * (-1 if neg else 1)
        base, sw = tok.rsplit(".", 1)
        if base in V:
            vec = V[base]
        elif base in F:
            vec = F[base]
        else:
            vec = R.setdefault(base, [0.0] * 4)
        out = np.array([vec[comp(c)] for c in (sw * 4)[:4]], dtype=object)
        return -out if neg else out

    def dst(tok, vals, lanes=None):
        base, mask = tok.split(".")
        reg = R.setdefault(base, [0.0] * 4)
        for i, c in enumerate("xyzw"):
            if c in mask:
                reg[i] = vals[i]

    skip = []                                             # if_nz nesting: True while in a branch not taken
    for line in new.splitlines():
        line = line.strip()
        if not line or line.startswith(("//", "ps_", "dcl_", "ret")):
            continue
        if line == "endif":
            skip.pop()
            continue
        if line == "else":
            skip[-1] = not skip[-1] if not any(skip[:-1]) else True
            continue
        if any(skip):
            if line.startswith("if_"):
                skip.append(True)
            continue
        op, rest = line.split(" ", 1)
        if op == "if_nz":
            skip.append(not src(rest)[0])
            continue
        args = [a.strip() for a in re.split(r",\s*(?![^()]*\))", rest)]
        if op.startswith("sample_indexable"):
            dst(args[0], list(tex) * 1)
        elif op.startswith("ld_indexable"):
            idx = int(args[1][2:].split(",")[0])
            dst(args[0], src_ini(ini, idx, args[2]))
        else:
            a = [src(x) for x in args[1:]]
            f = {"add": lambda: a[0] + a[1], "mul": lambda: a[0] * a[1], "mad": lambda: a[0] * a[1] + a[2],
                 "mad_sat": lambda: np.array([min(max(v, 0), 1) for v in a[0] * a[1] + a[2]], dtype=object),
                 "max": lambda: np.array([max(x, y) for x, y in zip(a[0], a[1])], dtype=object),
                 "min": lambda: np.array([min(x, y) for x, y in zip(a[0], a[1])], dtype=object),
                 "div": lambda: np.array([x / y for x, y in zip(a[0], a[1])], dtype=object),
                 "mov": lambda: a[0],
                 "ubfe": lambda: np.array([0, 0, 0, 0], dtype=object),   # unpacking: not needed by the tests
                 "itof": lambda: np.array([float(int(v)) for v in a[0]], dtype=object),
                 "ne": lambda: np.array([x != y for x, y in zip(a[0], a[1])], dtype=object),
                 "ine": lambda: np.array([int(x) != int(y) for x, y in zip(a[0], a[1])], dtype=object),
                 "eq": lambda: np.array([x == y for x, y in zip(a[0], a[1])], dtype=object),
                 "lt": lambda: np.array([x < y for x, y in zip(a[0], a[1])], dtype=object),
                 "and": lambda: np.array([_and(x, y) for x, y in zip(a[0], a[1])], dtype=object),
                 "or": lambda: np.array([bool(x) or bool(y) for x, y in zip(a[0], a[1])], dtype=object),
                 "movc": lambda: np.array([y if x else z for x, y, z in zip(a[0], a[1], a[2])], dtype=object)}[op]()
            dst(args[0], list(f))
    return tuple(round(float(v), 3) for v in R["o0"][:3])


def _and(x, y):
    """Bitwise and as the shaders use it: a comparison's all-ones mask keeps the other value, or two ints."""
    if isinstance(x, bool) and isinstance(y, bool):
        return x and y
    if isinstance(x, bool) or isinstance(y, bool):
        mask, other = (x, y) if isinstance(x, bool) else (y, x)
        return other if mask else 0
    return int(x) & int(y) if isinstance(x, int) and isinstance(y, int) else 0


def src_ini(ini, idx, tok):
    sw = tok.split(".")[1]
    vec = ini.get(idx, (0, 0, 0, 0))
    return [vec["xyzw".index(c)] for c in sw]


def test_panel_shaders_recolour_ui_but_not_pictures():
    pytest.importorskip("numpy")
    for asm in (UI_MAIN_PS, UI_TEXT_PS):
        new, hit = hm.patch_groups(asm)
        assert len(hit) == 1 and hit[0].startswith("VoxPilotUi") and "// voxpilot-ui" in new
        assert hm.patch_groups(new)[1] == []                         # never twice
    orange = (1.0, 0.45, 0.0, 1)
    swapped = (0.0, 0.45, 1.0)                                       # the test matrix swaps red and blue
    # flat orange fill (flags 64: fill colour, texture alpha mask): recoloured
    assert run_ui(UI_MAIN_PS, (1, 1, 1, 1), 0.0, 64, (1, 1, 1, 1), v3=orange) == swapped
    # a portrait: picture pixels (flag 4, v0.z = 1), neutral tint: exactly as it was
    skin = (0.8, 0.55, 0.4, 1)
    assert run_ui(UI_MAIN_PS, skin, 1.0, 4, (1, 1, 1, 1)) == (0.8, 0.55, 0.4)
    assert run_ui(UI_MAIN_PS, skin, 0.0, 0, (0.6, 0.6, 0.6, 1)) == (0.48, 0.33, 0.24)   # picture, dimmed grey
    # a white icon tinted orange: the tint is a HUD colour, so it's recoloured
    assert run_ui(UI_MAIN_PS, (1, 1, 1, 1), 1.0, 4, orange) == swapped
    # solid colour from the tint alone (flag 1): recoloured
    assert run_ui(UI_MAIN_PS, (0.3, 0.3, 0.3, 1), 0.0, 1, orange) == swapped
    # panels switched off (x13 = 0): nothing changes
    assert run_ui(UI_MAIN_PS, (1, 1, 1, 1), 0.0, 64, (1, 1, 1, 1), v3=orange, panels=0.0) == (1.0, 0.45, 0.0)
    assert "x13 = 0" in hm.config_text(hc.IDENTITY, [], panels=False)


def test_panels_switch_reloads(tmp_path):
    g = make_game(tmp_path)
    hm.install(g, engine_zip(tmp_path), manifest=tmp_path / "m.json")
    lookup = lambda n: hc.PRESETS.get(n)
    data = {"ships": {"7:krait": "Gold"}}
    hm.apply_theme(data, g, hc.PRESETS["Gold"], "Gold", lookup)
    assert hm.apply_theme(data, g, hc.PRESETS["Gold"], "Gold", lookup)["key"] == "F13"
    data["mod_panels"] = False                     # not a colour change: needs the settings reload
    assert hm.apply_theme(data, g, hc.PRESETS["Gold"], "Gold", lookup) == {"key": "F24", "written": True}
    assert "x13 = 0" in (g / "d3dx.ini").read_text()
    res = hm.check_shaders(g)
    assert res["ui_patched"] == [] and res["ui_missed"] == []


# the ship hologram: a shared 3D shader (bigger CB1) that also draws things that aren't HUD-coloured
HOLO_PS = """ps_5_0
dcl_constantbuffer CB1[280], immediateIndexed
dcl_input_ps linear v1.xyzw
dcl_output o0.xyzw
dcl_temps 2
mul r1.xyz, v1.xyzx, v1.wwww
mul r0.xyz, r1.xyzx, cb1[90].yyyy
mov o0.xyz, r0.xyzx
ret
"""


# a shared shader with the hologram hull's structure (23-entry material buffer, exactly 7 textures)
HULL_PS = HOLO_PS.replace("dcl_constantbuffer CB1[280], immediateIndexed\n",
                          "dcl_constantbuffer CB1[280], immediateIndexed\ndcl_constantbuffer cb2[23], immediateIndexed\n"
                          + "dcl_resource_texture2d (float,float,float,float) t0\n" * 7)


def test_hologram_recoloured_only_where_hud_coloured():
    pytest.importorskip("numpy")
    assert hm.patch_groups(HOLO_PS)[1] == []          # other shared (world) shaders are never patched
    new, hit = hm.patch_groups(HULL_PS)
    assert hit == ["VoxPilotHudHolo1"] and hm.patch_groups(new)[1] == []
    HOLO_PS_ = HULL_PS
    red, orange, star = (0.7, 0.0, 0.0, 1), (1.0, 0.45, 0.0, 1), (1.0, 0.8, 0.5, 1)
    # not a hologram draw (x15 = 0: stars, lights, ships): nothing changes, whatever the colour
    for c in (red, orange, star):
        assert run_ui(HOLO_PS_, (0, 0, 0, 0), 0, 0, c) == c[:3]
    # mode 1, your hologram's hull: only HUD red goes through the matrix (the test matrix swaps red and blue)
    assert run_ui(HOLO_PS_, (0, 0, 0, 0), 0, 0, red, holo=1) == (0.0, 0.0, 0.7)
    assert run_ui(HOLO_PS_, (0, 0, 0, 0), 0, 0, orange, holo=1) == orange[:3]
    # mode 2, the target hologram: orange goes through, other colours don't
    assert run_ui(HOLO_PS_, (0, 0, 0, 0), 0, 0, orange, holo=2) == (0.0, 0.45, 1.0)
    assert run_ui(HOLO_PS_, (0, 0, 0, 0), 0, 0, star, holo=2) == star[:3]
    # mode 3, the outline: everything
    assert run_ui(HOLO_PS_, (0, 0, 0, 0), 0, 0, star, holo=3) == (0.5, 0.8, 1.0)
    # the flat HUD shaders still recolour everything
    assert hm.patch_groups(HUD_PS)[1][0] == "VoxPilotHud1"


def test_starport_text_takes_the_accent_colour():
    pytest.importorskip("numpy")
    accent = (0.2, 1.0, 0.4)
    # Elite-orange text: the accent colour at the text's brightness
    assert run_ui(UI_TEXT_PS, (1, 1, 1, 1), 0, 64, (1, 1, 1, 1), v3=(1.0, 0.42, 0.0, 1), accent=accent) == accent
    assert run_ui(UI_TEXT_PS, (1, 1, 1, 1), 0, 64, (1, 1, 1, 1), v3=(0.5, 0.21, 0.0, 1),
                  accent=accent) == (0.1, 0.5, 0.2)
    # white text: just the matrix (white stays white with this matrix)
    assert run_ui(UI_TEXT_PS, (1, 1, 1, 1), 0, 64, (1, 1, 1, 1), v3=(1, 1, 1, 1), accent=accent) == (1.0, 1.0, 1.0)
    # a portrait in the main shader is still untouched
    assert run_ui(UI_MAIN_PS, (0.8, 0.55, 0.4, 1), 1.0, 4, (1, 1, 1, 1)) == (0.8, 0.55, 0.4)


def test_hologram_shaders_are_flagged_by_hash():
    text = hm.config_text(hc.PRESETS["Gold"], [])
    assert "x15 = 0" in text
    for h, mode in hm.HOLO_SHADERS.items():
        assert f"[ShaderOverrideVoxPilotHolo-{h}]\r\nhash={h}\r\nx15 = {mode}\r\npost x15 = 0" in text


def test_accent_default_and_config():
    gold = hc.PRESETS["Gold"]
    a = hm.default_accent(gold)
    assert len(a) == 3 and all(0 <= v <= 1 for v in a)
    assert hm.default_accent(hc.IDENTITY) == hm.default_accent(hc.IDENTITY)
    text = hm.config_text(gold, [("Gold", gold, (0.1, 0.2, 0.3))], accent=(0.5, 0.6, 0.7))
    assert "x14 = 0.5" in text and "y14 = 0.6" in text and "z14 = 0.7" in text
    assert "x14 = 0.1" in text                       # each preset key carries its own accent


def test_editing_a_preset_slot_reloads(tmp_path):
    g = make_game(tmp_path)
    hm.install(g, engine_zip(tmp_path), manifest=tmp_path / "m.json")
    lookup = lambda n: hc.PRESETS.get(n)
    data = {"ships": {"7:krait": "Gold"}}
    hm.apply_theme(data, g, hc.PRESETS["Gold"], "Gold", lookup)
    assert hm.apply_theme(data, g, hc.PRESETS["Gold"], "Gold", lookup)["key"] == "F13"
    data["accents"] = {"Gold": (0.1, 0.9, 0.1)}       # the slot's accent changed: the keys must be rewritten
    assert hm.apply_theme(data, g, hc.PRESETS["Gold"], "Gold", lookup)["key"] == "F24"


def test_check_finishes_itself_after_a_session(tmp_path, monkeypatch):
    monkeypatch.setattr(hm, "CHECK_REPORT", tmp_path / "data" / "shader-check.txt")
    monkeypatch.setattr(hm, "CHECK_SUMMARY", tmp_path / "data" / "shader-check.json")
    g = make_game(tmp_path)
    hm.install(g, engine_zip(tmp_path), manifest=tmp_path / "m.json")
    assert hm.finish_check(g) is None                       # no check running
    hm.set_checking(g, True)
    assert hm.finish_check(g) is None                       # on, but Elite hasn't exported anything yet
    assert hm.status(g)["checking"]
    (g / "ShaderCache").mkdir(exist_ok=True)
    (g / "ShaderCache" / "aaaaaaaaaaaaaaaa-ps.txt").write_text(HUD_PS)
    res = hm.finish_check(g)
    assert res["patched"] == ["aaaaaaaaaaaaaaaa"]
    assert not hm.status(g)["checking"] and not hm.has_exports(g)   # export off again, dumps gone
    last = hm.last_check()
    assert last["patched"] == ["aaaaaaaaaaaaaaaa"] and "when" in last and hm.CHECK_REPORT.is_file()


def test_check_keeps_hologram_candidates(tmp_path, monkeypatch):
    monkeypatch.setattr(hm, "CHECK_REPORT", tmp_path / "data" / "shader-check.txt")
    monkeypatch.setattr(hm, "CHECK_SUMMARY", tmp_path / "data" / "shader-check.json")
    monkeypatch.setattr(hm, "CHECK_KEEP", tmp_path / "data" / "keep")
    g = make_game(tmp_path)
    hm.install(g, engine_zip(tmp_path), manifest=tmp_path / "m.json")
    hm.set_checking(g, True)
    (g / "ShaderCache").mkdir(exist_ok=True)
    (g / "ShaderCache" / "aaaaaaaaaaaaaaaa-ps.txt").write_text(HUD_PS)
    (g / "ShaderCache" / "bbbbbbbbbbbbbbbb-ps.txt").write_text(HOLO_PS)
    res = hm.finish_check(g)
    assert hm.last_check()["holo"] == ["bbbbbbbbbbbbbbbb"]
    assert (tmp_path / "data" / "keep" / "bbbbbbbbbbbbbbbb-ps.txt").read_text() == HOLO_PS
    assert "Possible hologram shaders: 1" in hm.CHECK_REPORT.read_text()
    assert not hm.has_exports(g)


def test_reloads_close_together_are_merged(monkeypatch):
    import threading
    import time as t
    sent = []
    done = threading.Event()

    class KB:
        def press(self, key, mods, ms):
            sent.append((key, t.monotonic()))
            done.set()
    monkeypatch.setattr(hm, "RELOAD_GAP", 0.3)
    monkeypatch.setattr(hm, "_reload", {"last": 0.0, "queued": False})
    hm.press("F24", KB())
    done.wait(2)
    done.clear()
    hm.press("F24", KB())                                  # within the gap: queued...
    hm.press("F24", KB())                                  # ...and this one merged into it
    hm.press("F13", KB())                                  # preset keys are never held back
    t.sleep(0.6)
    keys = [k for k, _ in sent]
    assert keys.count("F24") == 2 and "F13" in keys
    f24 = [w for k, w in sent if k == "F24"]
    assert f24[1] - f24[0] >= 0.25


OUTLINE_PS = """ps_5_0
dcl_constantbuffer cb1[332], immediateIndexed
dcl_constantbuffer cb2[5], immediateIndexed
dcl_output o0.xyzw
dcl_temps 3
mul r1.xyz, r0.xxxx, cb2[4].xyzx
mad r2.xyz, -cb2[4].xyzx, r0.xxxx, cb2[3].xyzx
mul o0.xyz, r0.xyzx, cb1[90].yyyy
ret
"""


def test_hologram_shaders_recognised_and_learned(tmp_path, monkeypatch):
    monkeypatch.setattr(hm, "HOLO_LEARNED", tmp_path / "data" / "holograms.json")
    assert hm.holo_mode(OUTLINE_PS) == 3 and hm.holo_mode(HUD_PS) == 0 and hm.holo_mode(WORLD_PS) == 0
    hull = HOLO_PS.replace("dcl_constantbuffer CB1[280], immediateIndexed",
                           "dcl_immediateConstantBuffer { { 1.000000, 0, 0, 0} }\\ndcl_constantbuffer cb1[279], "
                           "immediateIndexed\\ndcl_constantbuffer cb2[23], immediateIndexed\\n"
                           + "dcl_resource_texture2d (float,float,float,float) t0\\n" * 7)
    assert hm.holo_mode(hull) == 3
    g = make_game(tmp_path)
    hm.install(g, engine_zip(tmp_path), manifest=tmp_path / "m.json")
    (g / "ShaderCache").mkdir(exist_ok=True)
    (g / "ShaderCache" / "1111111111111111-ps.txt").write_text(OUTLINE_PS)
    (g / "ShaderCache" / "2222222222222222-ps.txt").write_text(hull)
    (g / "ShaderCache" / "3333333333333333-ps.txt").write_text(HOLO_PS)       # shared, but not a hologram
    cands = hm.holo_candidates(g)
    assert set(cands) == {"1111111111111111", "2222222222222222", "3333333333333333"}
    assert sorted(hm.learn_holograms(g, cands)) == ["1111111111111111", "2222222222222222"]
    assert hm.holo_shaders()["1111111111111111"] == 3 and "3333333333333333" not in hm.holo_shaders()
    ini = (g / "d3dx.ini").read_text()
    assert "[ShaderOverrideVoxPilotHolo-1111111111111111]" in ini and ini.count("ShaderOverrideVoxPilotHolo-b8091a679addbe1b") == 1
    assert hm.learn_holograms(g, cands) == []                                # nothing new the second time
    assert (g / "d3dx.ini").read_text().count("[ShaderOverrideVoxPilotHolo-") == len(hm.holo_shaders())


def test_parts_can_be_switched_off():
    full = hm.config_text(hc.PRESETS["Gold"], [])
    assert "[ShaderRegexVoxPilotHud1]" in full and "[ShaderRegexVoxPilotUiMain]" in full and "ShaderOverrideVoxPilotHolo" in full
    no_holo = hm.config_text(hc.PRESETS["Gold"], [], parts=["hud", "panels"])
    assert "ShaderRegexVoxPilotHudHolo" not in no_holo and "ShaderOverrideVoxPilotHolo" not in no_holo
    assert "[ShaderRegexVoxPilotHud1]" in no_holo and "switched off (Troubleshoot): holograms" in no_holo
    none = hm.config_text(hc.PRESETS["Gold"], [], parts=[])
    assert "[ShaderRegex" not in none and "x10 = " in none        # 3DMigoto alone, settings still there
    assert hm.parts_on(None) == set(hm.PARTS)


VOLUME_PS = """ps_5_0
dcl_globalFlags refactoringAllowed
dcl_constantbuffer CB1[91], immediateIndexed
dcl_constantbuffer CB2[1], immediateIndexed
dcl_sampler s0, mode_default
dcl_resource_texture2d (float,float,float,float) t0
dcl_resource_texture3d (float,float,float,float) t1
dcl_input_ps linear v1.xyz
dcl_output o0.xyzw
dcl_temps 2
sample_l_indexable(texture3d)(float,float,float,float) r0.xyzw, v1.xyzx, t1.xyzw, s0, l(0.000000)
add o0.w, -r0.w, l(1.000000)
mul o0.xyz, r0.xyzx, cb1[90].yyyy
ret
"""


def test_volume_shaders_like_nebulae_are_never_patched():
    # the nebulae step through a 3D texture and end like a HUD shader: they must be left alone
    assert hm.patch_groups(VOLUME_PS)[1] == []
    assert hm.patch_groups(VOLUME_PS.replace("CB1[91]", "CB1[332]"))[1] == []
    flat = VOLUME_PS.replace("dcl_resource_texture3d (float,float,float,float) t1\n", "")
    assert hm.patch_groups(flat)[1] == ["VoxPilotHudOut"]          # the same shader without one: a HUD shader


FLAT_PS = """ps_5_0
dcl_constantbuffer CB2[3], immediateIndexed
dcl_input_ps linear v0.xyzw
dcl_input_ps linear v1.xyzw
dcl_input_ps linear v2.xyzw
dcl_output o0.xyzw
dcl_temps 3
and r0.xyzw, cb2[2].xxxx, l(1, 128, 0x00010000, 0x00020000)
movc r1.xyzw, r0.xxxx, l(1.000000,1.000000,1.000000,1.000000), v2.xyzw
mad r1.xyzw, r1.xyzw, v0.xyzw, v1.xyzw
mov o0.xyzw, r1.xyzw
ret
"""

LIGHT_PS = """ps_5_0
dcl_constantbuffer CB2[47], immediateIndexed
dcl_input_ps constant v0.xyzw
dcl_input_ps constant v1.xyzw
dcl_input_ps linear v2.xyz
dcl_output o0.xyz
dcl_temps 6
ubfe r5.xy, l(10, 10, 0, 0), l(10, 20, 0, 0), v1.xxxx
mov r4.xyz, v0.xyzx
mul r3.w, v1.y, cb2[46].z
mul r4.xyz, r3.wwww, r4.xyzx
mov o0.xyz, r4.xyzx
ret
"""


def test_flat_layers_are_left_for_the_window_to_tint():
    # flat shapes can be layers that the window's own shader tints later: patching both left them near black
    assert hm.patch_groups(FLAT_PS)[1] == []


def test_cockpit_light_follows_the_hud_colour():
    pytest.importorskip("numpy")
    orange, white = (1.0, 0.42, 0.0, 1), (1.0, 1.0, 1.0, 1)
    def light(colour, dist):
        return run_ui(LIGHT_PS, (0, 0, 0, 0), 0, 0, (0, 1.0, 0, 0), v2=(0, 0, dist, 0), v0=colour)
    assert light(orange, 1.0) == (0.0, 0.42, 1.0)                # an orange light in your cockpit
    assert light(orange, 40.0) == orange[:3]                     # a station light far away: untouched
    assert light(white, 1.0) == white[:3]                        # white stays white (the test matrix swaps r/b)
    assert light((0.9, 0.8, 0.2, 1), 1.0) == (0.2, 0.8, 0.9)     # any light in the cockpit takes the theme


def test_orange_icons_inside_pictures_take_the_theme():
    pytest.importorskip("numpy")
    # an icon texture drawn in HUD orange, as a picture (flag 4, all texture), white tint: recoloured
    assert run_ui(UI_MAIN_PS, (1.0, 0.42, 0.0, 1), 1.0, 4, (1, 1, 1, 1)) == (0.0, 0.42, 1.0)
    # a portrait's skin and room colours: unchanged
    assert run_ui(UI_MAIN_PS, (0.8, 0.55, 0.4, 1), 1.0, 4, (1, 1, 1, 1)) == (0.8, 0.55, 0.4)
    assert run_ui(UI_MAIN_PS, (0.2, 0.3, 0.5, 1), 1.0, 4, (1, 1, 1, 1)) == (0.2, 0.3, 0.5)


def test_world_effects_never_patched():
    """Particles/dust, sky reflections, scene refraction and planets end like the HUD but are left alone."""
    assert hm.patch_groups(HUD_PS)[1]
    for extra in ("dcl_resource_structured t1, 96\n", "dcl_resource_texture2darray (float,float,float,float) t2\n",
                  "dcl_resource_texturecube (float,float,float,float) t3\n",
                  "dcl_resource_texture3d (float,float,float,float) t1\n"):
        asm = HUD_PS.replace("dcl_input_ps linear v0.xyzw\n", extra + "dcl_input_ps linear v0.xyzw\n")
        assert hm.patch_groups(asm)[1] == [], extra
    for body in ("mul r0.xyz, r0.xyzx, cb1[90].zzzz\n", "mov r0.x, cb1[72].x\n"):
        asm = HUD_PS.replace("mov o0.xyz, r0.xyzx", body + "mov o0.xyz, r0.xyzx")
        assert hm.patch_groups(asm)[1] == [], body


PANEL_LINES_PS = """ps_5_0
dcl_globalFlags refactoringAllowed
dcl_constantbuffer cb1[91], immediateIndexed
dcl_constantbuffer cb2[62], immediateIndexed
dcl_resource_texture2d (float,float,float,float) t2
dcl_input_ps linear v0.xyzw
dcl_output o0.xyzw
dcl_output o3.xyzw
dcl_temps 2
mul r0.xyw, v0.xxxx, v0.xyxz
mul o3.xyz, r0.xywx, cb1[90].yyyy
mov o0.xyzw, l(0,0,0,0)
ret
"""


def test_side_panel_lines_by_texture_like_edhm(tmp_path):
    new, hit = hm.patch_groups(PANEL_LINES_PS)
    assert hit == ["VoxPilotHudPanelLines"] and hm.patch_groups(new)[1] == []
    assert "l(16, 0, 0, 0), t120" in new and "l(214.000000)" in new and "if_nz r903.w" in new
    text = hm.config_text(hm.IDENTITY, [])
    assert "[TextureOverrideVoxPilot-7dc8b228]\r\nhash = 7dc8b228\r\nfilter_index = 214" in text
    sec = text.split("[ShaderRegexVoxPilotHudPanelLines]")[1].split("[ShaderRegexVoxPilotHudPanelLines.Pattern]")[0]
    assert "x16 = ps-t2" in sec and "post x16 = 0" in sec
    assert "TextureOverrideVoxPilot" not in hm.config_text(hm.IDENTITY, [], parts=["holo", "panels"])


def test_live_mod_is_windows_only(tmp_path, monkeypatch):
    g = make_game(tmp_path)
    hm.install(g, engine_zip(tmp_path), manifest=tmp_path / "m.json")
    monkeypatch.setattr(hm, "SUPPORTED", False)                  # the Steam Deck: Classic method only
    assert hm.use_mod({"game_dir": str(g)}) is None
