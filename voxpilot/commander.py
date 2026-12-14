"""What Elite's journal says about you, kept up to date for the commander pages: engineering materials,
mining, earnings this session, your fleet carrier and colonization construction sites.

Pure logic: feed() takes journal events one at a time (from journal.JournalWatcher), prime() rebuilds the
picture from your recent journals at startup. Nothing here writes to the game's files.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


def _ts(ev) -> float:
    try:
        return datetime.strptime(ev.get("timestamp", ""), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return time.time()


def _loc(d: dict, key: str = "Name") -> str:
    """The readable name: Elite's localized one if there is one."""
    return str(d.get(key + "_Localised") or d.get(key) or "").strip()


def _commodity(d: dict, key: str = "Name") -> str:
    loc = d.get(key + "_Localised")
    if loc:
        return str(loc)
    raw = str(d.get(key) or "")
    raw = re.sub(r"^\$|_name;$", "", raw)
    return raw[:1].upper() + raw[1:]


# ---- engineering materials ---------------------------------------------------------------
class Materials:
    CATS = ("Raw", "Manufactured", "Encoded")

    def __init__(self):
        self.items: dict[str, dict] = {}      # norm(name) -> {"name", "cat", "count"}
        self.known = False                    # seen a full Materials list yet

    def _get(self, name: str, cat: str = "", display: str = "") -> dict:
        k = norm(display or name)
        it = self.items.get(k) or self.items.get(norm(name))
        if it is None:
            it = {"name": display or name[:1].upper() + name[1:], "cat": cat, "count": 0, "alias": norm(name)}
            self.items[k] = it
        if cat and not it["cat"]:
            it["cat"] = cat
        return it

    def count(self, name: str) -> int:
        k = norm(name)
        it = self.items.get(k) or next((i for i in self.items.values() if i.get("alias") == k), None)
        return int(it["count"]) if it else 0

    def add(self, name, n, cat="", display=""):
        it = self._get(name, cat, display)
        it["count"] = max(0, it["count"] + int(n))

    def feed(self, ev: dict) -> bool:
        e = ev.get("event")
        if e == "Materials":
            self.items.clear()
            for cat in self.CATS:
                for m in ev.get(cat, []) or []:
                    it = self._get(m.get("Name", ""), cat, m.get("Name_Localised") or "")
                    it["count"] = int(m.get("Count", 0))
            self.known = True
        elif e == "MaterialCollected":
            self.add(ev.get("Name", ""), ev.get("Count", 1), ev.get("Category", ""), ev.get("Name_Localised") or "")
        elif e == "MaterialDiscarded":
            self.add(ev.get("Name", ""), -int(ev.get("Count", 1)), ev.get("Category", ""), ev.get("Name_Localised") or "")
        elif e == "MaterialTrade":
            p, r = ev.get("Paid") or {}, ev.get("Received") or {}
            self.add(p.get("Material", ""), -int(p.get("Quantity", 0)), p.get("Category", ""),
                     p.get("Material_Localised") or "")
            self.add(r.get("Material", ""), int(r.get("Quantity", 0)), r.get("Category", ""),
                     r.get("Material_Localised") or "")
        elif e in ("EngineerCraft", "Synthesis", "TechnologyBroker"):
            for m in ev.get("Ingredients") or ev.get("Materials") or []:
                self.add(m.get("Name", ""), -int(m.get("Count", 0)), m.get("Category", ""), m.get("Name_Localised") or "")
        elif e == "EngineerContribution" and ev.get("Type") == "Materials":
            self.add(ev.get("Material", ""), -int(ev.get("Quantity", 0)), "", ev.get("Material_Localised") or "")
        elif e == "MissionCompleted":
            for m in ev.get("MaterialsReward") or []:
                self.add(m.get("Name", ""), int(m.get("Count", 0)), m.get("Category", ""), m.get("Name_Localised") or "")
        elif e == "ScientificResearch":
            self.add(ev.get("Name", ""), -int(ev.get("Count", 0)), ev.get("Category", ""), ev.get("Name_Localised") or "")
        else:
            return False
        return True


def shopping_list(wishes: list, materials: Materials) -> list[dict]:
    """What a wish list of blueprints needs. wishes: [{"blueprint", "grade", "rolls"}]: each grade from 1 up
    to grade, rolls times. Returns [{"name", "need", "have", "short"}], most short first."""
    from . import loadout as L
    need: dict[str, int] = {}
    for w in wishes:
        for g in range(1, int(w.get("grade", 5)) + 1):
            for name, n in L.blueprint_components(w["blueprint"], g).items():
                need[name] = need.get(name, 0) + int(n) * int(w.get("rolls", 1) or 1)
    out = []
    for name, n in need.items():
        have = materials.count(name)
        out.append({"name": name, "need": n, "have": have, "short": max(0, n - have)})
    out.sort(key=lambda r: (-r["short"], r["name"]))
    return out


# ---- mining ------------------------------------------------------------------------------
class Mining:
    def __init__(self):
        self.reset()

    def reset(self):
        self.rings: dict = getattr(self, "rings", {})   # rings in this system (kept across resets)
        self.prospects: list[dict] = []
        self.refined: dict[str, int] = {}
        self.first_refined: float | None = None
        self.last_refined: float | None = None
        self.limpets = {"Prospector": 0, "Collection": 0}
        self.started = time.time()

    def feed(self, ev: dict) -> bool:
        e = ev.get("event")
        if e == "LoadGame":
            self.reset()
            return True
        if e in ("Location", "FSDJump", "CarrierJump"):
            if ev.get("StarSystem") != getattr(self, "system", None):
                self.rings = {}
            self.system = ev.get("StarSystem", "")
            return True
        if e == "Scan" and ev.get("Rings"):
            for r in ev["Rings"]:
                kind = str(r.get("RingClass", "")).replace("eRingClass_", "").replace("MetalRich", "Metal Rich") \
                    .replace("Metalic", "Metallic")
                ring = self.rings.setdefault(r.get("Name", ""), {"type": "", "reserve": "", "hotspots": {}})
                ring["type"] = kind
                ring["reserve"] = str(ev.get("ReserveLevel", "")).replace("Resources", "")
            return True
        if e == "SAASignalsFound" and " Ring" in str(ev.get("BodyName", "")):
            ring = self.rings.setdefault(ev["BodyName"], {"type": "", "reserve": "", "hotspots": {}})
            ring["hotspots"] = {_loc(x, "Type"): int(x.get("Count", 0)) for x in ev.get("Signals", [])
                                if "SAA_SignalType" not in str(x.get("Type", ""))}
            return True
        if e == "ProspectedAsteroid":
            mats = [(_loc(m), float(m.get("Proportion", 0))) for m in ev.get("Materials", [])]
            mats.sort(key=lambda x: -x[1])
            self.prospects.append({"t": _ts(ev), "materials": mats, "content": _loc(ev, "Content").replace("$AsteroidMaterialContent_", ""),
                                   "motherlode": _loc(ev, "MotherlodeMaterial"), "remaining": float(ev.get("Remaining", 100))})
            del self.prospects[:-200]
        elif e == "MiningRefined":
            name = _commodity(ev, "Type")
            self.refined[name] = self.refined.get(name, 0) + 1
            t = _ts(ev)
            self.first_refined = self.first_refined or t
            self.last_refined = t
        elif e == "LaunchDrone" and ev.get("Type") in self.limpets:
            self.limpets[ev["Type"]] += 1
        else:
            return False
        return True

    @property
    def tonnes(self) -> int:
        return sum(self.refined.values())

    def per_hour(self, now: float | None = None) -> float:
        if not self.first_refined:
            return 0.0
        hours = max(((now or self.last_refined or time.time()) - self.first_refined) / 3600, 1 / 60)
        return self.tonnes / hours

    def target_share(self, name: str) -> tuple[float, int]:
        """Average share of this material in asteroids prospected, and how many had it."""
        vals = [p for p in (dict(x["materials"]).get(name) for x in self.prospects) if p]
        return (sum(vals) / len(vals) if vals else 0.0), len(vals)


# ---- earnings ----------------------------------------------------------------------------
INCOME = {
    "RedeemVoucher": ("Vouchers", lambda ev: ev.get("Amount", 0)),
    "MarketSell": ("Trade", lambda ev: ev.get("TotalSale", 0)),
    "MissionCompleted": ("Missions", lambda ev: ev.get("Reward", 0)),
    "SellExplorationData": ("Exploration", lambda ev: ev.get("TotalEarnings", ev.get("BaseValue", 0))),
    "MultiSellExplorationData": ("Exploration", lambda ev: ev.get("TotalEarnings", 0)),
    "SellOrganicData": ("Exobiology", lambda ev: sum(int(b.get("Value", 0)) + int(b.get("Bonus", 0))
                                                     for b in ev.get("BioData", []))),
    "ShipyardSell": ("Ships & modules", lambda ev: ev.get("ShipPrice", 0)),
    "SellShipOnRebuy": ("Ships & modules", lambda ev: ev.get("ShipPrice", 0)),
    "ModuleSell": ("Ships & modules", lambda ev: ev.get("SellPrice", 0)),
    "ModuleSellRemote": ("Ships & modules", lambda ev: ev.get("SellPrice", 0)),
    "SellDrones": ("Trade", lambda ev: ev.get("TotalSale", 0)),
    "SearchAndRescue": ("Missions", lambda ev: ev.get("Reward", 0)),
    "DatalinkVoucher": ("Vouchers", lambda ev: 0),
    "CommunityGoalReward": ("Missions", lambda ev: ev.get("Reward", 0)),
    "PowerplaySalary": ("Missions", lambda ev: ev.get("Amount", 0)),
    "SellMicroResources": ("On foot", lambda ev: ev.get("Price", 0)),
    "SellSuit": ("On foot", lambda ev: ev.get("Price", 0)),
    "SellWeapon": ("On foot", lambda ev: ev.get("Price", 0)),
    "CancelTaxi": ("Running costs", lambda ev: ev.get("Refund", 0)),
    "CancelDropship": ("Running costs", lambda ev: ev.get("Refund", 0)),
    # selling the old ship or module when you buy a new one in its place
    "ShipyardBuy": ("Ships & modules", lambda ev: ev.get("SellPrice", 0) if ev.get("SellOldShip") else 0),
    "ModuleBuy": ("Ships & modules", lambda ev: ev.get("SellPrice", 0) if ev.get("SellItem") else 0),
}
# Moving credits between you and your fleet carrier (CarrierBankTransfer) isn't earning or spending: it's your
# money either way, so it's left out. Deliveries to colonization construction sites are paid by the site
# (ColonisationContribution, at each commodity's price on the site's list): see Session.feed.
SPENDING = {
    "MarketBuy": ("Trade", lambda ev: ev.get("TotalCost", 0)),
    "BuyDrones": ("Running costs", lambda ev: ev.get("TotalCost", 0)),
    "RefuelAll": ("Running costs", lambda ev: ev.get("Cost", 0)),
    "RefuelPartial": ("Running costs", lambda ev: ev.get("Cost", 0)),
    "Repair": ("Running costs", lambda ev: ev.get("Cost", 0)),
    "RepairAll": ("Running costs", lambda ev: ev.get("Cost", 0)),
    "BuyAmmo": ("Running costs", lambda ev: ev.get("Cost", 0)),
    "RestockVehicle": ("Running costs", lambda ev: ev.get("Cost", 0)),
    "Resurrect": ("Rebuys & fines", lambda ev: ev.get("Cost", 0)),
    "PayFines": ("Rebuys & fines", lambda ev: ev.get("Amount", 0)),
    "PayBounties": ("Rebuys & fines", lambda ev: ev.get("Amount", 0)),
    "ShipyardBuy": ("Ships & modules", lambda ev: ev.get("ShipPrice", 0)),
    "ModuleBuy": ("Ships & modules", lambda ev: ev.get("BuyPrice", 0)),
    "ShipyardTransfer": ("Ships & modules", lambda ev: ev.get("TransferPrice", 0)),
    "FetchRemoteModule": ("Ships & modules", lambda ev: ev.get("TransferCost", 0)),
    "EngineerContribution": ("Running costs", lambda ev: ev.get("Credits", 0) if ev.get("Type") == "Credits" else 0),
    "CrewHire": ("Crew", lambda ev: ev.get("Cost", 0)),
    "NpcCrewPaidWage": ("Crew", lambda ev: ev.get("Amount", 0)),
    "PowerplayFastTrack": ("Running costs", lambda ev: ev.get("Cost", 0)),
    "PayLegacyFines": ("Rebuys & fines", lambda ev: ev.get("Amount", 0)),
    "ModuleRetrieve": ("Ships & modules", lambda ev: ev.get("Cost", 0)),
    "ModuleStore": ("Ships & modules", lambda ev: ev.get("Cost", 0)),
    "BuyExplorationData": ("Exploration", lambda ev: ev.get("Cost", 0)),
    "BuyTradeData": ("Trade", lambda ev: ev.get("Cost", 0)),
    "BuyMicroResources": ("On foot", lambda ev: ev.get("TotalCost", ev.get("Price", 0))),
    "BuySuit": ("On foot", lambda ev: ev.get("Price", 0)),
    "BuyWeapon": ("On foot", lambda ev: ev.get("Price", 0)),
    "UpgradeSuit": ("On foot", lambda ev: ev.get("Cost", 0)),
    "UpgradeWeapon": ("On foot", lambda ev: ev.get("Cost", 0)),
    "BookTaxi": ("Running costs", lambda ev: ev.get("Cost", 0)),
    "BookDropship": ("Running costs", lambda ev: ev.get("Cost", 0)),
    "CarrierBuy": ("Carrier", lambda ev: ev.get("Price", 0)),
}


class Session:
    """Credits in and out since the game was loaded (or since you pressed reset)."""

    def __init__(self, pay: dict | None = None):
        # kept across sessions (the hold and the construction sites outlive a game session):
        self.pay: dict = {} if pay is None else pay     # construction site MarketID -> {commodity id: credits per t}
        self.cost: dict = {}                            # commodity id -> [tonnes bought, average price paid]
        self.reset()

    def reset(self, at: float | None = None):
        self.started = at or time.time()
        self.loaded = at is not None            # started at a game load (else it starts at the first event seen)
        self.last = self.started                # time of the latest journal event in this session
        self.ended: float | None = None         # when the game was closed (the session is over)
        self.entries: list[tuple] = []          # (time, category, amount, what)
        self.trade_profit = 0
        self.pending: dict[str, int] = {"Bounties": 0, "Combat bonds": 0}
        self.credits: int | None = None

    def feed(self, ev: dict) -> bool:
        e = ev.get("event")
        t = _ts(ev)
        if e == "LoadGame":
            self.reset(t)
            self.credits = ev.get("Credits")
            return True
        if e == "Shutdown":
            self.end(t)
            return True
        if not self.loaded and t < self.started:
            self.started = t                     # a journal that continues a session (no LoadGame in it)
        self.last = max(self.last, t)
        if e == "Died":
            self.pending = {k: 0 for k in self.pending}     # unredeemed vouchers are lost with the ship
            self.cost.clear()                               # and so is the cargo
            return True
        if e == "ColonisationConstructionDepot":
            self.pay[str(ev.get("MarketID"))] = {commodity_id(r.get("Name")): int(r.get("Payment", 0) or 0)
                                                 for r in ev.get("ResourcesRequired", [])}
            return False
        if e == "ColonisationContribution":
            return self._delivered(ev, t)
        if e == "Bounty":
            self.pending["Bounties"] += int(ev.get("TotalReward", ev.get("Reward", 0)) or 0)
            return True
        if e == "FactionKillBond":
            self.pending["Combat bonds"] += int(ev.get("Reward", 0) or 0)
            return True
        changed = False
        if e in INCOME:
            cat, fn = INCOME[e]
            amt = int(fn(ev) or 0)
            if e == "RedeemVoucher":
                kind = str(ev.get("Type", "")).lower()
                cat = {"bounty": "Combat", "combatbond": "Combat", "trade": "Trade", "settlement": "Exploration",
                       "scannable": "Exploration", "codex": "Exploration"}.get(kind, "Vouchers")
                key = "Bounties" if kind == "bounty" else "Combat bonds" if kind == "combatbond" else None
                if key:
                    self.pending[key] = max(0, self.pending[key] - amt)
            if amt:
                self.entries.append((t, cat, amt, self._what(ev, True)))
                changed = True
            if e == "MarketSell":
                n = int(ev.get("Count", 0) or 0)
                self.trade_profit += int(ev.get("TotalSale", 0)) - int(ev.get("AvgPricePaid", 0)) * n
                self._used(commodity_id(ev.get("Type")), n)
        if e == "MarketBuy":
            self._bought(commodity_id(ev.get("Type")), int(ev.get("Count", 0) or 0),
                         int(ev.get("BuyPrice", 0) or 0) or (int(ev.get("TotalCost", 0) or 0)
                                                             // max(1, int(ev.get("Count", 1) or 1))))
        elif e == "EjectCargo":
            self._used(commodity_id(ev.get("Type")), int(ev.get("Count", 0) or 0))
        if e in SPENDING:
            cat, fn = SPENDING[e]
            amt = int(fn(ev) or 0)
            if amt:
                self.entries.append((t, cat, -amt, self._what(ev, False)))
                changed = True
        if e == "MissionCompleted" and ev.get("Donated"):
            self.entries.append((t, "Missions", -int(ev["Donated"]), "Donation"))
            changed = True
        del self.entries[:-2000]
        return changed

    # ---- what your cargo cost (for the profit on colonization deliveries)
    def _bought(self, cid: str, n: int, price: int):
        if not cid or n <= 0:
            return
        have, avg = self.cost.get(cid, (0, 0))
        self.cost[cid] = [have + n, (have * avg + n * price) / (have + n)]

    def _used(self, cid: str, n: int) -> float | None:
        """n tonnes left the hold: their average price paid, or None if VoxPilot didn't see them bought."""
        c = self.cost.get(cid)
        if not c or n <= 0:
            return None
        avg = c[1]
        c[0] -= n
        if c[0] <= 0:
            self.cost.pop(cid, None)
        return avg

    def _delivered(self, ev: dict, t: float) -> bool:
        """A delivery to a colonization construction site: the site pays each commodity's price on its list."""
        prices = self.pay.get(str(ev.get("MarketID"))) or {}
        total = profit = 0
        known = True
        tonnes, names = 0, []
        for c in ev.get("Contributions", []):
            cid, n = commodity_id(c.get("Name")), int(c.get("Amount", 0) or 0)
            if n <= 0:
                continue
            tonnes += n
            names.append(_commodity(c))
            price = prices.get(cid)
            paid = self._used(cid, n)
            if price is None:
                known = False
                continue
            total += price * n
            if paid is not None:
                profit += round((price - paid) * n)
        if not tonnes:
            return False
        what = f"Delivered {tonnes:,} t " + (names[0] if len(names) == 1 else f"({len(names)} commodities)")
        if total:
            self.entries.append((t, "Colonization", total, what))
            self.trade_profit += profit
        elif not known:
            self.entries.append((t, "Colonization", 0, what + " (dock at the site again to see its price list)"))
        return True

    @staticmethod
    def _what(ev, income: bool = True) -> str:
        e = ev.get("event")
        if e == "ShipyardBuy":
            ship = lambda k: str(ev.get(k + "_Localised") or ev.get(k) or "").replace("_", " ").title()
            return f"Sold your {ship('SellOldShip')}" if income else f"Bought a {ship('ShipType')}"
        if e == "ModuleBuy":
            return ("Sold " + _loc(ev, "SellItem")) if income else _loc(ev, "BuyItem")
        if e in ("MarketSell", "MarketBuy"):
            return f"{ev.get('Count', '')} t {_commodity(ev, 'Type')}"
        if e == "MissionCompleted":
            return _loc(ev, "LocalisedName") or ev.get("Name", "Mission")
        if e == "RedeemVoucher":
            return f"{ev.get('Type', '').title()} vouchers"
        if e in ("ModuleSell", "ModuleSellRemote"):
            return _loc(ev, "SellItem")
        if e == "ShipyardSell":
            return str(ev.get("ShipType_Localised") or ev.get("ShipType") or "")
        return re.sub(r"(?<!^)([A-Z])", r" \1", e)

    @property
    def income(self) -> int:
        return sum(a for _t, _c, a, _w in self.entries if a > 0)

    @property
    def spent(self) -> int:
        return -sum(a for _t, _c, a, _w in self.entries if a < 0)

    def by_category(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for _t, c, a, _w in self.entries:
            out[c] = out.get(c, 0) + a
        return dict(sorted(out.items(), key=lambda kv: -kv[1]))

    def end(self, at: float | None = None):
        """The game was closed: the session stops here (its time and per-hour rate stop counting)."""
        if self.ended is None:
            self.ended = max(at or self.last, self.started)

    def duration(self, now: float | None = None) -> float:
        """Seconds the session has run (up to when the game closed, if it has)."""
        return max(0.0, (self.ended or now or time.time()) - self.started)

    def per_hour(self, now: float | None = None) -> float:
        hours = max(self.duration(now) / 3600, 1 / 60)
        return (self.income - self.spent) / hours


class EarningsLog:
    """Every game session's earnings, from all your journals, kept in VoxPilot's data (so it survives journals
    being cleared). A session starts when the game loads (LoadGame) and runs until the next load; a journal
    that continues a session (Elite splits long ones into .02, .03 files) is joined onto it. Each journal is
    read once, unless it has grown since."""

    EVENTS = tuple(dict.fromkeys(tuple(INCOME) + tuple(SPENDING) + (
        "LoadGame", "Shutdown", "Bounty", "FactionKillBond", "FSDJump", "Docked", "Undocked", "Touchdown", "Liftoff",
        "Died", "EjectCargo", "ColonisationConstructionDepot", "ColonisationContribution")))
    MAX_ENTRIES = 3000                 # per session, newest kept
    VERSION = 2                        # what's counted changed: journals read under an older version are read again

    def __init__(self):
        self.files: dict = {}           # journal file name -> {"sig": [size, mtime], "segments": [...]}
        self.pay: dict = {}             # construction site MarketID -> {commodity id: credits per tonne}

    def _segments(self, events) -> list[dict]:
        """Cut one journal's events at each game load: [{"load": {...} or None, "first", "last", "entries",
        "trade_profit"}]. A segment without "load" continues the session from the journal before."""
        segs, sess, cur = [], None, None

        def close():
            if cur is not None and (cur["load"] or sess.entries):
                cur["entries"] = [list(x) for x in sess.entries]
                cur["trade_profit"] = sess.trade_profit
                segs.append(cur)
        for ev in events:
            t = _ts(ev)
            if ev.get("event") == "LoadGame" or cur is None:
                if ev.get("event") == "LoadGame":
                    close()
                    cur = {"load": {"cmdr": ev.get("Commander", ""), "credits": ev.get("Credits"),
                                    "ship": ev.get("Ship_Localised") or ev.get("Ship", ""), "mode": ev.get("GameMode", "")},
                           "first": t, "last": t, "entries": [], "trade_profit": 0}
                else:
                    cur = {"load": None, "first": t, "last": t, "entries": [], "trade_profit": 0}
                sess = Session(self.pay)
            if ev.get("event") == "Shutdown":
                cur["shutdown"] = True
            sess.feed(ev)
            if ev.get("event") == "LoadGame":
                sess.credits = ev.get("Credits")
            cur["last"] = max(cur["last"], t)
        close()
        return segs

    def update(self, files) -> bool:
        from . import journal
        changed = False
        for f in files:
            try:
                st = f.stat()
            except OSError:
                continue
            sig = [st.st_size, int(st.st_mtime)]
            if (self.files.get(f.name) or {}).get("sig") == sig:
                continue
            self.files[f.name] = {"sig": sig, "segments": self._segments(journal.read_events(f, self.EVENTS))}
            changed = True
        return changed

    def sessions(self) -> list[dict]:
        """Sessions with any earnings or spending, newest first: {"start", "end", "hours", "cmdr", "credits",
        "ship", "mode", "income", "spent", "net", "per_hour", "trade_profit", "by_category", "entries", "ended"}
        ("ended": the game was closed at the end of it)."""
        out, cur = [], None
        for name in sorted(self.files):                 # journal names sort by date (and part)
            for seg in self.files[name]["segments"]:
                # a new session at each game load, and after the game was closed (never joined across a restart)
                if seg["load"] or cur is None or cur.get("ended"):
                    if cur is not None:
                        out.append(cur)
                    load = seg["load"] or {}
                    cur = {"start": seg["first"], "end": seg["last"], "cmdr": load.get("cmdr", ""),
                           "credits": load.get("credits"), "ship": load.get("ship", ""), "mode": load.get("mode", ""),
                           "entries": [], "trade_profit": 0, "source": name}
                cur["end"] = max(cur["end"], seg["last"])
                cur["entries"] += [tuple(e) for e in seg["entries"]]
                cur["trade_profit"] += seg.get("trade_profit", 0)
                if seg.get("shutdown"):
                    cur["ended"] = True
        if cur is not None:
            out.append(cur)
        result = []
        for s in out:
            if not s["entries"]:
                continue
            s["entries"] = s["entries"][-self.MAX_ENTRIES:]
            s["income"] = sum(a for _t, _c, a, _w in s["entries"] if a > 0)
            s["spent"] = -sum(a for _t, _c, a, _w in s["entries"] if a < 0)
            s["net"] = s["income"] - s["spent"]
            s["hours"] = max((s["end"] - s["start"]) / 3600, 1 / 60)
            s["per_hour"] = s["net"] / s["hours"]
            cats: dict = {}
            for _t, c, a, _w in s["entries"]:
                cats[c] = cats.get(c, 0) + a
            s["by_category"] = dict(sorted(cats.items(), key=lambda kv: -kv[1]))
            result.append(s)
        return list(reversed(result))

    def to_dict(self) -> dict:
        return {"v": self.VERSION, "files": self.files, "pay": self.pay}

    @classmethod
    def from_dict(cls, d: dict | None) -> "EarningsLog":
        log = cls()
        if d and d.get("v") == cls.VERSION:
            log.files = dict(d.get("files") or {})
            log.pay = dict(d.get("pay") or {})
        return log


def earnings_log(store=None, journal_files=None) -> EarningsLog:
    """The session log, brought up to date from the journals (and saved in VoxPilot's data, if `store`)."""
    from . import journal
    log = EarningsLog.from_dict(store.load_data("earnings_log") if store else None)
    files = journal.journals() if journal_files is None else journal_files
    if log.update(files) and store:
        store.save_data("earnings_log", log.to_dict())
    return log


# ---- fleet carrier -----------------------------------------------------------------------
class Carrier:
    def __init__(self):
        self.stats: dict = {}
        self.name = self.callsign = ""
        self.system = ""
        self.fuel: int | None = None
        self.jump: dict | None = None          # {"system", "body", "departure"}
        self.last_jump: float | None = None
        self.orders: dict[str, dict] = {}       # commodity -> {"kind", "amount", "price"}
        self.carrier_id = None

    def feed(self, ev: dict) -> bool:
        e = ev.get("event")
        if e == "CarrierStats":
            self.stats = ev
            self.carrier_id = ev.get("CarrierID", self.carrier_id)
            self.name, self.callsign = ev.get("Name", self.name), ev.get("Callsign", self.callsign)
            self.fuel = ev.get("FuelLevel", self.fuel)
        elif e == "CarrierBuy":
            self.carrier_id = ev.get("CarrierID")
            self.callsign = ev.get("Callsign", "")
            self.system = ev.get("Location", self.system)
        elif e == "CarrierJumpRequest":
            if self.carrier_id and ev.get("CarrierID") not in (None, self.carrier_id):
                return False
            self.jump = {"system": ev.get("SystemName", ""), "body": ev.get("Body", ""),
                         "departure": ev.get("DepartureTime", "")}
        elif e == "CarrierJumpCancelled":
            self.jump = None
        elif e in ("CarrierJump", "CarrierLocation"):
            if e == "CarrierLocation" and str(ev.get("CarrierType", "FleetCarrier")) != "FleetCarrier":
                return False
            if self.carrier_id and ev.get("CarrierID", ev.get("MarketID")) not in (None, self.carrier_id):
                return False
            self.system = ev.get("StarSystem", self.system)
            if e == "CarrierJump" or (self.jump and self.jump.get("system") == self.system):
                self.last_jump = _ts(ev)
                self.jump = None
        elif e == "CarrierDepositFuel":
            self.fuel = ev.get("Total", self.fuel)
        elif e == "CarrierFinance":
            fin = dict(self.stats.get("Finance") or {})
            fin.update({k: v for k, v in ev.items() if k not in ("timestamp", "event")})
            self.stats = dict(self.stats, Finance=fin)
        elif e == "CarrierBankTransfer":
            fin = dict(self.stats.get("Finance") or {})
            fin["CarrierBalance"] = ev.get("CarrierBalance", fin.get("CarrierBalance"))
            self.stats = dict(self.stats, Finance=fin)
        elif e == "CarrierTradeOrder":
            name = _commodity(ev, "Commodity")
            if ev.get("CancelTrade"):
                self.orders.pop(name, None)
            elif ev.get("PurchaseOrder"):
                self.orders[name] = {"kind": "buying", "amount": int(ev["PurchaseOrder"]), "price": ev.get("Price")}
            elif ev.get("SaleOrder"):
                self.orders[name] = {"kind": "selling", "amount": int(ev["SaleOrder"]), "price": ev.get("Price")}
        elif e == "CarrierNameChange":
            self.name = ev.get("Name", self.name)
        else:
            return False
        return True

    @property
    def known(self) -> bool:
        return bool(self.stats or self.callsign)

    def departure_in(self, now: float | None = None) -> float | None:
        if not self.jump or not self.jump.get("departure"):
            return None
        try:
            t = datetime.strptime(self.jump["departure"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
        except ValueError:
            return None
        return t - (now or time.time())


# ---- colonization ------------------------------------------------------------------------
def commodity_id(raw) -> str:
    """Elite's own name for a commodity, the same in every event: "$aluminium_name;", "aluminium" and
    "Aluminium" are all "aluminium". The readable names can differ from it (Agri-Medicines is
    "agriculturalmedicines"), so holds and construction lists are matched on this."""
    return norm(re.sub(r"^\$|_name;$", "", str(raw or "")))


def is_construction_site(name: str = "", station_type: str = "") -> bool:
    """A colonization construction site (or the System Colonization Ship) from its Docked name and type."""
    n, t = str(name or "").lower(), str(station_type or "").lower()
    return "construction" in t or "construction site" in n or "colonisationship" in n or "colonisation ship" in n


class Colony:
    """Your colonies (systems you've claimed) and every construction site you've docked at, from the journal."""

    def __init__(self):
        self.depots: dict = {}       # MarketID -> {"name","system","progress","complete","failed","resources","updated"}
        self.stations: dict = {}     # MarketID -> (station, system), from Docked events
        self.station_types: dict = {}  # MarketID -> Elite's StationType
        self.claims: list[str] = []  # systems you've claimed, oldest first
        self.claimed_at: dict = {}   # system -> when you claimed it
        self.beacons: dict = {}      # system -> body the beacon was deployed at
        self.docked_mid = None       # MarketID of the station you're docked at (None in flight)

    # what's where
    def colonies(self) -> list[dict]:
        """Your colonies, newest claim first: {"system", "claimed", "beacon", "sites", "building", "built",
        "stations"} (sites: the construction sites there, building: not finished, built: finished;
        stations: stations there you've docked at that aren't construction sites)."""
        out = []
        for sysname in reversed(self.claims):
            key = norm(sysname)
            sites = [(mid, d) for mid, d in self.depots.items() if norm(d.get("system")) == key]
            stations = sorted({n for mid, (n, s) in self.stations.items()
                               if norm(s) == key and mid not in self.depots
                               and not is_construction_site(n, self.station_types.get(mid, ""))})
            out.append({"system": sysname, "claimed": self.claimed_at.get(sysname), "beacon": self.beacons.get(sysname, ""),
                        "sites": sites, "building": [x for x in sites if not x[1]["complete"] and not x[1]["failed"]],
                        "built": [x for x in sites if x[1]["complete"]], "stations": stations})
        return out

    def is_yours(self, depot: dict) -> bool:
        return norm(depot.get("system")) in {norm(c) for c in self.claims}

    def active(self):
        """(MarketID, depot) to follow right now: the site you're docked at, else the newest unfinished one
        (yours first), or None."""
        if self.docked_mid in self.depots:
            return self.docked_mid, self.depots[self.docked_mid]
        open_ = [(mid, d) for mid, d in self.depots.items() if not d["complete"] and not d["failed"]]
        if not open_:
            return None
        open_.sort(key=lambda kv: (not self.is_yours(kv[1]), -kv[1]["updated"]))
        return open_[0]

    def _depot(self, mid) -> dict:
        d = self.depots.get(mid)
        if d is None:
            name, system = self.stations.get(mid, ("", ""))
            d = self.depots[mid] = {"name": name, "system": system, "progress": 0.0, "complete": False,
                                    "failed": False, "resources": [], "updated": 0.0}
        return d

    def _arrived(self, ev: dict) -> bool:
        mid = ev.get("MarketID")
        if not mid:
            return False
        name = ev.get("StationName_Localised") or ev.get("StationName", "")
        self.stations[mid] = (name, ev.get("StarSystem", ""))
        self.station_types[mid] = str(ev.get("StationType") or "")
        self.docked_mid = mid
        d = self.depots.get(mid)
        if d is None and is_construction_site(ev.get("StationName", "") + " " + name, ev.get("StationType", "")):
            d = self._depot(mid)                  # listed now; its needs arrive with the depot event
            d["updated"] = _ts(ev)
        if d is not None:
            d["name"], d["system"] = self.stations[mid]
            return True
        return False

    def feed(self, ev: dict) -> bool:
        e = ev.get("event")
        if e == "Docked":
            return self._arrived(ev)
        if e == "Location":
            if ev.get("Docked"):
                return self._arrived(ev)
            self.docked_mid = None
            return False
        if e in ("Undocked", "Died", "LoadGame"):
            changed = self.docked_mid in self.depots
            self.docked_mid = None
            return changed
        if e == "ColonisationConstructionDepot":
            mid = ev.get("MarketID")
            d = self._depot(mid)
            name, system = self.stations.get(mid, ("", ""))
            d["resources"] = [{"name": _commodity(r), "id": commodity_id(r.get("Name")),
                               "required": int(r.get("RequiredAmount", 0)), "provided": int(r.get("ProvidedAmount", 0)),
                               "payment": int(r.get("Payment", 0))} for r in ev.get("ResourcesRequired", [])]
            d.update(name=name or d["name"], system=system or d["system"],
                     progress=float(ev.get("ConstructionProgress", 0)), complete=bool(ev.get("ConstructionComplete")),
                     failed=bool(ev.get("ConstructionFailed")), updated=_ts(ev))
            return True
        if e == "ColonisationContribution":
            d = self.depots.get(ev.get("MarketID"))
            if not d:
                return False
            for c in ev.get("Contributions", []):
                cid = commodity_id(c.get("Name"))
                for r in d["resources"]:
                    if r.get("id", commodity_id(r["name"])) == cid or norm(r["name"]) == norm(_commodity(c)):
                        r["provided"] = min(r["required"], r["provided"] + int(c.get("Amount", 0)))
            total = sum(r["required"] for r in d["resources"]) or 1
            d["progress"] = sum(r["provided"] for r in d["resources"]) / total
            d["updated"] = _ts(ev)
            return True
        if e == "ColonisationSystemClaim":
            sysname = ev.get("StarSystem", "")
            if sysname and sysname not in self.claims:
                self.claims.append(sysname)
            if sysname:
                self.claimed_at[sysname] = _ts(ev)
            return True
        if e == "ColonisationSystemClaimRelease":
            sysname = ev.get("StarSystem", "")
            if sysname in self.claims:
                self.claims.remove(sysname)
            self.claimed_at.pop(sysname, None)
            self.beacons.pop(sysname, None)
            return True
        if e == "ColonisationBeaconDeployed":
            sysname = ev.get("StarSystem", "")
            if sysname:
                if sysname not in self.claims:     # a claim from before your journals (or another PC)
                    self.claims.append(sysname)
                self.beacons[sysname] = ev.get("BodyName", "") or ""
            return True
        return False


COLONY_EVENTS = ("Docked", "Location", "ColonisationConstructionDepot", "ColonisationContribution",
                 "ColonisationSystemClaim", "ColonisationSystemClaimRelease", "ColonisationBeaconDeployed")
_SLIM = ("timestamp", "event", "MarketID", "StationName", "StationName_Localised", "StationType", "StarSystem",
         "Docked")


def colony_history(store=None, journal_files=None) -> Colony:
    """Your colonies and construction sites from ALL your journals (claims and sites can be months old), so
    the Colonization page never loses them. Each journal is read once (the colonization lines are kept in
    VoxPilot's data), unless it has grown since."""
    from . import journal
    files = journal.journals() if journal_files is None else journal_files
    cache = (store.load_data("colony_log") if store else None) or {}
    if cache.get("v") != 1:
        cache = {"v": 1, "files": {}}
    old, cached, changed = cache.get("files") or {}, {}, False
    for f in files:
        try:
            st = f.stat()
        except OSError:
            continue
        sig = [st.st_size, int(st.st_mtime)]
        hit = old.get(f.name)
        if not hit or hit.get("sig") != sig:
            evs = []
            for ev in journal.read_events(f, COLONY_EVENTS):
                if ev.get("event") in ("Docked", "Location"):
                    if ev.get("event") == "Location" and not ev.get("Docked"):
                        continue
                    ev = {k: ev[k] for k in _SLIM if k in ev}
                evs.append(ev)
            hit, changed = {"sig": sig, "events": evs}, True
        cached[f.name] = hit
    if store and (changed or set(cached) != set(old)):
        try:
            store.save_data("colony_log", {"v": 1, "files": cached})
        except OSError:
            pass
    col = Colony()
    for name in cached:                           # in the journals' own order (oldest first)
        for ev in cached[name]["events"]:
            col.feed(ev)
    col.docked_mid = None                         # where you are now comes from the live journal
    return col


# ---- exobiology ---------------------------------------------------------------------------
_EXO: dict | None = None


def exo_data() -> dict:
    global _EXO
    if _EXO is None:
        import json
        from pathlib import Path
        _EXO = json.loads((Path(__file__).with_name("exobio.json")).read_text(encoding="utf-8"))
        _EXO["by_name"] = {v["name"].lower(): v for v in _EXO["species"].values()}
    return _EXO


def species_info(key: str = "", name: str = "") -> dict | None:
    d = exo_data()
    return d["species"].get(str(key).lower()) or d["by_name"].get(str(name).lower())


def colony_range(genus: str) -> int:
    """Meters between samples of one species (the Codex's colony range)."""
    r = exo_data()["range"]
    g = str(genus or "")
    return r.get(g) or next((v for k, v in r.items() if g.lower().startswith(k.lower())), 100)


def genus_values(genus: str) -> tuple[int, int]:
    vals = [v["value"] for v in exo_data()["species"].values() if v["genus"].lower() == str(genus).lower()]
    return (min(vals), max(vals)) if vals else (0, 0)


def surface_distance(a: tuple, b: tuple, radius: float) -> float:
    """Meters between two (latitude, longitude) points on a body of this radius (m)."""
    import math
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * radius * math.asin(min(1.0, math.sqrt(h)))


class Exobio:
    """Biological signals in the system, the species you're sampling (and how far you are from your previous
    samples), and analyzed data you haven't sold yet."""

    def __init__(self):
        self.system = ""
        self.system_address = None
        self.bodies: dict = {}           # body id -> {"name", "count", "genuses", "atmosphere", "gravity", "temp", "done"}
        self.current: dict | None = None  # {"species", "genus", "body", "samples": [(lat, lon)], "value", "range"}
        self.unsold: list[dict] = []      # {"species", "genus", "value", "body", "system", "t"}
        self.sold_total = 0
        self.lost: list[dict] = []
        self.position: dict | None = None  # from Status.json: lat, lon, radius, body
        self._env: dict = {}              # body id -> planet environment from its Scan (this system)

    def status(self, st: dict) -> bool:
        if st.get("Latitude") is not None and st.get("PlanetRadius"):
            self.position = {"lat": float(st["Latitude"]), "lon": float(st["Longitude"]),
                             "radius": float(st["PlanetRadius"]), "body": st.get("BodyName", "")}
        else:
            self.position = None
        return True

    def _body(self, ev) -> dict:
        bid = ev.get("BodyID", ev.get("Body"))
        if bid not in self.bodies:
            self.bodies[bid] = dict({"name": "", "count": 0, "genuses": [], "done": {}}, **self._env.get(bid, {}))
        b = self.bodies[bid]
        if ev.get("BodyName"):
            b["name"] = ev["BodyName"]
        return b

    def feed(self, ev: dict) -> bool:
        e = ev.get("event")
        if e == "LoadGame":
            self.sold_total = 0                     # "sold this session"; unsold data carries over
            return True
        if e in ("Location", "FSDJump", "CarrierJump"):
            if ev.get("SystemAddress") != self.system_address:
                self.bodies, self._env = {}, {}
            self.system, self.system_address = ev.get("StarSystem", ""), ev.get("SystemAddress")
            if e != "Location":
                self.current = None             # left the planet: unfinished samples don't come with you
            return True
        if e == "LeaveBody" and self.current:
            self.current = None                 # flew away from the planet: unfinished samples are lost
            return True
        if e in ("FSSBodySignals", "SAASignalsFound"):
            if ev.get("SystemAddress") not in (None, self.system_address):
                return False
            bio = next((s for s in ev.get("Signals", []) if "Biological" in str(s.get("Type", ""))), None)
            if not bio and not ev.get("Genuses"):
                return False
            b = self._body(ev)
            if bio:
                b["count"] = int(bio.get("Count", 0))
            if ev.get("Genuses"):
                b["genuses"] = [_loc(g, "Genus") for g in ev["Genuses"]]
            return True
        if e == "Scan" and ev.get("PlanetClass") and ev.get("SystemAddress") in (None, self.system_address):
            # the planet's environment (for which species could grow there), whichever comes first: this scan
            # or its biological signals
            env = {"atmosphere": ev.get("Atmosphere") or ev.get("AtmosphereType") or "",
                   "planet_class": ev.get("PlanetClass") or "", "volcanism": ev.get("Volcanism") or ""}
            if ev.get("SurfacePressure") is not None:
                env["pressure"] = float(ev["SurfacePressure"]) / 101325.0       # Pa -> atm
            if ev.get("SurfaceGravity") is not None:
                env["gravity"] = float(ev["SurfaceGravity"]) / 9.80665
            if ev.get("SurfaceTemperature") is not None:
                env["temp"] = float(ev["SurfaceTemperature"])
            bid = ev.get("BodyID", ev.get("Body"))
            self._env[bid] = env
            if bid in self.bodies:
                self._body(ev).update(env)
                return True
            return False
        if e == "ScanOrganic":
            kind = str(ev.get("ScanType", ""))
            info = species_info(ev.get("Species", ""), ev.get("Species_Localised", "")) or {}
            name = ev.get("Species_Localised") or info.get("name") or ev.get("Species", "?")
            genus = ev.get("Genus_Localised") or info.get("genus", "")
            pos = (self.position["lat"], self.position["lon"]) if self.position else None
            if kind == "Log" or not self.current or self.current["species"] != name:
                self.current = {"species": name, "genus": genus, "body": ev.get("Body"), "samples": [],
                                "value": info.get("value", 0), "range": colony_range(info.get("genus") or genus),
                                "variant": ev.get("Variant_Localised", "")}
            if pos:
                self.current["samples"].append(pos)
            else:
                self.current["samples"].append(None)
            b = self.bodies.get(ev.get("Body"))
            if kind == "Analyse":
                self.unsold.append({"species": name, "genus": genus, "value": info.get("value", 0),
                                    "body": (b or {}).get("name") or (self.position or {}).get("body", ""),
                                    "system": self.system, "t": _ts(ev)})
                if b is not None:
                    b["done"][name] = 3
                self.current = None
            elif b is not None:
                b["done"][name] = len(self.current["samples"])
            return True
        if e == "SellOrganicData":
            sold = [str(x.get("Species_Localised") or x.get("Species", "")).lower() for x in ev.get("BioData", [])]
            for nm in sold:
                hit = next((u for u in self.unsold if u["species"].lower() == nm), None)
                if hit:
                    self.unsold.remove(hit)
            self.sold_total += sum(int(x.get("Value", 0)) + int(x.get("Bonus", 0)) for x in ev.get("BioData", []))
            return True
        if e in ("Died", "Resurrect") and self.unsold:
            self.lost, self.unsold, self.current = list(self.unsold), [], None
            return True
        return False

    @property
    def unsold_value(self) -> int:
        return sum(u["value"] for u in self.unsold)

    def signals(self, body: dict) -> list[dict]:
        """Every biological signal on a body, one each: {"genus", "species" (once you've scanned it, else ""),
        "samples" (0-3), "likely" (species of that genus that suit this planet, best first), "value": (low, high)}.
        Genuses come from mapping the body; signals not mapped yet are listed as unknown (genus "")."""
        from . import exoenv
        env_row = {"atmosphere": body.get("atmosphere"), "subtype": body.get("planet_class"),
                   "gravity": body.get("gravity"), "surface_temperature": body.get("temp"),
                   "surface_pressure": body.get("pressure"),
                   "volcanism_type": body.get("volcanism") if "volcanism" in body else None}
        species = exo_data()["species"].values()

        def genus_of(name):
            info = species_info(name=name) or {}
            return info.get("genus") or str(name).split(" ")[0]

        def same(g1, g2):
            a, b = str(g1).lower().rstrip("s"), str(g2).lower().rstrip("s")
            return bool(a) and (a == b or a.startswith(b) or b.startswith(a))
        out, used = [], set()
        for g in body.get("genuses") or []:
            scanned = next((sp for sp in body.get("done", {}) if sp not in used and same(genus_of(sp), g)), "")
            if scanned:
                used.add(scanned)
            cands = [v["name"] for v in species if same(v["genus"], g)]
            likely = []
            if not scanned:
                fits = []
                for nm in cands:
                    m = exoenv.best_match(env_row, nm)
                    if m is not None:
                        fits.append((m[0], -(species_info(name=nm) or {}).get("value", 0), nm))
                best = min((f[0] for f in fits), default=None)
                likely = [nm for n, _v, nm in sorted(fits) if n == best and n == 0]
            info = species_info(name=scanned) or {}
            vals = (info.get("value", 0),) * 2 if scanned else genus_values(g)
            if likely and not scanned:
                lv = [(species_info(name=n) or {}).get("value", 0) for n in likely]
                vals = (min(lv), max(lv))
            out.append({"genus": g, "species": scanned, "samples": body.get("done", {}).get(scanned, 0) if scanned
                        else 0, "likely": likely, "value": vals})
        for sp, n in body.get("done", {}).items():      # scanned, but the body wasn't mapped
            if sp not in used:
                info = species_info(name=sp) or {}
                out.append({"genus": genus_of(sp), "species": sp, "samples": n, "likely": [],
                            "value": (info.get("value", 0),) * 2})
        for _ in range(max(0, int(body.get("count", 0)) - len(out))):
            out.append({"genus": "", "species": "", "samples": 0, "likely": [], "value": (0, 0)})
        return out

    def distances(self) -> list[float]:
        """Meters from where you are now to each previous sample of the species you're sampling."""
        if not (self.current and self.position):
            return []
        here = (self.position["lat"], self.position["lon"])
        return [surface_distance(here, p, self.position["radius"]) for p in self.current["samples"] if p]


class BioHistory:
    """Every species you've analyzed (all three samples), from all your journals: which body, in which system.
    ScanOrganic only gives the body's number, so its name comes from Touchdown/ApproachBody/Disembark.
    Old journals don't change, so each file is read once (the result is saved with the other VoxPilot data)."""

    EVENTS = ("ScanOrganic", "Touchdown", "ApproachBody", "Disembark", "Liftoff", "Embark", "Scan",
              "SAAScanComplete")
    VERSION = 3                       # 2: first footfall (Scan's WasFootfalled, where you walked); 3: every body scanned

    def __init__(self):
        self.done: set = set()        # (system address, body id, species lower)
        self.names: dict = {}         # (system address, body id) -> body name
        self.files: dict = {}         # journal file name -> [size, modified time]
        self.footfall: set = set()    # (system address, body id): someone (maybe you) has set foot there
        self.no_footfall: set = set() # (system address, body id): nobody had when you scanned it
        self.scanned: set = set()     # (system address, body id): bodies you've scanned (FSS, probes, nav beacon...)

    def feed(self, ev: dict):
        e = ev.get("event")
        addr, bid = ev.get("SystemAddress"), ev.get("BodyID")
        if e in ("Scan", "SAAScanComplete") and addr is not None and bid is not None:
            self.scanned.add((addr, bid))
            if ev.get("BodyName"):
                self.names.setdefault((addr, bid), str(ev["BodyName"]))
        if e == "Scan" and addr is not None and bid is not None and "WasFootfalled" in ev:
            if ev.get("WasFootfalled"):
                self.footfall.add((addr, bid))
                self.no_footfall.discard((addr, bid))
            elif (addr, bid) not in self.footfall:
                self.no_footfall.add((addr, bid))
            return
        if e == "Disembark" and ev.get("OnPlanet") and not ev.get("OnStation") and addr is not None \
                and bid is not None:
            self.footfall.add((addr, bid))           # you've walked there: the first footfall is taken
            self.no_footfall.discard((addr, bid))
        if e in ("Touchdown", "ApproachBody", "Disembark", "Liftoff", "Embark") and addr is not None \
                and bid is not None and ev.get("Body"):
            self.names[(addr, bid)] = str(ev["Body"])
        elif e == "ScanOrganic" and str(ev.get("ScanType", "")) == "Analyse" and addr is not None:
            body = ev.get("Body", bid)
            info = species_info(ev.get("Species", ""), ev.get("Species_Localised", "")) or {}
            name = info.get("name") or ev.get("Species_Localised") or ev.get("Species") or ""
            if body is not None and name:
                self.done.add((addr, body, str(name).lower()))

    def update(self, files) -> bool:
        """Read journals that are new or have grown since last time. Returns True if anything changed."""
        from . import journal
        changed = False
        for f in files:
            try:
                st = f.stat()
            except OSError:
                continue
            sig = [st.st_size, int(st.st_mtime)]
            if self.files.get(f.name) == sig:
                continue
            for ev in journal.read_events(f, self.EVENTS):
                self.feed(ev)
            self.files[f.name] = sig
            changed = True
        return changed

    def analysed(self, species: str, body_name: str = "", system_address=None, body_id=None) -> bool:
        """Have you analyzed this species on this body? Matched by Elite's ids when known, else by body name."""
        sp = str(species).lower()
        if system_address is not None and body_id is not None and (system_address, body_id, sp) in self.done:
            return True
        if body_name:
            bn = body_name.lower()
            return any(sp == s and self.names.get((a, b), "").lower() == bn for a, b, s in self.done)
        return False

    def analysed_any(self, body_name: str = "", system_address=None, body_id=None) -> bool:
        """Have you analyzed any species on this body?"""
        if system_address is not None and body_id is not None and \
                any(a == system_address and b == body_id for a, b, _s in self.done):
            return True
        if body_name:
            bn = body_name.lower()
            return any(self.names.get((a, b), "").lower() == bn for a, b, _s in self.done)
        return False

    def _ids(self, body_name="", system_address=None, body_id=None):
        if system_address is not None and body_id is not None:
            return (system_address, body_id)
        if body_name:
            bn = body_name.lower()
            return next((k for k, n in self.names.items() if n.lower() == bn), None)
        return None

    def footfalled(self, body_name: str = "", system_address=None, body_id=None) -> bool:
        """Has anyone set foot on this body, as far as your journals know (a scan said so, or you walked there)?"""
        k = self._ids(body_name, system_address, body_id)
        return k in self.footfall if k else False

    def has_scanned(self, body_name: str = "", system_address=None, body_id=None) -> bool:
        """Have you scanned this body yourself (FSS, probes, nav beacon), as far as your journals know?"""
        k = self._ids(body_name, system_address, body_id)
        return k in self.scanned if k else False

    def unfooted(self, body_name: str = "", system_address=None, body_id=None) -> bool:
        """Did your own scan of this body say nobody had set foot on it yet?"""
        k = self._ids(body_name, system_address, body_id)
        return k in self.no_footfall if k else False

    def to_dict(self) -> dict:
        return {"v": self.VERSION, "files": self.files, "done": sorted(list(x) for x in self.done),
                "names": [[a, b, n] for (a, b), n in self.names.items()],
                "footfall": sorted(list(x) for x in self.footfall),
                "no_footfall": sorted(list(x) for x in self.no_footfall),
                "scanned": sorted(list(x) for x in self.scanned)}

    @classmethod
    def from_dict(cls, d: dict | None) -> "BioHistory":
        h = cls()
        if d:
            # an older save didn't read Scan events: read every journal once more to learn first footfalls
            h.files = {k: list(v) for k, v in (d.get("files") or {}).items()} if d.get("v") == cls.VERSION else {}
            h.done = {(a, b, s) for a, b, s in d.get("done") or []}
            h.names = {(a, b): n for a, b, n in d.get("names") or []}
            h.footfall = {(a, b) for a, b in d.get("footfall") or []}
            h.no_footfall = {(a, b) for a, b in d.get("no_footfall") or []} - h.footfall
            h.scanned = {(a, b) for a, b in d.get("scanned") or []}
        return h


def bio_history(store=None, journal_files=None) -> BioHistory:
    """Your analyzed species, kept up to date from the journals (and saved in VoxPilot's data, if `store`)."""
    from . import journal
    h = BioHistory.from_dict(store.load_data("exobio_history") if store else None)
    files = journal.journals() if journal_files is None else journal_files
    if h.update(files) and store:
        store.save_data("exobio_history", h.to_dict())
    return h


# ---- combat -------------------------------------------------------------------------------
class Combat:
    """Kills, bounties and bonds this session, and vouchers still to hand in (by faction: you redeem them with
    that faction, or at Interstellar Factors)."""

    def __init__(self):
        self.unredeemed: dict[str, dict] = {}     # faction -> {"bounty": cr, "bond": cr}
        self.rebuy: int | None = None
        self.reset()

    def reset(self):
        self.kills: list[dict] = []               # {"t", "target", "faction", "reward", "kind"}
        self.deaths = 0
        self.interdicted = 0
        self.escaped = 0
        self.redeemed = 0

    def _add(self, faction, kind, amount):
        u = self.unredeemed.setdefault(faction or "?", {"bounty": 0, "bond": 0})
        u[kind] = max(0, u[kind] + int(amount))

    def feed(self, ev: dict) -> bool:
        e = ev.get("event")
        if e == "LoadGame":
            self.reset()
            return True
        if e == "Bounty":
            rewards = ev.get("Rewards") or [{"Faction": ev.get("Faction", ""), "Reward": ev.get("Reward", 0)}]
            for r in rewards:
                self._add(r.get("Faction", ""), "bounty", r.get("Reward", 0))
            self.kills.append({"t": _ts(ev), "target": _loc(ev, "Target") or _loc(ev, "PilotName") or "?",
                               "faction": ev.get("VictimFaction_Localised") or ev.get("VictimFaction", ""),
                               "reward": int(ev.get("TotalReward", ev.get("Reward", 0)) or 0), "kind": "Bounty"})
        elif e == "FactionKillBond":
            self._add(ev.get("AwardingFaction_Localised") or ev.get("AwardingFaction", ""), "bond", ev.get("Reward", 0))
            self.kills.append({"t": _ts(ev), "target": "Combat zone kill",
                               "faction": ev.get("VictimFaction_Localised") or ev.get("VictimFaction", ""),
                               "reward": int(ev.get("Reward", 0) or 0), "kind": "Bond"})
        elif e == "RedeemVoucher" and str(ev.get("Type", "")).lower() in ("bounty", "combatbond"):
            kind = "bounty" if str(ev["Type"]).lower() == "bounty" else "bond"
            facs = ev.get("Factions") or [{"Faction": ev.get("Faction", ""), "Amount": ev.get("Amount", 0)}]
            for f in facs:
                self._add(f.get("Faction", ""), kind, -int(f.get("Amount", 0) or 0))
            self.redeemed += int(ev.get("Amount", 0) or 0)
        elif e == "Died":
            self.deaths += 1
            self.unredeemed = {}                  # vouchers are lost when you die
        elif e == "Interdicted":
            self.interdicted += 1
        elif e == "EscapeInterdiction":
            self.escaped += 1
        elif e == "Loadout" and ev.get("Rebuy") is not None:
            self.rebuy = int(ev["Rebuy"])
        else:
            return False
        self.unredeemed = {k: v for k, v in self.unredeemed.items() if v["bounty"] or v["bond"]}
        del self.kills[:-500]
        return True

    @property
    def bounty_total(self) -> int:
        return sum(k["reward"] for k in self.kills if k["kind"] == "Bounty")

    @property
    def bond_total(self) -> int:
        return sum(k["reward"] for k in self.kills if k["kind"] == "Bond")


# ---- exploration --------------------------------------------------------------------------
HIGH_VALUE = {"Earthlike body": "Earth-like world", "Water world": "Water world", "Ammonia world": "Ammonia world"}


class Exploration:
    """The bodies in the system you're in (from your scans), which are worth mapping, and your trip so far."""

    def __init__(self):
        self.system = ""
        self.bodies: dict = {}        # body id -> {...}
        self.body_count: int | None = None
        self.all_found = False
        self.reset()

    def reset(self):
        self.jumps = 0
        self.distance = 0.0
        self.scanned = 0
        self.mapped = 0
        self.first_discoveries = 0

    def feed(self, ev: dict) -> bool:
        e = ev.get("event")
        if e == "LoadGame":
            self.reset()
            return True
        if e in ("FSDJump", "CarrierJump", "Location"):
            if ev.get("StarSystem") != self.system:
                self.bodies, self.body_count, self.all_found = {}, None, False
            self.system = ev.get("StarSystem", "")
            if e == "FSDJump":
                self.jumps += 1
                self.distance += float(ev.get("JumpDist", 0) or 0)
            return True
        if e == "FSSDiscoveryScan":
            self.body_count = int(ev.get("BodyCount", 0) or 0)
            return True
        if e == "FSSAllBodiesFound":
            self.all_found = True
            return True
        if e == "Scan" and ev.get("ScanType") != "NavBeaconDetail" and ev.get("BodyName"):
            if ev.get("StarSystem") and ev["StarSystem"] != self.system:
                return False
            bid = ev.get("BodyID")
            new = bid not in self.bodies
            pc = ev.get("PlanetClass") or ""
            kind = pc or (f"{ev.get('StarType', '')} star" if ev.get("StarType") else "")
            if "Belt Cluster" in ev["BodyName"] or not kind:
                return False
            terra = str(ev.get("TerraformState", "")) in ("Terraformable", "Terraforming", "Terraformed")
            self.bodies[bid] = {"name": ev["BodyName"], "kind": HIGH_VALUE.get(pc, kind), "planet": bool(pc),
                                "ls": float(ev.get("DistanceFromArrivalLS", 0) or 0), "landable": bool(ev.get("Landable")),
                                "terraformable": terra, "discovered": bool(ev.get("WasDiscovered", True)),
                                "was_mapped": bool(ev.get("WasMapped", True)),
                                "mapped": (self.bodies.get(bid) or {}).get("mapped", False),
                                "atmosphere": ev.get("Atmosphere") or ""}
            if new:
                self.scanned += 1
                if not self.bodies[bid]["discovered"]:
                    self.first_discoveries += 1
            return True
        if e == "SAAScanComplete":
            b = self.bodies.get(ev.get("BodyID"))
            if b and not b["mapped"]:
                b["mapped"] = True
                self.mapped += 1
            return True
        return False

    @staticmethod
    def worth(b: dict) -> str:
        """Why a body is worth mapping, or ''."""
        if not b.get("planet"):
            return ""
        if b["kind"] in HIGH_VALUE.values():
            return "High value: map it" + (" (terraformable)" if b["terraformable"] else "")
        if b["terraformable"]:
            return "Terraformable: map it"
        return ""


# ---- all of it together ------------------------------------------------------------------
@dataclass
class Commander:
    materials: Materials = field(default_factory=Materials)
    mining: Mining = field(default_factory=Mining)
    session: Session = field(default_factory=Session)
    carrier: Carrier = field(default_factory=Carrier)
    colony: Colony = field(default_factory=Colony)
    exobio: Exobio = field(default_factory=Exobio)
    combat: Combat = field(default_factory=Combat)
    exploration: Exploration = field(default_factory=Exploration)
    cargo: dict = field(default_factory=dict)          # what's in your hold: name -> tonnes
    cargo_ids: dict = field(default_factory=dict)      # Elite's commodity id -> the name used in `cargo`
    cargo_known: bool = False                          # seen a full list of the hold (journal or Cargo.json)
    cargo_capacity: int | None = None
    credits: int | None = None
    docked: tuple | None = None                         # (station, system) while docked
    fuel: float | None = None                           # main tank (t), from Status.json
    fuel_capacity: float | None = None                  # from your loadout
    balance: int | None = None                          # credits, from Status.json
    body: str = ""                                      # the planet you're near or on, from Status.json
    version: int = 0

    # ---- the hold
    def held(self, item) -> int:
        """Tonnes of a commodity in your hold. item: a name ("Agri-Medicines"), Elite's id
        ("agriculturalmedicines", "$agriculturalmedicines_name;") or a construction resource {"id", "name"}."""
        if isinstance(item, dict):
            cid, name = item.get("id") or commodity_id(item.get("name")), item.get("name", "")
        else:
            cid, name = commodity_id(item), str(item or "")
        disp = self.cargo_ids.get(cid)
        if disp is None and name:
            k = norm(name)
            disp = next((d for d in self.cargo if norm(d) == k), None)
        return int(self.cargo.get(disp, 0)) if disp else 0

    def _set_hold(self, inventory: list):
        self.cargo, self.cargo_ids = {}, {}
        for i in inventory:
            self._add_hold(i.get("Name"), _commodity(i), int(i.get("Count", 0)))
        self.cargo_known = True

    def _add_hold(self, raw, display: str, n: int):
        cid = commodity_id(raw or display)
        if not cid or not n:
            return
        disp = self.cargo_ids.get(cid) or display or cid
        self.cargo_ids[cid] = disp
        left = int(self.cargo.get(disp, 0)) + int(n)
        if left > 0:
            self.cargo[disp] = left
        else:
            self.cargo.pop(disp, None)
            self.cargo_ids.pop(cid, None)

    def _hold_event(self, ev: dict) -> bool:
        """Keep the hold up to date between full lists: buying, selling, delivering, scooping, refining..."""
        e = ev.get("event")
        if e == "Cargo":
            if ev.get("Vessel", "Ship") == "Ship" and isinstance(ev.get("Inventory"), list):
                self._set_hold(ev["Inventory"])
                return True
            return False
        if e == "MarketBuy":
            self._add_hold(ev.get("Type"), _commodity(ev, "Type"), int(ev.get("Count", 0)))
        elif e == "MarketSell":
            self._add_hold(ev.get("Type"), _commodity(ev, "Type"), -int(ev.get("Count", 0)))
        elif e == "ColonisationContribution":
            for c in ev.get("Contributions", []):
                self._add_hold(c.get("Name"), _commodity(c), -int(c.get("Amount", 0)))
        elif e == "EjectCargo":
            self._add_hold(ev.get("Type"), _commodity(ev, "Type"), -int(ev.get("Count", 0)))
        elif e == "CollectCargo":
            self._add_hold(ev.get("Type"), _commodity(ev, "Type"), 1)
        elif e == "MiningRefined":
            self._add_hold(ev.get("Type"), _commodity(ev, "Type"), 1)
        elif e == "BuyDrones":
            self._add_hold("drones", "Limpet", int(ev.get("Count", 0)))
        elif e == "SellDrones":
            self._add_hold("drones", "Limpet", -int(ev.get("Count", 0)))
        elif e == "LaunchDrone":
            self._add_hold("drones", "Limpet", -1)
        elif e == "CargoTransfer":
            for t in ev.get("Transfers", []):
                d = str(t.get("Direction", "")).lower()
                n = int(t.get("Count", 0))
                self._add_hold(t.get("Type"), _commodity(t, "Type"), n if d == "toship" else -n)
        elif e == "CargoDepot":
            kind = str(ev.get("UpdateType", "")).lower()
            n = int(ev.get("Count", 0))
            if kind in ("collect", "deliver") and ev.get("CargoType"):
                self._add_hold(ev["CargoType"], _commodity(ev, "CargoType"), n if kind == "collect" else -n)
        elif e == "MissionCompleted":
            for c in ev.get("CommodityReward") or []:
                self._add_hold(c.get("Name"), _commodity(c), int(c.get("Count", 0)))
        elif e in ("TechnologyBroker", "EngineerContribution"):
            items = ev.get("Commodities") or ([{"Name": ev.get("Commodity"), "Count": ev.get("Quantity", 0),
                                               "Name_Localised": ev.get("Commodity_Localised")}]
                                              if ev.get("Type") == "Commodity" else [])
            for c in items:
                self._add_hold(c.get("Name"), _commodity(c), -int(c.get("Count", 0)))
        elif e == "Died":
            self.cargo, self.cargo_ids = {}, {}
        else:
            return False
        return True

    def feed(self, ev: dict):
        e = ev.get("event")
        changed = False
        for part in (self.materials, self.mining, self.session, self.carrier, self.colony, self.exobio, self.combat,
                     self.exploration):
            changed = part.feed(ev) or changed
        changed = self._hold_event(ev) or changed
        if e == "Loadout" and (ev.get("CargoCapacity") is not None or ev.get("FuelCapacity")):
            if ev.get("CargoCapacity") is not None:
                self.cargo_capacity = int(ev["CargoCapacity"])
            fc = ev.get("FuelCapacity")
            if isinstance(fc, dict) and fc.get("Main") is not None:
                self.fuel_capacity = float(fc["Main"])
            changed = True
        elif e == "LoadGame" and ev.get("Credits") is not None:
            self.credits = int(ev["Credits"])
            changed = True
        elif e == "Docked" or (e == "Location" and ev.get("Docked")):
            self.docked = (ev.get("StationName_Localised") or ev.get("StationName", ""), ev.get("StarSystem", ""))
            changed = True
        elif e in ("Undocked", "Died") or (e == "Location" and not ev.get("Docked")):
            changed = changed or self.docked is not None
            self.docked = None
        if changed:
            self.version += 1

    def cargo_file(self, c: dict | None) -> bool:
        """Elite's Cargo.json (the hold as it is now). True if it changed anything."""
        if not c or c.get("Vessel", "Ship") != "Ship" or not isinstance(c.get("Inventory"), list):
            return False
        before = dict(self.cargo)
        self._set_hold(c["Inventory"])
        if self.cargo != before:
            self.version += 1
            return True
        return False

    def status(self, st: dict):
        """Elite's Status.json changed (your position on a planet, fuel, credits, among other things)."""
        fuel = st.get("Fuel")
        if isinstance(fuel, dict) and fuel.get("FuelMain") is not None:
            self.fuel = float(fuel["FuelMain"])
        if st.get("Balance") is not None:
            self.balance = int(st["Balance"])
        self.body = str(st.get("BodyName") or "")
        if self.exobio.status(st):
            self.version += 1

    def prime(self, files: list) -> None:
        """Rebuild from your recent journals (oldest first). Materials come from the newest full list on;
        mining and earnings only from the newest game session."""
        from .journal import parse_lines
        for i, p in enumerate(files):
            try:
                events = parse_lines(p.read_text(encoding="utf-8", errors="ignore").splitlines())
            except OSError:
                continue
            last = i == len(files) - 1
            for ev in events:
                if not last and ev.get("event") in ("ProspectedAsteroid", "MiningRefined", "LaunchDrone"):
                    continue
                self.feed(ev)
        self.version += 1
