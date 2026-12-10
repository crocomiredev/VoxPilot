"""EDDN (community data): messages follow EDDN's schemas and rules."""
import json
from pathlib import Path

import pytest

from voxpilot import eddn

SCHEMAS = Path(__file__).parent / "eddn_schemas"
T = "2026-12-10T20:00:00Z"
SESSION = [
    {"timestamp": T, "event": "Fileheader", "gameversion": "4.1.3.0", "build": "r319999/r0 ", "part": 1},
    {"timestamp": T, "event": "Commander", "FID": "F1", "Name": "Jameson"},
    {"timestamp": T, "event": "LoadGame", "Commander": "Jameson", "Horizons": True, "Odyssey": True,
     "gameversion": "4.1.3.0", "build": "r319999/r0 ", "Credits": 1000},
    {"timestamp": T, "event": "Location", "StarSystem": "Praea Euq BT-I b23-5", "SystemAddress": 11675734648521,
     "StarPos": [730.96875, 65.875, 716.46875], "Docked": False, "Latitude": 1.0, "Longitude": 2.0,
     "Factions": [{"Name": "Foo", "MyReputation": 10.0, "HappiestSystem": True, "FactionState": "None"}]},
]
ADDR = 11675734648521
EVENTS = {
    "journal": [
        {"timestamp": T, "event": "Scan", "ScanType": "Detailed", "BodyName": "Praea Euq BT-I b23-5 1", "BodyID": 1,
         "StarSystem": "Praea Euq BT-I b23-5", "SystemAddress": ADDR, "PlanetClass": "High metal content body",
         "Atmosphere": "thin carbon dioxide atmosphere", "AtmosphereType": "CarbonDioxide",
         "Materials": [{"Name": "iron", "Name_Localised": "Iron", "Percent": 20.0}], "WasDiscovered": True,
         "WasMapped": False, "WasFootfalled": False},
        {"timestamp": T, "event": "SAASignalsFound", "BodyName": "Praea Euq BT-I b23-5 1", "BodyID": 1,
         "SystemAddress": ADDR, "Signals": [{"Type": "$SAA_SignalType_Biological;", "Type_Localised": "Biological",
                                             "Count": 2}],
         "Genuses": [{"Genus": "$Codex_Ent_Stratum_Genus_Name;", "Genus_Localised": "Stratum"}]},
        {"timestamp": T, "event": "Docked", "StationName": "Foo Port", "StarSystem": "Praea Euq BT-I b23-5",
         "SystemAddress": ADDR, "MarketID": 1, "Wanted": True, "ActiveFine": True, "CockpitBreach": False},
    ],
    "fssbodysignals": [{"timestamp": T, "event": "FSSBodySignals", "BodyName": "Praea Euq BT-I b23-5 1", "BodyID": 1,
                        "SystemAddress": ADDR, "Signals": [{"Type": "$SAA_SignalType_Biological;",
                                                            "Type_Localised": "Biological", "Count": 2}]}],
    "fssdiscoveryscan": [{"timestamp": T, "event": "FSSDiscoveryScan", "Progress": 0.5, "BodyCount": 12,
                          "NonBodyCount": 3, "SystemName": "Praea Euq BT-I b23-5", "SystemAddress": ADDR}],
    "fssallbodiesfound": [{"timestamp": T, "event": "FSSAllBodiesFound", "SystemName": "Praea Euq BT-I b23-5",
                           "SystemAddress": ADDR, "Count": 12}],
    "scanbarycentre": [{"timestamp": T, "event": "ScanBaryCentre", "StarSystem": "Praea Euq BT-I b23-5",
                        "SystemAddress": ADDR, "BodyID": 4, "SemiMajorAxis": 1.0, "Eccentricity": 0.1,
                        "OrbitalInclination": 0.0, "Periapsis": 1.0, "OrbitalPeriod": 100.0, "AscendingNode": 2.0,
                        "MeanAnomaly": 3.0}],
    "navbeaconscan": [{"timestamp": T, "event": "NavBeaconScan", "SystemAddress": ADDR, "NumBodies": 12}],
    "codexentry": [{"timestamp": T, "event": "CodexEntry", "EntryID": 2420405, "Name": "$Codex_Ent_Stratum_02_Name;",
                    "Name_Localised": "Stratum Tectonicas", "SubCategory": "$Codex_SubCategory_Organic_Structures;",
                    "Category": "$Codex_Category_Biology;", "Region": "$Codex_RegionName_18;",
                    "System": "Praea Euq BT-I b23-5", "SystemAddress": ADDR, "BodyID": 1, "Latitude": 1.0,
                    "Longitude": 2.0, "IsNewEntry": True, "NewTraitsDiscovered": False, "VoucherAmount": 2500}],
    "approachsettlement": [{"timestamp": T, "event": "ApproachSettlement", "Name": "Foo Outpost", "MarketID": 7,
                            "SystemAddress": ADDR, "BodyID": 1, "BodyName": "Praea Euq BT-I b23-5 1",
                            "Latitude": 1.0, "Longitude": 2.0, "StationGovernment": "$government_Corporate;",
                            "StationGovernment_Localised": "Corporate",
                            "StationEconomies": [{"Name": "$economy_Extraction;", "Name_Localised": "Extraction",
                                                  "Proportion": 1.0}]}],
}


def state():
    st = eddn.State()
    for ev in SESSION:
        st.track(ev)
    st.track({"event": "ApproachBody", "Body": "Praea Euq BT-I b23-5 1", "BodyID": 1, "SystemAddress": ADDR})
    st.status_body = "Praea Euq BT-I b23-5 1"
    return st


def no_localised(v):
    if isinstance(v, dict):
        return all(not k.endswith("_Localised") and no_localised(x) for k, x in v.items())
    if isinstance(v, list):
        return all(no_localised(x) for x in v)
    return True


@pytest.mark.parametrize("name", sorted(EVENTS))
def test_messages_follow_eddn_schemas(name):
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((SCHEMAS / f"{name}-v1.0.json").read_text(encoding="utf-8"))
    st = state()
    for ev in EVENTS[name]:
        url, msg = eddn.build(ev, st)
        assert url == f"https://eddn.edcd.io/schemas/{name}/1"
        body = eddn.envelope(url, msg, st, "1.2.3")
        jsonschema.validate(body, schema)
        assert no_localised(msg) and msg["StarPos"] == [730.96875, 65.875, 716.46875] and msg["odyssey"] is True
        assert body["header"] == {"uploaderID": "Jameson", "softwareName": "VoxPilot", "softwareVersion": "1.2.3",
                                  "gameversion": "4.1.3.0", "gamebuild": "r319999/r0 "}


def test_forbidden_keys_removed_and_location_checked():
    st = state()
    _u, loc = eddn.build(SESSION[3], st)
    assert "Latitude" not in loc and "Longitude" not in loc
    assert loc["Factions"] == [{"Name": "Foo", "FactionState": "None"}]
    _u, docked = eddn.build(EVENTS["journal"][2], st)
    assert not {"Wanted", "ActiveFine", "CockpitBreach"} & set(docked)
    _u, sig = eddn.build(EVENTS["journal"][1], st)
    assert sig["StarSystem"] == "Praea Euq BT-I b23-5"                     # added from where you are
    _u, codex = eddn.build(EVENTS["codexentry"][0], st)
    assert codex["BodyName"] == "Praea Euq BT-I b23-5 1" and codex["BodyID"] == 1
    assert not {"IsNewEntry", "NewTraitsDiscovered"} & set(codex)
    st.status_body = ""                                                   # not on/near a body per Status.json
    _u, codex = eddn.build(EVENTS["codexentry"][0], st)
    assert "BodyName" not in codex and "BodyID" not in codex
    _u, fds = eddn.build(EVENTS["fssdiscoveryscan"][0], st)
    assert "Progress" not in fds
    # a line about another system is dropped, never "fixed"
    other = dict(EVENTS["fssbodysignals"][0], SystemAddress=123)
    assert eddn.build(other, st) is None
    assert eddn.build(dict(EVENTS["journal"][0], StarSystem="Sol"), st) is None
    # settlements without a position, and kinds EDDN doesn't take, aren't sent
    assert eddn.build({k: v for k, v in EVENTS["approachsettlement"][0].items() if k != "Latitude"}, st) is None
    assert eddn.build({"timestamp": T, "event": "ReceiveText", "Message": "hi"}, st) is None
    assert eddn.build(EVENTS["navbeaconscan"][0], eddn.State()) is None   # don't know where you are yet


def test_sender_sends_only_live_lines_and_follows_eddn_retry_rules():
    sent, codes = [], []

    def upload(body):
        sent.append(body)
        return codes.pop(0) if codes else 200
    on = [True]
    s = eddn.Sender("1.2.3", enabled=lambda: on[0], upload=upload)
    s._start = lambda: None                      # run the queue by hand
    s.prime(SESSION + EVENTS["journal"])         # the session so far: state only, nothing sent
    assert s._q.qsize() == 0 and s.state.cmdr == "Jameson" and s.state.live
    s.feed(EVENTS["fssbodysignals"][0])
    assert s._q.qsize() == 1
    on[0] = False
    s.feed(EVENTS["fssbodysignals"][0])          # switched off: nothing queued
    assert s._q.qsize() == 1
    codes[:] = [400]
    assert s.send_now(s._q.get()) is True and s.dropped == 1 and s.sent == 0   # refused: never resent
    s.upload = lambda body: (_ for _ in ()).throw(OSError("offline"))
    assert s.send_now({"message": {"event": "X"}}) is False and "couldn't reach EDDN" in s.last_error
    s.upload = upload
    assert s.send_now({"message": {"event": "X"}}) is True and s.sent == 1
    legacy = eddn.Sender("1.2.3", upload=upload)
    legacy._start = lambda: None
    legacy.prime([dict(SESSION[0], gameversion="3.8.0.404")] + SESSION[1:2] + SESSION[3:])
    legacy.feed(EVENTS["fssbodysignals"][0])
    assert legacy._q.qsize() == 0                # the legacy galaxy isn't sent to the live schemas
