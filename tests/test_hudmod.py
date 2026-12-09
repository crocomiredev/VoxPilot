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
                 "check_foreground_window=0", "stereo_params=-1", "ini_params=120", "show_warnings=0",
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
                assert line.endswith("\\n") or line.endswith("${pre}") or line.endswith("${line}"), line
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
                        lambda req, timeout=0: seen.append(req.full_url) or Resp(good))
    dest = hm.download_engine(tmp_path / "dl" / "engine.zip")
    assert dest.read_bytes() == good and seen == [hm.ENGINE_URL]
    assert hm.ENGINE_URL.startswith("https://github.com/bo3b/3Dmigoto/releases/download/")
    monkeypatch.setattr(hm.urllib.request, "urlopen", lambda req, timeout=0: Resp(b"not a zip"))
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
    assert "HUD shaders recoloured: 1" in rep and "cb1[90].xxxx" in rep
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
