"""Sends exploration and station data from Elite's journal to EDDN (the Elite Dangerous Data Network), the relay
Spansh, EDSM, Inara and the other community sites listen to, the same way ED Market Connector does.

What goes out: game data from the journal lines Elite writes while VoxPilot is running (jumps, FSS and
probe scans, body signals, Codex entries, settlements, dockings), with the keys EDDN's rules forbid removed
(fines, fuel, your position on a planet, anything "_Localised"). The header carries your commander name as
the uploader ID (EDDN's own rule; the relay hides it before passing anything on), VoxPilot's name and version
and the game version. No audio, no transcripts, nothing you say, and nothing from before VoxPilot was running.
Rules: https://github.com/EDCD/EDDN/blob/live/docs/Developers.md
"""
from __future__ import annotations

import copy
import gzip
import json
import queue
import threading
import time
import urllib.error
import urllib.request
from . import net

UPLOAD_URL = "https://eddn.edcd.io:4430/upload/"
SOFTWARE = "VoxPilot"
SCHEMA = "https://eddn.edcd.io/schemas/{}/1"
RETRY_SECONDS = 60          # EDDN: wait at least a minute before retrying
QUEUE_MAX = 500

JOURNAL_EVENTS = {"Docked", "FSDJump", "Scan", "Location", "SAASignalsFound", "CarrierJump"}
# keys the journal/1 schema forbids anywhere in a message, and inside each faction
JOURNAL_DISALLOWED = {"ActiveFine", "CockpitBreach", "BoostUsed", "FuelLevel", "FuelUsed", "JumpDist", "Latitude",
                      "Longitude", "Wanted", "IsNewEntry", "NewTraitsDiscovered", "Traits", "VoucherAmount"}
FACTION_DISALLOWED = {"HappiestSystem", "HomeSystem", "MyReputation", "SquadronFaction"}
_FLAGS = {"event", "timestamp", "horizons", "odyssey", "StarPos", "SystemAddress"}
# event -> (schema, the only keys it allows (None: any but the forbidden ones), keys to drop, name key to add)
SCHEMAS = {
    "FSSBodySignals": ("fssbodysignals", _FLAGS | {"BodyID", "BodyName", "Signals", "StarSystem"}, set(),
                       "StarSystem"),
    "FSSDiscoveryScan": ("fssdiscoveryscan", _FLAGS | {"BodyCount", "NonBodyCount", "SystemName"}, {"Progress"},
                         None),
    "FSSAllBodiesFound": ("fssallbodiesfound", _FLAGS | {"Count", "SystemName"}, set(), None),
    "ScanBaryCentre": ("scanbarycentre", _FLAGS | {"AscendingNode", "BodyID", "Eccentricity", "MeanAnomaly",
                                                   "OrbitalInclination", "OrbitalPeriod", "Periapsis",
                                                   "SemiMajorAxis", "StarSystem"}, set(), "StarSystem"),
    "NavBeaconScan": ("navbeaconscan", _FLAGS | {"NumBodies", "StarSystem"}, set(), "StarSystem"),
    "CodexEntry": ("codexentry", _FLAGS | {"BodyID", "BodyName", "Category", "EntryID", "Latitude", "Longitude",
                                           "Name", "NearestDestination", "Region", "SubCategory", "System",
                                           "Traits", "VoucherAmount"}, {"IsNewEntry", "NewTraitsDiscovered"},
                   None),
    "ApproachSettlement": ("approachsettlement", _FLAGS | {"BodyID", "BodyName", "Latitude", "Longitude", "MarketID",
                                                           "Name", "StarSystem", "StationAllegiance",
                                                           "StationEconomies", "StationEconomy", "StationFaction",
                                                           "StationGovernment", "StationServices"}, set(),
                           "StarSystem"),
}
NESTED_ALLOWED = {("FSSBodySignals", "Signals"): {"Type", "Count"},
                  ("ApproachSettlement", "StationEconomies"): {"Name", "Proportion"},
                  ("ApproachSettlement", "StationFaction"): {"Name", "FactionState"}}


def _strip_localised(v):
    if isinstance(v, dict):
        return {k: _strip_localised(x) for k, x in v.items() if not k.endswith("_Localised")}
    if isinstance(v, list):
        return [_strip_localised(x) for x in v]
    return v


class State:
    """What the messages need from earlier journal lines: game version, commander, expansions, where you are."""

    def __init__(self):
        self.gameversion = ""
        self.gamebuild = ""
        self.cmdr = ""
        self.horizons = None
        self.odyssey = None
        self.system = ""
        self.address = None
        self.pos = None
        self.body_name = ""        # from the journal: the body you're near (ApproachBody / Touchdown ...)
        self.body_id = None
        self.status_body = ""      # from Status.json

    def track(self, ev: dict):
        e = ev.get("event")
        if e == "Fileheader":
            self.gameversion = str(ev.get("gameversion", ""))
            self.gamebuild = str(ev.get("build", ""))
            self.system, self.address, self.pos = "", None, None
        elif e == "LoadGame":
            if ev.get("gameversion") and not self.gameversion:
                self.gameversion = str(ev["gameversion"])
            if ev.get("build") and not self.gamebuild:
                self.gamebuild = str(ev["build"])
            self.cmdr = str(ev.get("Commander") or "")
            self.horizons = ev["Horizons"] if isinstance(ev.get("Horizons"), bool) else None
            self.odyssey = ev["Odyssey"] if isinstance(ev.get("Odyssey"), bool) else None
        elif e == "Commander" and ev.get("Name"):
            self.cmdr = str(ev["Name"])
        elif e in ("FSDJump", "Location", "CarrierJump"):
            self.system = str(ev.get("StarSystem") or "")
            self.address = ev.get("SystemAddress")
            p = ev.get("StarPos")
            self.pos = list(p) if isinstance(p, list) and len(p) == 3 else None
            if e != "Location":
                self.body_name, self.body_id = "", None
        elif e in ("ApproachBody", "Touchdown", "Liftoff") and ev.get("Body"):
            self.body_name, self.body_id = str(ev["Body"]), ev.get("BodyID")
        elif e == "LeaveBody":
            self.body_name, self.body_id = "", None

    @property
    def live(self) -> bool:
        """EDDN's live galaxy: game 4.0 or later (older clients are the legacy galaxy)."""
        try:
            return int(self.gameversion.split(".")[0]) >= 4
        except (ValueError, IndexError):
            return False


def build(ev: dict, st: State) -> tuple[str, dict] | None:
    """(schema URL, message) for one journal event, or None if it isn't sent (not a kind EDDN takes, or it
    doesn't match where you are)."""
    e = ev.get("event")
    if e not in JOURNAL_EVENTS and e not in SCHEMAS:
        return None
    if st.pos is None or not st.system:
        return None                     # we don't know where you are yet
    # location cross-check: a message about another system is never augmented (dropped instead)
    if ev.get("SystemAddress") is not None and st.address is not None and ev["SystemAddress"] != st.address:
        return None
    for k in ("StarSystem", "SystemName", "System"):
        if ev.get(k) and str(ev[k]).lower() != st.system.lower():
            return None
    msg = _strip_localised(copy.deepcopy(ev))
    if e in JOURNAL_EVENTS:
        name = "journal"
        for k in JOURNAL_DISALLOWED:
            msg.pop(k, None)
        for f in msg.get("Factions") or []:
            if isinstance(f, dict):
                for k in FACTION_DISALLOWED:
                    f.pop(k, None)
        msg.setdefault("StarSystem", st.system)
    else:
        name, allowed, drop, add = SCHEMAS[e]
        if e == "ApproachSettlement" and (msg.get("Latitude") is None or msg.get("Longitude") is None):
            return None                 # only the ones with a position on the planet are taken
        if e == "CodexEntry":
            # body: only as Status.json names it, and its id only when the journal agrees
            msg.pop("BodyName", None)
            jid = msg.pop("BodyID", None)
            if st.status_body:
                msg["BodyName"] = st.status_body
                bid = st.body_id if st.body_id is not None else jid
                if st.body_name and st.body_name.lower() == st.status_body.lower() and bid is not None:
                    msg["BodyID"] = bid
        if add:
            msg.setdefault(add, st.system)
        for k in drop:
            msg.pop(k, None)
        msg = {k: v for k, v in msg.items() if k in allowed}
        for (ev_name, key), keep in NESTED_ALLOWED.items():
            if ev_name == e and key in msg:
                v = msg[key]
                if isinstance(v, list):
                    msg[key] = [{a: b for a, b in x.items() if a in keep} for x in v if isinstance(x, dict)]
                elif isinstance(v, dict):
                    msg[key] = {a: b for a, b in v.items() if a in keep}
    msg.setdefault("StarPos", list(st.pos))
    if st.address is not None:
        msg.setdefault("SystemAddress", st.address)
    if msg.get("SystemAddress") is None:
        return None
    for k in ("horizons", "odyssey"):
        v = getattr(st, k)
        if isinstance(v, bool):
            msg[k] = v
        else:
            msg.pop(k, None)
    return SCHEMA.format(name), msg


def envelope(schema: str, msg: dict, st: State, version: str) -> dict:
    return {"$schemaRef": schema,
            "header": {"uploaderID": st.cmdr, "softwareName": SOFTWARE, "softwareVersion": version,
                       "gameversion": st.gameversion, "gamebuild": st.gamebuild},
            "message": msg}


def _upload(body: dict, timeout: float = 20) -> int:
    data = gzip.compress(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    req = urllib.request.Request(UPLOAD_URL, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "Content-Encoding": "gzip",
                                          "User-Agent": f"{SOFTWARE}"})
    try:
        with net.urlopen(req, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


class Sender:
    """Feed it every journal line (and Status.json); it sends what EDDN takes, on its own thread.
    enabled() -> bool is checked for every line. upload(body) -> HTTP status (for tests)."""

    def __init__(self, version: str, enabled=lambda: True, upload=None, log=None):
        self.version = version
        self.enabled = enabled
        self.upload = upload or _upload
        self.log = log or (lambda *a: None)
        self.state = State()
        self.sent = 0
        self.dropped = 0
        self.last_error = ""
        self._q: queue.Queue = queue.Queue(maxsize=QUEUE_MAX)
        self._thread = None
        self._told = set()

    def prime(self, events):
        """Earlier lines of this game session: they set the state, nothing is sent."""
        for ev in events:
            self.state.track(ev)

    def status(self, st: dict):
        self.state.status_body = str(st.get("BodyName") or "") if st else ""

    def feed(self, ev: dict):
        self.state.track(ev)
        if not self.enabled() or not self.state.live or not self.state.cmdr:
            return
        try:
            out = build(ev, self.state)
        except Exception:
            out = None
        if not out:
            return
        body = envelope(out[0], out[1], self.state, self.version)
        try:
            self._q.put_nowait(body)
        except queue.Full:
            self.dropped += 1
            return
        self._start()

    def _start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True, name="eddn")
            self._thread.start()

    def send_now(self, body) -> bool:
        """One message; False = try again later (couldn't reach EDDN)."""
        try:
            code = self.upload(body)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            self.last_error = (net.problem(e, "EDDN", host="eddn.edcd.io") if net.is_certificate_error(e)
                               else f"couldn't reach EDDN ({e.__class__.__name__})")
            return False
        if code == 200:
            self.sent += 1
            return True
        # 400 / 426: EDDN refused it; never resend (EDDN's rule). 413: too big. Anything else: give up on it too.
        self.dropped += 1
        self.last_error = f"EDDN refused a {body['message'].get('event', '')} message (HTTP {code})"
        key = (code, body["message"].get("event"))
        if key not in self._told:
            self._told.add(key)
            self.log(f"EDDN: {self.last_error}. VoxPilot won't send it again.", "dim")
        return True

    def _run(self):
        while True:
            body = self._q.get()
            while not self.send_now(body):
                time.sleep(RETRY_SECONDS)
