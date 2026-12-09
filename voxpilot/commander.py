"""What Elite's journal says about you, kept up to date for the commander pages: engineering materials,
mining, earnings this session, your fleet carrier and colonisation construction sites.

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
    """The readable name: Elite's localised one if there is one."""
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
    "ModuleSell": ("Ships & modules", lambda ev: ev.get("SellPrice", 0)),
    "ModuleSellRemote": ("Ships & modules", lambda ev: ev.get("SellPrice", 0)),
    "SellDrones": ("Trade", lambda ev: ev.get("TotalSale", 0)),
    "SearchAndRescue": ("Missions", lambda ev: ev.get("Reward", 0)),
    "DatalinkVoucher": ("Vouchers", lambda ev: 0),
    "CommunityGoalReward": ("Missions", lambda ev: ev.get("Reward", 0)),
    "CarrierBankTransfer": ("Carrier", lambda ev: ev.get("Withdraw", 0)),
}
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
    "CarrierBankTransfer": ("Carrier", lambda ev: ev.get("Deposit", 0)),
    "CarrierDepositFuel": ("Carrier", lambda ev: 0),
    "PowerplayFastTrack": ("Running costs", lambda ev: ev.get("Cost", 0)),
}


class Session:
    """Credits in and out since the game was loaded (or since you pressed reset)."""

    def __init__(self):
        self.reset()

    def reset(self, at: float | None = None):
        self.started = at or time.time()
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
                self.entries.append((t, cat, amt, self._what(ev)))
                changed = True
            if e == "MarketSell":
                self.trade_profit += int(ev.get("TotalSale", 0)) - int(ev.get("AvgPricePaid", 0)) * int(ev.get("Count", 0))
        if e in SPENDING:
            cat, fn = SPENDING[e]
            amt = int(fn(ev) or 0)
            if amt:
                self.entries.append((t, cat, -amt, self._what(ev)))
                changed = True
        if e == "MissionCompleted" and ev.get("Donated"):
            self.entries.append((t, "Missions", -int(ev["Donated"]), "Donation"))
            changed = True
        del self.entries[:-2000]
        return changed

    @staticmethod
    def _what(ev) -> str:
        e = ev.get("event")
        if e in ("MarketSell", "MarketBuy"):
            return f"{ev.get('Count', '')} t {_commodity(ev, 'Type')}"
        if e == "MissionCompleted":
            return _loc(ev, "LocalisedName") or ev.get("Name", "Mission")
        if e == "RedeemVoucher":
            return f"{ev.get('Type', '').title()} vouchers"
        if e in ("ModuleBuy", "ModuleSell", "ModuleSellRemote"):
            return _loc(ev, "BuyItem" if e == "ModuleBuy" else "SellItem")
        if e in ("ShipyardBuy", "ShipyardSell"):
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

    def per_hour(self, now: float | None = None) -> float:
        hours = max(((now or time.time()) - self.started) / 3600, 1 / 60)
        return (self.income - self.spent) / hours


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


# ---- colonisation ------------------------------------------------------------------------
class Colony:
    def __init__(self):
        self.depots: dict = {}                 # MarketID -> {"name","system","progress","complete","failed","resources","updated"}
        self.stations: dict = {}               # MarketID -> (station, system), from Docked events
        self.claims: list[str] = []

    def feed(self, ev: dict) -> bool:
        e = ev.get("event")
        if e == "Docked" and ev.get("MarketID"):
            self.stations[ev["MarketID"]] = (ev.get("StationName_Localised") or ev.get("StationName", ""),
                                             ev.get("StarSystem", ""))
            d = self.depots.get(ev["MarketID"])
            if d:
                d["name"], d["system"] = self.stations[ev["MarketID"]]
            return bool(d)
        if e == "ColonisationConstructionDepot":
            mid = ev.get("MarketID")
            name, system = self.stations.get(mid, ("", ""))
            res = [{"name": _commodity(r), "required": int(r.get("RequiredAmount", 0)),
                    "provided": int(r.get("ProvidedAmount", 0)), "payment": int(r.get("Payment", 0))}
                   for r in ev.get("ResourcesRequired", [])]
            self.depots[mid] = {"name": name or (self.depots.get(mid) or {}).get("name", ""),
                                "system": system or (self.depots.get(mid) or {}).get("system", ""),
                                "progress": float(ev.get("ConstructionProgress", 0)),
                                "complete": bool(ev.get("ConstructionComplete")),
                                "failed": bool(ev.get("ConstructionFailed")), "resources": res, "updated": _ts(ev)}
            return True
        if e == "ColonisationContribution":
            d = self.depots.get(ev.get("MarketID"))
            if not d:
                return False
            for c in ev.get("Contributions", []):
                name = _commodity(c)
                for r in d["resources"]:
                    if norm(r["name"]) == norm(name):
                        r["provided"] = min(r["required"], r["provided"] + int(c.get("Amount", 0)))
            total = sum(r["required"] for r in d["resources"]) or 1
            d["progress"] = sum(r["provided"] for r in d["resources"]) / total
            return True
        if e == "ColonisationSystemClaim":
            sysname = ev.get("StarSystem", "")
            if sysname and sysname not in self.claims:
                self.claims.append(sysname)
            return True
        return False


# ---- all of it together ------------------------------------------------------------------
@dataclass
class Commander:
    materials: Materials = field(default_factory=Materials)
    mining: Mining = field(default_factory=Mining)
    session: Session = field(default_factory=Session)
    carrier: Carrier = field(default_factory=Carrier)
    colony: Colony = field(default_factory=Colony)
    cargo: dict = field(default_factory=dict)          # what's in your hold: name -> tonnes
    cargo_capacity: int | None = None
    credits: int | None = None
    docked: tuple | None = None                         # (station, system) while docked
    version: int = 0

    def feed(self, ev: dict):
        e = ev.get("event")
        changed = False
        for part in (self.materials, self.mining, self.session, self.carrier, self.colony):
            changed = part.feed(ev) or changed
        if e == "Cargo" and ev.get("Vessel", "Ship") == "Ship" and "Inventory" in ev:
            self.cargo = {_commodity(i): int(i.get("Count", 0)) for i in ev["Inventory"]}
            changed = True
        elif e == "Loadout" and ev.get("CargoCapacity") is not None:
            self.cargo_capacity = int(ev["CargoCapacity"])
            changed = True
        elif e == "LoadGame" and ev.get("Credits") is not None:
            self.credits = int(ev["Credits"])
            changed = True
        elif e == "Docked":
            self.docked = (ev.get("StationName_Localised") or ev.get("StationName", ""), ev.get("StarSystem", ""))
            changed = True
        elif e == "Undocked":
            self.docked = None
            changed = True
        if changed:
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
