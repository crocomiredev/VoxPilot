"""The uninstaller (both editions): it undoes exactly what VoxPilot added outside its folder, keeps everything
of yours, and only ever deletes a real VoxPilot folder."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import uninstall as U  # noqa: E402
from voxpilot import binds_import, hudcolor, hudmod  # noqa: E402
from test_hudmod import engine_zip, make_game  # noqa: E402


def test_graphics_settings_lose_only_voxpilots_parts(tmp_path):
    f = tmp_path / "GraphicsConfigurationOverride.xml"
    hudcolor.write_matrix([[0, 1, 0], [1, 0, 0], [0, 0, 1]], path=f, backup_dir=tmp_path / "b")
    hudcolor.write_skybox(4096, path=f, backup_dir=tmp_path / "b")
    hudcolor.write_nebula(2, path=f, backup_dir=tmp_path / "b")
    assert len(hudcolor.undo_voxpilot(f)) == 4 and not f.exists()          # only VoxPilot's: the file goes
    f.write_text('<?xml version="1.0"?>\n<GraphicsConfig><Shadows><High><Size>4096</Size></High></Shadows>'
                 "</GraphicsConfig>")
    hudcolor.write_matrix([[0, 1, 0], [1, 0, 0], [0, 0, 1]], path=f, backup_dir=tmp_path / "b")
    assert hudcolor.undo_voxpilot(f) == ["HUD color (back to Elite's orange)"]
    txt = f.read_text()
    assert "<Size>4096</Size>" in txt and "GUIColour" not in txt                # your own setting stays
    assert hudcolor.undo_voxpilot(f) == [] and hudcolor.undo_voxpilot(tmp_path / "missing.xml") == []


BINDS = """<?xml version="1.0" encoding="UTF-8" ?>
<Root PresetName="Custom">
 <LandingGearToggle><Primary Device="Keyboard" Key="Key_L" /><Secondary Device="{NoDevice}" Key="" /></LandingGearToggle>
 <HyperSuperCombination><Primary Device="Keyboard" Key="Key_J" /><Secondary Device="231D0200" Key="Joy_5" /></HyperSuperCombination>
 <ToggleCargoScoop><Primary Device="{NoDevice}" Key="" /><Secondary Device="{NoDevice}" Key="" /></ToggleCargoScoop>
</Root>
"""


def test_only_the_vjoy_buttons_voxpilot_added_are_removed(tmp_path):
    bdir, backups = tmp_path / "Bindings", tmp_path / "backups"
    bdir.mkdir()
    f = bdir / "Custom.4.2.binds"
    f.write_text(BINDS)
    res = binds_import.assign_vjoy_buttons(f, ["LandingGearToggle", "ToggleCargoScoop"], "vJoy", backup_dir=backups)
    assert set(res["assigned"]) == {"LandingGearToggle", "ToggleCargoScoop"}
    txt = f.read_text().replace('Device="{NoDevice}" Key="" /><Secondary Device="vJoy"',
                                'Device="Keyboard" Key="Key_K" /><Secondary Device="vJoy"')
    f.write_text(txt)                                     # later you bound a key yourself
    assert binds_import.remove_vjoy_buttons(bdir, backups) == {"Custom.4.2.binds": 2}
    p = binds_import.parse_binds_full(f)
    out = f.read_text()
    assert "vJoy" not in out and 'Device="231D0200" Key="Joy_5"' in out and 'Key="Key_K"' in out
    assert 'Key="Key_L"' in out and p is not None
    assert binds_import.remove_vjoy_buttons(bdir, backups) == {}               # nothing left to do


@pytest.mark.parametrize("before,binary,after", [
    (b'"LaunchOptions"\t\t"/home/deck/VoxPilot/steamdeck/voxpilot-game.sh %command%"', False,
     b'"LaunchOptions"\t\t"%command%"'),
    (b'"LaunchOptions"\t\t"PROTON_LOG=1 /home/deck/VoxPilot/steamdeck/voxpilot-game.sh %command% -autorun"', False,
     b'"LaunchOptions"\t\t"PROTON_LOG=1 %command% -autorun"'),
    (b'"LaunchOptions"\t\t"\\"/home/deck/My Games/VoxPilot/steamdeck/voxpilot-game.sh\\" %command%"', False,
     b'"LaunchOptions"\t\t"%command%"'),
    (b'\x01LaunchOptions\x00/home/deck/VoxPilot/steamdeck/voxpilot-game.sh %command%\x00\x08', True,
     b'\x01LaunchOptions\x00%command%\x00\x08'),
    (b'\x01LaunchOptions\x00"/run/media/SD/VoxPilot/steamdeck/voxpilot-game.sh" %command%\x00', True,
     b'\x01LaunchOptions\x00%command%\x00'),
    (b'"LaunchOptions"\t\t"gamemoderun %command%"', False, b'"LaunchOptions"\t\t"gamemoderun %command%"'),
])
def test_steam_launch_option_cleanup(before, binary, after):
    assert U.strip_launch_option(before, binary) == after


def test_hud_mod_removed_and_edhm_put_back(tmp_path, monkeypatch):
    monkeypatch.setattr(hudmod, "MANIFEST", tmp_path / "data/hudmod/installed.json")
    monkeypatch.setattr(hudmod, "SET_ASIDE", tmp_path / "data/hudmod/set-aside")
    g = make_game(tmp_path)
    (g / "d3d11.dll").write_bytes(b"edhm d3d11")
    (g / "d3dx.ini").write_text("; EDHM's settings")
    (g / "EDHM-ini").mkdir()
    (g / "EDHM-ini/Startup-Profile.ini").write_text("[Constants]")
    before = {p.relative_to(g): p.read_bytes() for p in g.rglob("*") if p.is_file()}
    hudmod.set_aside_other(g)
    hudmod.install(g, engine_zip(tmp_path))
    assert hudmod.installed(g)
    got = U.hud_mod()
    assert any("HUD mod removed" in s for s in got) and any("EDHM put back" in s for s in got)
    assert {p.relative_to(g): p.read_bytes() for p in g.rglob("*") if p.is_file()} == before
    assert U.hud_mod() == []                                                  # nothing left


def test_main_flow(tmp_path, monkeypatch):
    calls = []
    for name in ("hud_mod", "elite_settings", "vjoy", "pip_cache", "temp_files", "deck_launch_options",
                 "deck_shortcuts", "deck_key_rule"):
        monkeypatch.setattr(U, name, lambda n=name: calls.append(n) or [f"{n} done"])
    monkeypatch.setattr(U, "wait_until_closed", lambda: True)
    monkeypatch.setattr(U, "elite_running", lambda: False)
    monkeypatch.setattr(U, "size_of", lambda p: 1_048_576 * 5)
    monkeypatch.setattr(U, "YES", True)
    assert U.main() == 0
    assert calls[:5] == ["hud_mod", "elite_settings", "vjoy", "pip_cache", "temp_files"]
    # said no: nothing touched
    calls.clear()
    monkeypatch.setattr(U, "YES", False)
    monkeypatch.setattr("builtins.input", lambda q="": "n")
    assert U.main() == 1 and calls == []
    # a mod that can't be put back stops everything before the folder is deleted
    monkeypatch.setattr(U, "YES", True)
    monkeypatch.setattr(U, "hud_mod", lambda: ["couldn't put back", "STOP"])
    assert U.main() == 1
    # still running: nothing removed
    monkeypatch.setattr(U, "wait_until_closed", lambda: False)
    assert U.main() == 2


def test_pip_cache_is_asked_and_cleared(tmp_path, monkeypatch):
    c = tmp_path / "pipcache"
    (c / "http-v2").mkdir(parents=True)
    (c / "http-v2/x").write_bytes(b"0" * 5000)
    monkeypatch.setenv("PIP_CACHE_DIR", str(c))
    monkeypatch.setattr(U, "YES", False)
    monkeypatch.setattr("builtins.input", lambda q="": "n")
    assert U.pip_cache() == [] and c.exists()
    monkeypatch.setattr("builtins.input", lambda q="": "")                   # Enter: the default (yes)
    assert U.pip_cache() and not c.exists()


def test_deck_shortcuts_removed(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    for p in (tmp_path / ".local/share/applications/voxpilot.desktop", tmp_path / "Desktop/VoxPilot.desktop"):
        p.parent.mkdir(parents=True)
        p.write_text("[Desktop Entry]")
    assert len(U.deck_shortcuts()) == 2 and not list(tmp_path.rglob("*.desktop"))


def test_windows_uninstaller_script():
    bat = (ROOT / "uninstall.bat").read_bytes()
    assert b"\r\n" in bat and bat.count(b"\n") == bat.count(b"\r\n")         # Windows line endings
    s = bat.decode()
    assert 'if not exist "%APP%\\VoxPilot.pyw"' in s                          # only ever a VoxPilot folder
    assert "tools\\uninstall.py" in s and 'rmdir /s /q "%APP%"' in s and "vp-uninstall.bat" in s
    assert s.index("tools\\uninstall.py") < s.index("rmdir /s /q")


@pytest.mark.skipif(not shutil.which("bash"), reason="needs bash")
def test_deck_uninstaller_only_deletes_a_voxpilot_folder(tmp_path):
    fake = tmp_path / "NotVoxPilot"
    (fake / "steamdeck").mkdir(parents=True)
    shutil.copy(ROOT / "steamdeck/uninstall.sh", fake / "steamdeck/uninstall.sh")
    (fake / "precious.txt").write_text("keep me")
    r = subprocess.run(["bash", str(fake / "steamdeck/uninstall.sh"), "--yes"], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=60)
    assert "doesn't look like a VoxPilot folder" in r.stdout and (fake / "precious.txt").exists()
    assert subprocess.run(["bash", "-n", str(ROOT / "steamdeck/uninstall.sh")]).returncode == 0
