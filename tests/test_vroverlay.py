"""The overlay as a floating screen in VR (SteamVR), with a stand-in for the openvr module."""
import math
import types

import pytest

from voxpilot import vroverlay as vro
from voxpilot.overlay import Notes


class FakeCtl:
    def __init__(self, **vr):
        self.settings = {"vr_overlay": vr} if vr else {}
        self.saved = 0
        self.logs = []
        self.listening = True
        self.overlay_notes = Notes()

    def save_settings(self):
        self.saved += 1

    def log(self, msg, level="info"):
        self.logs.append(msg)


def head_matrix(yaw_deg=0.0, pitch_deg=0.0, pos=(0.0, 0.0, 0.0)):
    """A head pose looking along -z turned by yaw (left +) and pitch (up +)."""
    y, p = math.radians(yaw_deg), math.radians(pitch_deg)
    fwd = (-math.sin(y) * math.cos(p), math.sin(p), -math.cos(y) * math.cos(p))
    z = tuple(-c for c in fwd)
    x = vro._norm(vro._cross((0, 1, 0), z))
    yy = vro._cross(z, x)
    return [[x[0], yy[0], z[0], pos[0]], [x[1], yy[1], z[1], pos[1]], [x[2], yy[2], z[2], pos[2]]]


def fake_openvr(scene_key="steam.app.359320"):
    import openvr as real
    calls = {"raw": [], "transform": [], "shown": [], "init": 0, "shutdown": 0, "events": [], "width": [],
             "head": head_matrix()}

    class Overlay:
        def createOverlay(self, key, name):
            calls["created"] = (key, name)
            return 7

        def setOverlaySortOrder(self, h, n):
            pass

        def setOverlayRaw(self, h, buf, w, hgt, bpp):
            assert len(bytes(buf)) == w * hgt * bpp
            calls["raw"].append((w, hgt))

        def setOverlayWidthInMeters(self, h, w):
            calls["width"].append(w)

        def setOverlayAlpha(self, h, a):
            calls["alpha"] = a

        def setOverlayTransformAbsolute(self, h, origin, t):
            assert origin == real.TrackingUniverseSeated
            calls["transform"].append([[t.m[r][c] for c in range(4)] for r in range(3)])

        def showOverlay(self, h):
            calls["shown"].append(True)

        def hideOverlay(self, h):
            calls["shown"].append(False)

        def destroyOverlay(self, h):
            calls["destroyed"] = True

    class Pose:
        bPoseIsValid = True

        @property
        def mDeviceToAbsoluteTracking(self):              # like SteamVR's: a ctypes HmdMatrix34_t
            t = real.HmdMatrix34_t()
            for r in range(3):
                for c in range(4):
                    t.m[r][c] = calls["head"][r][c]
            return t

    class System:
        def pollNextEvent(self, ev):
            if calls["events"]:
                ev.eventType = calls["events"].pop(0)
                return True
            return False

        def acknowledgeQuit_Exiting(self):
            calls["acked"] = True

        def getDeviceToAbsoluteTrackingPose(self, origin, t, n):
            return [Pose() for _ in range(n)]

    class Apps:
        def getCurrentSceneProcessId(self):
            return 1234 if calls.get("scene", scene_key) else 0

        def getApplicationKeyByProcessId(self, pid):
            return calls.get("scene", scene_key)

    def init(kind):
        assert kind == real.VRApplication_Overlay
        calls["init"] += 1

    def shutdown():
        calls["shutdown"] += 1

    m = types.SimpleNamespace(
        init=init, shutdown=shutdown, VRApplication_Overlay=real.VRApplication_Overlay,
        VROverlay=Overlay, VRSystem=System, VRApplications=Apps, VREvent_t=real.VREvent_t,
        VREvent_Quit=real.VREvent_Quit, TrackingUniverseSeated=real.TrackingUniverseSeated,
        k_unMaxTrackedDeviceCount=4, k_unTrackedDeviceIndex_Hmd=0, HmdMatrix34_t=real.HmdMatrix34_t)
    return m, calls


def test_facing_points_the_screen_at_your_head():
    for pos in [(0.3, -0.26, -0.62), (-0.5, 0.2, -0.4), (0.0, 0.0, -1.0)]:
        m = vro.facing(pos)
        x = [m[r][0] for r in range(3)]
        y = [m[r][1] for r in range(3)]
        z = [m[r][2] for r in range(3)]
        for a, b in ((x, y), (y, z), (x, z)):
            assert abs(sum(i * j for i, j in zip(a, b))) < 1e-9          # square corners
        to_eye = vro._norm(tuple(-c for c in pos))
        assert vro.angle_between(z, to_eye) < 1e-6                      # front faces you
        assert abs(x[1]) < 1e-9 and y[1] > 0                            # upright, not rolled
        assert [m[r][3] for r in range(3)] == list(pos)


def test_gaze_and_nudges():
    eye, fwd = vro.gaze(head_matrix())
    assert eye == (0.0, 0.0, 0.0) and vro.angle_between(fwd, (0, 0, -1)) < 1e-6
    p = vro.gaze_point(head_matrix(yaw_deg=90), 0.5)                    # turned left
    assert abs(p[0] + 0.5) < 1e-9 and abs(p[2]) < 1e-9
    pos, w = vro.nudge((0.0, 0.0, -0.6), 0.36, "closer")
    assert pos[2] > -0.6 and w == 0.36
    pos, w = vro.nudge((0.0, 0.0, -0.6), 0.36, "further")
    assert pos[2] < -0.6
    pos, w = vro.nudge((0.0, 0.0, -0.6), 0.36, "bigger")
    assert w > 0.36 and pos == (0.0, 0.0, -0.6)
    assert vro.nudge((0, 0, -0.26), 0.36, "closer")[0][2] == pytest.approx(-vro.MIN_DIST)
    assert vro.nudge((0, 0, -1), vro.MIN_WIDTH, "smaller")[1] == vro.MIN_WIDTH


def test_render_draws_the_overlay_lines():
    rows = [("status_lit", "LISTENING · COMPUTER", 1.0), ("info", "Fuel 12.4 t of 32 t", 1.0),
            ("command", "› deploy landing gear", 1.0),
            ("reply", "COMPUTER: Landing gear deployed. " * 4, 0.5)]
    img = vro.render(rows, 0.6, placing=True)
    assert img.mode == "RGBA" and img.width == vro.TEX_W and 120 < img.height <= vro.TEX_MAX_H
    assert img.getpixel((img.width // 2, img.height // 2))[3] > 0     # backdrop
    assert img.getbbox() is not None
    clear = vro.render([("status", "VOXPILOT", 1.0)], 0.0)
    assert clear.getpixel((clear.width // 2, clear.height - 10))[3] == 0  # no backdrop: see-through


def test_elite_app_keys():
    assert vro.is_elite_key("steam.app.359320")
    assert vro.is_elite_key("system.generated.EliteDangerous64.exe")
    assert not vro.is_elite_key("steam.app.620980") and not vro.is_elite_key("")


def test_waits_for_steamvr_and_never_starts_it():
    vr, calls = fake_openvr()
    v = vro.VROverlay(FakeCtl(), vr=vr, steamvr_check=lambda: False)
    v.step(now=100)
    assert v.state == "waiting" and calls["init"] == 0


def test_shows_the_screen_in_elite_and_places_it_by_gaze():
    vr, calls = fake_openvr()
    ctl = FakeCtl()
    v = vro.VROverlay(ctl, vr=vr, steamvr_check=lambda: True)
    v.step(now=100)
    assert calls["init"] == 1 and calls["created"][0] == "voxpilot.hud"
    assert v.state == "showing" and calls["shown"] == [True]
    assert calls["raw"] and calls["raw"][0][0] == vro.TEX_W
    assert calls["transform"][-1][0][3] == pytest.approx(vro.DEFAULT_POS[0])
    raws = len(calls["raw"])
    v.step(now=100.1)
    assert len(calls["raw"]) == raws                                    # nothing changed, nothing re-sent
    # a command shows up on the screen
    ctl.overlay_notes.add("command", "deploy landing gear")
    v.step(now=100.2)
    assert len(calls["raw"]) == raws + 1
    # place it: the screen follows your gaze, then locks when you hold still
    v.command("place")
    calls["head"] = head_matrix(yaw_deg=30)
    v.step(now=101.0)
    assert v.state == "placing"
    calls["head"] = head_matrix(yaw_deg=-40, pitch_deg=-20)
    for t in (101.5, 102.5):
        v.step(now=t)
    assert v.state == "placing" and "pos" not in ctl.settings.get("vr_overlay", {})   # not steady long enough
    v.step(now=103.1)
    pos = ctl.settings["vr_overlay"]["pos"]
    want = vro.gaze_point(head_matrix(yaw_deg=-40, pitch_deg=-20))
    assert pos == pytest.approx(list(want), abs=1e-3) and ctl.saved
    v.step(now=105.0)
    assert v.state == "showing"
    # fine-tune by voice
    v.command("closer")
    v.step(now=105.1)
    closer = ctl.settings["vr_overlay"]["pos"]
    assert math.dist(closer, (0, 0, 0)) < math.dist(pos, (0, 0, 0))
    v.command("bigger")
    v.step(now=105.2)
    assert ctl.settings["vr_overlay"]["width"] > vro.DEFAULTS["width"] and calls["width"][-1] > vro.DEFAULTS["width"]
    v.command("reset")
    v.step(now=105.3)
    assert ctl.settings["vr_overlay"]["pos"] is None


def test_placing_stops_by_itself():
    vr, calls = fake_openvr()
    ctl = FakeCtl()
    v = vro.VROverlay(ctl, vr=vr, steamvr_check=lambda: True)
    v.step(now=0)
    v.command("place")
    v.step(now=1)
    for i in range(30):                                                  # keeps looking around
        calls["head"] = head_matrix(yaw_deg=(i % 2) * 20)
        v.step(now=1.5 + i * 0.5)
    assert v.state == "showing" and ctl.settings["vr_overlay"]["pos"]


def test_hidden_outside_elite_and_when_switched_off():
    vr, calls = fake_openvr(scene_key="steam.app.620980")
    ctl = FakeCtl()
    v = vro.VROverlay(ctl, vr=vr, steamvr_check=lambda: True)
    v.step(now=0)
    assert v.state == "waiting_elite" and True not in calls["shown"]
    ctl.settings["vr_overlay"] = {"elite_only": False}
    v.step(now=1)
    assert v.state == "showing"
    v.command("hide")
    v.step(now=2)
    assert v.state == "off" and not v.connected and calls["shutdown"] == 1


def test_lets_go_when_steamvr_quits():
    vr, calls = fake_openvr()
    v = vro.VROverlay(FakeCtl(), vr=vr, steamvr_check=lambda: True)
    v.step(now=0)
    calls["events"].append(vr.VREvent_Quit)
    v.step(now=1)
    assert calls.get("acked") and not v.connected and v.state == "waiting" and calls["shutdown"] == 1


def test_no_openvr_package():
    ctl = FakeCtl()
    v = vro.VROverlay(ctl, vr=None, steamvr_check=lambda: True)
    v._openvr = lambda: None
    v.step(now=0)
    assert v.state == "no_openvr" and "installed" in v.status()


def test_voice_commands_reach_the_screen():
    from voxpilot import starter
    from voxpilot.matcher import expand
    p = starter.elite_profile()
    acts = {c.get("app_action"): c for c in p["commands"]}
    for name in ("vr_place", "vr_closer", "vr_further", "vr_bigger", "vr_smaller", "vr_show", "vr_hide", "vr_reset"):
        assert name in acts and name[3:] in vro.COMMANDS
    said = {x for raw in acts["vr_place"]["phrases"] for x in expand(raw)}
    assert "move the screen" in said and "place the overlay here" in said
    said = {x for raw in acts["vr_closer"]["phrases"] for x in expand(raw)}
    assert "bring the screen closer" in said
    # no phrase means two different things
    owner = {}
    for c in p["commands"]:
        for raw in c["phrases"]:
            for x in expand(raw):
                assert owner.setdefault(x, c["id"]) == c["id"], x
    # profiles saved before 1.38.0 get the VR commands
    old = starter.elite_profile()
    old["commands"] = [c for c in old["commands"] if not str(c.get("app_action", "")).startswith("vr_")]
    old["version"] = 7
    assert starter.upgrade_profile(old)
    assert {c.get("app_action") for c in old["commands"]} >= {"vr_place", "vr_hide"}


def test_controller_sends_vr_commands():
    got = []
    from voxpilot.controller import Controller
    fake = types.SimpleNamespace(command=got.append)
    Controller._app_action(types.SimpleNamespace(vr=fake), "vr_bigger")
    assert got == ["bigger"]


def test_vr_hotkey_doesnt_also_fire_the_overlay_hotkey():
    from voxpilot import hotkeys
    held = {"LeftCtrl", "LeftShift", "F11"}
    fired = []
    w = hotkeys.Watcher(lambda: {}, fired.append, is_down=lambda k: k in held)
    w.step()
    assert fired == ["vr_place"]
    held.discard("LeftShift")
    w.step()
    held.clear()
    w.step()
    held.update({"LeftCtrl", "F11"})
    w.step()
    assert fired == ["vr_place", "overlay"]
