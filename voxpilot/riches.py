"""Road to Riches: an exploration route of nearby systems with valuable bodies to scan and map.

Planned by Spansh (https://spansh.co.uk/riches), the free route planner most Elite tools use:
VoxPilot sends your start system, jump range and preferences, waits for the plan, then shows the
systems and bodies with their values. Progress (systems reached, bodies scanned and mapped) comes
from Elite's journal on this PC. Nothing but the route request is sent anywhere.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field

ROUTE_URL = "https://spansh.co.uk/api/riches/route"
RESULTS_URL = "https://spansh.co.uk/api/results/{job}"
USER_AGENT = "VoxPilot (Elite voice commands; https://github.com/matthewbrightdev-source/VoxPilot)"


@dataclass
class Settings:
    start: str = ""                 # start system (blank = where you are)
    finish: str = ""                # optional destination system
    jump_range: float = 30.0        # light years (from your loadout when known)
    radius: float = 25.0            # how far from the straight line to look, ly
    max_systems: int = 25
    max_arrival: int = 50000        # max distance from the arrival star, ls (keeps it practical)
    min_value: int = 300000         # only bodies worth at least this many credits
    use_mapping: bool = True        # value bodies by detailed surface scanning (much more money)
    loop: bool = True               # come back to the start
    avoid_thargoids: bool = True

    def body(self) -> dict:
        b = {"from": self.start, "range": round(float(self.jump_range), 2), "radius": round(float(self.radius), 1),
             "max_results": int(self.max_systems), "max_distance": int(self.max_arrival),
             "min_value": int(self.min_value), "use_mapping_value": 1 if self.use_mapping else 0,
             "avoid_thargoids": 1 if self.avoid_thargoids else 0, "loop": 1 if (self.loop and not self.finish) else 0}
        if self.finish:
            b["to"] = self.finish
        return b


@dataclass
class Body:
    name: str
    kind: str                       # e.g. "Earth-like world", "Water world"
    arrival: float                  # ls from the arrival star
    scan_value: int
    map_value: int
    terraformable: bool = False
    scanned: bool = False
    mapped: bool = False

    @property
    def short(self) -> str:
        return self.name


@dataclass
class System:
    name: str
    jumps: int
    coords: tuple | None
    bodies: list = field(default_factory=list)
    visited: bool = False

    def value(self, mapping: bool = True) -> int:
        return sum(b.map_value if mapping else b.scan_value for b in self.bodies)


@dataclass
class Route:
    settings: Settings
    systems: list
    error: str = ""
    planned_at: float = 0.0

    @property
    def total_value(self) -> int:
        return sum(s.value(self.settings.use_mapping) for s in self.systems)

    @property
    def total_jumps(self) -> int:
        return sum(int(s.jumps or 0) for s in self.systems)

    def next_system(self) -> System | None:
        """The first stop you haven't reached yet (skips the start)."""
        for s in self.systems:
            if not s.visited and s.bodies:
                return s
        return next((s for s in self.systems if not s.visited), None)

    def mark_arrived(self, system: str) -> bool:
        """You arrived in a system: that one and every stop before it count as reached."""
        idx = next((i for i, s in enumerate(self.systems) if s.name.lower() == (system or "").lower()), None)
        if idx is None:
            return False
        changed = False
        for s in self.systems[:idx + 1]:
            if not s.visited:
                s.visited = changed = True
        return changed

    def mark_body(self, body: str, mapped: bool) -> bool:
        for s in self.systems:
            for b in s.bodies:
                if b.name.lower() == (body or "").lower():
                    if mapped and not b.mapped:
                        b.mapped = b.scanned = True
                        return True
                    if not mapped and not b.scanned:
                        b.scanned = True
                        return True
        return False


# ---- Spansh -----------------------------------------------------------------------------
class SpanshClient:
    """Keeps Spansh's session cookie between the route request and fetching the results."""

    def __init__(self, timeout: float = 20):
        self.timeout = timeout
        self.cookies: dict = {}

    def _open(self, req):
        req.add_header("User-Agent", USER_AGENT)
        req.add_header("Accept", "application/json")
        if self.cookies:
            req.add_header("Cookie", "; ".join(f"{k}={v}" for k, v in self.cookies.items()))
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            for raw in r.headers.get_all("Set-Cookie") or []:
                name, _, rest = raw.partition("=")
                if name.strip() and rest:
                    self.cookies[name.strip()] = rest.split(";", 1)[0]
            return r.status, json.loads(r.read().decode("utf-8") or "{}")

    def _post_form(self, url: str, body: dict):
        form = urllib.parse.urlencode({k: v for k, v in body.items()}).encode()
        req = urllib.request.Request(url, data=form, method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        try:
            return self._open(req)
        except urllib.error.HTTPError as e:
            if e.code == 400:                     # Spansh explains: {"error": "Could not find station"}
                try:
                    msg = json.loads(e.read().decode("utf-8") or "{}").get("error")
                except (ValueError, OSError):
                    msg = None
                if msg:
                    raise RouteError(str(msg)) from None
            raise

    def submit(self, body: dict, url: str | None = None, form: bool = False) -> str:
        """Ask Spansh to plan the route. Returns the job id. form=True sends form fields (as Spansh's own
        pages do) straight away."""
        url = url or ROUTE_URL
        if form:
            _code, data = self._post_form(url, body)
        else:
            req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                         headers={"Content-Type": "application/json"})
            try:
                _code, data = self._open(req)
            except urllib.error.HTTPError as e:
                if e.code not in (400, 415, 422):
                    raise
                # some Spansh versions take form fields (as its web page sends) instead of JSON
                _code, data = self._post_form(url, body)
        if data.get("error"):
            raise RouteError(str(data["error"]))
        job = data.get("job")
        if not job:
            raise RouteError("Spansh didn't accept the route request.")
        return str(job)

    def results(self, job: str) -> dict | None:
        """The finished plan, or None while Spansh is still working on it."""
        req = urllib.request.Request(RESULTS_URL.format(job=urllib.parse.quote(job)))
        code, data = self._open(req)
        if data.get("error"):
            raise RouteError(str(data["error"]))
        if code == 202 or str(data.get("status", "")).lower() in ("queued", "running", "pending") or \
                str(data.get("state", "")).lower() in ("unstarted", "started"):
            return None
        return data


class RouteError(Exception):
    pass


def parse_result(data: dict) -> list:
    systems = []
    for s in data.get("result") or []:
        coords = (s.get("x"), s.get("y"), s.get("z")) if s.get("x") is not None else None
        bodies = []
        for b in s.get("bodies") or []:
            bodies.append(Body(name=str(b.get("name", "?")), kind=str(b.get("subtype") or b.get("type") or "Body"),
                               arrival=float(b.get("distance_to_arrival") or 0),
                               scan_value=int(b.get("estimated_scan_value") or 0),
                               map_value=int(b.get("estimated_mapping_value") or 0),
                               terraformable=bool(b.get("is_terraformable"))))
        bodies.sort(key=lambda b: b.arrival)
        systems.append(System(name=str(s.get("name", "?")), jumps=int(s.get("jumps") or 0), coords=coords,
                              bodies=bodies))
    return systems


def plan(settings: Settings, client: SpanshClient | None = None, wait: float = 180, poll_every: float = 2.0,
         sleep=time.sleep, progress=None) -> Route:
    """Plan a Road to Riches route (blocking: call it off the GUI thread)."""
    if not settings.start:
        return Route(settings, [], "No start system. Start Elite, or type one in.")
    client = client or SpanshClient()
    try:
        job = client.submit(settings.body())
        deadline = time.monotonic() + wait
        while True:
            data = client.results(job)
            if data is not None:
                break
            if time.monotonic() > deadline:
                return Route(settings, [], "Spansh is taking too long. Try again in a minute.")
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
    systems = parse_result(data)
    if not systems:
        return Route(settings, [], "No route found. Try a bigger radius or a lower minimum value.")
    if systems and systems[0].name.lower() == settings.start.lower():
        systems[0].visited = True           # that's where you are
    return Route(settings, systems, "", time.time())


def credits(n: int) -> str:
    if n >= 1_000_000_000:
        return f"{n / 1e9:.2f} bn"
    if n >= 1_000_000:
        return f"{n / 1e6:.1f} m"
    if n >= 1000:
        return f"{n / 1e3:.0f} k"
    return str(n)


def spoken_credits(n: int) -> str:
    if n >= 1_000_000_000:
        return f"{n / 1e9:.1f} billion credits"
    if n >= 1_000_000:
        return f"{n / 1e6:.0f} million credits"
    return f"{n:,} credits"


# ---- saving the route between sessions ----------------------------------------------------
def to_dict(r: Route) -> dict:
    return {"settings": asdict(r.settings), "systems": [asdict(s) for s in r.systems], "error": r.error,
            "planned_at": r.planned_at}


def from_dict(d: dict) -> Route | None:
    try:
        st = Settings(**{k: v for k, v in (d.get("settings") or {}).items() if k in Settings.__dataclass_fields__})
        systems = []
        for s in d.get("systems") or []:
            bodies = [Body(**{k: v for k, v in b.items() if k in Body.__dataclass_fields__}) for b in s.get("bodies", [])]
            coords = tuple(s["coords"]) if s.get("coords") else None
            systems.append(System(name=s["name"], jumps=int(s.get("jumps") or 0), coords=coords, bodies=bodies,
                                  visited=bool(s.get("visited"))))
        return Route(st, systems, d.get("error", ""), float(d.get("planned_at") or 0))
    except (KeyError, TypeError, ValueError):
        return None
