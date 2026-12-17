"""The Steam Deck (Linux) edition: same code as Windows, its own key presses, folders, mic, voice and launchers.
These run on any OS (everything Linux-only is faked), so both editions are checked on every test run."""
import os
import stat
import struct
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from voxpilot import linux, keys  # noqa: E402


def test_every_key_has_a_linux_code():
    linux._build_keycodes()
    for name in keys.KEY_NAMES + list(keys.MOUSE_BUTTONS):
        assert name in linux.KEYCODES, name
    k = linux.KEYCODES
    assert (k["Escape"], k["A"], k["Space"], k["F12"], k["NumpadMultiply"]) == (1, 30, 57, 88, 55)
    assert (k["Up"], k["Left"], k["RightCtrl"], k["NumpadEnter"], k["Delete"]) == (103, 105, 97, 96, 111)
    assert (k["F13"], k["F24"], k["MouseLeft"], k["Mouse5"]) == (183, 194, 0x110, 0x114)


def test_virtual_keyboard_sends_key_events(monkeypatch):
    import fcntl
    writes, ioctls = [], []
    monkeypatch.setattr(os, "open", lambda path, flags: 99)
    monkeypatch.setattr(os, "write", lambda fd, b: writes.append(bytes(b)) or len(b))
    monkeypatch.setattr(os, "close", lambda fd: None)
    monkeypatch.setattr(fcntl, "ioctl", lambda fd, req, arg=0: ioctls.append((req, arg)))
    monkeypatch.setattr(linux.time, "sleep", lambda s: None)
    u = linux.UInput()
    assert (linux.UI_SET_EVBIT, linux.EV_KEY) in ioctls and (linux.UI_SET_KEYBIT, 57) in ioctls
    assert ioctls[-1] == (linux.UI_DEV_CREATE, 0)
    assert len(writes[0]) == 1116 and writes[0].startswith(b"VoxPilot virtual keyboard")   # uinput_user_dev
    writes.clear()
    u.key("Space", True)
    u.key("Space", False)
    ev = [linux._EVENT.unpack(w)[2:] for w in writes]
    assert ev == [(1, 57, 1), (0, 0, 0), (1, 57, 0), (0, 0, 0)]       # key down, sync, key up, sync


def test_keyboard_backend_uses_uinput_on_linux(monkeypatch):
    pressed = []

    class Fake:
        def key(self, name, down):
            pressed.append((name, down))
    monkeypatch.setattr(keys, "IS_WINDOWS", False)
    monkeypatch.setattr(keys, "IS_LINUX", True)
    monkeypatch.setattr(linux, "make_uinput", lambda log=None: Fake())
    monkeypatch.setattr(keys.time, "sleep", lambda s: None)
    kb = keys.KeyboardBackend()
    kb.press("G", ["LeftShift"])
    assert pressed == [("LeftShift", True), ("G", True), ("G", False), ("LeftShift", False)]


def test_no_uinput_access_says_how_to_fix(monkeypatch):
    def denied(*a, **k):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(os, "open", denied)
    said = []
    assert linux.make_uinput(lambda m, lvl="info": said.append(m)) is None
    assert "install.sh" in said[0] and "Permission denied" in said[0]


def _prefix(lib: Path, appid: str, journal_time: float | None) -> Path:
    user = lib / "steamapps/compatdata" / appid / "pfx/drive_c/users/steamuser"
    j = user / "Saved Games/Frontier Developments/Elite Dangerous"
    j.mkdir(parents=True)
    (user / "AppData/Local/Frontier Developments/Elite Dangerous/Options/Bindings").mkdir(parents=True)
    if journal_time:
        f = j / "Journal.2026-12-17T200000.01.log"
        f.write_text('{"event":"Fileheader"}\n')
        os.utime(f, (journal_time, journal_time))
    return user


def test_elite_folders_found_in_any_proton_prefix(tmp_path, monkeypatch):
    home = tmp_path / "home"
    steam = home / ".local/share/Steam"
    sd = tmp_path / "run/media/deck/SD"
    (sd / "steamapps").mkdir(parents=True)
    (steam / "steamapps").mkdir(parents=True)
    (steam / "steamapps/libraryfolders.vdf").write_text(f'"libraryfolders" {{ "1" {{ "path" "{sd}" }} }}')
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    linux._USER_CACHE.clear()
    assert linux.elite_user(refresh=True) is None
    assert linux.journal_dir() == steam.resolve() / "steamapps/compatdata/359320/pfx/drive_c/users/steamuser" / \
        "Saved Games/Frontier Developments/Elite Dangerous"                     # where it will be
    _prefix(steam, "359320", 1_000)                                               # the Steam version, old
    store = _prefix(sd, "3112657412", 2_000)                                      # Frontier store, newer, on SD
    assert linux.elite_user(refresh=True) == store.resolve()
    assert linux.journal_dir() == store.resolve() / "Saved Games/Frontier Developments/Elite Dangerous"
    from voxpilot import binds_import, hudcolor, journal
    monkeypatch.setattr(sys, "platform", "linux")
    assert journal.journal_dir() == linux.journal_dir()
    assert binds_import.default_binds_dir() == store.resolve() / \
        "AppData/Local/Frontier Developments/Elite Dangerous/Options/Bindings"
    assert hudcolor.override_path().name == "GraphicsConfigurationOverride.xml" and \
        str(store.resolve()) in str(hudcolor.override_path())
    linux._USER_CACHE.clear()


def test_pipewire_microphone(tmp_path, monkeypatch):
    fake = tmp_path / "bin"
    fake.mkdir()
    rec = fake / "parec"
    rec.write_text("#!/bin/sh\nhead -c 6400 /dev/zero\n")                       # 0.2 s of silence at 16 kHz
    rec.chmod(0o755)
    monkeypatch.setenv("PATH", str(fake) + os.pathsep + os.environ.get("PATH", ""))
    sd = linux.PipeSoundDevice()
    assert sd.query_devices(None, "input")["default_samplerate"] == 16000
    got = []
    import time
    with sd.RawInputStream(samplerate=16000, blocksize=1600, device=None, dtype="int16", channels=1,
                           callback=lambda data, n, t, st: got.append(n)):
        for _ in range(40):
            if len(got) >= 2:
                break
            time.sleep(0.05)
    assert got[:2] == [1600, 1600]


def test_audio_falls_back_to_pipewire(monkeypatch):
    from voxpilot import audio
    monkeypatch.setattr(audio, "_SD", None)
    monkeypatch.setitem(sys.modules, "sounddevice", None)              # PortAudio missing (SteamOS)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(linux, "_recorder", lambda rate: ["parec"])
    assert isinstance(audio.sounddevice(), linux.PipeSoundDevice)
    monkeypatch.setattr(audio, "_SD", None)


def test_free_voice_on_linux_is_espeak(monkeypatch):
    from voxpilot import systemvoice as sv
    said = []
    monkeypatch.setattr(sv, "IS_LINUX", True)
    monkeypatch.setattr(sv, "IS_WINDOWS", False)
    monkeypatch.setattr(linux, "has_espeak", lambda: True)
    monkeypatch.setattr(linux.espeak, "speak", lambda text, voice, wpm: said.append((text, voice)) or True)
    assert sv.speak("Galaxy map's open", "")
    assert sv.speak("Hello", "espeak:en-gb+m7")
    assert sv.speak("Hi", "win:Microsoft Zira Desktop")                      # a Windows voice: the default here
    assert said == [("Galaxy map's open", "en-us"), ("Hello", "en-gb+m7"), ("Hi", "en-us")]
    assert sv.label_for("").startswith("Default voice (eSpeak NG")
    assert sv.list_voices()[0].id == ""


def test_espeak_makes_speech_if_installed():
    pytest.importorskip("espeakng_loader")
    pcm = linux.espeak.synth("Landing gear deployed", "en-us", 175)
    assert pcm and len(pcm) > linux.espeak.rate * 2 * 0.5              # at least half a second of sound


def test_headless_runs_listens_and_stops(tmp_path, monkeypatch):
    from voxpilot import headless, actions
    monkeypatch.setattr(headless, "GUI_PID", tmp_path / "gui.pid")
    monkeypatch.setattr(headless, "HEADLESS_PID", tmp_path / "headless.pid")
    beeps = []
    monkeypatch.setattr(actions, "beep", lambda: beeps.append(1))

    class FakeKb:
        def prepare(self):
            return True

    class FakeCtl:
        settings = {"check_updates": False}
        log_lines = []

        def __init__(self):
            self.kb = FakeKb()
            self.n = 0
            self.down = False

        def start_listening(self):
            return True

        def poll(self):
            self.n += 1
            if self.n == 2:
                return [("log", ("12:00:00", "good", "Listening on Default microphone (PipeWire)"))]
            if self.n == 5:
                os.kill(os.getpid(), __import__("signal").SIGTERM)       # the game closed: the wrapper stops us
            return []

        def shutdown(self):
            self.down = True
    made = []
    import voxpilot.controller as C
    monkeypatch.setattr(C, "Controller", lambda: made.append(FakeCtl()) or made[-1])
    import signal
    old = signal.getsignal(signal.SIGTERM), signal.getsignal(signal.SIGINT)
    try:
        assert headless.main(["--headless"]) == 0
    finally:
        signal.signal(signal.SIGTERM, old[0])
        signal.signal(signal.SIGINT, old[1])
    assert beeps == [1] and made[0].down and not (tmp_path / "headless.pid").exists()
    # the window's already open (Desktop Mode): don't start a second listener
    import subprocess
    gui = subprocess.Popen(["bash", "-c", "exec -a VoxPilot.pyw sleep 30"])
    try:
        (tmp_path / "gui.pid").write_text(str(gui.pid))
        __import__("time").sleep(0.2)
        made.clear()
        assert headless.main(["--headless"]) == 0 and not made
        # a leftover marker whose number now belongs to some other program doesn't count
        other = subprocess.Popen(["sleep", "30"])
        try:
            (tmp_path / "gui.pid").write_text(str(other.pid))
            assert not headless._alive(tmp_path / "gui.pid")
        finally:
            other.kill(); other.wait()
    finally:
        gui.kill()


def test_update_keeps_deck_python_and_script_permissions(tmp_path, monkeypatch):
    if sys.platform == "win32":
        pytest.skip("file modes")
    from voxpilot import updater
    app, data = tmp_path / "app", tmp_path / "app/data"
    (app / "voxpilot").mkdir(parents=True)
    (app / ".python/bin").mkdir(parents=True)
    (app / ".python/bin/python3").write_text("deck python")
    (app / "voxpilot/__init__.py").write_text('__version__ = "1.0"')
    zp = tmp_path / "u.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("VoxPilot-main/VoxPilot.pyw", "")
        z.writestr("VoxPilot-main/voxpilot/__init__.py", '__version__ = "2.0"')
        z.writestr("VoxPilot-main/steamdeck/voxpilot-game.sh", "#!/bin/bash\n")   # no exec bit in the zip
        z.writestr("VoxPilot-main/.python/bin/python3", "not this")
    updater.install_from_zip(zp, app, data)
    assert (app / ".python/bin/python3").read_text() == "deck python"
    mode = (app / "steamdeck/voxpilot-game.sh").stat().st_mode
    assert mode & stat.S_IXUSR


def test_deck_scripts_are_sound():
    d = ROOT / "steamdeck"
    for name in ("install.sh", "get.sh", "voxpilot.sh", "voxpilot-game.sh"):
        src = (d / name).read_bytes()
        assert src.startswith(b"#!/bin/bash\n") and b"\r\n" not in src, name
    game = (d / "voxpilot-game.sh").read_text()
    assert '"$@"' in game and "--headless --with-game" in game and "-u LD_PRELOAD" in game
    inst = (d / "install.sh").read_text()
    assert "requirements.txt" in inst and "download_model.py" in inst and "60-voxpilot-uinput.rules" in inst
    assert "espeakng-loader" in (ROOT / "requirements.txt").read_text()
    import subprocess
    import shutil
    if shutil.which("bash"):
        for name in ("install.sh", "get.sh", "voxpilot.sh", "voxpilot-game.sh"):
            r = subprocess.run(["bash", "-n", str(d / name)], capture_output=True, text=True)
            assert r.returncode == 0, (name, r.stderr)


def test_both_editions_share_one_codebase():
    """One VoxPilot for Windows and the Steam Deck: same package, same version, same updater and repo."""
    from voxpilot import updater, GITHUB_REPO, __version__
    assert (ROOT / "setup.bat").exists() and (ROOT / "steamdeck/install.sh").exists()
    assert updater.API.endswith(GITHUB_REPO) and __version__
    assert ".python" in updater.KEEP and ".venv" in updater.KEEP
