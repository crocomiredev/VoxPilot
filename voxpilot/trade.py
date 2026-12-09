"""Trade route planner, using Spansh's free trade router (https://spansh.co.uk/trade).

Sends only the planner settings (start station, hops, cargo, capital, filters) to Spansh.
"""
from __future__ import annotations

import time
import urllib.error
from dataclasses import asdict, dataclass, field

from .riches import RouteError, SpanshClient

TRADE_URL = "https://spansh.co.uk/api/trade/route"


@dataclass
class Settings:
    system: str = ""
    station: str = ""
    max_hops: int = 4
    max_hop_distance: float = 30
    max_cargo: int = 100
    starting_capital: int = 1_000_000
    max_system_distance: int = 5000          # ls from the star
    max_price_age_days: int = 30
    large_pad: bool = False
    planetary: bool = False
    player_owned: bool = False                # fleet carriers
    prohibited: bool = False
    permit: bool = False
    unique: bool = True                       # don't visit a station twice

    def body(self) -> dict:
        b = {"system": self.system, "station": self.station, "max_hops": int(self.max_hops),
             "max_hop_distance": float(self.max_hop_distance), "max_cargo": int(self.max_cargo),
             "starting_capital": int(self.starting_capital), "max_system_distance": int(self.max_system_distance),
             "requires_large_pad": int(self.large_pad), "allow_planetary": int(self.planetary),
             "allow_player_owned": int(self.player_owned), "allow_prohibited": int(self.prohibited),
             "permit": int(self.permit), "unique": int(self.unique)}
        if self.max_price_age_days:
            b["max_price_age"] = int(self.max_price_age_days) * 86400    # Spansh wants seconds
        return b


@dataclass
class Buy:
    name: str
    amount: int
    buy: int
    sell: int
    profit: int          # per tonne


@dataclass
class Hop:
    from_station: str
    from_system: str
    to_station: str
    to_system: str
    distance: float
    to_arrival: float | None
    goods: list = field(default_factory=list)       # [Buy]
    profit: int = 0
    cumulative: int = 0
    done: bool = False


@dataclass
class Route:
    settings: Settings
    hops: list
    error: str = ""
    planned: float = 0.0

    @property
    def total(self) -> int:
        return self.hops[-1].cumulative if self.hops else 0

    @property
    def next_hop(self) -> Hop | None:
        return next((h for h in self.hops if not h.done), None)

    def arrived(self, station: str, system: str) -> bool:
        """You docked somewhere: tick off the hop that ends there."""
        h = self.next_hop
        if h and h.to_station.lower() == (station or "").lower() and h.to_system.lower() == (system or "").lower():
            h.done = True
            return True
        return False


def parse_result(data: dict) -> list:
    hops = []
    for r in data.get("result") or []:
        src, dst = r.get("source") or {}, r.get("destination") or {}
        goods = []
        for c in r.get("commodities") or []:
            sc, dc = c.get("source_commodity") or {}, c.get("destination_commodity") or {}
            goods.append(Buy(str(c.get("name", "?")), int(c.get("amount", 0) or 0), int(sc.get("buy_price", 0) or 0),
                             int(dc.get("sell_price", 0) or 0), int(c.get("profit", 0) or 0)))
        hops.append(Hop(str(src.get("station", "?")), str(src.get("system", "?")), str(dst.get("station", "?")),
                        str(dst.get("system", "?")), float(r.get("distance", 0) or 0), dst.get("distance_to_arrival"),
                        goods, int(r.get("total_profit", 0) or 0), int(r.get("cumulative_profit", 0) or 0)))
    return hops


def plan(settings: Settings, client: SpanshClient | None = None, wait: float = 300, poll_every: float = 5.0,
         sleep=time.sleep, progress=None) -> Route:
    """Plan a trade route (blocking: call it off the GUI thread). Spansh's trade router is slow (often a
    minute or more), so this waits up to 5 minutes."""
    if not (settings.system and settings.station):
        return Route(settings, [], "Pick a start system and station (dock somewhere in Elite, or type them in).")
    client = client or SpanshClient(timeout=30)
    try:
        job = client.submit(settings.body(), url=TRADE_URL, form=True)
        deadline = time.monotonic() + wait
        while True:
            data = client.results(job)
            if data is not None:
                break
            if time.monotonic() > deadline:
                return Route(settings, [], "Spansh is still working on it. Try again in a few minutes.")
            if progress:
                progress()
            sleep(poll_every)
    except RouteError as e:
        return Route(settings, [], f"Spansh: {e}")
    except urllib.error.HTTPError as e:
        return Route(settings, [], f"Spansh said: HTTP {e.code}")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return Route(settings, [], f"Couldn't reach Spansh ({getattr(e, 'reason', e)}). Check your internet.")
    except ValueError:
        return Route(settings, [], "Spansh sent back something unexpected.")
    if str(data.get("status", "")).lower() == "error":
        return Route(settings, [], f"Spansh: {data.get('error', 'the route failed')}")
    hops = parse_result(data)
    if not hops:
        return Route(settings, [], "No profitable route found. Try more hops, a longer hop distance or older prices.")
    return Route(settings, hops, "", time.time())


def to_dict(route: Route) -> dict:
    return asdict(route)


def from_dict(d: dict) -> Route | None:
    try:
        st = Settings(**{k: v for k, v in (d.get("settings") or {}).items() if k in Settings.__dataclass_fields__})
        hops = []
        for h in d.get("hops", []):
            goods = [Buy(**g) for g in h.get("goods", [])]
            hops.append(Hop(**{**{k: v for k, v in h.items() if k in Hop.__dataclass_fields__}, "goods": goods}))
        return Route(st, hops, d.get("error", ""), float(d.get("planned", 0) or 0))
    except (TypeError, ValueError):
        return None
