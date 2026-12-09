"""Neutron highway routes, using Spansh's free neutron plotter (https://spansh.co.uk/plotter).

Sends only the route request (from, to, jump range, efficiency) to Spansh.
"""
from __future__ import annotations

import time
import urllib.error
from dataclasses import asdict, dataclass, field

from .riches import RouteError, SpanshClient

NEUTRON_URL = "https://spansh.co.uk/api/route"


@dataclass
class Waypoint:
    system: str
    jumps: int                 # jumps to get here from the previous waypoint
    distance_jumped: float
    distance_left: float
    neutron: bool
    done: bool = False


@dataclass
class NeutronRoute:
    source: str
    destination: str
    jump_range: float
    distance: float = 0.0
    total_jumps: int = 0
    waypoints: list = field(default_factory=list)
    error: str = ""

    @property
    def next_stop(self) -> Waypoint | None:
        return next((w for w in self.waypoints[1:] if not w.done), None)

    def arrived(self, system: str) -> bool:
        """You jumped somewhere: tick off that waypoint (and any before it)."""
        names = [w.system.lower() for w in self.waypoints]
        if (system or "").lower() not in names:
            return False
        i = names.index(system.lower())
        changed = False
        for w in self.waypoints[:i + 1]:
            if not w.done:
                w.done, changed = True, True
        return changed


def plan_neutron(source: str, destination: str, jump_range: float, efficiency: int = 60, overcharge: bool = False,
                 client: SpanshClient | None = None, wait: float = 120, poll_every: float = 2.0,
                 sleep=time.sleep) -> NeutronRoute:
    """Plot a neutron route (blocking: call it off the GUI thread). overcharge: the SCO frame shift drive's
    6x boost instead of the usual 4x."""
    route = NeutronRoute(source, destination, float(jump_range))
    if not (source and destination):
        route.error = "Type a start and a destination system."
        return route
    client = client or SpanshClient(timeout=30)
    body = {"from": source, "to": destination, "range": jump_range, "efficiency": int(efficiency),
            "supercharge_multiplier": 6 if overcharge else 4}
    try:
        job = client.submit(body, url=NEUTRON_URL, form=True)
        deadline = time.monotonic() + wait
        while True:
            data = client.results(job)
            if data is not None:
                break
            if time.monotonic() > deadline:
                route.error = "Spansh is still working on it. Try again in a minute."
                return route
            sleep(poll_every)
    except RouteError as e:
        route.error = f"Spansh: {e}"
        return route
    except urllib.error.HTTPError as e:
        route.error = f"Spansh said: HTTP {e.code}"
        return route
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        route.error = f"Couldn't reach Spansh ({getattr(e, 'reason', e)}). Check your internet."
        return route
    except ValueError:
        route.error = "Spansh sent back something unexpected."
        return route
    if str(data.get("status", "")).lower() == "error" or data.get("error"):
        route.error = f"Spansh: {data.get('error', 'the route failed')}"
        return route
    res = data.get("result") or {}
    route.distance = float(res.get("distance", 0) or 0)
    route.total_jumps = int(res.get("total_jumps", 0) or 0)
    for w in res.get("system_jumps") or []:
        route.waypoints.append(Waypoint(str(w.get("system", "?")), int(w.get("jumps", 0) or 0),
                                        float(w.get("distance_jumped", 0) or 0), float(w.get("distance_left", 0) or 0),
                                        bool(w.get("neutron_star"))))
    if route.waypoints:
        route.waypoints[0].done = True            # where you start
    else:
        route.error = "Spansh didn't return a route."
    return route


def to_dict(r: NeutronRoute) -> dict:
    return asdict(r)


def from_dict(d: dict) -> NeutronRoute | None:
    try:
        wps = [Waypoint(**w) for w in d.get("waypoints", [])]
        return NeutronRoute(d["source"], d["destination"], float(d["jump_range"]), float(d.get("distance", 0)),
                            int(d.get("total_jumps", 0)), wps, d.get("error", ""))
    except (KeyError, TypeError, ValueError):
        return None
