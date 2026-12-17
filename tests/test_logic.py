import pytest
"""Run with:  python -m pytest tests   (or just: python tests/test_logic.py)"""
import ast
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from voxpilot import binds_import, keys
from voxpilot.matcher import Matcher, expand, normalize
from voxpilot.profiles import Store
from voxpilot.starter import elite_profile


def cmd(phrases, words=(), no_act=False, name="x"):
    return {"id": name, "phrases": phrases, "enabled": True, "activation": list(words),
            "no_activation": no_act, "actions": [{"type": "key", "key": "L"}]}


def test_expand():
    assert expand("[deploy|lower] landing gear") == ["deploy landing gear", "lower landing gear"]
    assert expand("[deploy|] landing gear") == ["deploy landing gear", "landing gear"]
    assert expand("[a;b] c") == ["a c", "b c"]
    assert normalize("4 pips to Engines!") == "four pips to engines"
    assert normalize("throttle 75") == "throttle seventy five"


def test_multiple_activation_words():
    gear = cmd(["landing gear"], ["computer"], name="gear")
    gal = cmd(["galaxy map"], ["navigator"], name="gal")
    anyw = cmd(["lights"], [], name="lights")
    panic = cmd(["emergency stop"], [], no_act=True, name="panic")
    m = Matcher(commands=[gear, gal, anyw, panic], activation_words=["computer", "navigator"],
                window_seconds=5, continuous=False)
    t = 100.0
    # asleep: plain command ignored
    assert m.handle("landing gear", now=t).kind == "asleep"
    # right word + command in one phrase
    r = m.handle("computer landing gear", now=t)
    assert r.kind == "command" and r.command is gear
    # wrong word for that command
    assert m.handle("navigator landing gear", now=t).kind == "wrong_word"
    assert m.handle("navigator galaxy map", now=t).command is gal
    # a command with no words listed accepts any activation word
    assert m.handle("navigator lights", now=t).command is anyw
    assert m.handle("computer lights", now=t).command is anyw
    # no-activation command always works
    assert m.handle("emergency stop", now=t).kind == "command"
    # wake alone opens a window bound to that word
    assert m.handle("navigator", now=t).kind == "wake"
    assert m.handle("landing gear", now=t + 1).kind == "wrong_word"
    assert m.handle("galaxy map", now=t + 1).command is gal
    # …and the crew member stops listening once the command fires
    assert m.handle("galaxy map", now=t + 2).kind == "asleep"
    m.handle("navigator", now=t)
    # window expires
    assert m.handle("galaxy map", now=t + 10).kind == "asleep"
    # sleep phrase
    m.handle("computer", now=t + 20)
    assert m.handle("that's all", now=t + 21).kind == "sleep"
    assert m.handle("landing gear", now=t + 22).kind == "asleep"


def test_stops_listening_after_command():
    gear = cmd(["landing gear"], ["computer"])
    m = Matcher(commands=[gear], activation_words=["computer"], window_seconds=5)  # default: not continuous
    m.handle("computer", now=0)
    assert m.handle("landing gear", now=1).kind == "command"
    assert not m.is_awake(now=1.1)
    assert m.handle("landing gear", now=2).kind == "asleep"
    assert m.tick(now=10, prompt_after=3) is None  # no sign-off after a command closed the window
    m.handle("computer landing gear", now=20)
    assert not m.is_awake(now=20.1)


def test_continuous_window():
    gear = cmd(["landing gear"], ["computer"])
    m = Matcher(commands=[gear], activation_words=["computer"], window_seconds=5, continuous=True)
    m.handle("computer", now=0)
    assert m.handle("landing gear", now=4).kind == "command"
    assert m.handle("landing gear", now=8).kind == "command"  # window was extended at t=4
    assert m.handle("landing gear", now=20).kind == "asleep"


def test_grammar_and_modes():
    gear = cmd(["landing gear"], ["computer"])
    gal = cmd(["galaxy map"], ["navigator"])
    m = Matcher(commands=[gear, gal], activation_words=["computer", "navigator"])
    g = m.grammar()
    assert "computer landing gear" in g and "navigator galaxy map" in g
    assert "navigator landing gear" not in g
    assert g[-1] == "[unk]"
    m.mode = "always"
    m.rebuild()
    assert m.handle("landing gear").kind == "command"
    assert m.handle("computer landing gear").kind == "command"
    # activation mode with no words falls back to always-listening
    m2 = Matcher(commands=[gear], activation_words=[], mode="activation")
    assert m2.handle("landing gear").kind == "command"


def test_low_confidence_and_unk():
    m = Matcher(commands=[cmd(["landing gear"])], activation_words=["computer"], min_confidence=0.6)
    assert m.handle("computer landing gear", confidence=0.3).kind == "low_confidence"
    assert m.handle("[unk]").kind == "unknown"


def test_starter_profile_no_duplicates():
    p = elite_profile()
    m = Matcher(commands=p["commands"], activation_words=p["activation_words"])
    assert not m.duplicates, m.duplicates
    for c in p["commands"]:
        for a in c["actions"]:
            if a["type"] == "key":
                assert a["key"] in keys.SCAN
                assert all(x in keys.SCAN for x in a["mods"])


BINDS = """<?xml version="1.0" encoding="UTF-8" ?>
<Root PresetName="Custom" MajorVersion="4" MinorVersion="0">
  <LandingGearToggle>
    <Primary Device="Keyboard" Key="Key_G" />
    <Secondary Device="{NoDevice}" Key="" />
  </LandingGearToggle>
  <GalaxyMapOpen>
    <Primary Device="231D0200" Key="Joy_5" />
    <Secondary Device="Keyboard" Key="Key_M">
      <Modifier Device="Keyboard" Key="Key_LeftControl" />
    </Secondary>
  </GalaxyMapOpen>
  <ResetPowerDistribution>
    <Primary Device="Keyboard" Key="Key_Numpad_5" />
  </ResetPowerDistribution>
  <IncreaseEnginesPower>
    <Primary Device="Keyboard" Key="Key_Numpad_8" />
  </IncreaseEnginesPower>
  <ToggleCargoScoop>
    <Primary Device="231D0200" Key="Joy_3" />
  </ToggleCargoScoop>
</Root>"""


def test_binds_import():
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "Custom.4.0.binds"
        f.write_text(BINDS)
        b = binds_import.parse_binds(f)
        assert b["LandingGearToggle"] == ("G", [])
        assert b["GalaxyMapOpen"] == ("M", ["LeftCtrl"])
        assert "ToggleCargoScoop" not in b  # joystick only
        p = elite_profile()
        rep = binds_import.import_into(p, f)
        gear = next(c for c in p["commands"] if c.get("ed_bind") == "LandingGearToggle")
        assert gear["actions"][0]["key"] == "G"
        assert any(e["action"] == "GalaxyMapOpen" for e in rep["added"])
        scoop = next(c for c in p["commands"] if c.get("ed_bind") == "ToggleCargoScoop")
        assert scoop["enabled"] is False
        combo = next(c for c in p["commands"] if c.get("ed_combo"))
        assert combo["actions"][0]["key"] == "Numpad5" and combo["actions"][2]["key"] == "Numpad8"


def test_store_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        s = Store(Path(d) / "profiles", Path(d) / "settings.json")
        p = elite_profile()
        s.save(p)
        assert s.list_profiles() == ["Elite Dangerous"]
        assert s.load("Elite Dangerous")["activation_words"] == ["computer", "navigator", "tactical", "fighter"]
        assert s.unique_name("Elite Dangerous") == "Elite Dangerous 2"


def test_privacy_no_audio_or_transcript_writing():
    """No module may record audio, write audio/log files, or use the network, except:
    profiles.py writes config JSON; voicegen.py sends *reply text* to ElevenLabs and caches clips;
    updater.py downloads new versions from GitHub; finder.py sends *station searches* to Spansh; riches.py sends
    *route requests* (start system, jump range, preferences) to Spansh; trade.py sends *trade route requests*
    (start station, cargo, capital, preferences) to Spansh; routes.py sends *neutron route requests* (from, to,
    jump range) to Spansh; hudmod.py downloads the 3DMigoto engine from GitHub when you click Install; eddn.py
    sends *journal game data* (scans, jumps, dockings; no audio, no transcripts) to EDDN.
    None of those may touch the microphone or recognisers. Reading files is allowed only where it's
    needed: Elite's journal (journal.py) and a screenshot you pick for the HUD preview (hudeditor.py).
    Writing is allowed for settings (profiles, hudcolor themes + Elite's colour file, VoxPilot's HUD mod files
    in the game folder (hudmod.py), binds backups)."""
    banned_imports = {"wave", "soundfile", "scipy", "pydub", "logging", "requests", "urllib", "socket", "http"}
    files = list((ROOT / "voxpilot").glob("*.py")) + list((ROOT / "voxpilot" / "engines").glob("*.py"))
    assert len(files) > 15
    for py in files:
        tree = ast.parse(py.read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    imported.add("." + (node.module or ""))
                else:
                    imported.add((node.module or "").split(".")[0])
        net_ok = py.name in ("voicegen.py", "updater.py", "finder.py", "riches.py", "trade.py", "routes.py",
                              "hudmod.py", "eddn.py", "net.py")
        allowed = {"urllib"} if net_ok else set()
        assert not (banned_imports - allowed) & imported, f"{py.name} imports {imported & banned_imports}"
        if net_ok:
            assert not {"sounddevice", "vosk", "faster_whisper", ".engine", ".engines", ".controller"} & imported, (py.name, imported)
        if py.name not in ("profiles.py", "voicegen.py", "updater.py", "hudcolor.py", "hudmod.py",
                           "binds_import.py", "journal.py", "linux.py", "headless.py"):
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    f = node.func
                    if isinstance(f, ast.Name) and f.id == "open":
                        raise AssertionError(f"{py.name} opens a file")
                    if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and \
                            f.value.id in ("webbrowser", "Image", "url_opener"):
                        continue   # opening a web page / reading an image you picked / a web request (net.py)
                    if isinstance(f, ast.Attribute) and f.attr in ("write_text", "write_bytes", "open"):
                        raise AssertionError(f"{py.name} writes a file ({f.attr})")
    # Steam Deck: linux.py opens only the virtual keyboard device, and speech goes straight to the player (never
    # a file); headless.py writes only its "running" marker (a process id), and prints, never logs to a file
    lin = (ROOT / "voxpilot" / "linux.py").read_text(encoding="utf-8")
    assert lin.count("os.open(") == 1 and 'path: str = "/dev/uinput"' in lin
    import re as _re
    assert "write_text" not in lin and "write_bytes" not in lin and not _re.search(r"(?<![\w.])open\(", lin)
    hl = (ROOT / "voxpilot" / "headless.py").read_text(encoding="utf-8")
    assert hl.count("write_text(") == 1 and "pidfile.write_text(str(os.getpid()))" in hl and " open(" not in hl
    # engines keep audio queues bounded and never log
    eng = ROOT / "voxpilot" / "engines"
    vosk_src = (eng / "vosk_engine.py").read_text(encoding="utf-8")
    assert "Queue(maxsize=" in vosk_src and "SetLogLevel(-1)" in vosk_src
    for name in ("whisper_engine.py", "smart_engine.py"):
        src = (eng / name).read_text(encoding="utf-8")
        assert "Queue(maxsize=" in src, name
        # free transcripts must never be emitted: only matched command phrases
        assert '_emit("final", text' not in src and '_emit("final", heard' not in src, name
        assert "discarded" in src, name


def test_snap_to_grammar():
    from voxpilot.engines.common import bias_prompt, snap_to_grammar
    g = ["computer deploy landing gear", "computer retract landing gear", "tactical deploy heat sink",
         "navigator open galaxy map", "computer", "[unk]"]
    assert snap_to_grammar("Computer, deploy landing gear.", g)[0] == "computer deploy landing gear"
    assert snap_to_grammar("computer deploy the landing gear", g)[0] == "computer deploy landing gear"
    assert snap_to_grammar("tactical deploy heatsink", g)[0] == "tactical deploy heat sink"
    assert snap_to_grammar("navigator open the galaxy map please", g)[0] == "navigator open galaxy map"
    assert snap_to_grammar("what's for dinner tonight", g)[0] is None
    assert snap_to_grammar("", g)[0] is None
    assert "computer" in bias_prompt(g)


def test_energy_vad():
    import numpy as np
    from voxpilot.engines.common import EnergyVAD
    rate = 16000
    vad = EnergyVAD(rate, end_silence=0.3)
    block = rate // 20
    quiet = np.zeros(block, dtype=np.float32) + 0.001
    loud = (np.sin(np.arange(block) / 5.0) * 0.3).astype(np.float32)
    out = None
    for _ in range(10):
        assert vad.feed(quiet) is None
    for _ in range(10):
        assert vad.feed(loud) is None
    for _ in range(10):
        r = vad.feed(quiet)
        out = r if r is not None else out
    assert out is not None and out.size >= 10 * block


def test_engine_registry():
    from voxpilot.engines import ENGINES, is_installed
    assert set(ENGINES) == {"smart", "vosk", "windows", "whisper"}
    for e in ENGINES:
        ok, why = is_installed(e)
        assert isinstance(ok, bool) and why


def test_updater_versions_and_install():
    import zipfile
    from voxpilot import updater
    assert updater.is_newer("1.2.0", "1.1.0") and updater.is_newer("v1.10", "1.9.9")
    assert not updater.is_newer("1.1.0", "1.1.0") and not updater.is_newer("1.0.9", "1.1.0")
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        app = d / "app"
        (app / "voxpilot").mkdir(parents=True)
        (app / "voxpilot" / "old_module.py").write_text("x=1")
        (app / "voxpilot" / "gui.py").write_text("old")
        (app / "VoxPilot.pyw").write_text("old")
        (app / "requirements.txt").write_text("vosk")
        (app / "data").mkdir()
        (app / "data" / "settings.json").write_text('{"mine": true}')
        zp = d / "u.zip"
        with zipfile.ZipFile(zp, "w") as z:
            z.writestr("crocomiredev-VoxPilot-abc/VoxPilot.pyw", "new")
            z.writestr("crocomiredev-VoxPilot-abc/voxpilot/gui.py", "new")
            z.writestr("crocomiredev-VoxPilot-abc/requirements.txt", "vosk\nnumpy")
            z.writestr("crocomiredev-VoxPilot-abc/data/settings.json", "{}")  # must be ignored
        r = updater.install_from_zip(zp, app, app / "data")
        assert (app / "VoxPilot.pyw").read_text() == "new"
        assert (app / "voxpilot" / "gui.py").read_text() == "new"
        assert not (app / "voxpilot" / "old_module.py").exists()
        assert (app / "data" / "settings.json").read_text() == '{"mine": true}'
        assert r["requirements_changed"]
        assert (Path(r["backup"]) / "voxpilot" / "gui.py").read_text() == "old"
        bad = d / "bad.zip"
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("../evil.py", "x")
        try:
            updater.install_from_zip(bad, app, app / "data")
            raise AssertionError("unsafe zip accepted")
        except ValueError:
            pass


def test_multiple_stop_phrases():
    m = Matcher(commands=[cmd(["landing gear"], ["computer"])], activation_words=["computer"],
                sleep_phrase="that's all, dismissed, [stand|] down")
    assert m.sleep_norms == ["that's all", "dismissed", "stand down", "down"]
    for p in ("dismissed", "stand down"):
        m.handle("computer", now=0)
        assert m.handle(p, now=1).kind == "sleep"
    assert "dismissed" in m.grammar()


def test_pause_prompt_and_timeout():
    m = Matcher(commands=[cmd(["landing gear"], ["computer"])], activation_words=["computer"], window_seconds=6)
    m.handle("computer", now=0)
    assert m.tick(now=1, prompt_after=3) is None
    assert m.tick(now=3.1, prompt_after=3) == ("prompt", "computer")
    assert m.tick(now=4, prompt_after=3) is None           # only asks once
    assert m.is_awake(now=8.5)                             # prompt gave you more time
    assert m.tick(now=9.2, prompt_after=3) == ("timeout", "computer")
    # one-breath commands don't trigger prompts or sign-offs
    m.handle("computer landing gear", now=20)
    assert m.tick(now=24, prompt_after=3) is None
    assert m.tick(now=27, prompt_after=3) is None
    # giving a command after waking means no "Sir?"
    m.handle("computer", now=40)
    m.handle("landing gear", now=41)
    assert m.tick(now=44, prompt_after=3) is None


def test_replies():
    from voxpilot.replies import ReplyPicker, parse_lines, role_for
    import random
    c = {"id": "g", "activation": ["computer"],
         "reply": {"mode": "custom", "lines": ["deploy|lower => Deploying landing gear, sir.",
                                                "retract => Retracting landing gear, sir.", "Landing gear, sir."]}}
    rp = ReplyPicker(random.Random(1))
    assert rp.for_command(c, "computer lower landing gear", None) == "Deploying landing gear, sir."
    assert rp.for_command(c, "retract landing gear", None) == "Retracting landing gear, sir."
    assert rp.for_command(c, "landing gear", None) == "Landing gear, sir."
    role = {"acks": ["Yes, sir.", "On it, sir."], "wake": ["Sir?"], "prompt": [], "timeout": ["Standing by."]}
    a1 = rp.for_command({"id": "x", "reply": {"mode": "ack"}}, "x", role)
    a2 = rp.for_command({"id": "x", "reply": {"mode": "ack"}}, "x", role)
    assert {a1, a2} == {"Yes, sir.", "On it, sir."}          # no back-to-back repeats
    assert rp.for_command({"reply": {"mode": "none"}}, "x", role) is None
    assert rp.for_role(role, "prompt") is None               # emptied list = silent
    assert parse_lines(["a|b => Hi", "Plain"]) == [(["a", "b"], "Hi"), (None, "Plain")]
    prof = {"roles": {"computer": role, "fighter": {"acks": ["Wilco!"]}}, "activation_words": ["computer", "fighter"]}
    assert role_for(prof, c, "fighter")[0] == "fighter"
    assert role_for(prof, c, None)[0] == "computer"


def test_profile_upgrade_adds_fighter_and_voices():
    from voxpilot.starter import TEMPLATES, make_command, upgrade_profile
    old = {"name": "Elite Dangerous", "version": 1, "activation_words": ["computer", "navigator", "tactical"],
           "target_window": "", "commands": [make_command(t) for t in TEMPLATES if t[4] and t[2] != "fighter"]}
    for c in old["commands"]:
        c.pop("reply")
    assert upgrade_profile(old)
    assert "fighter" in old["activation_words"] and old["roles"]["fighter"]["voice_id"]
    assert sum(c["category"] == "Fighter" for c in old["commands"]) >= 7
    hp = next(c for c in old["commands"] if c["ed_bind"] == "DeployHardpointToggle")
    assert any("Deploying hardpoints" in l for l in hp["reply"]["lines"])
    assert not upgrade_profile(old)  # second run changes nothing
    m = Matcher(commands=old["commands"], activation_words=old["activation_words"])
    assert not m.duplicates


def test_voice_cache_and_key_storage():
    from voxpilot.voicegen import ClipCache, protect, unprotect
    with tempfile.TemporaryDirectory() as d:
        cc = ClipCache(Path(d))
        p = cc.store("v1", "m", "Yes, sir.", b"\x00\x01" * 100)
        assert p.exists() and p.read_bytes()[:4] == b"RIFF" and cc.has("v1", "m", "Yes, sir.")
        assert not cc.has("v2", "m", "Yes, sir.")
    assert unprotect(protect("sk_test_123")) == "sk_test_123"
    assert "sk_test_123" not in protect("sk_test_123")


def test_backup_voice_used_when_main_voice_unavailable():
    from voxpilot import voicegen
    calls = []

    class FakeClient:
        def tts_pcm(self, text, vid):
            calls.append(vid)
            if vid == "library_voice":
                raise voicegen.ElevenLabsError("ElevenLabs error 404: voice_not_found")
            return b"\x00\x00" * 50
    with tempfile.TemporaryDirectory() as d:
        bank = voicegen.VoiceBank({"elevenlabs_key": voicegen.protect("k"), "el_auto": True},
                                  cache=voicegen.ClipCache(Path(d)))
        bank.client = lambda: FakeClient()
        p = bank.clip("Acknowledged.", ["library_voice", "backup"])
        assert p and p.parent.name == "backup"
        bank.clip("Executing.", ["library_voice", "backup"])
        assert calls == ["library_voice", "backup", "backup"]  # bad voice remembered for the session
        assert bank.cached("Acknowledged.", ["library_voice", "backup"]) == p
        # without auto-generate, nothing is fetched
        bank.settings["el_auto"] = False
        assert bank.clip("New line.", ["backup"]) is None

def test_whisper_imports_without_pyav():
    """faster-whisper imports PyAV at load time; VoxPilot must still work when PyAV can't be installed."""
    import importlib
    with tempfile.TemporaryDirectory() as d:
        pkg = Path(d) / "faster_whisper"
        pkg.mkdir()
        (pkg / "audio.py").write_text("import av\ndef decode_audio(f):\n    return av.open(f)\n")
        (pkg / "__init__.py").write_text("from faster_whisper.audio import decode_audio\nclass WhisperModel: pass\n")
        sys.path.insert(0, d)
        saved = {k: sys.modules.pop(k) for k in list(sys.modules) if k == "av" or k.startswith("faster_whisper")}
        try:
            import builtins
            real_import = builtins.__import__

            def no_av(name, *a, **k):
                if name == "av" and "av" not in sys.modules:  # PyAV not installed
                    raise ImportError("no PyAV")
                return real_import(name, *a, **k)
            builtins.__import__ = no_av
            try:
                from voxpilot.engines import whisper_engine
                importlib.reload(whisper_engine)
                WM = whisper_engine._import_whisper()
            finally:
                builtins.__import__ = real_import
            assert WM.__name__ == "WhisperModel"
            try:
                sys.modules["av"].open
                raise AssertionError("stub should refuse use")
            except ImportError:
                pass
        finally:
            sys.path.remove(d)
            for k in [k for k in sys.modules if k == "av" or k.startswith("faster_whisper")]:
                del sys.modules[k]
            sys.modules.update(saved)


def test_whisper_installer_falls_back_without_pyav():
    from voxpilot import engines
    calls, logs = [], []
    real = engines._pip

    def fake(args, log=None, quiet_fail=False):
        calls.append(args)
        return len(calls) != 1  # first (normal) install fails like the PyAV build error
    engines._pip = fake
    try:
        assert engines.install_engine("whisper", log=lambda m, lvl="info": logs.append(m))
    finally:
        engines._pip = real
    assert "--no-deps" in calls[1] and "ctranslate2" in calls[2]
    assert any("PyAV" in m for m in logs)


def test_whisper_falls_back_to_cpu_when_cuda_libs_missing():
    import queue as q
    from voxpilot.engines import whisper_engine as we

    class Seg:
        text = " computer deploy landing gear"

    class FakeModel:
        made = []

        def __init__(self, size, device, compute_type, download_root):
            self.device = device
            FakeModel.made.append(device)

        def transcribe(self, audio, **kw):
            if self.device == "cuda":
                raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")
            return [Seg()], None
    ev = q.Queue()
    L = we.WhisperListener(ev, options={"whisper_model": "base.en"})
    L._WhisperModel, L._size = FakeModel, "base.en"
    L.options["activation_words"] = ["computer"]
    L._cuda_devices = lambda: 1
    model, used = L._load("auto")
    assert used == "cpu" and FakeModel.made == ["cuda", "cpu"]
    kinds = [e[0] for e in list(ev.queue)]
    assert "warn" in kinds  # user is told about GPU support
    # explicit GPU choice also falls back
    FakeModel.made.clear()
    assert L._load("cuda")[1] == "cpu"
    # a CUDA failure mid-session switches to CPU and still recognises the command
    import numpy as np
    L._device_used = "cuda"
    cuda_model = FakeModel("base.en", "cuda", "float16", "")
    new_model = L._recognise(cuda_model, np.zeros(16000, np.float32), ["computer deploy landing gear", "[unk]"], "")
    assert new_model.device == "cpu" and L._device_used == "cpu"
    finals = [e for e in list(ev.queue) if e[0] == "final"]
    assert finals and finals[-1][1] == "computer deploy landing gear"
    assert we.gpu_lib_error(RuntimeError("Library cublas64_12.dll is not found"))


def _elite_matchers():
    from voxpilot.intent import IntentMatcher
    from voxpilot.starter import TEMPLATES, four_pips_command, make_command
    cmds = [make_command(t, key="K") for t in TEMPLATES] + [four_pips_command()]
    words = ["computer", "navigator", "tactical", "fighter"]
    m = Matcher(commands=cmds, activation_words=words, sleep_phrase="that's all, dismissed, stand down")
    groups = {p: c["id"] for p, c in m.phrase_map.items()}
    return m, IntentMatcher.from_grammar(m.grammar(), words, groups)


def test_intent_matcher_understands_natural_phrasing():
    m, im = _elite_matchers()
    expect = {
        "navigator open left panel": "FocusLeftPanel",
        "navigator open the left panel": "FocusLeftPanel",
        "navigate her open left panel": "FocusLeftPanel",
        "navigator open the right panel": "FocusRightPanel",
        "navigator show me the galaxy map": "GalaxyMapOpen",
        "navigator open the system map": "SystemMapOpen",
        "computer put the landing gear down": "LandingGearToggle",
        "computer deploy landing gears": "LandingGearToggle",
        "tactical fire heat sinks": "DeployHeatSink",
        "tactical deploy the hard points": "DeployHardpointToggle",
        "computer turn the lights off": "ShipSpotLightToggle",
        "tactical select highest threat": "SelectHighestThreat",
        "computer engage the frame shift drive": "HyperSuperCombination",
        "fighter attack my target": "OrderFocusTarget",
    }
    for said, bind in expect.items():
        r = im.match(said)
        assert r.phrase, (said, r)
        h = m.handle(r.phrase)
        assert h.kind == "command" and h.command.get("ed_bind") == bind, (said, r.phrase, h.kind)
    assert im.match("navigator").phrase == "navigator"
    assert im.match("dismissed").phrase == "dismissed"
    assert im.match("what's for dinner tonight").phrase is None
    vague = im.match("navigator open panel")
    assert vague.phrase is None and vague.unclear


def test_smart_engine_decisions():
    from voxpilot.engines.smart_engine import decide
    m, im = _elite_matchers()
    # strict grammar forced "open left panel" onto the galaxy map; the free transcript overrules it
    r = decide(im, "navigator open the left panel", "navigator open galaxy map", 0.8)
    assert r[0] == "final" and m.handle(r[1]).command["ed_bind"] == "FocusLeftPanel"
    # agreement gives high confidence
    r = decide(im, "navigator left panel", "navigator left panel", 0.9)
    assert r[0] == "final" and r[2] >= 0.97
    # strict recogniser heard a command in noise, but nothing was actually said: press nothing
    assert decide(im, "", "tactical deploy heat sink", 0.7) == ("none",)
    # chit-chat that the strict recogniser forced onto a command is rejected
    assert decide(im, "i think we should get dinner", "computer boost", 0.65)[0] == "none"
    # vague request: unclear, nothing pressed
    assert decide(im, "navigator open panel", "", 0)[0] == "unclear"


def test_windows_engine_decisions():
    from voxpilot.engines.windows_engine import decide_windows
    from voxpilot.intent import IntentMatcher
    from voxpilot.starter import TEMPLATES, make_command
    m, im = _elite_matchers()
    # dictation catches what the command grammar would have forced elsewhere
    r = decide_windows(im, "dict", "navigator open the galaxy map", 0.7)
    assert r[0][0] == "final" and m.handle(r[0][1][0]).command["ed_bind"] == "GalaxyMapOpen"
    r = decide_windows(im, "dict", "navigator open the left panel", 0.7)
    assert m.handle(r[0][1][0]).command["ed_bind"] == "FocusLeftPanel"
    # near-tie between two different commands in the command grammar: don't guess
    r = decide_windows(im, "cmd", "navigator open comms", 0.55, "navigator open galaxy map", 0.52)
    assert r[0][0] == "unclear"
    # a clear command-grammar result goes straight through
    r = decide_windows(im, "cmd", "navigator open galaxy map", 0.9)
    assert r == [("final", ("navigator open galaxy map", 0.9))]
    # galaxy map switched off (no key bound): explain instead of pressing comms
    cmds = [make_command(t, key=("K" if t[0] != "GalaxyMapOpen" else None)) for t in TEMPLATES]
    words = ["computer", "navigator", "tactical", "fighter"]
    mm = Matcher(commands=cmds, activation_words=words)
    disabled = [x for c in cmds if not c["enabled"] for raw in c["phrases"] for x in expand(raw)]
    im2 = IntentMatcher.from_grammar(mm.grammar(), words, {p: c["id"] for p, c in mm.phrase_map.items()}, disabled)
    r = decide_windows(im2, "dict", "navigator open galaxy map", 0.7)
    assert r[0][0] == "disabled" and "galaxy map" in r[0][1][0]
    # chatter with an activation word
    assert decide_windows(im, "dict", "navigator how are you today", 0.6)[0][0] in ("nomatch", "unclear")
    assert decide_windows(im, "dict", "pass me the salt", 0.6) == []


def test_profile_v3_upgrade_adds_open_phrases():
    from voxpilot.starter import OLD_PHRASES_V2, TEMPLATES, make_command, upgrade_profile
    p = {"name": "Elite Dangerous", "version": 2, "activation_words": ["computer", "navigator", "tactical", "fighter"],
         "roles": {}, "commands": [make_command(t, key="K") for t in TEMPLATES]}
    for c in p["commands"]:
        if c["ed_bind"] in OLD_PHRASES_V2:
            c["phrases"] = list(OLD_PHRASES_V2[c["ed_bind"]])
    right = next(c for c in p["commands"] if c["ed_bind"] == "FocusRightPanel")
    right["phrases"] = ["my custom right panel phrase"]           # user-edited: keep it, add the new forms
    right_reply = dict(right["reply"])
    from voxpilot.starter import PROFILE_VERSION
    assert upgrade_profile(p) and p["version"] == PROFILE_VERSION
    left = next(c for c in p["commands"] if c["ed_bind"] == "FocusLeftPanel")
    assert "navigator open left panel" in Matcher(commands=[left], activation_words=["navigator"]).grammar()
    assert right["phrases"][0] == "my custom right panel phrase"
    assert "[open|show|focus|] [the|] [systems panel|right panel|ship panel]" in right["phrases"]
    assert len(right["phrases"]) == len(set(right["phrases"]))
    assert right["reply"] == right_reply                          # v1->v2 steps don't re-run
    assert not upgrade_profile(p)


def test_crew_board_helpers():
    import importlib
    import types
    if "tkinter" not in sys.modules:  # the board module imports tkinter; logic below doesn't need a display
        fake = types.ModuleType("tkinter")
        fake.Toplevel = type("Toplevel", (), {})
        fake.Frame = type("Frame", (), {})
        fake.TclError = Exception
        fake.font = types.ModuleType("tkinter.font")
        sys.modules["tkinter"], sys.modules["tkinter.font"] = fake, fake.font
    cb = importlib.import_module("voxpilot.crewboard")
    assert cb.mix("#000000", "#ffffff", 0.5) == "#808080" and cb.mix("#123456", "#abcdef", 0) == "#123456"
    assert cb.ease_out(0) == 0 and cb.ease_out(1) == 1 and 0.5 < cb.ease_out(0.5) < 1
    assert cb.ease_in_out(0.5) == 0.5
    assert cb.display_forms(["[open|show|focus|] [the|] [navigation panel|nav panel|left panel]"]) == \
        ("navigation panel", ["nav panel", "left panel"])
    assert cb.display_forms(["[deploy|lower] landing gear", "landing gear"])[0] == "landing gear"
    assert cb.display_forms(["[engage|charge|] frame shift drive", "[punch it|engage]"])[0] == "frame shift drive"
    rects = cb.grid_layout(4, 760, 500)
    assert len(rects) == 4 and all(r[2] <= 760 and r[3] <= 500 for r in rects)
    assert len({(r[0], r[1]) for r in rects}) == 4  # no overlaps
    assert cb.grid_layout(3, 380, 600)[1][0] == cb.grid_layout(3, 380, 600)[0][0]  # narrow: one column
    assert cb.fit_columns(12, 300, 44, 700) == 2 and cb.fit_columns(5, 400, 44, 700) == 1
    p = elite_profile()
    m = Matcher(commands=p["commands"], activation_words=p["activation_words"])
    cards = cb.board_data(p, m, {"mode": "activation"})
    assert [c["title"] for c in cards][:4] == ["Computer", "Navigator", "Tactical", "Fighter"]
    nav = next(c for c in cards if c["key"] == "navigator")
    assert any(x["label"] == "navigation panel" and x["key"] == "1" for x in nav["commands"])
    comp = next(c for c in cards if c["key"] == "computer")
    assert any(x["key"] == "Down …" for x in comp["commands"])  # multi-step command
    assert cb.board_data(p, m, {"mode": "always"})[0]["title"] == "Commands"


def test_controller_sends_crew_board_events():
    with tempfile.TemporaryDirectory() as d:
        from voxpilot.controller import Controller
        ctl = Controller(Store(Path(d) / "p", Path(d) / "s.json"))
        ctl.listening = True
        ctl.poll()
        ctl.heard("navigator", 0.9, simulated=True)
        ctl.heard("comms panel", 0.9, simulated=True)
        ev = [e for e in ctl.poll() if e[0] == "crew"]
        assert ev[0] == ("crew", ("wake", "navigator"))
        assert ev[1][1][0] == "command" and ev[1][1][1] == "navigator"
        ctl.heard("tactical", 0.9)
        ctl.matcher.awake_until = 0  # let the window run out
        ctl.poll()
        ev = [e for e in ctl.poll() if e[0] == "crew"]
        ctl.matcher.awake_word, ctl.matcher.awake_until, ctl.matcher.explicit = "tactical", 1.0, True
        ev += [e for e in ctl.poll() if e[0] == "crew"]
        assert ("crew", ("idle",)) in ev
        ctl.shutdown()


FULL_BINDS = """<?xml version="1.0" encoding="UTF-8" ?>
<Root PresetName="MyHotas" MajorVersion="4" MinorVersion="2">
  <KeyboardLayout>en-US</KeyboardLayout>
  <MouseXMode Value="" />
  <YawAxisRaw><Binding Device="231D0200" Key="Joy_XAxis" /></YawAxisRaw>
  <LandingGearToggle><Primary Device="231D0200" Key="Joy_7" /><Secondary Device="Keyboard" Key="Key_G" /></LandingGearToggle>
  <ShipSpotLightToggle><Primary Device="Keyboard" Key="Key_L"><Modifier Device="Keyboard" Key="Key_LeftShift" /></Primary>
    <Secondary Device="{NoDevice}" Key="" /></ShipSpotLightToggle>
  <ToggleCargoScoop><Primary Device="231D0200" Key="Joy_3" /><Secondary Device="{NoDevice}" Key="" /></ToggleCargoScoop>
  <DeployHeatSink><Primary Device="Mouse" Key="Mouse_4" /><Secondary Device="{NoDevice}" Key="" /></DeployHeatSink>
  <GalaxyMapOpen><Primary Device="{NoDevice}" Key="" /><Secondary Device="vJoy" Key="Joy_12" /></GalaxyMapOpen>
  <UseShieldCell><Primary Device="231D0200" Key="Joy_1" /><Secondary Device="231D0201" Key="Joy_2" /></UseShieldCell>
  <SystemMapOpen><Primary Device="{NoDevice}" Key="" /><Secondary Device="{NoDevice}" Key="" /></SystemMapOpen>
  <HumanoidToggleFlashlightButton><Primary Device="Keyboard" Key="Key_F" /></HumanoidToggleFlashlightButton>
  <WeaponColourToggle><Primary Device="Keyboard" Key="Key_F12" /></WeaponColourToggle>
  <PrimaryFire><Primary Device="Mouse" Key="Mouse_1" /></PrimaryFire>
</Root>"""


def test_find_active_binds_picks_newest_version_of_active_preset():
    from voxpilot import binds_import as bi
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "StartPreset.4.start").write_text("MyHotas\nMyHotas\nMyHotas\nMyHotas\n")
        for n in ("MyHotas.4.0.binds", "MyHotas.4.2.binds", "MyHotas.3.0.binds", "Other.4.9.binds"):
            (d / n).write_text(FULL_BINDS)
        p, why = bi.find_active_binds(d)
        assert p.name == "MyHotas.4.2.binds" and "MyHotas" in why
        (d / "StartPreset.4.start").write_text("KeyboardMouseOnly\n")
        for f in d.glob("*.binds"):
            f.unlink()
        p, why = bi.find_active_binds(d)
        assert p is None and "built-in preset" in why


def test_import_replaces_keys_with_users_binds():
    from voxpilot import binds_import as bi
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "MyHotas.4.2.binds"
        f.write_text(FULL_BINDS)
        parsed = bi.parse_binds_full(f)
        assert parsed.usable["LandingGearToggle"].key == "G"                    # keyboard secondary beats HOTAS primary
        assert parsed.usable["ShipSpotLightToggle"].mods == ["LeftShift"]
        assert parsed.usable["DeployHeatSink"].key == "Mouse4"                  # mouse binds are pressable
        assert parsed.usable["GalaxyMapOpen"].device == "vJoy" and parsed.usable["GalaxyMapOpen"].button == 12
        assert parsed.vjoy_device == "vJoy"
        assert "UseShieldCell" in parsed.other_device and "YawAxisRaw" not in parsed.usable
        p = elite_profile()
        rep = bi.import_into(p, f, include_other=True)
        by = {c.get("ed_bind"): c for c in p["commands"] if c.get("ed_bind")}
        assert by["LandingGearToggle"]["actions"][0]["key"] == "G"
        assert by["ShipSpotLightToggle"]["actions"][0] == {"type": "key", "key": "L", "mods": ["LeftShift"],
                                                           "hold_ms": 60, "times": 1, "gap_ms": 80}
        assert by["DeployHeatSink"]["actions"][0]["key"] == "Mouse4"
        assert by["GalaxyMapOpen"]["actions"][0]["type"] == "joy" and by["GalaxyMapOpen"]["actions"][0]["button"] == 12
        # HOTAS-only and unbound actions: default key removed, command switched off
        for b in ("ToggleCargoScoop", "UseShieldCell", "FireChaffLauncher"):
            assert by[b]["enabled"] is False and not [a for a in by[b]["actions"] if a["type"] in ("key", "joy")], b
        assert {e["action"] for e in rep["hotas_only"]} >= {"ToggleCargoScoop", "UseShieldCell"}
        assert any(e["action"] == "LandingGearToggle" and e["old"] == "L" and e["new"] == "G" for e in rep["updated"])
        # other bound actions become (switched-off) commands; continuous ones are skipped
        other = {c["ed_other"]: c for c in p["commands"] if c.get("ed_other")}
        assert "HumanoidToggleFlashlightButton" in other and other["HumanoidToggleFlashlightButton"]["enabled"] is False
        assert other["HumanoidToggleFlashlightButton"]["phrases"] == ["suit toggle flashlight"]
        assert "PrimaryFire" not in other and "WeaponColourToggle" in other
        # importing again is stable
        rep2 = bi.import_into(p, f, include_other=True)
        assert not rep2["updated"] and not rep2["other_added"]
        assert not Matcher(commands=p["commands"], activation_words=p["activation_words"]).duplicates


def test_assign_vjoy_buttons_only_fills_empty_slots():
    from voxpilot import binds_import as bi
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        f = d / "MyHotas.4.2.binds"
        f.write_text(FULL_BINDS)
        r = bi.assign_vjoy_buttons(f, ["ToggleCargoScoop", "SystemMapOpen", "UseShieldCell", "OrbitLinesToggle"],
                                   "vJoy", max_button=32, backup_dir=d / "bk")
        assert Path(r["backup"]).read_text() == FULL_BINDS                     # original kept
        assert set(r["assigned"]) == {"ToggleCargoScoop", "SystemMapOpen", "OrbitLinesToggle"}
        assert r["no_slot"] == ["UseShieldCell"]                                # both slots taken: untouched
        assert 12 not in r["assigned"].values()                                # button 12 already used by Galaxy Map
        parsed = bi.parse_binds_full(f)
        assert parsed.usable["ToggleCargoScoop"].device == "vJoy"
        assert bi.parse_binds_full(f).usable["LandingGearToggle"].key == "G"   # your binds untouched
        root = __import__("xml.etree.ElementTree", fromlist=["x"]).parse(f).getroot()
        assert root.get("PresetName") == "MyHotas" and root.find("ToggleCargoScoop/Primary").get("Key") == "Joy_3"
        # after assigning, an import presses those vJoy buttons
        p = elite_profile()
        bi.import_into(p, f)
        scoop = next(c for c in p["commands"] if c.get("ed_bind") == "ToggleCargoScoop")
        assert scoop["enabled"] and scoop["actions"][0]["type"] == "joy"
    assert bi.is_vjoy("vJoy") and bi.is_vjoy("1234BEAD") and bi.is_vjoy("12340FFB") and not bi.is_vjoy("231D0200")


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except Exception as e:
                fails += 1
                print("FAIL", name, repr(e))
    sys.exit(1 if fails else 0)


# ---------------------------------------------------------------- 1.5.0: station finder, hub, HUD
def test_finder_parses_spoken_searches():
    from voxpilot import finder as f
    q = f.parse("find the nearest station with five slot gatling guns")
    assert q.module == "Multi-Cannon" and q.size == 4 and q.notes          # weapons stop at size 4 (huge)
    q = f.parse("find me a four a gimballed multi cannon within fifty light years")
    assert (q.module, q.size, q.rating, q.mount, q.max_ly) == ("Multi-Cannon", 4, "A", "Gimballed", 50.0)
    q = f.parse("search for a 5a frame shift drive")
    assert (q.module, q.size, q.rating) == ("Frame Shift Drive", 5, "A")
    q = f.parse("where can i buy a python")
    assert q.ship == "Python" and not q.module
    q = f.parse("where can i sell tritium")
    assert q.commodity == "Tritium" and q.selling
    q = f.parse("find a station with a large pad that sells gold")
    assert q.commodity == "Gold" and not q.selling and q.pad == "L"
    q = f.parse("find a raw material trader")
    assert q.trader == "Raw" and "Material Trader" in q.services
    q = f.parse("find shield boosters size 3")
    assert q.module == "Shield Booster" and q.size is None                 # utilities have no size
    assert f.parse("find something nice").empty()
    assert f.plot_request("plot a course to the second one") == 2
    assert f.plot_request("take me there") == 1 and f.plot_request("open galaxy map") is None
    assert f.is_search("find gold") and not f.is_search("open the galaxy map")


def test_finder_request_and_verification():
    from voxpilot import finder as f
    q = f.parse("find a 4a gimballed multi cannon")
    body = f.build_request(q, ref_coords=(1, 2, 3), need_pad="L")
    assert body["filters"]["modules"][0]["class"] == ["4"] and body["filters"]["modules"][0]["rating"] == ["A"]
    assert body["filters"]["has_large_pad"] == {"value": True}
    assert body["reference_coords"] == {"x": 1, "y": 2, "z": 3} and "reference_system" not in body
    assert body["sort"] == [{"distance": {"direction": "asc"}}]
    mc = lambda c, r, m: {"name": "Multi-Cannon", "class": c, "rating": r, "weapon_mode": m}
    good = {"name": "A", "system_name": "S", "distance": 5, "type": "Coriolis Starport", "has_large_pad": True,
            "modules": [mc("4", "A", "Gimballed")]}
    assert f.match_row(q, good).matched == ["4A Gimballed Multi-Cannon"]
    assert f.match_row(q, dict(good, modules=[mc("4", "A", "Fixed")])) is None        # wrong mount
    assert f.match_row(q, dict(good, modules=[mc("3", "A", "Gimballed")])) is None    # wrong size
    assert f.match_row(q, dict(good, type="Drake-Class Carrier")) is None             # carriers off by default
    assert f.match_row(q, dict(good, has_large_pad=False, medium_pads=2), need_pad="L") is None


def test_finder_search_retries_other_filter_layout():
    import urllib.error
    from voxpilot import finder as f
    calls = []

    def post(body):
        calls.append(body)
        if len(calls) == 1:
            raise urllib.error.HTTPError("u", 400, "bad", {}, None)
        return {"count": 1, "results": [{"name": "Jameson Memorial", "system_name": "Shinrarta Dezhra",
                                          "distance": 3.2, "type": "Orbis Starport", "has_large_pad": True,
                                          "ships": [{"name": "Python", "price": 56000000}]}]}
    res = f.search(f.parse("where can i buy a python"), ref_system="Sol", post=post)
    assert len(calls) == 2 and res.stations[0].price == 56000000 and not res.error
    assert "Jameson Memorial" in f.speak_summary(res)
    bad = f.search(f.parse("find gold"), post=lambda b: (_ for _ in ()).throw(urllib.error.URLError("offline")))
    assert "internet" in bad.error


def test_finder_location_and_galaxy_map_keys():
    from voxpilot import finder as f
    w = f.location_from_events([
        {"event": "LoadGame", "Ship": "Anaconda"},
        {"event": "Location", "StarSystem": "Sol", "StarPos": [0, 0, 0], "Docked": True, "StationName": "Galileo"},
        {"event": "Undocked"}, {"event": "FSDJump", "StarSystem": "Wolf 359", "StarPos": [3.9, 6.5, -1.7]}])
    assert (w.system, w.coords, w.ship_kind, w.docked_at) == ("Wolf 359", (3.9, 6.5, -1.7), "anaconda", None)
    assert f.pad_for_ship("anaconda") == "L" and f.pad_for_ship("python") == "M" and f.pad_for_ship("eagle") == "S"
    acts, problems = f.map_actions({"GalaxyMapOpen": {"type": "key", "key": "M", "mods": []}})
    assert acts == [{"type": "key", "key": "M", "mods": [], "times": 1, "hold_ms": 150}] and not problems
    acts, problems = f.map_actions({})
    assert acts[0]["key"] == "M" and any("GalaxyMapOpen" in p for p in problems)   # fell back to Elite's default


def test_engines_route_searches_but_not_commands():
    from voxpilot.engines.common import finder_event
    from voxpilot.engines.windows_engine import decide_windows
    from voxpilot.intent import IntentMatcher
    im = IntentMatcher.from_grammar(["navigator open galaxy map", "navigator galaxy map", "[unk]"], ["navigator"],
                                    {}, [])
    assert finder_event(im, "navigator find the nearest material trader")[0:2] == ("query", "navigator")
    assert finder_event(im, "navigator plot a course to the third one") == ("plot", "navigator", 3)
    assert finder_event(im, "navigator open galaxy map") is None
    assert finder_event(im, "navigator find gold", enabled=False) is None
    assert decide_windows(im, "dict", "navigator find gold", 0.9)[0][0] == "query"
    assert decide_windows(im, "dict", "navigator open galaxy map", 0.9)[0][0] == "final"


def test_hud_colour_only_touches_elites_settings_file(tmp_path):
    """The classic HUD method edits one settings XML, never the game install or its DLLs. (The live method,
    hudmod.py, is tested in test_hudmod.py.)"""
    from voxpilot import hudcolor as hc
    p = tmp_path / "Options" / "Graphics" / "GraphicsConfigurationOverride.xml"
    p.parent.mkdir(parents=True)
    p.write_text("<GraphicsConfig><Other>keep</Other></GraphicsConfig>")
    hc.write_matrix(hc.PRESETS["Ice blue"], path=p, backup_dir=tmp_path / "bk")
    assert hc.read_matrix(p) == hc.PRESETS["Ice blue"] and "<Other>keep</Other>" in p.read_text()
    written = {q for q in tmp_path.rglob("*") if q.is_file()}
    assert written <= {p} | set((tmp_path / "bk").rglob("*"))
    assert "Options" in str(hc.override_path()) and "Graphics" in str(hc.override_path())
    src = (ROOT / "voxpilot" / "hudcolor.py").read_text()
    for bad in ("d3d11", "dxgi", "3dmigoto", ".dll", "Products", "steamapps"):
        assert bad.lower() not in src.lower(), bad


def test_hud_screenshot_recolour_matches_direct_colours():
    np = pytest.importorskip("numpy")
    Image = pytest.importorskip("PIL.Image")
    from voxpilot import hudcolor as hc
    cols = [hc.SAMPLES[k] for k in ("hud", "shield", "hostile", "friendly")]
    def img(m):
        a = np.zeros((8, 40, 3), dtype=np.uint8)
        for i, c in enumerate(cols):
            a[:, i * 10:(i + 1) * 10] = (np.array(hc.transform(c, m)) * 255).astype(np.uint8)
        return Image.fromarray(a)
    shot, want = img(hc.IDENTITY), img(hc.PRESETS["Ice blue"])
    got = hc.recolour_image(shot, hc.PRESETS["Ice blue"], hc.IDENTITY)
    assert np.abs(np.asarray(got, float) - np.asarray(want, float)).max() < 4


def test_hub_layout_keeps_tiles_clear_of_listener():
    pytest.importorskip("tkinter.filedialog")
    from voxpilot.hub import hub_layout, _short
    for w, h, secs in ((1080, 660, [5, 2, 1, 4]), (880, 600, [5, 5, 4, 4]), (1600, 900, [5, 1, 1, 4])):
        rects, heads, lst = hub_layout(w, h, secs)
        assert len(rects) == sum(secs) and len(heads) == len(secs)
        for r in rects:
            assert r[2] <= w and r[3] <= lst[1] - 10, (w, h, r, lst)
    assert _short("https://inara.cz/elite/") == "inara.cz" and _short(r"C:\Games\EDMC.exe").endswith("EDMC.exe")


def test_starter_phrases_never_collide():
    """Every phrase variant of the Elite profile, said with its crew member's word, reaches its own command."""
    from voxpilot.intent import IntentMatcher
    from voxpilot.matcher import Matcher, expand
    from voxpilot.starter import TEMPLATES, four_pips_command, make_command
    cmds = [make_command(t, key=t[4] or "K") for t in TEMPLATES] + [four_pips_command()]
    words = ["computer", "navigator", "tactical", "fighter"]
    m = Matcher(commands=cmds, activation_words=words, mode="activation")
    groups = {ph: c["id"] for ph, c in m.phrase_map.items()}
    im = IntentMatcher.from_grammar(m.grammar(), words, groups, [])
    n, bad = 0, []
    for c in cmds:
        for raw in c["phrases"]:
            for ph in expand(raw):
                n += 1
                r = im.match(f"{c['activation'][0]} {ph}")
                if not r.phrase or groups.get(im.split_word(r.phrase)[1]) != c["id"]:
                    bad.append(ph)
    assert n > 1200 and not bad, bad[:10]


def test_profile_upgrade_adds_natural_phrases_and_keeps_yours():
    from voxpilot.starter import EXTRA_PHRASES, PROFILE_VERSION, elite_profile, upgrade_profile
    p = elite_profile()
    gear = next(c for c in p["commands"] if c.get("ed_bind") == "LandingGearToggle")
    gear["phrases"] = ["[deploy|lower|retract|raise|toggle] landing gear", "wheels please"]   # as saved in 1.4
    p["version"] = 3
    assert upgrade_profile(p) and p["version"] == PROFILE_VERSION
    assert "wheels please" in gear["phrases"]
    assert all(x in gear["phrases"] for x in EXTRA_PHRASES["LandingGearToggle"])
    assert len(gear["phrases"]) == len(set(gear["phrases"]))


def test_plot_course_to_nearest_ordinal_farthest_or_name():
    from voxpilot import finder as f
    from voxpilot.engines.common import finder_event
    from voxpilot.intent import IntentMatcher
    S = [f.Station("Jameson Memorial", "Shinrarta Dezhra", 3.1, 300, "Orbis Starport", "L"),
         f.Station("Big Port", "Wolf 359", 12.3, 80, "Orbis Starport", "L"),
         f.Station("Galileo", "Sol", 14.0, 500, "Ocellus Starport", "L"),
         f.Station("Far Port", "Barnard's Star", 30.5, 1200, "Coriolis Starport", "L")]
    cases = {
        "plot a course to the nearest station": "Jameson Memorial",
        "plot a course to the closest result": "Jameson Memorial",
        "plot a course to the closest one": "Jameson Memorial",
        "set a course for the nearest station": "Jameson Memorial",
        "navigate to the nearest one": "Jameson Memorial",
        "plot a route to the second closest station": "Big Port",
        "plot a course to the farthest one": "Far Port",
        "plot a course to the second farthest station": "Galileo",
        "plot a course to result number 3": "Galileo",
        "plot a course to jameson memorial": "Jameson Memorial",
        "plot a course to wolf three five nine": "Big Port",
        "plot a course to barnards star": "Far Port",
        "head to the closest station": "Jameson Memorial",
    }
    for said, want in cases.items():
        target, _strong = f.plot_course_target(said)
        assert f.pick_station(S, target).name == want, said
    assert f.pick_station(S, f.plot_course_target("plot a course to hutton orbital")[0]) is None
    assert f.pick_station(S, 9) is None
    im = IntentMatcher.from_grammar(["go to supercruise", "jump to the next system", "[unk]"],
                                    ["computer", "navigator"], {}, [])
    assert finder_event(im, "computer go to supercruise") is None          # a ship command, not a course
    assert finder_event(im, "computer jump to the next system") is None
    assert finder_event(im, "navigator go to the closest one") == ("plot", "navigator", 1)
    assert finder_event(im, "navigator plot a course to the nearest station") == ("plot", "navigator", 1)


def _store(tmp_path):
    """A Store that keeps profiles AND settings in the test's temp folder (never the real data/)."""
    from voxpilot.profiles import Store
    return Store(tmp_path / "profiles", tmp_path / "settings.json")


def _elite_intent():
    from voxpilot.intent import IntentMatcher
    from voxpilot.matcher import Matcher
    from voxpilot.starter import TEMPLATES, four_pips_command, make_command
    cmds = [make_command(t, key=t[4] or "K") for t in TEMPLATES] + [four_pips_command()]
    words = ["computer", "navigator", "tactical", "fighter"]
    m = Matcher(commands=cmds, activation_words=words, mode="activation")
    groups = {ph: c["id"] for ph, c in m.phrase_map.items()}
    return cmds, IntentMatcher.from_grammar(m.grammar(), words, groups, [])


def test_finder_never_takes_over_a_command():
    """None of the starter profile's command phrasings may be treated as a search or a course request."""
    from voxpilot.engines.common import finder_event
    from voxpilot.matcher import expand
    cmds, im = _elite_intent()
    taken = [ph for c in cmds for raw in c["phrases"] for ph in expand(raw)
             for fu in (False, True) if finder_event(im, f"{c['activation'][0]} {ph}", True, followup=fu)]
    assert not taken, taken[:10]


def test_finder_natural_phrasing():
    from voxpilot import finder as f
    from voxpilot.engines.common import finder_event
    _cmds, im = _elite_intent()
    kinds = {
        "navigator could you find me a 4a frame shift drive": "query",
        "navigator i'm looking for a raw material trader": "query",
        "navigator where can we offload tritium": "query",
        "navigator who sells low temperature diamonds": "query",
        "navigator i need interstellar factors": "query",
        "navigator nearest material trader": "query",
        "navigator is there a shipyard with an anaconda nearby": "query",
        "navigator take me to the nearest material trader": "query_plot",
        "navigator plot a course to the nearest interstellar factors": "query_plot",
        "navigator set course for the closest result": "plot",
        "navigator i'll take the second one": "plot",
        "navigator plot it": "plot",
    }
    for said, kind in kinds.items():
        e = finder_event(im, said, True)
        assert e and e[0] == kind, (said, e)
    assert f.parse("where can we offload tritium").selling
    assert f.parse("i need to pay off my bounty").services == ["Interstellar Factors Contact"]
    assert f.parse("where can i sell my exploration data").services == ["Universal Cartographics"]
    assert finder_event(im, "navigator show me the galaxy map", True) is None


def test_finder_waits_for_the_rest_of_a_paused_search():
    from voxpilot import finder as f
    from voxpilot.engines.common import finder_event
    _cmds, im = _elite_intent()
    assert f.incomplete("find the nearest station with") and not f.incomplete("find the nearest station with "
                                                                                "five slot gatling guns")
    # while the crew waits, the rest of the sentence comes through without an activation word...
    assert finder_event(im, "five slot gatling guns", True, followup=True) == ("followup", None,
                                                                              "five slot gatling guns")
    assert finder_event(im, "five slot gatling guns", True, followup=False) is None   # ...but only then
    assert finder_event(im, "navigator open galaxy map", True, followup=True) is None  # commands still win
    assert f.bare_plot("the second one") == 2 and f.bare_plot("number three") == 3 and f.bare_plot("gold") is None


def test_listener_ticker_scrolls_and_types_in():
    pytest.importorskip("tkinter.filedialog")
    from voxpilot.hub import ticker_step, ticker_window
    m = lambda t: len(t) * 7
    assert ticker_window("short", 100, m) == "short"
    w = ticker_window("navigator find the nearest station with five slot gatling guns", 140, m)
    assert w.startswith("…") and w.endswith("gatling guns") and m(w) <= 140      # newest words stay visible
    shown, target = "", "computer deploy landing gear"
    frames = 0
    while shown != target:
        shown = ticker_step(shown, target, target)
        frames += 1
        assert target.startswith(shown)
    assert 2 <= frames <= 12                                                     # types in, quickly
    # oldest words dropping off the front don't make it jump back
    old, new = "a b c   ·   hello there", "hello there   ·   next"
    assert new.startswith(ticker_step("hello there", new, old)[:5])


def test_spoken_words_shown_but_never_logged(tmp_path):
    """The ticker's words live in memory only: not in the activity log, not in settings, gone on stop."""
    from voxpilot.controller import Controller
    from voxpilot.profiles import Store
    ctl = Controller(_store(tmp_path))
    ctl.events.put(("said_partial", "navigator find the"))
    ctl.events.put(("said", "navigator find the nearest material trader"))
    ctl.poll()
    assert "material trader" in ctl.said_text()
    assert not any("material trader" in line[2] for line in ctl.log_lines)
    assert "material trader" not in (tmp_path / "settings.json").read_text() if (tmp_path / "settings.json").exists() else True
    ctl.set_show_words(False)
    assert ctl.said_text() == "" and not ctl.settings["show_words"]
    for name in ("smart_engine.py", "whisper_engine.py", "windows_engine.py", "vosk_engine.py"):
        src = (ROOT / "voxpilot" / "engines" / name).read_text()
        assert 'self.options.get("show_words")' in src, name                    # only when you've turned it on


def test_full_sentence_commands_dont_wait_for_the_crew(tmp_path):
    """'Computer, deploy landing gear' in one go, even if the recogniser splits it at the comma: the crew
    doesn't answer the activation word on its own and talk over the rest of the sentence."""
    import time as _t
    from voxpilot.controller import Controller
    from voxpilot.profiles import Store
    ctl = Controller(_store(tmp_path))
    said = []
    ctl.speaker.say = lambda text, *a, **k: said.append(text)
    ctl.listening = True
    assert ctl.heard("computer deploy landing gear").kind == "command"          # one breath
    said.clear()
    ctl.events.put(("final", "computer", 1.0))
    ctl.poll()
    assert said == []                                                            # no instant "listening" line
    ctl.events.put(("final", "deploy landing gear", 1.0))
    ctl.poll()
    _t.sleep(1.1)
    ctl.poll()
    assert said == ["Landing gear deploying."]                                   # only the command's reply
    said.clear()
    ctl.events.put(("final", "computer", 1.0))
    ctl.poll()
    _t.sleep(1.0)
    ctl.poll()
    assert len(said) == 1                                                        # you paused: now it answers


def test_windows_speech_free_dictation_only_for_finder(tmp_path):
    """Windows Speech: free dictation is off by default (it hurt accuracy); station searches use their own
    grammars, where dictation only follows a search/course opener."""
    import json as _json
    from voxpilot import finder as f
    from voxpilot.engines.windows_engine import PS_SCRIPT, decide_windows
    from voxpilot.profiles import DEFAULT_SETTINGS, Store
    assert DEFAULT_SETTINGS["windows_dictation"] is False
    st = _store(tmp_path)
    st.settings_file.parent.mkdir(parents=True, exist_ok=True)
    st.settings_file.write_text(_json.dumps({"settings_version": 4, "windows_dictation": True}))
    s = st.load_settings()
    assert s["windows_dictation"] is False and s["settings_version"] == 5          # upgraded once...
    s["windows_dictation"] = True
    st.save_settings(s)
    assert st.load_settings()["windows_dictation"] is True                          # ...and you can turn it on
    _cmds, im = _elite_intent()
    assert decide_windows(im, "search", "navigator find the nearest station with 5 slot gatling guns", 0.9)[0][0] \
        == "query"
    assert decide_windows(im, "plot", "navigator plot a course to the second one", 0.9) == [("plot", ("navigator", 2))]
    assert decide_windows(im, "dict", "five slot gatling guns", 0.9, followup=True)[0][0] == "followup"
    for h in f.SAPI_SEARCH_HEADS:   # every opener the grammar allows is one the finder understands
        assert f.is_search(h + " gold") or f.is_weak_search(h + " gold") or f.plot_course_target(h + " gold"), h
    for h in f.SAPI_PLOT_HEADS:
        for t in f.SAPI_PLOT_TARGETS:
            assert f.plot_course_target(h + " " + t) is not None, (h, t)
    assert "AppendDictation" in PS_SCRIPT and "$dict.Enabled = $useDictation" in PS_SCRIPT


def test_test_mode_fires_commands_without_pressing(tmp_path):
    import time as _t
    from voxpilot.controller import Controller
    from voxpilot.profiles import Store
    ctl = Controller(_store(tmp_path))
    said, pressed = [], []
    ctl.speaker.say = lambda text, *a, **k: said.append(text)
    ctl.kb.press = lambda *a, **k: pressed.append(a)
    ctl.kb.down = lambda *a: pressed.append(a)
    ctl.set_test_mode(True)
    assert ctl.heard("computer deploy landing gear").kind == "command"
    _t.sleep(0.3)
    assert pressed == [] and said == ["Landing gear deploying."]                 # reply yes, key press no
    assert any("would press L" in line[2] for line in ctl.log_lines)
    ctl.set_test_mode(False)
    ctl.heard("computer deploy landing gear")
    _t.sleep(0.3)
    assert pressed and pressed[0][0] == "L"
    assert "test_mode" not in ctl.settings                                        # never saved: off at next start


def test_crew_doesnt_hear_itself(tmp_path):
    """Through speakers the mic hears the crew; while a line plays (and just after) recognition is ignored,
    so a reply can't trigger another search or wake a crew member and make two voices."""
    import time as _t
    from voxpilot.controller import Controller
    from voxpilot.profiles import Store
    ctl = Controller(_store(tmp_path))

    class L:
        options = {}
    ctl.listener, ctl.listening = L(), True
    said = []
    ctl.speaker.say = lambda text, *a, **k: said.append(text)
    ctl.finder_window = _t.monotonic() + 15
    ctl.speaker.speaking = True
    ctl.events.put(("followup", None, "nearest is big port i found five options gold"))
    ctl.events.put(("final", "tactical", 1.0))
    ctl.poll()
    assert L.options["mute_until"] > _t.monotonic() and not ctl.matcher.is_awake() and said == []
    assert ctl.finder_busy is False
    ctl.speaker.speaking, ctl.speaker.quiet_since = False, _t.monotonic() - 1.0
    ctl.events.put(("final", "computer deploy landing gear", 1.0))
    ctl.poll()
    assert said == ["Landing gear deploying."]
    ctl.settings["ignore_while_speaking"] = False                               # headphones: talk over them
    ctl.speaker.speaking = True
    assert not ctl.crew_talking()
    for name in ("smart_engine.py", "vosk_engine.py", "whisper_engine.py"):
        assert "self._muted()" in (ROOT / "voxpilot" / "engines" / name).read_text(), name


def test_galaxy_map_in_current_system_points_at_the_station(tmp_path):
    import time as _t
    from voxpilot import finder as f
    from voxpilot.controller import Controller
    ctl = Controller(_store(tmp_path))
    said, pressed = [], []
    ctl.speaker.say = lambda text, *a, **k: said.append(text)
    ctl.kb.press = lambda *a, **k: pressed.append(a[0])
    st = f.Station("Big Port", "Wolf 359", 0.0, 80, "Orbis Starport", "L")
    ctl.whereabouts = lambda: f.Whereabouts(system="wolf 359")
    assert ctl.open_galaxy_map(st, word="navigator")
    _t.sleep(1.0)
    assert "already in Wolf 359" in said[-1] and "navigation panel" in said[-1]
    assert pressed == ["M"]                                        # the galaxy map, nothing typed or plotted
    said.clear(); pressed.clear()
    ctl.whereabouts = lambda: f.Whereabouts(system="Wolf 359", docked_at="Big Port")
    ctl.open_galaxy_map(st, word="navigator")
    assert said == ["We're already docked at Big Port, sir."] and pressed == []
    assert f.same_system("Wolf 359", "WOLF 359") and not f.same_system("Wolf 359", "Wolf 1061")


def test_station_finder_lines_never_use_elevenlabs(tmp_path):
    """Searches and courses are spoken with the role's free (non-AI, offline) voice, never ElevenLabs."""
    import importlib.util
    import time as _t
    from voxpilot import systemvoice
    from voxpilot.controller import Controller
    from voxpilot.profiles import Store
    ctl = Controller(_store(tmp_path))
    el_calls, free_calls = [], []
    ctl.bank.clip = lambda text, ids, generate=None: el_calls.append(text)
    real = systemvoice.speak
    systemvoice.speak = lambda text, voice="", rate=190, engine=None, log=None: free_calls.append((text, voice)) or True
    try:
        ctl.say_as("navigator", "Nearest is Big Port in Wolf 359, sir.", live=True)
        ctl.say_as("navigator", "Aye, sir.")                                   # a normal reply may use ElevenLabs
        _t.sleep(0.6)
        assert el_calls == ["Aye, sir."]
        assert ("Nearest is Big Port in Wolf 359, sir.", "win:Microsoft David Desktop") in free_calls
        ctl.profile["roles"]["navigator"]["free_voice_all"] = True              # whole role on the free voice
        ctl.say_as("navigator", "Right away, sir.")
        _t.sleep(0.4)
        assert el_calls == ["Aye, sir."] and free_calls[-1][0] == "Right away, sir."
    finally:
        systemvoice.speak = real
    assert systemvoice.label_for("espeak:en-us+robosoft").startswith("eSpeak NG")
    assert systemvoice.label_for("win:Microsoft Zira Desktop") == "Windows · Zira"
    spec = importlib.util.spec_from_file_location("install_espeak", ROOT / "tools" / "install_espeak.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    asset, tag = mod.pick_msi([{"tag_name": "1.52.0", "assets": [{"name": "espeak-ng-X86.msi"},
                                                                   {"name": "espeak-ng-X64.msi"}]}])
    assert asset["name"] == "espeak-ng-X64.msi" and tag == "1.52.0"


def test_windows_voice_helper_protocol(tmp_path, monkeypatch):
    """The Windows-voice helper process: READY, LIST, SAY -> DONE, and a restart if it dies."""
    import subprocess as sp
    import sys as _sys
    from voxpilot import systemvoice as sv
    fake = tmp_path / "fake_helper.py"
    fake.write_text(
        "import sys, base64\n"
        "print('READY\\tMicrosoft David Desktop', flush=True)\n"
        "for line in sys.stdin:\n"
        "    p = line.rstrip('\\n').split('\\t')\n"
        "    if p[0] == 'LIST': print('VOICES\\tMicrosoft David Desktop|Microsoft Zira Desktop', flush=True)\n"
        "    elif p[0] == 'SAY':\n"
        "        text = base64.b64decode(p[3]).decode()\n"
        "        if text == 'crash': sys.exit(1)\n"
        "        open(sys.argv[1], 'a').write(p[1] + '|' + p[2] + '|' + text + '\\n')\n"
        "        print('DONE', flush=True)\n")
    log = tmp_path / "spoken.txt"
    real_popen = sp.Popen
    monkeypatch.setattr(sv.subprocess, "Popen",
                        lambda args, **kw: real_popen([_sys.executable, str(fake), str(log)],
                                                      **{k: v for k, v in kw.items() if k != "creationflags"}))
    h = sv._WinHelper()
    assert h.voices() == ["Microsoft David Desktop", "Microsoft Zira Desktop"]
    assert h.say("Nearest is Big Port, sir.", "Microsoft Zira Desktop", 190) == (True, "")
    assert h.say("crash", "", 190)[0] is False             # helper died mid-line...
    assert h.say("Plotting a course, sir.", "", 250)[0]    # ...and comes back for the next one
    assert log.read_text().splitlines() == ["Microsoft Zira Desktop|0|Nearest is Big Port, sir.",
                                            "|5|Plotting a course, sir."]
    h.close()


def test_no_voice_audio_or_personal_data_is_ever_published():
    """ElevenLabs clips (data/voice_cache) and any audio must never be committed to the repository."""
    import shutil as _sh
    import subprocess as _sp
    ign = (ROOT / ".gitignore").read_text()
    for rule in ("data/*", "voice_cache/", "*.wav", "*.mp3", "*.pcm"):
        assert rule in ign, rule
    hook = (ROOT / "tools" / "git-hooks" / "pre-commit").read_text()
    assert "wav|mp3" in hook and "voice_cache" in hook and "^data/" in hook
    if not (_sh.which("git") and (ROOT / ".git").exists()):
        return
    tracked = _sp.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True).stdout.splitlines()
    audio = [f for f in tracked if f.lower().rsplit(".", 1)[-1] in ("wav", "mp3", "ogg", "flac", "pcm", "m4a",
                                                                     "aac", "opus", "wma")]
    assert not audio, audio
    assert [f for f in tracked if f.startswith("data/")] == ["data/README.txt"]
    for path in ("data/voice_cache/abc.wav", "sounds/hello.mp3", "voxpilot/clip.wav"):
        r = _sp.run(["git", "-C", str(ROOT), "check-ignore", "-q", path])
        assert r.returncode == 0, f"{path} isn't ignored"


def test_nav_listener_name_clears_when_listening_window_ends(tmp_path):
    pytest.importorskip("tkinter.filedialog")
    import time as _t
    from voxpilot.controller import Controller
    from voxpilot.hub import Shell
    from voxpilot.profiles import Store
    ctl = Controller(_store(tmp_path))
    ctl.speaker.say = lambda *a, **k: None
    ctl.listening = True

    class S:            # just what Shell.state() reads
        level, ticker = 0.0, ""
    S.ctl = ctl
    ctl.heard("computer")
    assert Shell.state(S)["awake"] == "computer"
    ctl.matcher.awake_until = _t.monotonic() - 0.1      # the listening window runs out
    assert Shell.state(S)["awake"] is None              # no stale "COMPUTER" left in the nav bar
    ctl.heard("computer")
    ctl.heard("computer deploy landing gear")           # a command closes the window too
    assert Shell.state(S)["awake"] is None


def test_crew_board_voice_commands(tmp_path):
    import time as _t
    from voxpilot.controller import Controller
    from voxpilot.profiles import Store
    from voxpilot.starter import PROFILE_VERSION, elite_profile, upgrade_profile
    ctl = Controller(_store(tmp_path))
    ctl.speaker.say = lambda *a, **k: None
    assert ctl.heard("computer open the crew board").kind == "command"
    assert ctl.heard("computer close the crew board").kind == "command"
    _t.sleep(0.3)
    assert [e[1] for e in ctl.ui_events if e[0] == "app"] == ["crew_board_open", "crew_board_close"]
    p = elite_profile()                                   # a profile saved before 1.5.9 gets them added
    p["commands"] = [c for c in p["commands"] if not c.get("app_action")]
    p["version"] = 4
    upgrade_profile(p)
    assert p["version"] == PROFILE_VERSION
    assert {c.get("app_action") for c in p["commands"]} >= {"crew_board_open", "crew_board_close"}


def test_elite_vocabulary_fixes_mishearings():
    from voxpilot import finder as f
    from voxpilot.engines.common import bias_prompt
    from voxpilot.vocab import ELITE_TERMS, elite_fix
    assert elite_fix("find a material traitor") == "find a material trader"
    assert elite_fix("gimble multi canon") == "gimballed multi cannon"
    assert elite_fix("where can i sell try tium") == "where can i sell tritium"
    assert elite_fix("plot a course to shin rata dez ra") == "plot a course to shinrarta dezhra"
    assert elite_fix("eject the crate") == "eject the crate"                      # never over-corrects
    assert f.parse("find a five a frame shift dry").describe() == "5A Frame Shift Drive"
    assert f.parse("where can i buy a crate mark two").ship == "Krait MkII"
    p = bias_prompt(["computer deploy landing gear"], limit_chars=850, extra=ELITE_TERMS)
    assert "computer" in p and "Anaconda" in p and len(p) <= 850


def test_windows_search_item_phrases_all_parse():
    import random
    from voxpilot import finder as f
    items = f.sapi_item_phrases()
    assert len(items) > 400 and all("|" not in i for i in items)
    rnd = random.Random(3)
    for _ in range(2000):
        t = " ".join(x for x in (rnd.choice(f.SAPI_SEARCH_HEADS), rnd.choice([""] + f.SAPI_SIZES),
                                 rnd.choice([""] + f.SAPI_MOUNTS), rnd.choice(items)) if x)
        assert not f.parse(t).empty(), t


def test_last_search_is_remembered_shown_and_clearable(tmp_path):
    import time as _t
    from voxpilot import finder as f
    from voxpilot.controller import Controller
    ctl = Controller(_store(tmp_path))
    ctl.speaker.say = lambda *a, **k: None
    real = f.search
    f.search = lambda q, **k: f.SearchResult(q, [f.Station("Galileo", "Sol", 3.0, 500.0, "Ocellus Starport", "L", "",
                                                           ["4A Gimballed Multi-Cannon"])], "Sol")
    try:
        ctl.find("find the nearest 4a gimballed multi cannon", word="navigator", spoken=True)
        _t.sleep(0.4)
    finally:
        f.search = real
    busy = [e[1] for e in ctl.ui_events if e[0] == "finder_busy"]
    assert busy and busy[0][1] == "find the nearest 4a gimballed multi cannon" and busy[0][2] is True
    saved = (tmp_path / "finder_last.json").read_text()
    assert "Galileo" in saved and "find the nearest" not in saved                  # your words aren't saved
    ctl2 = Controller(_store(tmp_path))                                             # after a restart
    assert ctl2.finder_result.stations[0].name == "Galileo"
    assert ctl2.finder_result.query.describe() == "4A gimballed Multi-Cannon"
    ctl2.clear_search()
    assert ctl2.finder_result is None and not (tmp_path / "finder_last.json").exists()
    assert Controller(_store(tmp_path)).finder_result is None


def test_road_to_riches_plan_and_progress(tmp_path):
    from voxpilot import riches
    calls = {"results": 0}

    class FakeSpansh:
        def submit(self, body):
            calls["body"] = body
            return "job-1"

        def results(self, job):
            calls["results"] += 1
            if calls["results"] < 3:
                return None                                       # still planning
            return {"status": "ok", "result": [
                {"name": "Sol", "jumps": 0, "x": 0, "y": 0, "z": 0, "bodies": []},
                {"name": "Wolf 359", "jumps": 1, "x": 3.9, "y": 6.5, "z": -1.7, "bodies": [
                    {"name": "Wolf 359 A 2", "subtype": "Water world", "distance_to_arrival": 900,
                     "estimated_scan_value": 400000, "estimated_mapping_value": 1400000, "is_terraformable": True},
                    {"name": "Wolf 359 A 1", "subtype": "Earth-like world", "distance_to_arrival": 120,
                     "estimated_scan_value": 270000, "estimated_mapping_value": 2600000}]},
                {"name": "Ross 128", "jumps": 2, "bodies": [
                    {"name": "Ross 128 B", "subtype": "High metal content world", "distance_to_arrival": 40,
                     "estimated_scan_value": 50000, "estimated_mapping_value": 600000}]}]}
    st = riches.Settings(start="Sol", jump_range=42.5)
    route = riches.plan(st, client=FakeSpansh(), sleep=lambda s: None)
    assert not route.error and calls["results"] == 3
    b = calls["body"]
    assert b["from"] == "Sol" and b["range"] == 42.5 and b["use_mapping_value"] == 1 and b["loop"] == 1
    assert [s.name for s in route.systems] == ["Sol", "Wolf 359", "Ross 128"] and route.systems[0].visited
    assert route.systems[1].bodies[0].name == "Wolf 359 A 1"                     # nearest body first
    assert route.total_value == 4_600_000 and route.total_jumps == 3
    assert route.next_system().name == "Wolf 359"
    assert route.mark_arrived("Ross 128") and route.next_system() is None          # jumped ahead: all reached
    assert route.mark_body("Wolf 359 A 1", mapped=True) and route.systems[1].bodies[0].mapped
    again = riches.from_dict(riches.to_dict(route))                                # survives a restart
    assert again.total_value == route.total_value and again.systems[1].bodies[0].mapped
    assert riches.Settings(start="Sol", finish="Colonia").body()["to"] == "Colonia"
    assert riches.Settings(start="Sol", finish="Colonia").body()["loop"] == 0
    assert "Couldn't reach" in riches.plan(st, client=type("Off", (), {
        "submit": lambda self, b: (_ for _ in ()).throw(OSError("offline"))})()).error
    assert riches.credits(4_600_000) == "4.6 m"


def test_road_to_riches_journal_and_voice(tmp_path):
    import time as _t
    from voxpilot import riches
    from voxpilot.controller import Controller
    from voxpilot.engines.common import finder_event
    ctl = Controller(_store(tmp_path))
    said = []
    ctl.speaker.say = lambda text, *a, **k: said.append(text)
    ctl.riches = riches.Route(riches.Settings(start="Sol"), [
        riches.System("Sol", 0, None, [], True),
        riches.System("Wolf 359", 1, None, [riches.Body("Wolf 359 A 1", "Earth-like world", 120, 270000, 2600000)])])
    ctl._riches_arrived("Wolf 359")
    _t.sleep(0.3)
    assert ctl.riches.systems[1].visited and "stop 2" in said[-1] and "earth-like world" in said[-1]
    assert (tmp_path / "riches_route.json").exists()
    _cmds, im = _elite_intent()
    from voxpilot.matcher import Matcher
    from voxpilot.intent import IntentMatcher
    from voxpilot.starter import APP_COMMANDS, make_app_command
    cmds = _cmds + [make_app_command(a) for a in APP_COMMANDS]
    m = Matcher(commands=cmds, activation_words=["computer", "navigator", "tactical", "fighter"], mode="activation")
    groups = {ph: c["id"] for ph, c in m.phrase_map.items()}
    im = IntentMatcher.from_grammar(m.grammar(), ["computer", "navigator", "tactical", "fighter"], groups, [])
    for said_text, action in (("navigator plot a road to riches", "riches_plot"),
                              ("navigator find me a road to riches", None),
                              ("navigator next riches system", "riches_next"),
                              ("navigator take me to the next riches system", "riches_next"),
                              ("navigator show the road to riches", "riches_open")):
        assert finder_event(im, said_text, True) is None, said_text                 # not a station search
        r = im.match(said_text)
        got = next(c for c in cmds if c["id"] == groups[im.split_word(r.phrase)[1]]).get("app_action")
        assert got == (action or "riches_plot"), (said_text, got)


def test_starter_phrases_fit_the_expansion_limit():
    """Each [a|b] phrase expands to at most MAX_EXPANSIONS variants; anything beyond is silently dropped."""
    import re
    from voxpilot.matcher import MAX_EXPANSIONS
    from voxpilot.starter import APP_COMMANDS, TEMPLATES, four_pips_command

    def combos(p):
        n = 1
        for part in re.findall(r"\[([^\]]*)\]", p):
            n *= len(re.split(r"[|;]", part))
        return n
    phrases = [p for t in TEMPLATES for p in t[3]] + [p for a in APP_COMMANDS for p in a[2]] + \
        four_pips_command()["phrases"]
    too_big = [p for p in phrases if combos(p) > MAX_EXPANSIONS]
    assert not too_big, too_big


def test_spansh_client_against_a_local_stand_in(monkeypatch):
    """The real HTTP code: JSON refused -> form fallback, 202 'queued' polling, session cookie sent back."""
    import http.server
    import json as _json
    import threading
    import urllib.parse as up
    from voxpilot import riches
    seen = {"posts": [], "gets": 0, "cookie_ok": False}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"])).decode()
            seen["posts"].append(self.headers["Content-Type"])
            if self.headers["Content-Type"] == "application/json":
                self.send_response(415)
                self.end_headers()
                return
            assert up.parse_qs(body)["from"] == ["Sol"]
            self.send_response(200)
            self.send_header("Set-Cookie", "mojolicious=abc123; Path=/; HttpOnly")
            self.end_headers()
            self.wfile.write(_json.dumps({"job": "J1", "status": "queued"}).encode())

        def do_GET(self):
            seen["gets"] += 1
            seen["cookie_ok"] = "mojolicious=abc123" in (self.headers.get("Cookie") or "")
            if seen["gets"] < 3:
                self.send_response(202)
                self.end_headers()
                self.wfile.write(b'{"status": "queued"}')
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(_json.dumps({"status": "ok", "result": [
                {"name": "Sol", "jumps": 0, "bodies": []},
                {"name": "Wolf 359", "jumps": 1, "bodies": [{"name": "Wolf 359 A 1", "subtype": "Water world",
                                                            "distance_to_arrival": 10,
                                                            "estimated_scan_value": 1,
                                                            "estimated_mapping_value": 2}]}]}).encode())

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    monkeypatch.setattr(riches, "ROUTE_URL", base + "/api/riches/route")
    monkeypatch.setattr(riches, "RESULTS_URL", base + "/api/results/{job}")
    try:
        route = riches.plan(riches.Settings(start="Sol"), sleep=lambda s: None)
    finally:
        srv.shutdown()
    assert not route.error, route.error
    assert seen["posts"] == ["application/json", "application/x-www-form-urlencoded"]
    assert seen["gets"] == 3 and seen["cookie_ok"]
    assert [s.name for s in route.systems] == ["Sol", "Wolf 359"]


def test_vehicle_bay_searches():
    from voxpilot import finder as f
    q = f.parse("where can I buy a taipan")
    assert q.vehicle == "Taipan" and f.is_search("where can I buy a taipan")
    body = f.build_request(q)["filters"]
    assert body["modules"] == [{"name": ["Fighter Hangar"]}]
    assert body["allegiance"] == {"value": ["Independent", "Alliance"]}
    assert "Independent" in q.notes[0]
    assert f.parse("find condor fighters").vehicle == "F63 Condor"
    assert f.parse("find a gu 97").vehicle == "GU-97 Imperial Fighter"
    assert f.build_request(f.parse("find an xg8 javelin"))["filters"]["technology_broker"] == {"value": ["Guardian"]}
    scorp = f.parse("find a scorpion srv with a large pad")
    assert scorp.vehicle == "Scorpion SRV" and scorp.pad == "L"
    assert f.build_request(scorp)["filters"]["primary_economy"] == {"value": ["Military"]}
    assert f.build_request(f.parse("where can i get a scarab"))["filters"]["modules"] == \
        [{"name": ["Planetary Vehicle Hangar"]}]
    # the hangar modules themselves still mean the module
    assert f.parse("find a size 5 fighter hangar").module == "Fighter Hangar"
    assert f.parse("find a guardian fighter hangar").module == "Fighter Hangar"
    assert f.parse("find a taipan for my fighter bay").vehicle == "Taipan"
    # results are double-checked against the rule
    row = {"name": "A", "system_name": "S", "distance": 3, "type": "Coriolis Starport", "has_large_pad": True,
           "allegiance": "Federation", "modules": [{"name": "Fighter Hangar"}]}
    cq = f.parse("find a condor")
    assert f.match_row(cq, row).matched == ["F63 Condor"]
    assert f.match_row(cq, dict(row, allegiance="Empire")) is None
    assert f.match_row(cq, dict(row, modules=[{"name": "Cargo Rack"}])) is None
    # Windows Speech hears them
    phrases = f.sapi_item_phrases()
    assert "taipan" in phrases and "scorpion srv" in phrases and "a condor" in phrases


def test_search_autofill():
    from voxpilot import finder as f
    def texts(t):
        return [s.text for s in f.suggestions(t)]
    assert texts("gat")[0] == "Multi-Cannon"
    assert "gatling" in f.suggestions("gat")[0].hint
    assert texts("5a fr")[0] == "5A Frame Shift Drive"            # size and grade kept, modules only
    assert all(s.hint.startswith("module") for s in f.suggestions("5a fr"))
    assert texts("where can I sell pai") == ["where can I sell Painite"]
    assert texts("sell trit") == ["sell Tritium"]
    assert texts("tai")[0] == "Taipan"
    assert "Scorpion SRV" in texts("scor")
    assert "Raw Material Trader" in texts("raw")
    assert texts("") == [] and texts("zzzz") == []
    assert len(f.suggestions("a")) == 0 and len(f.suggestions("s")) == 0   # one letter: too early
    # every suggestion is something the finder actually understands
    for t in ("gat", "fsd", "ana", "tai", "condor", "xg", "scar", "int", "guar", "pain", "sell lt", "large", "5 slot gat"):
        for s in f.suggestions(t):
            if s.hint != "filter":
                assert not f.parse(s.text).empty(), s.text
    assert f.parse("sell painite").selling


def test_loadout_stock_ships_and_fitting_rules():
    from voxpilot import loadout as L
    assert len(L.ships()) >= 45
    for key, _name in L.ships():
        lo = L.Loadout.new(key)
        t = lo.totals()
        assert abs(t.total - lo.info["retail_cost"]) <= lo.info["retail_cost"] * 0.005, key   # stock = retail
        assert t.capacity > 0 and t.retracted <= t.capacity, key
        assert all(lo.fitted[s.key] for s in lo.slots() if s.kind == "core")
    lo = L.Loadout.new("anaconda")
    assert lo.totals().total == 146969451
    slots = {s.key: s for s in lo.slots()}
    mil = next(s for s in slots.values() if s.label.startswith("Military"))
    assert {m["grp"] for m in lo.options(mil)} <= {"hr", "mrp", "scb", "mahr", "ghrp", "gmrp", "gsrp"}
    pas = next(s for s in slots.values() if s.only == ("pas",))
    assert {m["grp"] for m in lo.options(pas)} == {"pas"}
    big = next(s for s in slots.values() if s.kind == "internal" and s.size == 7)
    grps = {m["grp"] for m in lo.options(big)}
    assert "fh" in grps and "pcq" not in grps and "pas" not in grps        # Anaconda: fighters, no luxury
    assert "pcq" in {m["grp"] for m in L.Loadout.new("beluga").options(
        next(s for s in L.Loadout.new("beluga").slots() if s.kind == "internal"))}
    assert "fh" not in {m["grp"] for m in L.Loadout.new("python").options(
        next(s for s in L.Loadout.new("python").slots() if s.kind == "internal" and s.size >= 5))}
    util = next(s for s in slots.values() if s.kind == "utility")
    assert all(m["class"] == 0 for m in lo.options(util))
    huge = next(s for s in slots.values() if s.kind == "hardpoint" and s.size == 4)
    assert all(1 <= m["class"] <= 4 and m["slot"] == "hardpoint" for m in lo.options(huge))
    fsd = slots["core2"]
    assert all(m["grp"] == "fsd" and m["class"] <= 6 for m in lo.options(fsd))
    import pytest
    with pytest.raises(ValueError):
        lo.fit("core0", None)                       # core slots can't be empty
    with pytest.raises(ValueError):
        lo.fit(util.key, lo.options(huge)[0]["id"])   # a weapon in a utility mount
    # Type-11 mining hardpoints only take mining tools
    t11 = L.Loadout.new("type_11_prospector")
    mine = next(s for s in t11.slots() if s.only and s.kind == "hardpoint")
    assert {m["grp"] for m in t11.options(mine)} <= {"abl", "ml", "mvr", "pwa", "scl", "sdm"}


def test_loadout_power_and_cost_tally():
    from voxpilot import loadout as L
    lo = L.Loadout.new("cobra_mk_iii", stock=False)
    base = lo.totals()
    assert base.module_cost > 0 and base.total == base.hull_cost + base.armour_cost + base.module_cost
    assert base.rebuy == round(base.total * 0.05)
    hp = [s for s in lo.slots() if s.kind == "hardpoint"]
    beam = next(m for m in lo.options(hp[0]) if m["grp"] == "bl" and m["class"] == hp[0].size)
    for s in hp:
        lo.fit(s.key, next(m for m in lo.options(s) if m["grp"] == "bl" and m["class"] == s.size)["id"])
    sg_slot = next(s for s in lo.slots() if s.kind == "internal" and s.size == 4)
    lo.fit(sg_slot.key, next(m for m in lo.options(sg_slot) if m["grp"] == "sg" and m["rating"] == "A")["id"])
    lo.fitted[sg_slot.key].priority = 2
    t = lo.totals()
    weapons = sum(lo.power_of(lo.fitted[s.key]) for s in hp)
    assert abs(t.deployed - t.retracted - weapons) < 1e-9           # weapons only draw when deployed
    assert t.module_cost - base.module_cost == sum(L.module(lo.fitted[s.key].id)["cost"]
                                                   for s in hp + [sg_slot])
    assert t.by_priority[2][0] == lo.power_of(lo.fitted[sg_slot.key])
    assert t.deployed > t.capacity                                   # beams overload a stock power plant
    # Elite switches off whole groups from priority 5 down until the rest fits
    for s in hp:
        lo.fitted[s.key].priority = 5
    t = lo.totals()
    assert set(t.shut_down) == {s.key for s in hp} and not t.shut_down_retracted
    # switched off: no draw
    lo.fitted[sg_slot.key].on = False
    assert lo.totals().by_priority[2][0] == 0
    lo.hatch.on = False
    assert abs(lo.totals().retracted - (t.retracted - lo.power_of(lo.fitted[sg_slot.key]) - L.HATCH_MW)) < 1e-9
    # one fuel scoop only
    ints = [s for s in lo.slots() if s.kind == "internal" and not s.only][:2]
    for s in ints:
        lo.fit(s.key, next(m for m in lo.options(s) if m["grp"] == "fs")["id"])
    assert any("fuel scoop" in w for w in lo.totals().warnings)
    # saving and loading keep everything
    import json
    d = lo.to_dict()
    back = L.Loadout.from_dict(json.loads(json.dumps(d)))
    assert back.to_dict() == d and back.totals().total == lo.totals().total


def test_loadout_from_journal():
    from voxpilot import loadout as L
    ev = {"event": "Loadout", "Ship": "krait_mkii", "ShipName": "Wanderer", "HullValue": 42409425,
          "ModulesValue": 80000000, "Modules": [
              {"Slot": "Armour", "Item": "krait_mkii_armour_grade3", "On": True, "Priority": 1},
              {"Slot": "PowerPlant", "Item": "int_powerplant_size7_class5", "On": True, "Priority": 1,
               "Engineering": {"Modifiers": [{"Label": "PowerCapacity", "Value": 36.3, "OriginalValue": 30}]}},
              {"Slot": "FrameShiftDrive", "Item": "int_hyperdrive_size5_class5", "On": True, "Priority": 4},
              {"Slot": "LargeHardpoint1", "Item": "hpt_multicannon_gimbal_large", "On": True, "Priority": 0},
              {"Slot": "MediumHardpoint2", "Item": "hpt_beamlaser_turret_medium", "On": True, "Priority": 2,
               "Engineering": {"Modifiers": [{"Label": "PowerDraw", "Value": 7.5, "OriginalValue": 6.0}]}},
              {"Slot": "TinyHardpoint1", "Item": "hpt_shieldbooster_size0_class5", "On": True, "Priority": 0},
              {"Slot": "Slot01_Size6", "Item": "int_shieldgenerator_size6_class5", "On": True, "Priority": 0},
              {"Slot": "Slot03_Size5", "Item": "int_fighterbay_size5_class1", "On": False, "Priority": 3},
              {"Slot": "PlanetaryApproachSuite", "Item": "int_planetapproachsuite_advanced", "On": True},
              {"Slot": "CargoHatch", "Item": "modularcargobaydoor", "On": True, "Priority": 2},
              {"Slot": "ShipCockpit", "Item": "krait_mkii_cockpit"}]}
    lo, notes = L.from_journal(ev)
    assert lo.ship == "krait_mkii" and lo.name == "Wanderer" and lo.armour == 2 and not notes
    t = lo.totals()
    assert t.capacity == 36.3 and t.paid == 122409425
    assert lo.fitted["core2"].priority == 5
    beam = next(f for f in lo.fitted.values() if f and L.module(f.id)["grp"] == "bl")
    assert lo.power_of(beam) == 7.5 and beam.engineered and beam.priority == 3
    fh = next(f for f in lo.fitted.values() if f and L.module(f.id)["grp"] == "fh")
    assert not fh.on and fh.priority == 4
    assert lo.hatch.priority == 3
    assert L.module(lo.fitted["core1"].id)["grp"] == "t"           # missing core modules get filled in
    assert L.ship_by_journal("type9_military") == "type_10_defender"
    import pytest
    with pytest.raises(ValueError):
        L.from_journal({"Ship": "not_a_ship", "Modules": []})


def test_nav_tabs_hidden_on_home():
    pytest.importorskip("tkinter.filedialog")
    from voxpilot import hub

    class Cv:
        def __getattr__(self, n):
            return lambda *a, **k: 1
    home = hub.draw_nav(Cv(), 1240, "home", st={}, tabs=False)
    assert not any(name in home for name, _ in hub.PAGES)
    assert {"toggle", "pop", "test", "listener"} <= set(home)
    full = hub.draw_nav(Cv(), 1240, "finder", st={})
    # only quick-access pages get a tab; the rest open from Home's tiles
    assert [n for n, _ in hub.NAV_TABS] == ["home", "voice", "board", "finder", "settings"]
    assert all(name in full for name, _ in hub.NAV_TABS) and "loadout" not in full and "trade" not in full
    # BACK: clickable only when there's somewhere to go back to
    assert "back" not in full and "back" in hub.draw_nav(Cv(), 1240, "finder", st={}, can_back=True)
    assert "back" in hub.draw_nav(Cv(), 1240, "home", st={}, tabs=False, can_back=True)


def test_trade_route_against_a_local_stand_in(monkeypatch):
    """Spansh's trade router: form fields (prices age in seconds), 202 'unstarted/started' polling, hops parsed;
    a 400 with Spansh's own error message is shown as that message."""
    import http.server
    import json as _json
    import threading
    import urllib.parse as up
    from voxpilot import riches, trade
    seen = {"form": None, "gets": 0}
    hop = {"source": {"system": "Lave", "station": "Lave Station", "distance_to_arrival": 278},
           "destination": {"system": "LP 547-159", "station": "Martin Gateway", "distance_to_arrival": 310},
           "distance": 27.09, "total_profit": 98900, "cumulative_profit": 98900,
           "commodities": [{"name": "Tea", "amount": 100, "profit": 989, "total_profit": 98900,
                            "source_commodity": {"buy_price": 1188}, "destination_commodity": {"sell_price": 2177}}]}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            form = up.parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
            seen["form"] = (self.headers["Content-Type"], form)
            if form["station"] == ["Nowhere"]:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b'{"error": "Could not find station"}')
                return
            self.send_response(202)
            self.end_headers()
            self.wfile.write(b'{"job": "T1", "status": "queued"}')

        def do_GET(self):
            seen["gets"] += 1
            if seen["gets"] < 3:
                self.send_response(202)
                self.end_headers()
                self.wfile.write(_json.dumps({"state": ["unstarted", "started"][seen["gets"] - 1],
                                              "status": "queued"}).encode())
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(_json.dumps({"state": "completed", "status": "ok", "result": [hop]}).encode())

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    monkeypatch.setattr(trade, "TRADE_URL", base + "/api/trade/route")
    monkeypatch.setattr(riches, "RESULTS_URL", base + "/api/results/{job}")
    try:
        st = trade.Settings(system="Lave", station="Lave Station", max_cargo=100, max_price_age_days=30, large_pad=True)
        route = trade.plan(st, sleep=lambda s: None)
        bad = trade.plan(trade.Settings(system="Lave", station="Nowhere"), sleep=lambda s: None)
    finally:
        srv.shutdown()
    ctype, form = seen["form"][0], None
    assert ctype == "application/x-www-form-urlencoded"
    assert not route.error, route.error
    assert route.total == 98900 and route.hops[0].goods[0].name == "Tea" and route.hops[0].goods[0].buy == 1188
    assert route.next_hop.to_station == "Martin Gateway"
    assert route.arrived("Martin Gateway", "LP 547-159") and route.next_hop is None
    assert bad.error == "Spansh: Could not find station"
    body = trade.Settings(system="A", station="B", max_price_age_days=30, large_pad=True).body()
    assert body["max_price_age"] == 30 * 86400 and body["requires_large_pad"] == 1
    assert trade.from_dict(trade.to_dict(route)).total == route.total
    assert trade.plan(trade.Settings()).error                   # no start station: says so, sends nothing


def test_commander_tracker():
    from voxpilot.commander import Commander, shopping_list
    c = Commander()
    for ev in [
        {"timestamp": "2026-12-08T10:00:00Z", "event": "LoadGame", "Credits": 1000},
        {"timestamp": "2026-12-08T10:00:01Z", "event": "Materials", "Raw": [{"Name": "arsenic", "Count": 3}],
         "Manufactured": [{"Name": "chemicalmanipulators", "Name_Localised": "Chemical Manipulators", "Count": 2}],
         "Encoded": [{"Name": "dataminedwake", "Name_Localised": "Datamined Wake Exceptions", "Count": 1}]},
        {"timestamp": "2026-12-08T10:01:00Z", "event": "MaterialCollected", "Category": "Raw", "Name": "arsenic", "Count": 2},
        {"timestamp": "2026-12-08T10:02:00Z", "event": "EngineerCraft", "Ingredients": [{"Name": "arsenic", "Count": 1}]},
        {"timestamp": "2026-12-08T10:02:30Z", "event": "MaterialTrade", "Paid": {"Material": "arsenic", "Quantity": 1},
         "Received": {"Material": "dataminedwake", "Material_Localised": "Datamined Wake Exceptions", "Quantity": 2}},
        {"timestamp": "2026-12-08T10:03:00Z", "event": "ProspectedAsteroid", "Materials": [
            {"Name": "Platinum", "Proportion": 30.0}], "Content_Localised": "Material Content: High", "Remaining": 100},
        {"timestamp": "2026-12-08T10:04:00Z", "event": "MiningRefined", "Type_Localised": "Platinum"},
        {"timestamp": "2026-12-08T10:34:00Z", "event": "MiningRefined", "Type_Localised": "Platinum"},
        {"timestamp": "2026-12-08T10:35:00Z", "event": "LaunchDrone", "Type": "Prospector"},
        {"timestamp": "2026-12-08T10:40:00Z", "event": "MarketSell", "Type_Localised": "Platinum", "Count": 2,
         "TotalSale": 500000, "AvgPricePaid": 0},
        {"timestamp": "2026-12-08T10:41:00Z", "event": "RefuelAll", "Cost": 800},
        {"timestamp": "2026-12-08T10:42:00Z", "event": "Bounty", "TotalReward": 50000},
        {"timestamp": "2026-12-08T10:42:30Z", "event": "FactionKillBond", "Reward": 20000},
        {"timestamp": "2026-12-08T10:43:00Z", "event": "RedeemVoucher", "Type": "bounty", "Amount": 50000},
        {"timestamp": "2026-12-08T10:44:00Z", "event": "MissionCompleted", "Reward": 120000, "Donated": 1000},
        {"timestamp": "2026-12-08T10:45:00Z", "event": "CarrierStats", "CarrierID": 7, "Callsign": "X9Z-12A",
         "Name": "WANDERER", "FuelLevel": 640, "Finance": {"CarrierBalance": 9}},
        {"timestamp": "2026-12-08T10:46:00Z", "event": "CarrierJumpRequest", "CarrierID": 7, "SystemName": "Colonia",
         "DepartureTime": "2026-12-08T11:01:00Z"},
        {"timestamp": "2026-12-08T10:46:10Z", "event": "CarrierJumpRequest", "CarrierID": 99, "SystemName": "Not mine"},
        {"timestamp": "2026-12-08T10:46:20Z", "event": "CarrierDepositFuel", "CarrierID": 7, "Amount": 100, "Total": 740},
        {"timestamp": "2026-12-08T10:47:00Z", "event": "CarrierTradeOrder", "CarrierID": 7, "Commodity": "tritium",
         "Commodity_Localised": "Tritium", "PurchaseOrder": 500, "Price": 50000},
        {"timestamp": "2026-12-08T10:48:00Z", "event": "Docked", "StationName": "Depot", "StarSystem": "HIP 1",
         "MarketID": 42},
        {"timestamp": "2026-12-08T10:49:00Z", "event": "ColonisationConstructionDepot", "MarketID": 42,
         "ConstructionProgress": 0.2, "ResourcesRequired": [
             {"Name": "$steel_name;", "Name_Localised": "Steel", "RequiredAmount": 1000, "ProvidedAmount": 200},
             {"Name": "$cmmcomposite_name;", "RequiredAmount": 200, "ProvidedAmount": 0}]},
        {"timestamp": "2026-12-08T10:50:00Z", "event": "ColonisationContribution", "MarketID": 42,
         "Contributions": [{"Name": "$steel_name;", "Name_Localised": "Steel", "Amount": 100}]},
        {"timestamp": "2026-12-08T10:51:00Z", "event": "Cargo", "Vessel": "Ship",
         "Inventory": [{"Name": "steel", "Name_Localised": "Steel", "Count": 200}]},
        {"timestamp": "2026-12-08T10:52:00Z", "event": "Loadout", "Ship": "python", "CargoCapacity": 256},
    ]:
        c.feed(ev)
    m = c.materials
    assert m.count("Arsenic") == 3 and m.count("Chemical Manipulators") == 2 and m.count("Datamined Wake Exceptions") == 3
    need = {r["name"]: r for r in shopping_list([{"blueprint": "FSD_LongRange", "grade": 1, "rolls": 3}], m)}
    assert need["Atypical Disrupted Wake Echoes"]["need"] == 3 and need["Atypical Disrupted Wake Echoes"]["short"] == 3
    assert c.mining.tonnes == 2 and c.mining.limpets["Prospector"] == 1
    assert abs(c.mining.per_hour() - 4.0) < 1e-6 and c.mining.target_share("Platinum") == (30.0, 1)
    s = c.session
    assert s.income == 500000 + 50000 + 120000 and s.spent == 800 + 1000
    assert s.pending == {"Bounties": 0, "Combat bonds": 20000} and s.trade_profit == 500000
    assert s.by_category()["Combat"] == 50000
    car = c.carrier
    assert car.callsign == "X9Z-12A" and car.fuel == 740 and car.jump["system"] == "Colonia"
    assert car.orders["Tritium"] == {"kind": "buying", "amount": 500, "price": 50000}
    d = c.colony.depots[42]
    assert d["name"] == "Depot" and d["system"] == "HIP 1"
    steel = next(r for r in d["resources"] if r["name"] == "Steel")
    assert steel["provided"] == 300 and {r["name"] for r in d["resources"]} == {"Steel", "Cmmcomposite"}
    assert c.cargo == {"Steel": 200} and c.cargo_capacity == 256 and c.docked == ("Depot", "HIP 1")
    v = c.version
    c.feed({"timestamp": "2026-12-08T11:00:00Z", "event": "LoadGame", "Credits": 5})
    assert c.version > v and c.mining.tonnes == 0 and c.session.income == 0     # a new game session


def test_loadout_engineering_and_performance():
    from voxpilot import loadout as L
    lo = L.Loadout.new("asp")
    fsd = "core2"
    lo.fit(fsd, next(m["id"] for m in lo.options(lo.slot(fsd)) if m["class"] == 5 and m["rating"] == "A"
                     and not m.get("name")))
    base = lo.totals()
    assert 25 < base.jump_empty < 35 and base.jump_laden < base.jump_empty < base.jump_max
    lo.engineer(fsd, "FSD_LongRange", 5, 1.0)
    f = lo.fitted[fsd]
    m = L.module(f.id)
    assert abs(lo.stat(f, "optmass") - m["optmass"] * 1.55) < 1e-6 and abs(lo.stat(f, "mass") - m["mass"] * 1.3) < 1e-6
    eng = lo.totals()
    assert eng.jump_empty > base.jump_empty * 1.4
    lo.engineer(fsd, "FSD_LongRange", 5, 0.0)                   # a minimum roll gives the grade's low end
    assert abs(lo.stat(lo.fitted[fsd], "optmass") - m["optmass"] * 1.45) < 1e-6
    import pytest
    with pytest.raises(ValueError):
        lo.engineer(fsd, "ShieldBooster_HeavyDuty", 5)          # wrong blueprint for an FSD
    lo.engineer(fsd, None)
    assert not lo.fitted[fsd].engineered and abs(lo.totals().jump_empty - base.jump_empty) < 1e-9
    # shields: a booster's boost compounds; armour blueprints raise hull strength
    sh0 = base.shields
    assert sh0 > 0
    ut = next(s for s in lo.slots() if s.kind == "utility")
    lo.fit(ut.key, next(m["id"] for m in lo.options(ut) if m["grp"] == "sb" and m["rating"] == "A"))
    t1 = lo.totals()
    boost = L.module(lo.fitted[ut.key].id)["shieldboost"]
    assert abs(t1.shields - sh0 * (1 + boost)) < 1e-6
    lo.engineer(ut.key, "ShieldBooster_HeavyDuty", 5, 1.0)
    assert abs(lo.stat(lo.fitted[ut.key], "shieldboost") - ((1 + boost) * 1.38 - 1)) < 1e-9
    arm0 = lo.totals().armour
    lo.engineer("armour", "Armour_HeavyDuty", 5, 1.0)
    assert abs(lo.totals().armour - lo.info["armour"] * (1 + lo.info["bulkheads"][0]["hullboost"] * 1.32)) < 1e-6
    assert lo.totals().armour >= arm0
    # engineering is saved with the build
    import json
    back = L.Loadout.from_dict(json.loads(json.dumps(lo.to_dict())))
    assert back.fitted[ut.key].blueprint == "ShieldBooster_HeavyDuty" and back.armour_eng.grade == 5
    assert abs(back.totals().shields - lo.totals().shields) < 1e-9
    # from the journal: exact engineered values win
    ev = {"Ship": "asp", "Modules": [
        {"Slot": "FrameShiftDrive", "Item": "int_hyperdrive_size5_class5", "On": True, "Priority": 0,
         "Engineering": {"BlueprintName": "FSD_LongRange", "Level": 5, "Quality": 0.8,
                         "Modifiers": [{"Label": "FSDOptimalMass", "Value": 1693.2}, {"Label": "Mass", "Value": 26.0}]}},
        {"Slot": "Armour", "Item": "asp_armour_grade1", "Engineering": {"BlueprintName": "Armour_HeavyDuty", "Level": 3,
         "Modifiers": [{"Label": "DefenceModifierHealthMultiplier", "Value": 105.0}]}}]}
    lj, _notes = L.from_journal(ev)
    fj = lj.fitted["core2"]
    assert fj.blueprint == "FSD_LongRange" and fj.grade == 5 and abs(fj.roll - 0.8) < 1e-9
    assert lj.stat(fj, "optmass") == 1693.2 and lj.bulkhead_stat("hullboost") == 1.05
    # an older (1.7.0) save still loads
    old = L.Fitted.from_dict({"id": fj.id, "power": 0.5, "mass": 3.0})
    assert old.power == 0.5 and old.mass == 3.0 and old.engineered


def test_where_to_buy_a_build():
    from voxpilot import finder, loadout as L
    lo = L.Loadout.new("krait_mkii")
    items = [(L.module(f.id)["symbol"], L.module_name(L.module(f.id))) for f in lo.fitted.values()
             if f and L.module(f.id).get("cost")]
    sent = {}
    rows = [{"name": "A", "system_name": "S", "distance": 4, "type": "Coriolis Starport", "has_large_pad": True,
             "modules": [{"ed_symbol": items[0][0]}]},
            {"name": "B", "system_name": "T", "distance": 9, "type": "Orbis Starport", "has_large_pad": True,
             "modules": [{"ed_symbol": s} for s, _ in items]},
            {"name": "C", "system_name": "U", "distance": 1, "type": "Outpost", "large_pads": 0, "medium_pads": 0,
             "small_pads": 2, "modules": [{"ed_symbol": s} for s, _ in items]}]

    def post(body):
        sent.update(body)
        return {"results": rows, "count": 3}
    res = finder.search_build(items, "my Krait", need_pad="M", post=post)
    assert [s.name for s in res.stations] == ["B", "A"]               # the outpost's pads are too small
    assert res.stations[0].matched[0] == f"{len(set(s for s, _ in items))} of {len(set(s for s, _ in items))} modules"
    assert res.stations[1].matched[1].startswith("missing:")
    assert sent["filters"]["services"] and res.query.describe() == "my Krait"
    assert "whole build" in res.query.notes[0]


def test_exobiology_tracker():
    from voxpilot import commander as C
    assert C.colony_range("Bacterium") == 500 and C.colony_range("Osseus") == 800 and C.colony_range("Stratum") == 500
    assert C.species_info("$Codex_Ent_Stratum_07_Name;")["name"] == "Stratum Tectonicas"
    assert C.species_info(name="Fonticulua Fluctus")["value"] == 20000000
    lo, hi = C.genus_values("Stratum")
    assert 0 < lo < hi == 19010800
    # 0.003 degrees of latitude on a 1,000 km planet is about 52 m
    assert abs(C.surface_distance((10, 20), (10.003, 20), 1_000_000) - 52.36) < 0.1
    c = C.Commander()
    for ev in [{"event": "FSDJump", "StarSystem": "HIP 1", "SystemAddress": 1},
               {"event": "FSSBodySignals", "SystemAddress": 1, "BodyName": "HIP 1 3 a", "BodyID": 12,
                "Signals": [{"Type": "$SAA_SignalType_Biological;", "Count": 2}]},
               {"event": "SAASignalsFound", "SystemAddress": 1, "BodyName": "HIP 1 3 a", "BodyID": 12,
                "Signals": [{"Type": "$SAA_SignalType_Biological;", "Count": 2}],
                "Genuses": [{"Genus": "$Codex_Ent_Stratum_Genus_Name;", "Genus_Localised": "Stratum"}]}]:
        c.feed(ev)
    assert c.exobio.bodies[12]["count"] == 2 and c.exobio.bodies[12]["genuses"] == ["Stratum"]
    sample = {"event": "ScanOrganic", "Genus_Localised": "Stratum", "Species": "$Codex_Ent_Stratum_07_Name;",
              "Species_Localised": "Stratum Tectonicas", "Body": 12}
    c.status({"Latitude": 10.0, "Longitude": 20.0, "PlanetRadius": 1_000_000, "BodyName": "HIP 1 3 a"})
    c.feed(dict(sample, ScanType="Log"))
    c.status({"Latitude": 10.003, "Longitude": 20.0, "PlanetRadius": 1_000_000, "BodyName": "HIP 1 3 a"})
    cur = c.exobio.current
    assert cur["range"] == 500 and cur["value"] == 19010800 and round(c.exobio.distances()[0]) == 52
    c.status({"Latitude": 10.03, "Longitude": 20.0, "PlanetRadius": 1_000_000, "BodyName": "HIP 1 3 a"})
    assert min(c.exobio.distances()) > 500                     # far enough for the next sample
    c.feed(dict(sample, ScanType="Sample"))
    c.feed(dict(sample, ScanType="Analyse"))
    assert c.exobio.current is None and c.exobio.unsold_value == 19010800 and c.exobio.bodies[12]["done"] == {
        "Stratum Tectonicas": 3}
    c.feed({"event": "SellOrganicData", "BioData": [{"Species_Localised": "Stratum Tectonicas", "Value": 19010800,
                                                      "Bonus": 76043200}]})
    assert not c.exobio.unsold and c.exobio.sold_total == 19010800 + 76043200
    c.feed(dict(sample, ScanType="Log"))
    c.feed(dict(sample, ScanType="Sample"))
    c.feed(dict(sample, ScanType="Analyse"))
    c.feed({"event": "Died"})
    assert not c.exobio.unsold and len(c.exobio.lost) == 1     # unsold data is lost when you die
    c.status({"Flags": 0})
    assert c.exobio.position is None and c.exobio.distances() == []


def test_mining_hotspots():
    from voxpilot import finder
    from voxpilot.commander import Commander
    sent = {}
    rows = {"results": [{"system_name": "Borann", "name": "Borann A 2", "distance": 12.5, "distance_to_arrival": 800,
                         "rings": [{"name": "Borann A 2 A Ring", "type": "Metallic",
                                    "signals": [{"name": "Platinum", "count": 2}, {"name": "Painite", "count": 1}]},
                                   {"name": "Borann A 2 B Ring", "type": "Icy", "signals": [{"name": "Tritium", "count": 1}]}]},
                        {"system_name": "Near", "name": "Near 1", "distance": 3.0, "rings": [
                            {"name": "Near 1 A Ring", "type": "Metallic", "signals": [{"name": "Platinum", "count": 1}]}]}]}

    def post(body):
        sent.update(body)
        return rows
    hot, err = finder.search_hotspots("Platinum", "Sol", ring_type="Metallic", reserve="Pristine", post=post)
    assert not err and [h.system for h in hot] == ["Near", "Borann"]
    assert hot[1].count == 2 and hot[1].others == "Painite ×1" and hot[1].ring_type == "Metallic"
    assert sent["filters"]["ring_signals"][0]["name"] == ["Platinum"] and sent["filters"]["rings"] == [{"type": ["Metallic"]}]
    assert sent["filters"]["reserve_level"] == {"value": ["Pristine"]} and sent["reference_system"] == "Sol"
    two, _ = finder.search_hotspots("Platinum", "Sol", min_count=2, post=post)
    assert [h.system for h in two] == ["Borann"]
    none, err = finder.search_hotspots("Void Opals", "Sol", post=lambda b: {"results": []})
    assert not none and "No Void Opals hotspots" in err
    # rings in the system you're in, from your own scans
    c = Commander()
    for ev in [{"event": "FSDJump", "StarSystem": "HIP 9"},
               {"event": "Scan", "BodyName": "HIP 9 5", "ReserveLevel": "PristineResources",
                "Rings": [{"Name": "HIP 9 5 A Ring", "RingClass": "eRingClass_MetalRich"}]},
               {"event": "SAASignalsFound", "BodyName": "HIP 9 5 A Ring", "Signals": [
                   {"Type": "LowTemperatureDiamond", "Type_Localised": "Low Temperature Diamonds", "Count": 2}]}]:
        c.feed(ev)
    assert c.mining.rings["HIP 9 5 A Ring"] == {"type": "Metal Rich", "reserve": "Pristine",
                                                "hotspots": {"Low Temperature Diamonds": 2}}
    c.feed({"event": "FSDJump", "StarSystem": "Elsewhere"})
    assert c.mining.rings == {}


def test_help_for_every_tool():
    pytest.importorskip("tkinter.filedialog")
    from voxpilot import helpwin
    import voxpilot.commanderwin  # noqa: F401  (fills in the exobiology guide)
    want = {"loadout", "materials", "trade", "mining", "exploration", "exobio", "combat", "earnings", "carrier",
            "colony", "finder", "hud", "riches", "voice", "settings"}
    assert want <= set(helpwin.HELP)
    for key, h in helpwin.HELP.items():
        assert h["name"] and h["tool"] and h["start"] and h["start_title"].isupper(), key
        for head, text in h["tool"] + h["start"]:
            assert head.isupper() and len(text) > 20, (key, head)
    assert helpwin.HELP["mining"]["start_title"] == "GETTING STARTED WITH MINING"
    src = Path(__file__).resolve().parent.parent / "voxpilot"
    pages = (src / "commanderwin.py").read_text() + (src / "tradewin.py").read_text()
    import re
    for key in re.findall(r'HELP_KEY = "(\w+)"', pages):
        assert key in helpwin.HELP


def test_combat_and_exploration_trackers():
    from voxpilot.commander import Commander, Exploration
    c = Commander()
    for ev in [{"timestamp": "2026-12-08T10:00:00Z", "event": "LoadGame"},
               {"timestamp": "2026-12-08T10:01:00Z", "event": "Bounty", "Target": "python", "Target_Localised": "Python",
                "VictimFaction": "Pirates", "TotalReward": 300000,
                "Rewards": [{"Faction": "Feds", "Reward": 200000}, {"Faction": "Locals", "Reward": 100000}]},
               {"timestamp": "2026-12-08T10:02:00Z", "event": "FactionKillBond", "Reward": 80000, "AwardingFaction": "Feds",
                "VictimFaction": "Imps"},
               {"timestamp": "2026-12-08T10:03:00Z", "event": "RedeemVoucher", "Type": "bounty", "Amount": 100000,
                "Factions": [{"Faction": "Locals", "Amount": 100000}]},
               {"timestamp": "2026-12-08T10:04:00Z", "event": "Interdicted"},
               {"timestamp": "2026-12-08T10:05:00Z", "event": "Loadout", "Ship": "krait_mkii", "Rebuy": 4000000}]:
        c.feed(ev)
    cb = c.combat
    assert len(cb.kills) == 2 and cb.bounty_total == 300000 and cb.bond_total == 80000
    assert cb.unredeemed == {"Feds": {"bounty": 200000, "bond": 80000}} and cb.rebuy == 4000000 and cb.interdicted == 1
    c.feed({"event": "Died"})
    assert cb.unredeemed == {} and cb.deaths == 1
    for ev in [{"event": "FSDJump", "StarSystem": "Wregoe X", "JumpDist": 42.5},
               {"event": "FSSDiscoveryScan", "BodyCount": 9},
               {"event": "Scan", "BodyName": "Wregoe X A", "BodyID": 0, "StarType": "K", "DistanceFromArrivalLS": 0,
                "WasDiscovered": True},
               {"event": "Scan", "BodyName": "Wregoe X 3", "BodyID": 5, "PlanetClass": "Earthlike body",
                "DistanceFromArrivalLS": 812.5, "TerraformState": "", "WasDiscovered": False, "WasMapped": False},
               {"event": "Scan", "BodyName": "Wregoe X 4", "BodyID": 6, "PlanetClass": "High metal content body",
                "TerraformState": "Terraformable", "WasDiscovered": True, "WasMapped": True, "Landable": False},
               {"event": "Scan", "BodyName": "Wregoe X 4 a", "BodyID": 7, "PlanetClass": "Rocky body", "Landable": True},
               {"event": "SAAScanComplete", "BodyName": "Wregoe X 3", "BodyID": 5}]:
        c.feed(ev)
    x = c.exploration
    assert x.jumps == 1 and x.distance == 42.5 and x.body_count == 9 and x.first_discoveries == 1
    assert x.bodies[5]["kind"] == "Earth-like world" and x.bodies[5]["mapped"] and x.mapped == 1
    assert Exploration.worth(x.bodies[5]).startswith("High value")
    assert Exploration.worth(x.bodies[6]) == "Terraformable: map it"
    assert Exploration.worth(x.bodies[7]) == "" and Exploration.worth(x.bodies[0]) == ""
    c.feed({"event": "FSDJump", "StarSystem": "Next", "JumpDist": 10})
    assert x.bodies == {} and x.jumps == 2


def test_locators():
    from voxpilot import finder
    sent = {}

    def post(rows):
        def f(body):
            sent.clear()
            sent.update(body)
            return {"results": rows}
        return f
    sysrows = [{"name": "War Here", "distance": 5.0, "population": 1000, "controlling_minor_faction_state": "War",
                "security": "Medium", "allegiance": "Federation", "controlling_minor_faction": "Feds"},
               {"name": "Empty", "distance": 2.0, "population": 0, "controlling_minor_faction_state": "War"}]
    found, err = finder.search_systems("Conflict zones (wars)", "Sol", post=post(sysrows))
    assert [p.system for p in found] == ["War Here"] and found[0].detail == "War" and "Feds" in found[0].extra
    assert sent["filters"] == {"state": {"value": ["War", "Civil War"]}} and sent["reference_system"] == "Sol"
    found, err = finder.search_bodies("Black holes", "Sol", post=post([{"system_name": "Sag A", "name": "Sag A*",
                                                                         "distance": 25900, "subtype": "Black Hole"}]))
    assert found[0].detail == "Black Hole" and sent["filters"]["subtype"] == {"value": ["Black Hole"]}
    found, err = finder.search_bodies("Planets with Guardian sites", "Sol", post=post([]))
    assert not found and err and sent["filters"]["signals"][0]["name"] == "Guardian"
    rows = [{"system_name": "HIP 1", "name": "HIP 1 3 a", "distance": 30, "landmarks": [
        {"subtype": "Stratum Tectonicas", "variant": "Emerald"}, {"subtype": "Stratum Tectonicas", "variant": "Lime"},
        {"subtype": "Bacterium Cerbrus"}]}]
    found, err = finder.search_species("Stratum Tectonicas", "Sol", post=post(rows))
    assert found[0].extra == "2 sites  ·  Emerald, Lime"
    assert sent["filters"] == {"landmark_subtype": {"value": ["Stratum Tectonicas"]}}


def test_neutron_route_against_a_local_stand_in(monkeypatch):
    import http.server
    import json as _json
    import threading
    import urllib.parse as up
    from voxpilot import riches, routes
    seen = {}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            form = up.parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
            seen.setdefault("forms", []).append(form)
            if form["from"] == ["Nowhere"]:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b'{"error": "Could not find starting system"}')
                return
            self.send_response(202)
            self.end_headers()
            self.wfile.write(b'{"job": "N1", "status": "queued"}')

        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(_json.dumps({"status": "ok", "state": "completed", "result": {
                "distance": 22000.5, "total_jumps": 128, "system_jumps": [
                    {"system": "Sol", "jumps": 0, "distance_jumped": 0, "distance_left": 22000.5, "neutron_star": False},
                    {"system": "PSR J1752-2806", "jumps": 10, "distance_jumped": 407.5, "distance_left": 21629.4,
                     "neutron_star": True},
                    {"system": "Colonia", "jumps": 3, "distance_jumped": 150, "distance_left": 0, "neutron_star": False}]}}).encode())

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    monkeypatch.setattr(routes, "NEUTRON_URL", base + "/api/route")
    monkeypatch.setattr(riches, "RESULTS_URL", base + "/api/results/{job}")
    try:
        r = routes.plan_neutron("Sol", "Colonia", 50, 60, overcharge=True, sleep=lambda s: None)
        bad = routes.plan_neutron("Nowhere", "Colonia", 50, sleep=lambda s: None)
    finally:
        srv.shutdown()
    assert not r.error and r.total_jumps == 128 and len(r.waypoints) == 3 and r.waypoints[1].neutron
    first = seen["forms"][0]
    assert first["supercharge_multiplier"] == ["6"] and first["range"] == ["50"] and first["efficiency"] == ["60"]
    assert r.next_stop.system == "PSR J1752-2806"
    assert r.arrived("PSR J1752-2806") and r.next_stop.system == "Colonia"
    assert not r.arrived("Somewhere else")
    assert bad.error == "Spansh: Could not find starting system"
    back = routes.from_dict(routes.to_dict(r))
    assert back.total_jumps == 128 and back.waypoints[1].done
    assert routes.plan_neutron("", "Colonia", 50).error


def test_popups_open_over_their_window_on_its_monitor():
    """Popups are centred over the window that opened them, including on a monitor left of or above the main one
    (negative coordinates), instead of wherever Windows puts new windows (the main monitor)."""
    pytest.importorskip("tkinter.filedialog")
    from voxpilot.popups import centre_over

    class W:
        def __init__(self, x=0, y=0, w=100, h=100, viewable=True):
            self.x, self.y, self.w, self.h, self.v, self.geo = x, y, w, h, viewable, None

        def update_idletasks(self):
            pass

        def winfo_rootx(self):
            return self.x

        def winfo_rooty(self):
            return self.y

        def winfo_width(self):
            return self.w

        def winfo_height(self):
            return self.h

        winfo_reqwidth, winfo_reqheight = winfo_width, winfo_height

        def winfo_viewable(self):
            return self.v

        def winfo_screenwidth(self):
            return 1920

        def winfo_screenheight(self):
            return 1080

        def geometry(self, g):
            self.geo = g
    main_left = W(-2560, 100, 1240, 800)                 # VoxPilot on a monitor left of the main one
    pop = W(w=1, h=1)
    assert centre_over(pop, main_left, 780, 660) == "780x660+-2330+170"
    main_right = W(1920, 0, 1240, 800)
    sized = W(w=400, h=300)
    assert centre_over(sized, main_right, upper=True) == "+2340+166"
    tall = W(w=400, h=1000)
    assert centre_over(tall, main_right).endswith("+0")   # never above the owner's top edge
    assert centre_over(W(w=200, h=100), None) == "+860+490"


def test_rhino_and_nomad_search_for_their_hangars():
    """The Rhino SRV and the Nomad come from the Elite store, not stations: searching for them finds the hangars
    they launch from (as Spansh names them), and says so."""
    from voxpilot import finder as f
    q = f.parse("navigator, where can I buy a rhino")
    assert q.vehicle == "Rhino SRV" and "Elite store" in q.notes[0] and q.describe() == "a hangar for the Rhino SRV"
    assert f.build_request(q)["filters"]["modules"] == [
        {"name": ["Large Planetary Vehicle Hangar", "Mk II Large Planetary Vehicle Hangar"]}]
    n = f.parse("find a nomad")
    assert n.vehicle == "Nomad" and f.build_request(n)["filters"]["modules"] == [{"name": ["Vessel Hangar",
                                                                                          "Mk II Vessel Hangar"]}]
    row = {"name": "Jameson Memorial", "system_name": "Shinrarta Dezhra", "distance": 3, "type": "Orbis Starport",
           "has_large_pad": True, "modules": [{"name": "Mk II Large Planetary Vehicle Hangar"}]}
    assert f.match_row(q, row).matched == ["Mk II Large Planetary Vehicle Hangar"]
    assert f.match_row(q, dict(row, modules=[{"name": "Planetary Vehicle Hangar"}])) is None
    # the hangars on their own, and "Mk II" isn't a size
    assert f.parse("find a large vehicle hangar").module == "Large Planetary Vehicle Hangar"
    mk2 = f.parse("find a mk 2 vessel hangar")
    assert mk2.module == "Vessel Hangar" and mk2.size is None
    assert f.parse("find a vehicle hangar").module == "Planetary Vehicle Hangar"
    assert f.parse("find a krait mk 2").ship == "Krait MkII"
    assert "rhino" in f.sapi_item_phrases() and "nomad" in f.sapi_item_phrases()
    assert f.suggestions("rhi")[0].text == "Rhino SRV"


def test_hud_theme_saved_again_after_elite_closes(monkeypatch):
    """Elite reads its HUD colours only when it starts, and may write its own settings back as it quits: once the
    game has closed, VoxPilot saves the current ship's theme again so it shows next launch."""
    import threading as _t
    import types
    from voxpilot import binds_import, controller
    runs = iter([True, True, False])
    monkeypatch.setattr(binds_import, "elite_running", lambda: next(runs))
    monkeypatch.setattr(controller.time, "sleep", lambda s: None)
    done = _t.Event()
    applied = []
    ship = types.SimpleNamespace(key="krait", label="Krait Mk II")

    def apply(s, startup=False):
        applied.append((s, startup))
        done.set()
    fake = types.SimpleNamespace(current_ship=lambda: ship, apply_ship_hud=apply, _finish_hud_check=lambda: None,
                                 _reset_classic_once=lambda: None)
    controller.Controller._hud_after_exit(fake)
    assert done.wait(5) and applied == [(ship, True)]


def test_law_and_disorder_finder_and_new_ships():
    """Dec 2026 (Law & Disorder): new ships, contacts and modules in the station finder; newer ships named."""
    from voxpilot import finder as f, journal as j
    q = f.parse("where can I buy a copperhead")
    assert q.ship == "Copperhead" and "ARX" in " ".join(q.notes)
    assert f.parse("nearest anaconda mark two for sale").ship == "Anaconda Mk II"
    assert f.parse("anaconda for sale").ship == "Anaconda" and not f.parse("anaconda for sale").notes
    assert f.parse("type 11 prospector shipyard").ship == "Type-11 Prospector"
    assert f.parse("5a prospector limpets").module == "Prospector Limpet Controller"
    assert f.parse("lynx highliner for sale").ship == "Lynx Highliner"
    assert f.parse("kestrel for sale").ship == "Kestrel Mk II"
    for text, svc in (("find a record cleaner", "Record Cleaner"), ("clear my notoriety", "Record Cleaner"),
                      ("syndicate administrator near me", "Syndicate Administrator")):
        q = f.parse(text)
        assert q.services == [svc] and q.notes, text
    assert f.parse("pay off my bounty").services == ["Interstellar Factors Contact"]
    assert f.parse("buy an fsd destabiliser").module == "FSD Destabiliser Mine Launcher"
    assert f.parse("scanner scrambler").module == "Scanner Scrambler"
    # every spelling of a new contact is searched for and accepted in results
    q = f.parse("find a record cleaner")
    body = f.build_request(q)
    assert set(f.SERVICE_VARIANTS["Record Cleaner"]) <= set(body["filters"]["services"]["name"]["value"])
    row = {"name": "Hideout", "system_name": "S", "distance": 3, "type": "Outpost", "has_large_pad": False,
           "services": [{"name": "Record Cleaners"}]}
    assert f.match_row(q, row) is not None
    assert f.match_row(q, dict(row, services=[{"name": "Black Market"}])) is None
    body = f.build_request(f.parse("buy a scanner scrambler"))
    assert "Scanner Scrambler" in str(body["filters"]["modules"])
    assert (f.pad_for_ship("anacondamkii"), f.pad_for_ship("copperhead"), f.pad_for_ship("smallcombat01_nx"),
            f.pad_for_ship("lakonminer"), f.pad_for_ship("mediumtransport01")) == ("L", "M", "S", "M", "M")
    assert j.Ship(1, "lakonminer").type_name == "Type-11 Prospector"
    assert j.Ship(2, "mediumtransport01").type_name == "Lynx Highliner"
    assert j.Ship(3, "anacondamkii").type_name == "Anaconda Mk II"
    # a ship newer than VoxPilot: the name Elite writes in the journal is used
    s = j.ship_from_event({"event": "Loadout", "Ship": "futureship_01", "Ship_Localised": "Future Ship",
                           "ShipID": 99})
    assert s.type_name == "Future Ship" and j.Ship(100, "futureship_01").type_name == "Future Ship"


def test_exobio_search_skips_bodies_you_have_analysed(tmp_path):
    import json as _json
    from voxpilot import commander as C, finder as f
    evs = [
        {"event": "ApproachBody", "StarSystem": "Col 285 Sector AB-C d1", "SystemAddress": 111, "Body": "Col 285 Sector AB-C d1 2 a", "BodyID": 7},
        {"event": "Touchdown", "SystemAddress": 111, "Body": "Col 285 Sector AB-C d1 2 a", "BodyID": 7},
        {"event": "ScanOrganic", "ScanType": "Log", "Genus": "$Codex_Ent_Bacterial_Genus_Name;", "Species": "$Codex_Ent_Bacterial_01_Name;",
         "Species_Localised": "Bacterium Aurasus", "SystemAddress": 111, "Body": 7},
        {"event": "ScanOrganic", "ScanType": "Analyse", "Species": "$Codex_Ent_Bacterial_01_Name;",
         "Species_Localised": "Bacterium Aurasus", "SystemAddress": 111, "Body": 7},
        # only started sampling this one: not done
        {"event": "ScanOrganic", "ScanType": "Sample", "Species_Localised": "Stratum Tectonicas", "SystemAddress": 111, "Body": 7},
    ]
    j = tmp_path / "Journal.2026-12-09T120000.01.log"
    j.write_text("\n".join(_json.dumps(e, separators=(",", ":")) for e in evs) + "\n", encoding="utf-8")

    class Store:
        saved = None

        def load_data(self, n):
            return self.saved

        def save_data(self, n, d):
            Store.saved = _json.loads(_json.dumps(d))
    st = Store()
    h = C.bio_history(st, [j])
    assert h.analysed("Bacterium Aurasus", "Col 285 Sector AB-C d1 2 a")
    assert h.analysed("bacterium aurasus", system_address=111, body_id=7)
    assert not h.analysed("Stratum Tectonicas", "Col 285 Sector AB-C d1 2 a")       # not finished
    assert not h.analysed("Bacterium Aurasus", "Col 285 Sector AB-C d1 3")          # another body
    # saved, and reloaded without reading the journal again
    assert Store.saved and C.bio_history(st, [j]).analysed("Bacterium Aurasus", "Col 285 Sector AB-C d1 2 a")

    rows = [{"name": "Col 285 Sector AB-C d1 2 a", "system_name": "Col 285 Sector AB-C d1", "distance": 3,
             "landmarks": [{"subtype": "Bacterium Aurasus"}]},
            {"name": "Synuefe XY 4 c", "system_name": "Synuefe XY", "distance": 9,
             "landmarks": [{"subtype": "Bacterium Aurasus"}]}]
    post = lambda body: {"results": rows}
    places, err = f.search_species("Bacterium Aurasus", "Sol", post=post,
                                   skip=lambda r: h.analysed("Bacterium Aurasus", r["name"]))
    assert [p.name for p in places] == ["Synuefe XY 4 c"] and places.hidden == 1 and not err
    places, err = f.search_species("Bacterium Aurasus", "Sol", post=lambda b: {"results": rows[:1]},
                                   skip=lambda r: h.analysed("Bacterium Aurasus", r["name"]))
    assert places == [] and "already analyzed" in err
    # other species on that body still show
    places, _ = f.search_species("Stratum Tectonicas", "Sol", post=lambda b: {"results": [
        dict(rows[0], landmarks=[{"subtype": "Stratum Tectonicas"}])]},
        skip=lambda r: h.analysed("Stratum Tectonicas", r["name"]))
    assert len(places) == 1


def test_earnings_session_log(tmp_path):
    import json as _json
    from voxpilot import commander as C

    def jl(name, evs):
        p = tmp_path / name
        p.write_text("\n".join(_json.dumps(e, separators=(",", ":")) for e in evs) + "\n", encoding="utf-8")
        return p
    a = jl("Journal.2026-12-08T180000.01.log", [
        {"timestamp": "2026-12-08T18:00:00Z", "event": "LoadGame", "Commander": "Jameson", "Credits": 1000000,
         "Ship": "python", "Ship_Localised": "Python", "GameMode": "Open"},
        {"timestamp": "2026-12-08T18:10:00Z", "event": "MarketSell", "Type": "gold", "Type_Localised": "Gold",
         "Count": 10, "SellPrice": 9000, "TotalSale": 90000, "AvgPricePaid": 8000},
        {"timestamp": "2026-12-08T18:20:00Z", "event": "RefuelAll", "Cost": 500, "Amount": 10},
        {"timestamp": "2026-12-08T19:00:00Z", "event": "Shutdown"},
        # a load where nothing was earned or spent: not listed
        {"timestamp": "2026-12-08T20:00:00Z", "event": "LoadGame", "Commander": "Jameson", "Credits": 1089500},
        {"timestamp": "2026-12-08T20:05:00Z", "event": "FSDJump", "StarSystem": "Sol"},
        {"timestamp": "2026-12-08T21:00:00Z", "event": "LoadGame", "Commander": "Jameson", "Credits": 1089500},
        {"timestamp": "2026-12-08T21:30:00Z", "event": "MissionCompleted", "Name": "Mission_Delivery",
         "LocalisedName": "Deliver 6 units of Gold", "Reward": 250000},
    ])
    b = jl("Journal.2026-12-08T210000.02.log", [      # Elite continued that session in a second file
        {"timestamp": "2026-12-08T22:15:00Z", "event": "SellExplorationData", "TotalEarnings": 40000},
    ])

    class Store:
        saved = None

        def load_data(self, n):
            return self.saved

        def save_data(self, n, d):
            Store.saved = _json.loads(_json.dumps(d))
    log = C.earnings_log(Store(), [a, b])
    ss = log.sessions()
    assert len(ss) == 2                                  # newest first, the empty one left out
    last, first = ss
    assert first["cmdr"] == "Jameson" and first["ship"] == "Python" and first["credits"] == 1000000
    assert first["income"] == 90000 and first["spent"] == 500 and first["net"] == 89500
    assert first["trade_profit"] == 10000 and first["by_category"] == {"Trade": 90000, "Running costs": -500}
    assert [e[3] for e in first["entries"]] == ["10 t Gold", "Refuel All"]
    assert abs(first["hours"] - 1.0) < 1e-6          # 18:00 load to 19:00 shutdown
    assert last["income"] == 290000 and len(last["entries"]) == 2      # joined across the .02 file
    assert abs(last["hours"] - 1.25) < 1e-6
    assert Store.saved is not None
    # reading again from the saved log: same result, and no journal needs reading
    again = C.EarningsLog.from_dict(Store.saved)
    assert again.update([a, b]) is False and again.sessions()[0]["net"] == 290000


def test_galaxy_map_button_knows_when_the_map_is_open():
    from voxpilot import finder as f
    binds = {"GalaxyMapOpen": {"type": "key", "key": "M", "mods": []},
             "GalaxyMapOpen_Humanoid": {"type": "key", "key": "N", "mods": []},
             "UI_Back": {"type": "key", "key": "Backspace", "mods": []}}
    closed, _ = f.map_actions(binds, focus=0)
    assert [a["key"] for a in closed] == ["M"] and closed[0]["hold_ms"] >= 150
    # already open: nothing pressed (M would close it)
    assert f.map_actions(binds, focus=f.GALAXY_MAP) == ([], [])
    # a cockpit panel is open: back out of it first
    panel, _ = f.map_actions(binds, focus=2)
    assert panel[0]["key"] == "Backspace" and panel[2]["key"] == "M"
    # on foot the map has its own key
    foot, _ = f.map_actions(binds, vehicle=f.vehicle_from_status({"Flags2": 1}))
    assert foot[0]["key"] == "N"
    assert f.vehicle_from_status({"Flags": 0x04000000}) == "srv" and f.vehicle_from_status(None) == "ship"
    # the map only on a HOTAS: say so
    _, probs = f.map_actions({}, other_device={"GalaxyMapOpen": "ThrustMasterWarthogJoystick"})
    assert any("only bound to your ThrustMasterWarthogJoystick" in p for p in probs)
    # nothing left of the old automatic plotting
    assert not hasattr(f, "plot_actions") and not hasattr(f, "DEFAULT_PLOT_STEPS")


def test_executor_stops_when_the_map_never_opens():
    import threading
    import types
    from voxpilot import actions
    pressed = []

    class KB:
        def press(self, key, mods, ms):
            pressed.append(key)
    ex = actions.Executor(KB(), types.SimpleNamespace(say=lambda t: None))
    done = threading.Event()
    ex.run({"actions": [{"type": "key", "key": "M"},
                        {"type": "waitfor", "what": "the galaxy map", "ms": 300, "check": lambda: False,
                         "abort": True},
                        {"type": "key", "key": "Enter"}, {"type": "app", "action": "x"}]})
    ex.on_app = lambda a: done.set()
    ex.run({"actions": [{"type": "key", "key": "A"},
                        {"type": "waitfor", "ms": 2000, "check": lambda: True, "settle_ms": 0},
                        {"type": "key", "key": "B"}, {"type": "app", "action": "x"}]})
    assert done.wait(5)
    assert pressed == ["M", "A", "B"]                     # Enter was never pressed into another screen


def test_read_navroute(tmp_path):
    import json as js
    from voxpilot import journal as jr
    assert jr.read_navroute(tmp_path) is None
    (tmp_path / "NavRoute.json").write_text(js.dumps({"event": "NavRoute", "Route": [
        {"StarSystem": "Sol"}, {"StarSystem": "Wolf 359"}]}))
    assert [r["StarSystem"] for r in jr.read_navroute(tmp_path)] == ["Sol", "Wolf 359"]
    assert jr.read_navroute(tmp_path, since=time.time() + 60) is None


def test_skybox_detail_only_touches_its_setting(tmp_path):
    from voxpilot import hudcolor as hc
    p = tmp_path / "GraphicsConfigurationOverride.xml"
    bk = tmp_path / "bk"
    assert hc.read_skybox(p) == 0
    hc.write_skybox(0, path=p, backup_dir=bk)
    assert not p.exists()                                   # nothing to undo, nothing written
    p.write_text("<GraphicsConfig><Other>keep</Other><GalaxyBackground><Low><TextureSize>512</TextureSize>"
                 "</Low></GalaxyBackground></GraphicsConfig>")
    hc.write_matrix(hc.PRESETS["Ice blue"], path=p, backup_dir=bk)
    hc.write_skybox(8192, path=p, backup_dir=bk)
    assert hc.read_skybox(p) == 8192 and hc.read_matrix(p) == hc.PRESETS["Ice blue"]
    txt = p.read_text()
    assert "<Other>keep</Other>" in txt and "<TextureSize>512</TextureSize>" in txt
    hc.write_skybox(0, path=p, backup_dir=bk)              # back to Elite's default: only our line goes
    txt = p.read_text()
    assert hc.read_skybox(p) == 0 and "<High>" not in txt and "<TextureSize>512</TextureSize>" in txt
    assert hc.read_matrix(p) == hc.PRESETS["Ice blue"] and list(bk.iterdir())


def test_nebula_detail_levels(tmp_path):
    from voxpilot import hudcolor as hc
    p = tmp_path / "GraphicsConfigurationOverride.xml"
    bk = tmp_path / "bk"
    assert hc.read_nebula(p) == 0
    hc.write_skybox(4096, path=p, backup_dir=bk)
    hc.write_nebula(2, path=p, backup_dir=bk)
    assert hc.read_nebula(p) == 2 and hc.read_skybox(p) == 4096
    assert "<HighResNebulaDimensions>512</HighResNebulaDimensions>" in p.read_text()
    hc.write_nebula(1, path=p, backup_dir=bk)
    assert hc.read_nebula(p) == 1 and "HighResNebulaDimensions" not in p.read_text()
    hc.write_nebula(0, path=p, backup_dir=bk)
    assert hc.read_nebula(p) == 0 and "GalaxyMap" not in p.read_text() and hc.read_skybox(p) == 4096
    p.write_text("<GraphicsConfig><GalaxyMap><High><HighResNebulasCount>200</HighResNebulasCount>"
                 "<StarInstanceCount>12000</StarInstanceCount></High></GalaxyMap></GraphicsConfig>")
    assert hc.read_nebula(p) == -1                          # someone's own values: recognised as custom
    hc.write_nebula(0, path=p, backup_dir=bk)
    assert "<StarInstanceCount>12000</StarInstanceCount>" in p.read_text()   # other settings stay


def test_session_ends_when_the_game_closes(tmp_path):
    import json as _json
    from voxpilot import commander as C
    def parse_ts(t):
        return C._ts({"timestamp": t})
    s = C.Session()
    s.feed({"timestamp": "2026-12-09T18:00:00Z", "event": "LoadGame", "Credits": 5})
    s.feed({"timestamp": "2026-12-09T18:30:00Z", "event": "MissionCompleted", "Name": "M", "Reward": 100000})
    s.feed({"timestamp": "2026-12-09T19:00:00Z", "event": "Shutdown"})
    later = parse_ts("2026-12-09T23:00:00Z")
    assert s.ended == parse_ts("2026-12-09T19:00:00Z")
    assert s.duration(later) == 3600 and s.per_hour(later) == 100000      # stops counting at shutdown
    s.feed({"timestamp": "2026-12-10T09:00:00Z", "event": "LoadGame", "Credits": 100005})
    assert s.ended is None and s.entries == []                              # next load: a fresh session
    # a crash (no Shutdown): ended at the last thing that happened
    s.feed({"timestamp": "2026-12-10T09:20:00Z", "event": "RefuelAll", "Cost": 50})
    s.end()
    assert s.ended == parse_ts("2026-12-10T09:20:00Z")

    def jl(name, evs):
        p = tmp_path / name
        p.write_text("\n".join(_json.dumps(e, separators=(",", ":")) for e in evs) + "\n", encoding="utf-8")
        return p
    # after a shutdown, a journal without its own load never continues the closed session
    a = jl("Journal.2026-12-09T180000.01.log", [
        {"timestamp": "2026-12-09T18:00:00Z", "event": "LoadGame", "Commander": "J", "Credits": 1},
        {"timestamp": "2026-12-09T18:10:00Z", "event": "RefuelAll", "Cost": 500},
        {"timestamp": "2026-12-09T19:00:00Z", "event": "Shutdown"}])
    b = jl("Journal.2026-12-09T200000.01.log", [
        {"timestamp": "2026-12-09T20:30:00Z", "event": "SellExplorationData", "TotalEarnings": 40000}])
    log = C.EarningsLog()
    log.update([a, b])
    new, old = log.sessions()
    assert old["ended"] and old["spent"] == 500 and abs(old["hours"] - 1.0) < 1e-6
    assert new["income"] == 40000 and not new.get("ended")


def test_nav_bar_tabs_are_customisable():
    from voxpilot import navtabs as hub
    assert [n for n, _l in hub.nav_tabs(None)] == hub.DEFAULT_NAV
    tabs = hub.nav_tabs(["exobio", "hud", "nope", "hud", "home"])
    assert [n for n, _l in tabs] == ["exobio", "hud", "home", "settings"]       # Settings always stays
    assert tabs[0] == ("exobio", "EXOBIOLOGY")
    many = hub.nav_tabs([n for n, _l in hub.PAGES])
    assert len(many) == hub.MAX_NAV and many[-1][0] == "settings"


def test_classic_resets_to_orange_once_and_has_no_per_ship(tmp_path, monkeypatch):
    import types
    from voxpilot import controller, hudcolor as hc
    p = tmp_path / "GraphicsConfigurationOverride.xml"
    monkeypatch.setattr(hc, "override_path", lambda: p)
    monkeypatch.setattr(hc, "DATA_DIR", tmp_path)            # backups land here too
    monkeypatch.setattr(hc.ThemeStore.__init__, "__defaults__", (tmp_path / "themes.json",))
    hc.write_matrix(hc.PRESETS["Ice blue"], path=p, backup_dir=tmp_path / "bk")
    logs = []
    fake = types.SimpleNamespace(log=lambda m, k="": logs.append(m))
    controller.Controller._reset_classic_once(fake)
    assert hc.preset_name(hc.read_matrix(p)) == hc.DEFAULT_THEME and logs
    hc.write_matrix(hc.PRESETS["Ice blue"], path=p, backup_dir=tmp_path / "bk")   # chosen later on purpose
    controller.Controller._reset_classic_once(fake)
    assert hc.read_matrix(p) == hc.PRESETS["Ice blue"]                            # only ever once


def test_species_environment_matching():
    from voxpilot import exoenv, finder as f, commander as C
    names = {v["name"] for v in C.exo_data()["species"].values()}
    assert names <= set(exoenv.data())                       # every species VoxPilot lists has its environment
    arcus = "Aleoida Arcus"          # CO2, rocky / high metal, 0.04-0.276 g, 175-180 K, no volcanism
    good = {"subtype": "High metal content world", "atmosphere": "Thin Carbon dioxide", "gravity": 0.1,
            "surface_temperature": 178, "surface_pressure": 0.03, "volcanism_type": "No volcanism"}
    assert exoenv.best_match(good, arcus)[0] == 0
    hot = dict(good, surface_temperature=190.4)
    n, fails, _e = exoenv.best_match(hot, arcus)
    assert n == 1 and fails[0].startswith("temperature 190 K (needs 175")
    assert exoenv.best_match(dict(hot, atmosphere="Thin Ammonia"), arcus)[0] == 2
    assert exoenv.best_match(dict(good, volcanism_type="Minor Water Magma"), arcus)[0] == 1
    assert "Thin Carbon dioxide" in exoenv.spansh_atmospheres(arcus) and "175–180 K" in exoenv.describe(arcus)


def test_sendinput_made_once(monkeypatch):
    """A second keyboard backend (the HUD mod's theme keys) used to re-declare SendInput and break the first."""
    from voxpilot import keys
    made = []
    monkeypatch.setattr(keys, "_SENDINPUT", None)
    monkeypatch.setattr(keys, "_build_sendinput", lambda: made.append(1) or ("send", "mouse"))
    assert keys._make_sendinput() == keys._make_sendinput() == ("send", "mouse") and made == [1]


def test_toggle_listening_hotkey():
    from voxpilot import hotkeys
    s = {}
    assert hotkeys.combo(s, "listen") == {"key": "F12", "mods": ["LeftCtrl"]}       # default
    assert hotkeys.describe(hotkeys.combo(s, "listen"))
    held, fired = set(), []
    w = hotkeys.Watcher(lambda: s, fired.append, is_down=lambda k: k in held)
    held |= {"F12"}
    w.step()
    assert fired == []                                   # Ctrl isn't down
    held |= {"RightCtrl"}                                # either Ctrl counts
    w.step(); w.step()
    assert fired == ["listen"]                           # once per press, not while held
    held.clear(); w.step()
    held |= {"F12", "LeftCtrl"}; w.paused = True; w.step()
    assert fired == ["listen"]                           # paused while you choose a key
    w.paused = False; held.clear(); w.step()
    hotkeys.set_combo(s, "listen", "Insert", [])
    held |= {"Insert"}; w.step()
    assert fired == ["listen", "listen"]
    hotkeys.set_combo(s, "listen", None)                 # switched off
    assert hotkeys.combo(s, "listen") is None and s["hotkeys"]["listen"] is None
    held.clear(); w.step(); held |= {"Insert"}; w.step()
    assert fired == ["listen", "listen"]


def test_exobio_search_radius():
    from voxpilot import finder as f, commander as C
    names = {v["name"] for v in C.exo_data()["species"].values()}
    sent = []

    def post(body):
        sent.append(body)
        return {"results": [{"name": "A 1", "system_name": "A", "distance": 12.0,
                             "landmarks": [{"subtype": "Bacterium Aurasus"}]},
                            {"name": "B 1", "system_name": "B", "distance": 80.0,     # Spansh ignored the limit
                             "landmarks": [{"subtype": "Bacterium Aurasus"}]}]}
    places, err = f.search_species("Bacterium Aurasus", "Sol", post=post, max_ly=50)
    assert sent[-1]["filters"]["distance"] == {"min": "0", "max": "50.0"} and [p.system for p in places] == ["A"]
    places, err = f.search_species("Bacterium Aurasus", "Sol", post=post)
    assert "distance" not in sent[-1]["filters"] and len(places) == 2


def test_journals_know_first_footfall():
    from voxpilot import finder as f, commander as C
    h = C.BioHistory()
    h.feed({"event": "Scan", "SystemAddress": 1, "BodyID": 2, "BodyName": "Foo 2", "WasFootfalled": True})
    h.feed({"event": "Scan", "SystemAddress": 1, "BodyID": 3, "BodyName": "Foo 3", "WasFootfalled": False})
    h.feed({"event": "Scan", "SystemAddress": 1, "BodyID": 4, "BodyName": "Foo 4", "WasFootfalled": False})
    h.feed({"event": "Disembark", "SystemAddress": 1, "BodyID": 4, "Body": "Foo 4", "OnPlanet": True})
    assert h.footfalled("", 1, 2) and h.footfalled("Foo 4") and not h.footfalled("", 1, 3)
    assert h.unfooted("Foo 3") and not h.unfooted("", 1, 4)
    h2 = C.BioHistory.from_dict(h.to_dict())
    assert h2.footfall == h.footfall and h2.no_footfall == h.no_footfall and h2.files == h.files
    old = C.BioHistory.from_dict({"files": {"Journal.1.log": [1, 2]}, "done": []})   # saved before footfall
    assert old.files == {}                                                          # so journals are read again


def test_sampling_lists_every_signal():
    from voxpilot import commander as C
    x = C.Exobio()
    x.feed({"event": "FSDJump", "StarSystem": "Foo", "SystemAddress": 9})
    # the scan before the signals: its environment is kept for when the signals arrive
    x.feed({"event": "Scan", "SystemAddress": 9, "BodyID": 3, "BodyName": "Foo 3", "PlanetClass": "Rocky body",
            "Atmosphere": "thin carbon dioxide atmosphere", "SurfaceGravity": 0.1 * 9.80665,
            "SurfaceTemperature": 178.0, "SurfacePressure": 0.03 * 101325, "Volcanism": ""})
    x.feed({"event": "FSSBodySignals", "SystemAddress": 9, "BodyID": 3, "BodyName": "Foo 3",
            "Signals": [{"Type": "$SAA_SignalType_Biological;", "Count": 4}]})
    x.feed({"event": "SAASignalsFound", "SystemAddress": 9, "BodyID": 3, "BodyName": "Foo 3",
            "Signals": [{"Type": "$SAA_SignalType_Biological;", "Count": 4}],
            "Genuses": [{"Genus": "$Codex_Ent_Aleoids_Genus_Name;", "Genus_Localised": "Aleoida"},
                        {"Genus": "$Codex_Ent_Bacterial_Genus_Name;", "Genus_Localised": "Bacterium"}]})
    b = x.bodies[3]
    b["done"]["Bacterium Aurasus"] = 2
    sigs = x.signals(b)
    assert len(sigs) == 4                                              # every signal, not one row per body
    assert sigs[0]["genus"] == "Aleoida" and "Aleoida Arcus" in sigs[0]["likely"] and not sigs[0]["species"]
    assert sigs[1]["species"] == "Bacterium Aurasus" and sigs[1]["samples"] == 2
    assert sigs[2]["genus"] == "" and sigs[3]["genus"] == ""          # not mapped yet


def test_voice_lines_editable_with_placeholders():
    """Settings > Voice lines: VoxPilot's own lines use your words, fill in {placeholders}, can be silenced."""
    import random
    from voxpilot import voicelines as VL
    from voxpilot.replies import ReplyPicker
    s, rp = {}, ReplyPicker(random.Random(2))
    assert VL.pick(s, rp, "map.opened", system="Sol") == "Galaxy map's open, sir. Sol is on the clipboard."
    VL.set_lines(s, "map.opened", ["Map's up for {system}.", "  "])
    assert VL.is_custom(s, "map.opened")
    assert VL.pick(s, rp, "map.opened", system="Sol") == "Map's up for Sol."
    VL.set_lines(s, "map.opened", list(VL.BY_KEY["map.opened"].defaults))   # same as default: forgotten
    assert not VL.is_custom(s, "map.opened") and "map.opened" not in s.get("voice_lines", {})
    VL.set_lines(s, "map.docked", [])                                       # empty = silent
    assert VL.pick(s, rp, "map.docked", station="Port") is None
    VL.reset(s, "map.docked")
    assert VL.pick(s, rp, "map.docked", station="Port") == "We're already docked at Port, sir."
    assert not any(k.startswith("course.") for k in VL.BY_KEY)
    VL.set_enabled(s, "search.searching", False)
    assert VL.pick(s, rp, "search.searching") is None
    VL.set_enabled(s, "search.searching", True)
    assert VL.pick(s, rp, "search.searching") in VL.BY_KEY["search.searching"].defaults
    # unknown or broken placeholders never crash: they're said as typed
    assert VL.fill("Off to {sytem}, {system}.", {"system": "Sol"}) == "Off to {sytem}, Sol."
    assert VL.fill("Broken {system", {"system": "Sol"}) == "Broken {system"
    assert VL.fill("We're in {system}, sir. {arrival}Done.", {"system": "Sol", "arrival": ""}) == \
        "We're in Sol, sir. Done."
    for d in VL.CATALOGUE:                                       # every default fills in with its examples
        for t in d.defaults:
            assert "{" not in VL.example(d.key, t), (d.key, t)
        assert d.trigger in VL.TRIGGERS and d.group in VL.GROUPS


def test_voice_lines_for_actions_that_arent_voice_commands():
    """Clicks and game events follow "Also speak for actions that aren't voice commands"; voice never does."""
    from voxpilot import voicelines as VL
    s = {"speak_unprompted": False}
    assert VL.pick(s, None, "map.opened", voiced=True, system="Sol")
    assert VL.pick(s, None, "map.opened", voiced=False, system="Sol") is None
    assert VL.pick(s, None, "riches.arrived", voiced=False, stop=1) is None
    s["speak_unprompted"] = True
    assert VL.pick(s, None, "map.opened", voiced=False, system="Sol")


def test_search_summary_uses_voice_lines():
    from voxpilot import finder as f, voicelines as VL
    q = f.parse("find a 4a frame shift drive")
    st = [f.Station("Big Port", "Wolf 359", 7.84, 80, "Orbis Starport", "L"),
          f.Station("Small Port", "Wolf 359", 9.0, 90, "Outpost", "M")]
    s = {}
    assert VL.search_summary(s, None, f.SearchResult(q, st, "Sol")).endswith(
        "Nearest is Big Port in Wolf 359, 7.8 light years away. I found 2 options.")
    assert VL.search_summary(s, None, f.SearchResult(q, st[:1], "Sol")).endswith("7.8 light years away.")
    VL.set_lines(s, "search.more", [])
    VL.set_lines(s, "search.nearest", ["{station}, {distance}."])
    assert VL.search_summary(s, None, f.SearchResult(q, st, "Sol")).endswith("Big Port, 7.8 light years away.")
    assert "nearby, sir" in VL.search_summary(s, None, f.SearchResult(q, [], "Sol"))
    VL.set_enabled(s, "search.nearest", False)
    assert VL.search_summary(s, None, f.SearchResult(q, st, "Sol")) is None


def test_galaxy_map_lines_editable_and_quiet_for_clicks(tmp_path):
    import time as _t
    from voxpilot import finder as f, voicelines as VL
    from voxpilot.controller import Controller
    ctl = Controller(_store(tmp_path))
    said = []
    ctl.speaker.say = lambda text, *a, **k: said.append(text)
    ctl.test_mode = True
    ctl.executor.test_mode = True
    ctl.whereabouts = lambda: f.Whereabouts(system="Sol")
    VL.set_lines(ctl.settings, "map.opened", ["Map for {system}, commander."])
    assert ctl.open_galaxy_map("Wolf 359", word="navigator")                       # by voice
    assert said == ["Map for Wolf 359, commander."]
    said.clear()
    ctl.settings["speak_unprompted"] = False
    assert ctl.open_galaxy_map("Wolf 359", word="navigator", from_click=True)      # an Open galaxy map button
    assert said == []
    ctl.open_galaxy_map("Wolf 359", word="navigator")                              # voice still answered
    assert said == ["Map for Wolf 359, commander."]
    said.clear()
    ctl.whereabouts = lambda: f.Whereabouts(system="Wolf 359", docked_at="Big Port")
    ctl.open_galaxy_map(f.Station("Big Port", "Wolf 359", 0.0, 80, "Orbis Starport", "L"), word="navigator",
                        from_click=True)
    _t.sleep(0.1)
    assert said == []


def test_old_plot_settings_are_dropped(tmp_path):
    import json as js
    st = _store(tmp_path)
    st.settings_file.parent.mkdir(parents=True, exist_ok=True)
    st.settings_file.write_text(js.dumps({"finder_plot_steps": "bind X", "voice_lines": {
        "course.plotting": {"lines": ["x"]}, "search.searching": {"enabled": False}}}))
    s = st.load_settings()
    assert "finder_plot_steps" not in s and list(s["voice_lines"]) == ["search.searching"]


def test_first_footfall_search_uses_the_template():
    from voxpilot import finder as f
    tpl = f.FOOTFALL_TEMPLATE["filters"]
    st = f.footfall_filters("Stratum Tectonicas")
    # only the planet types and atmospheres change; the rest is the template's
    for k in ("distance", "gravity", "updated_at"):
        assert st[k] == tpl[k]
    assert st["subtype"] == {"value": ["High metal content world"]}
    assert {"Thin Carbon dioxide", "Hot thin Carbon dioxide", "Thin Ammonia", "Thin Oxygen"} <= set(st["atmosphere"]["value"])
    fl = f.footfall_filters("Fonticulua Fluctus", max_ly=500)
    assert fl["subtype"] == {"value": ["Icy body"]} and "Thin Oxygen" in fl["atmosphere"]["value"]
    assert fl["distance"] == {"max": 500.0, "min": 0} and fl["updated_at"] == tpl["updated_at"]
    # a species that never grows at 0.45 g or less gets the gravity it needs instead of nothing
    from voxpilot import exoenv
    real = exoenv.environments
    exoenv.environments = lambda sp: [{"atm": ["Argon"], "body": ["Rocky body"], "g": [0.5, 0.6]}]
    try:
        assert f.footfall_filters("Heavy")["gravity"] == {"comparison": "<=>", "value": [0.5, 0.6]}
    finally:
        exoenv.environments = real

    good = {"subtype": "High metal content world", "atmosphere": "Thin Carbon dioxide", "gravity": 0.2,
            "surface_temperature": 200, "surface_pressure": 0.05, "volcanism_type": "No volcanism",
            "updated_at": "2019-03-01T10:00:00Z"}
    rows = [dict(good, name="Cold 1", system_name="Cold", distance=3.0, surface_temperature=150, system_id64=1, body_id=1),
            dict(good, name="Good 1", system_name="Good", distance=8.0, system_id64=2, body_id=1),
            dict(good, name="Walked 1", system_name="Walked", distance=1.0, system_id64=3, body_id=1),
            dict(good, name="Bad 1", system_name="Bad", distance=2.0, surface_temperature=150, gravity=0.9,
                 system_id64=4, body_id=1)]
    sent = []

    def post(b):
        sent.append(b)
        return {"results": rows if b["page"] == 0 else []}
    places, err = f.search_footfall("Stratum Tectonicas", "Praea Euq BT-I b23-5", post=post,
                                    skip=lambda r: r["name"] == "Walked 1")
    assert err == "" and sent[0]["reference_system"] == "Praea Euq BT-I b23-5"
    assert sent[0]["sort"] == [{"distance": {"direction": "asc"}}] and sent[0]["filters"]["updated_at"] == tpl["updated_at"]
    assert "signals" not in sent[0]["filters"]                     # like the template: no biological-signal filter
    assert [p.name for p in places] == ["Good 1", "Cold 1"] and places.matched == 1
    assert places.hidden == 1 and places.unsuited == 1
    assert "nobody's reported it since 2019-03-01" in places[0].extra and "except temperature" in places[1].extra
    places, err = f.search_footfall("Stratum Tectonicas", "Sol", post=lambda b: {"results": []}, max_ly=300)
    assert not places and "within 300 ly of Sol" in err


def test_journals_know_scanned_bodies():
    from voxpilot import commander as C
    h = C.BioHistory()
    h.feed({"event": "Scan", "ScanType": "Detailed", "SystemAddress": 5, "BodyID": 2, "BodyName": "Bar 2"})
    h.feed({"event": "SAAScanComplete", "SystemAddress": 5, "BodyID": 3, "BodyName": "Bar 3"})
    assert h.has_scanned("", 5, 2) and h.has_scanned("Bar 3") and not h.has_scanned("", 5, 4)
    assert C.BioHistory.from_dict(h.to_dict()).scanned == h.scanned
    assert C.BioHistory.from_dict({"v": 2, "files": {"J.log": [1, 2]}}).files == {}   # read again for scans


def test_certificate_problems_explained():
    import ssl
    import urllib.error
    from voxpilot import net
    assert net.ssl_context() is net.ssl_context()                     # made once
    expired = urllib.error.URLError(ssl.SSLCertVerificationError(
        1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: certificate has expired (_ssl.c:1087)"))
    assert net.is_certificate_error(expired)
    wrong_clock = net.problem(expired, "Spansh", offset=lambda *a: -400 * 86400)   # PC a year behind
    assert "this PC's clock says" in wrong_clock and "Date & time" in wrong_clock
    clock_ok = net.problem(expired, "Spansh", offset=lambda *a: 3)
    assert "looked expired" in clock_ok and "inspecting secure connections" in clock_ok
    assert net.problem(expired, "Spansh", offset=lambda *a: None).startswith("Couldn't connect to Spansh securely")
    offline = urllib.error.URLError(OSError("getaddrinfo failed"))
    assert net.problem(offline, "Spansh") == "Couldn't reach Spansh (OSError). Check your internet connection."
    assert net.problem(urllib.error.URLError("timed out"), "Spansh") == \
        "Couldn't reach Spansh (timed out). Check your internet connection."


def test_push_to_talk_keeps_speech_from_before_a_pause():
    """Vosk closes an utterance at every pause, including the one after you stop talking but before you let go of
    push-to-talk. Every piece is kept and joined, so the command isn't lost."""
    import json
    from voxpilot.engines.common import merge_results
    from voxpilot.engines.smart_engine import SmartListener, decide
    m, im = _elite_matchers()
    held = [json.dumps({"text": "navigator", "result": [{"word": "navigator", "conf": 1.0}]}),
            json.dumps({"text": "open the left panel", "result": [{"word": "open", "conf": 0.9}]})]
    final_after_pause = json.dumps({"text": ""})       # what's left when the key is let go
    merged = merge_results(held + [final_after_pause, "not json"])
    heard, conf = SmartListener._parse(merged)
    assert heard == "navigator open the left panel" and 0.9 <= conf <= 1.0
    r = decide(im, heard, "", 0)
    assert r[0] == "final" and m.handle(r[1]).command["ed_bind"] == "FocusLeftPanel"
    assert json.loads(merge_results([final_after_pause]))["text"] == ""


def test_in_game_overlay_lines():
    import types
    from voxpilot import overlay as ov
    m = types.SimpleNamespace(is_awake=lambda: False, awake_word=None)
    ctl = types.SimpleNamespace(listening=True, test_mode=False, settings={"mode": "activation"}, matcher=m,
                                finder_pending=None, ptt_active=False)
    notes = ov.Notes()
    opts = ov.settings({})
    assert opts["on"] and opts["elite_only"] and opts["corner"] == "top right"
    assert ov.lines(ctl, notes, opts) == [("status", "VOXPILOT LISTENING", 1.0)]
    m.is_awake, m.awake_word = (lambda: True), "computer"
    notes.add("command", "computer open the scanner")
    notes.add("reply", "Initiating system scan.", who="computer")
    now = notes.items[-1][0]
    rows = ov.lines(ctl, notes, opts, now=now + 1)
    assert rows == [("status_lit", "LISTENING · COMPUTER", 1.0), ("command", "› computer open the scanner", 1.0),
                    ("reply", "COMPUTER: Initiating system scan.", 1.0)]
    fading = ov.lines(ctl, notes, opts, now=now + opts["seconds"] - 0.75)
    assert 0 < fading[1][2] < 1                                    # fades out at the end
    assert len(ov.lines(ctl, notes, opts, now=now + opts["seconds"] + 1)) == 1      # gone, status stays
    quiet = ov.settings({"overlay": {"commands": False, "status": False, "bogus": 1}})
    assert [r[0] for r in ov.lines(ctl, notes, quiet, now=now + 1)] == ["reply"] and "bogus" not in quiet
    ctl.settings = {"mode": "ptt", "ptt_key": "F1"}
    assert ov.status_line(ctl) == ("HOLD F1 TO TALK", False)
    ctl.ptt_active = True
    assert ov.status_line(ctl) == ("LISTENING · PUSH-TO-TALK", True)
    ctl.listening = False
    assert ov.status_line(ctl) == ("VOXPILOT · NOT LISTENING", False)
    assert ov.place("top right", 1920, 1080, 460, 80, 24, 120) == (1436, 120)
    assert ov.place("bottom center", 1920, 1080, 460, 80, 24, 120) == (730, 880)
    assert ov.place("top left", 1920, 1080, 460, 80, 24, 120) == (24, 120)


def test_overlay_placement_after_dragging():
    from voxpilot import overlay as ov
    assert ov.corner_for(1400, 100, 460, 80, 1920, 1080) == ("top right", 60, 100)
    assert ov.corner_for(30, 900, 460, 80, 1920, 1080) == ("bottom left", 30, 100)
    assert ov.corner_for(700, 950, 460, 80, 1920, 1080)[0] == "bottom center"
    # dragging it then placing it again lands it in the same spot
    corner, dx, dy = ov.corner_for(1400, 100, 460, 80, 1920, 1080)
    assert ov.place(corner, 1920, 1080, 460, 80, dx, dy) == (1400, 100)
    assert ov.panel_rect(None, 1920, 1080) == (269, 151, 1382, 777)              # 72%, centred
    assert ov.panel_rect([3000, -50, 800, 600], 1920, 1080) == (1120, 0, 800, 600)   # kept on screen
    assert ov.panel_rect([0, 0, 100, 100], 1920, 1080)[2:] == (520, 360)            # not too small


def test_overlay_sample_distance_until_done_or_gone():
    import types
    from voxpilot import commander as C, overlay as ov
    cm = C.Commander()
    ctl = types.SimpleNamespace(listening=False, settings={}, commander=cm)
    opts = ov.settings({})
    assert ov.sample_line(ctl) is None
    x = cm.exobio
    x.feed({"event": "FSDJump", "StarSystem": "Foo", "SystemAddress": 9})
    x.status({"Latitude": 10.0, "Longitude": 20.0, "PlanetRadius": 3_000_000, "BodyName": "Foo 1"})

    def scan(kind):
        x.feed({"event": "ScanOrganic", "ScanType": kind, "Genus": "$Codex_Ent_Bacterial_Genus_Name;",
                "Genus_Localised": "Bacterium", "Species": "$Codex_Ent_Bacterial_01_Name;",
                "Species_Localised": "Bacterium Aurasus", "SystemAddress": 9, "Body": 1})
    scan("Log")
    kind, text = ov.sample_line(ctl)
    assert kind == "sample_near" and text.startswith("Bacterium Aurasus  1/3") and "of 500 m" in text
    assert ("sample_near", text, 1.0) in ov.lines(ctl, ov.Notes(), opts)
    x.status({"Latitude": 10.02, "Longitude": 20.0, "PlanetRadius": 3_000_000, "BodyName": "Foo 1"})   # ~1 km
    kind, text = ov.sample_line(ctl)
    assert kind == "sample_ok" and text.endswith("✓")
    assert ov.sample_line(ctl) and not [r for r in ov.lines(ctl, ov.Notes(), ov.settings({"overlay": {"samples": False}}))
                                         if r[0].startswith("sample")]
    scan("Sample")
    scan("Analyse")                                   # all three: the line goes
    assert ov.sample_line(ctl) is None
    scan("Log")
    assert ov.sample_line(ctl)
    x.feed({"event": "LeaveBody", "SystemAddress": 9, "Body": "Foo 1", "BodyID": 1})   # left the planet
    assert ov.sample_line(ctl) is None
    scan("Log")
    x.feed({"event": "FSDJump", "StarSystem": "Bar", "SystemAddress": 10})
    assert ov.sample_line(ctl) is None


def test_alien_site_searches():
    from voxpilot import finder as f
    sent = []
    rows = [{"system_name": "Synuefe XR-H d11-102", "name": "Synuefe XR-H d11-102 1 b", "distance": 12.5,
             "distance_to_arrival": 400,
             "landmarks": [{"subtype": "Guardian Relic Tower"}, {"subtype": "Guardian Relic Tower"},
                           {"subtype": "Guardian Pylon"}, {"subtype": "Bacterium Aurasus"}]},
            {"system_name": "Other", "name": "Other 2", "distance": 30.0, "landmarks": []}]

    def post(b):
        sent.append(b)
        return {"results": rows}
    names = f.GUARDIAN_SITES["Any Guardian site"][0]
    places, err = f.search_landmarks(names, "Sol", post=post, max_ly=200, what="any guardian site")
    assert err == "" and sent[0]["filters"]["landmark_subtype"] == {"value": names}
    assert float(sent[0]["filters"]["distance"]["max"]) == 200
    assert places[0].detail == "Guardian Relic Tower" and places[0].extra == "Guardian Relic Tower ×2  ·  Guardian Pylon"
    assert "Bacterium" not in places[0].extra and places[0].arrival == 400
    places, err = f.search_landmarks(["Thargoid Pod"], "Sol", post=lambda b: {"results": []}, what="thargoid pods")
    assert not places and "thargoid pods" in err
    # every search names real Spansh landmarks
    for table in (f.GUARDIAN_SITES, f.THARGOID_SITES):
        for what, (n, hint) in table.items():
            assert n and hint
    # Thargoid ships: one row per system with Thargoid sites, nearest first
    trows = [{"system_name": "B", "name": "B 1", "distance": 9.0, "landmarks": [{"subtype": "Thargoid Structure"}]},
             {"system_name": "A", "name": "A 1", "distance": 4.0, "landmarks": [{"subtype": "Common Thargoid Barnacle"}]},
             {"system_name": "A", "name": "A 2", "distance": 4.0,
              "landmarks": [{"subtype": "Thargoid Scout Shipwreck"}]}]
    places, err = f.search_thargoid_ships("Merope", post=lambda b: {"results": trows})
    assert [p.system for p in places] == ["A", "B"] and "2 planets" in places[0].extra
    assert "Thargoid Scout Shipwreck" in places[0].extra


def test_journals_list_non_human_signals():
    from voxpilot import journal as jr
    with tempfile.TemporaryDirectory() as d:
        Path(d, "Journal.2026-12-01T100000.01.log").write_text("\n".join([
            '{"timestamp":"2026-12-01T10:00:00Z","event":"Location","StarSystem":"Merope","SystemAddress":11}',
            '{"timestamp":"2026-12-01T10:01:00Z","event":"FSSSignalDiscovered","SystemAddress":11,'
            '"SignalName":"$USS_NonHumanSignalSource;","USSType":"$USS_Type_NonHuman;","ThreatLevel":4}',
            '{"timestamp":"2026-12-01T10:02:00Z","event":"FSSSignalDiscovered","SystemAddress":11,'
            '"SignalName":"$USS_NonHumanSignalSource;","USSType":"$USS_Type_NonHuman;","ThreatLevel":6}',
            '{"timestamp":"2026-12-01T10:03:00Z","event":"FSSSignalDiscovered","SystemAddress":11,'
            '"SignalName":"$USS;","USSType":"$USS_Type_Salvage;","ThreatLevel":0}',
            '{"timestamp":"2026-12-01T11:00:00Z","event":"FSDJump","StarSystem":"Celaeno","SystemAddress":22}',
            '{"timestamp":"2026-12-01T11:01:00Z","event":"FSSSignalDiscovered","SystemAddress":22,'
            '"USSType":"$USS_Type_NonHuman;","ThreatLevel":3}',
        ]) + "\n", encoding="utf-8")
        Path(d, "Journal.2026-11-01T100000.01.log").write_text(
            '{"timestamp":"2026-11-01T10:00:00Z","event":"Location","StarSystem":"Sol","SystemAddress":1}\n',
            encoding="utf-8")
        rows = jr.nonhuman_sightings(Path(d))
    assert [r["system"] for r in rows] == ["Celaeno", "Merope"]
    assert rows[1]["threats"] == [4, 6] and rows[1]["count"] == 2 and rows[0]["threats"] == [3]


def test_overlay_live_info():
    import json, types
    from voxpilot import commander as C, overlay as ov, journal as jr
    cm = C.Commander()
    ctl = types.SimpleNamespace(listening=False, settings={}, commander=cm, journal=None)
    # nothing picked yet: the sample distance, as before; switched off stays off
    assert ov.info_keys(ov.settings({})) == ["samples"]
    assert ov.info_keys(ov.settings({"overlay": {"samples": False}})) == []
    opts = ov.settings({"overlay": {"info": ["fuel", "net", "bogus", "rebuy", "cargo"]}})
    assert ov.info_keys(opts) == ["net", "rebuy", "fuel", "cargo"]          # drawing order, unknown ones dropped
    assert ov.info_lines(ctl, opts) == []                                 # nothing to say yet
    cm.feed({"timestamp": "2026-12-12T10:00:00Z", "event": "LoadGame", "Credits": 1000})
    cm.feed({"timestamp": "2026-12-12T10:05:00Z", "event": "MarketSell", "Type": "gold", "Count": 10,
             "TotalSale": 2_500_000, "AvgPricePaid": 100})
    cm.feed({"timestamp": "2026-12-12T10:06:00Z", "event": "Repair", "Cost": 500})
    cm.feed({"timestamp": "2026-12-12T10:07:00Z", "event": "Loadout", "CargoCapacity": 64, "Rebuy": 3_000_000,
             "FuelCapacity": {"Main": 32.0, "Reserve": 0.6}})
    cm.status({"Fuel": {"FuelMain": 6.0, "FuelReservoir": 0.5}, "Balance": 2_499_500})
    rows = dict((t.split("  ")[0], (k, t)) for k, t in ov.info_lines(ctl, opts))
    assert rows["NET THIS SESSION"] == ("info", "NET THIS SESSION  +2.50M CR")
    assert rows["REBUY"][0] == "info_warn" and "NOT ENOUGH CREDITS" in rows["REBUY"][1]
    assert rows["FUEL"] == ("info_warn", "FUEL  6.0 / 32 t  (19%)  ·  LOW")
    assert rows["CARGO"] == ("info", "CARGO  0 / 64 t")
    assert ov.money(-1234) == "-1,234 CR" and ov.money(3_400_000_000) == "3.40B CR"
    # every item copes with an empty commander
    every = ov.settings({"overlay": {"info": ov.INFO_KEYS}})
    ov.info_lines(types.SimpleNamespace(listening=False, settings={}, commander=C.Commander(), journal=None), every)
    # the route: jumps left from where you are, and whether the next star can be scooped
    with tempfile.TemporaryDirectory() as d:
        Path(d, "NavRoute.json").write_text(json.dumps({"event": "NavRoute", "Route": [
            {"StarSystem": "Sol", "StarClass": "G"}, {"StarSystem": "Alpha Centauri", "StarClass": "K"},
            {"StarSystem": "Barnard's Star", "StarClass": "M"}, {"StarSystem": "Wolf 359", "StarClass": "DA"}]}))
        jr._route_cache.clear()
        assert jr.route_left(Path(d), "Sol") == {"jumps": 3, "to": "Wolf 359", "next": "Alpha Centauri",
                                                 "next_class": "K"}
        assert jr.route_left(Path(d), "Wolf 359") is None and jr.route_left(Path(d), "Nowhere") is None
        ctl.journal = types.SimpleNamespace(dir=Path(d), where=types.SimpleNamespace(system="Barnard's Star"))
        kind, text = ov.info_line(ctl, "route")
        assert kind == "info_warn" and text == "ROUTE  1 jump to Wolf 359  ·  next star not scoopable (DA)"
        ctl.journal.where.system = "Sol"
        assert ov.info_line(ctl, "route") == ("info", "ROUTE  3 jumps to Wolf 359  ·  next star scoopable")
        cm.docked = ("Abraham Lincoln", "Sol")
        assert ov.info_line(ctl, "location") == ("info", "SOL  ·  docked at Abraham Lincoln")
    # drawn under the listening status
    kinds = [r[0] for r in ov.lines(ctl, ov.Notes(), opts)]
    assert kinds[0] == "status" and set(kinds[1:]) <= {"info", "info_warn"} and len(kinds) == 5


def test_ship_hud_colours():
    import types
    from voxpilot import hudcolor as hc, shipcolours as sc
    blue = hc.PRESETS["Ice blue"]
    # standard orange: nothing changes
    assert sc.recolour("#ff7100", None) == "#ff7100" and sc.recolour("#ff7100", sc.BASE) == "#ff7100"
    p = sc.hud_colour([blue])
    assert sc.describe(p) == "cyan" and sc.describe(sc.hud_colour([hc.PRESETS["Crimson"]])) == "red"
    new = sc.recolour("#ff7100", p)
    h, s_, v = __import__("colorsys").rgb_to_hsv(*sc._rgb(new))
    assert 0.5 < h < 0.75 and sc._lum(sc._rgb(new)) >= sc._lum(sc._rgb("#ff7100")) * 0.8   # blue, still readable
    for keep in ("#7fd37a", "#ffc24d", "#ff4a3d", "#59b8ff", "#010101", "#ffffff", "#808080"):
        assert sc.recolour(keep, p) == keep                                 # colours that mean something
    assert sc.norm("#ABC") == "#aabbcc" and sc.norm("red") is None
    # the classic setting first, then the mod's theme for this ship
    with tempfile.TemporaryDirectory() as d:
        store = hc.ThemeStore(Path(d) / "t.json")
        ship = types.SimpleNamespace(key="id:7", kind="krait_mkii", label="Krait Mk II")
        store.assign("id:7", "Crimson")
        mats, parts = sc.hud_sources(ship, store, classic=blue, mod_game=Path(d))
        assert mats == [blue, hc.PRESETS["Crimson"]] and "Classic" in parts[0] and "Krait Mk II" in parts[1]
        mats, parts = sc.hud_sources(ship, store, classic=hc.IDENTITY, mod_game=None)
        assert mats == [] and parts == []                                   # no mod, standard classic
    # palettes change in place and come back; values seen on screen map back to their originals
    rc = sc.Recolourer()
    pal = {"a": "#ff7100", "g": "#7fd37a"}
    rc.register(pal)
    assert rc.set_primary(p) and pal["a"] == new and pal["g"] == "#7fd37a"
    assert rc.colour(new) == new                                            # not shifted twice
    assert not rc.set_primary(p)
    rc.log_style("configure", "X.TLabel", {"foreground": new, "font": "x"})
    assert rc.styles == {("configure", "X.TLabel", "foreground"): "#ff7100"}
    assert rc.set_primary(None) and pal["a"] == "#ff7100"


def test_colony_hold_and_delivery_profit(tmp_path):
    """Your colony is found from any journal, the hold follows Cargo.json and every purchase/delivery, and
    deliveries to a construction site count as earnings (at the site's price) with their trade profit."""
    import json
    from voxpilot import commander as C
    ts = lambda m: f"2026-12-08T10:{m:02d}:00Z"
    depot = {"timestamp": ts(3), "event": "ColonisationConstructionDepot", "MarketID": 77, "ConstructionProgress": 0.1,
             "ResourcesRequired": [
                 {"Name": "$steel_name;", "Name_Localised": "Steel", "RequiredAmount": 1000, "ProvidedAmount": 100,
                  "Payment": 6000},
                 {"Name": "$agriculturalmedicines_name;", "Name_Localised": "Agri-Medicines", "RequiredAmount": 50,
                  "ProvidedAmount": 0, "Payment": 2000}]}
    old = [{"timestamp": ts(0), "event": "ColonisationSystemClaim", "StarSystem": "HIP 9"},
           {"timestamp": ts(1), "event": "ColonisationBeaconDeployed", "StarSystem": "HIP 9", "BodyName": "HIP 9 A 1"},
           {"timestamp": ts(2), "event": "Docked", "MarketID": 77, "StarSystem": "HIP 9", "StationType": "SurfaceStation",
            "StationName": "$EXT_PANEL_ColonisationShip; Orbital Construction Site: Hub",
            "StationName_Localised": "Orbital Construction Site: Hub"},
           depot]
    d = tmp_path / "journals"
    d.mkdir()
    for i in range(15):                                   # the claim is older than the last 12 journals
        (d / f"Journal.2026-12-{i + 1:02d}T000000.01.log").write_text(
            "\n".join(json.dumps(e, separators=(',', ':')) for e in (old if i == 0 else [{"timestamp": ts(1), "event": "Music"}])) + "\n")
    import os
    for i, f in enumerate(sorted(d.glob("Journal.*"))):
        os.utime(f, (1_700_000_000 + i, 1_700_000_000 + i))
    from voxpilot.journal import journals
    files = journals(d)
    col = C.colony_history(None, files)
    assert col.claims == ["HIP 9"] and col.beacons["HIP 9"] == "HIP 9 A 1"
    site = col.depots[77]
    assert site["system"] == "HIP 9" and site["name"] == "Orbital Construction Site: Hub" and col.is_yours(site)
    mine = col.colonies()[0]
    assert mine["system"] == "HIP 9" and len(mine["building"]) == 1 and col.active()[0] == 77
    cached = {}

    class Store:
        def load_data(self, n): return cached.get(n)
        def save_data(self, n, v): cached[n] = json.loads(json.dumps(v))
    C.colony_history(Store(), files)
    assert C.colony_history(Store(), files).claims == ["HIP 9"] and "colony_log" in cached

    c = C.Commander()
    c.colony = col
    c.feed({"timestamp": ts(4), "event": "LoadGame", "Credits": 1000})
    c.feed(depot)
    # the journal's Cargo lines only list the hold at load; Cargo.json has it after that
    c.feed({"timestamp": ts(5), "event": "Cargo", "Vessel": "Ship", "Count": 0, "Inventory": []})
    c.feed({"timestamp": ts(6), "event": "MarketBuy", "Type": "steel", "Type_Localised": "Steel", "Count": 400,
            "BuyPrice": 4000, "TotalCost": 1_600_000})
    c.feed({"timestamp": ts(6), "event": "MarketBuy", "Type": "agriculturalmedicines",
            "Type_Localised": "Agri-Medicines", "Count": 50, "BuyPrice": 1000, "TotalCost": 50_000})
    c.feed({"timestamp": ts(6), "event": "Cargo", "Vessel": "Ship", "Count": 450})       # no Inventory
    assert c.held("Steel") == 400 and c.held(site["resources"][1]) == 50 and c.held("$steel_name;") == 400
    assert c.cargo_file({"event": "Cargo", "Vessel": "Ship", "Inventory": [
        {"Name": "steel", "Name_Localised": "Steel", "Count": 400},
        {"Name": "agriculturalmedicines", "Name_Localised": "Agri-Medicines", "Count": 50}]}) is False   # same
    c.feed({"timestamp": ts(8), "event": "ColonisationContribution", "MarketID": 77, "Contributions": [
        {"Name": "$steel_name;", "Name_Localised": "Steel", "Amount": 400},
        {"Name": "$agriculturalmedicines_name;", "Name_Localised": "Agri-Medicines", "Amount": 50}]})
    assert c.held("Steel") == 0 and not c.cargo
    assert c.colony.depots[77]["resources"][0]["provided"] == 500
    s = c.session
    assert s.spent == 1_650_000 and s.income == 400 * 6000 + 50 * 2000
    assert s.by_category()["Colonization"] == 2_500_000
    assert s.trade_profit == 400 * 2000 + 50 * 1000
    # moving credits to your carrier isn't profit or loss; selling your old ship is income
    c.feed({"timestamp": ts(9), "event": "CarrierBankTransfer", "Deposit": 5_000_000, "PlayerBalance": 1,
            "CarrierBalance": 5_000_000})
    c.feed({"timestamp": ts(9), "event": "ShipyardBuy", "ShipType": "python", "ShipPrice": 56_000_000,
            "SellOldShip": "adder", "SellShipID": 3, "SellPrice": 80_000})
    assert s.spent == 1_650_000 + 56_000_000 and s.income == 2_500_000 + 80_000
    c.feed({"timestamp": ts(10), "event": "Bounty", "TotalReward": 9000})
    c.feed({"timestamp": ts(11), "event": "Died"})
    assert s.pending["Bounties"] == 0 and c.docked is None

    # the session log reads it from the journals the same way (site prices carry across journals)
    j1, j2 = d / "Journal.2026-12-20T000000.01.log", d / "Journal.2026-12-21T000000.01.log"
    j1.write_text("\n".join(json.dumps(e, separators=(',', ':')) for e in [
        {"timestamp": "2026-12-20T10:00:00Z", "event": "LoadGame", "Commander": "X", "Credits": 1}, depot]) + "\n")
    j2.write_text("\n".join(json.dumps(e, separators=(',', ':')) for e in [
        {"timestamp": "2026-12-21T10:00:00Z", "event": "LoadGame", "Commander": "X", "Credits": 1},
        {"timestamp": "2026-12-21T10:01:00Z", "event": "ColonisationContribution", "MarketID": 77,
         "Contributions": [{"Name": "$steel_name;", "Amount": 10}]}]) + "\n")
    log = C.EarningsLog()
    log.update([j1, j2])
    assert log.sessions()[0]["by_category"] == {"Colonization": 60_000}


def test_overlay_colonization_progress():
    import types
    from voxpilot import commander as C, overlay as ov
    c = C.Commander()
    ctl = types.SimpleNamespace(commander=c)
    assert ov.info_line(ctl, "colony") is None                     # no sites yet: nothing shown
    c.feed({"timestamp": "2026-12-08T10:00:00Z", "event": "Docked", "MarketID": 5, "StarSystem": "HIP 9",
            "StationName": "Orbital Construction Site: Hub", "StationType": "SpaceConstructionDepot"})
    assert ov.info_line(ctl, "colony") == ("info", "COLONY  Hub (HIP 9)  ·  dock there to load its list")
    c.feed({"timestamp": "2026-12-08T10:01:00Z", "event": "ColonisationConstructionDepot", "MarketID": 5,
            "ConstructionProgress": 0.25, "ResourcesRequired": [
                {"Name": "$steel_name;", "Name_Localised": "Steel", "RequiredAmount": 1000, "ProvidedAmount": 250}]})
    c.feed({"timestamp": "2026-12-08T10:02:00Z", "event": "Cargo", "Vessel": "Ship",
            "Inventory": [{"Name": "steel", "Count": 300}]})
    c.feed({"timestamp": "2026-12-08T10:02:00Z", "event": "Loadout", "Ship": "type9", "CargoCapacity": 200})
    assert ov.info_line(ctl, "colony") == ("info", "COLONY  Hub (HIP 9)  25.0%  ·  750 t to go  ·  300 t aboard  ·  "
                                                   "3 trips")
    assert "colony" in ov.INFO_KEYS and ov.info_keys({"info": ["colony", "net"]}) == ["net", "colony"]


def test_finder_has_every_module_with_sizes_and_grades():
    from voxpilot import finder as f
    import json
    data = json.loads((Path(f.__file__).parent / "modules.json").read_text(encoding="utf-8"))
    assert len(data["modules"]) > 150
    # every module in the EDCD list can be searched for by its exact Spansh name
    names = {n for m in f.MODULES.values() for n in m[0]}
    missing = [m["name"] for m in data["modules"] if m["name"] not in names]
    assert not missing, missing
    # newer drives
    assert f.parse("find a 5A SCO frame shift drive").module == "Frame Shift Drive (SCO)"
    q = f.parse("where can i buy a mark two supercharge overdrive fsd")
    assert q.module.startswith("Mk II Supercharge") and q.size == 8 and q.notes
    assert f.module_sizes("Frame Shift Drive (SCO)") == [2, 3, 4, 5, 6, 7, 8]
    # size and grade checked against the real list
    q = f.parse("find a 5F frame shift drive")
    assert q.size == 5 and q.rating is None and q.notes
    q = f.parse("find a 2H planetary vehicle hangar")
    assert (q.module, q.size, q.rating) == ("Planetary Vehicle Hangar", 2, "H")
    assert f.parse("find a 1F cytoscrambler").module == "Cytoscrambler Burst Laser"
    # module names that contain a service word stay modules
    q = f.parse("find a repair limpet controller")
    assert q.module == "Repair Limpet Controller" and not q.services
    assert f.parse("find a station with repair and rearm").services == ["Repair", "Restock"]
    # armour for a named ship
    q = f.parse("military grade composite for my anaconda")
    assert q.for_ship == "Anaconda" and "anaconda" in q.describe().lower()
    # every size/grade/mount the autofill offers parses back to the same thing
    for key, m in f.MODULES.items():
        for mt in [None] + (["Gimballed"] if m[2] == "weapon" else []):
            for v in f.module_variants(key, mount=mt):
                q = f.parse("find " + v)
                assert q.module == key, v
                if v[0].isdigit():
                    assert (q.size, q.rating) == (int(v[0]), v[1]), v


def test_autofill_offers_size_and_grade():
    from voxpilot import finder as f
    labels = lambda t: [s.label for s in f.suggestions(t)]
    assert labels("sco")[0] == "Frame Shift Drive (SCO)"
    assert "5A Frame Shift Drive (SCO)" in labels("5 sco")
    assert all(x.startswith("5") for x in labels("5 sco"))
    got = labels("where can i get a 6a fr")
    assert "6A Frame Shift Drive" in got and "6A Frame Shift Drive (SCO)" in got
    assert any(x.startswith("3C Gimballed Multi-Cannon") for x in labels("3c gimballed multi"))
    hint = f.suggestions("frame shift drive (sco)")[0].hint
    assert "sizes 2–8" in hint and "grades A–E" in hint
