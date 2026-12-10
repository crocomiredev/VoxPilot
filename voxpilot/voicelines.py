"""VoxPilot's own spoken lines (station search, plotting a course, Road to Riches), editable in
Settings > Voice lines.

Each line has a key, the words it says by default (one is picked at random if there are several) and the
{placeholders} VoxPilot fills in, e.g. "Plotting a course to {system}, sir.". Your changes are saved in
settings["voice_lines"]:
    {"course.plotting": {"lines": ["Laying in a course for {system}."], "enabled": True}}
A key that isn't there uses the defaults. An empty list of lines, or enabled False, means silence.

These lines are always spoken in the role's free voice (never ElevenLabs), because they change every time.

trigger says what makes VoxPilot say the line:
    "voice"   only in answer to something you said
    "both"    after a voice command, or after you click a button (e.g. Plot course in the Station finder)
    "auto"    on its own, when something happens in the game (e.g. arriving at a Road to Riches stop)
Lines said after a click or a game event are skipped while settings["speak_unprompted"] is off.
"""
from __future__ import annotations

import string
from dataclasses import dataclass, field

TRIGGERS = {
    "voice": "After a voice command",
    "both": "After a voice command, or when you click a button",
    "auto": "On its own, when something happens in the game",
}


@dataclass(frozen=True)
class LineDef:
    key: str
    group: str
    label: str
    when: str                       # when it's said, in plain words
    trigger: str                    # voice | both | auto
    defaults: tuple[str, ...]
    fields: dict = field(default_factory=dict)   # placeholder -> example value (also used for previews)


GROUPS = ("Station search", "Plotting a course", "Road to Riches")

CATALOGUE: tuple[LineDef, ...] = (
    # ---- station search ------------------------------------------------------------------------
    LineDef("search.what", "Station search", "Asking what to look for",
            'You said "find the nearest…" and then stopped.', "voice",
            ("What should I look for, sir?", "Find what, sir?", "Go ahead, sir. What do you need?",
             "What are we looking for, sir?")),
    LineDef("search.no_item", "Station search", "Didn't catch an item",
            "You were asked what to look for, but VoxPilot still couldn't tell.", "voice",
            ("Sorry sir, I didn't catch an item. Try something like a 4A frame shift drive or a material trader.",)),
    LineDef("search.empty", "Station search", "Nothing to look for",
            "A search had no module, ship, commodity or service in it.", "voice",
            ("Sorry sir, what should I look for?",)),
    LineDef("search.searching", "Station search", "Searching",
            "Straight after you ask for a search, while it runs.", "voice",
            ("Searching, sir.", "One moment, sir.", "Checking now, sir.", "Looking that up, sir.")),
    LineDef("search.nearest", "Station search", "Nearest result",
            "The search found stations.", "voice",
            ("Nearest is {station} in {system}, {distance}.",),
            {"station": "Jameson Memorial", "system": "Shinrarta Dezhra", "distance": "12.4 light years away",
             "count": "8", "item": "a 4A frame shift drive"}),
    LineDef("search.more", "Station search", "How many results",
            'Added after "Nearest result" when there\'s more than one station.', "voice",
            ("I found {count} options.",),
            {"count": "8"}),
    LineDef("search.none", "Station search", "No results",
            "The search found no stations.", "voice",
            ("No stations with {item} nearby, sir.",),
            {"item": "a 4A frame shift drive"}),
    LineDef("search.offline", "Station search", "Galaxy database unreachable",
            "VoxPilot couldn't reach the galaxy database (no internet, or the site is down).", "voice",
            ("I couldn't reach the galaxy database, sir.",)),
    LineDef("search.nearest_plot", "Station search", "Nearest result, plotting",
            '"Take me to the nearest…": the search found a station and VoxPilot plots a course to it.', "voice",
            ("Nearest is {station} in {system}. Plotting a course, sir.",),
            {"station": "Jameson Memorial", "system": "Shinrarta Dezhra"}),
    LineDef("search.nothing_to_plot", "Station search", "No results to plot to",
            '"Plot a course to the nearest one" before any search.', "voice",
            ("There's nothing to plot a course to yet, sir. Ask me to find something first.",)),
    LineDef("search.only_n", "Station search", "Not that many results",
            '"Plot a course to the fifth one" when there are fewer results.', "voice",
            ("I only have {count} results, sir.",),
            {"count": "3"}),
    LineDef("search.not_found", "Station search", "Station not in the results",
            '"Plot a course to <name>" when that station isn\'t in the results.', "voice",
            ("I don't see {target} in the results, sir.",),
            {"target": "Jameson Memorial"}),
    # ---- plotting a course ---------------------------------------------------------------------
    LineDef("course.plotting", "Plotting a course", "Plotting a course",
            "VoxPilot opens the galaxy map and plots a route to a system.", "both",
            ("Plotting a course to {system}, sir.",),
            {"system": "Shinrarta Dezhra"}),
    LineDef("course.plotted", "Plotting a course", "Course plotted",
            "Elite has plotted the route.", "both",
            ("Course plotted. {jumps_text}.",),
            {"jumps": "3", "jumps_text": "3 jumps", "system": "Shinrarta Dezhra"}),
    LineDef("course.not_confirmed", "Plotting a course", "Route not confirmed",
            "No route turned up within 45 seconds (out of range, or the map didn't open).", "both",
            ("I couldn't confirm the route to {system}, sir.",),
            {"system": "Shinrarta Dezhra"}),
    LineDef("course.docked", "Plotting a course", "Already docked there",
            "You asked for a course to the station you're docked at.", "both",
            ("We're already docked at {station}, sir.",),
            {"station": "Jameson Memorial"}),
    LineDef("course.in_system", "Plotting a course", "Already in that system",
            "The station is in the system you're in, so VoxPilot opens the navigation panel instead.", "both",
            ("We're already in {system}, sir. {arrival}I've opened the navigation panel so you can select it.",),
            {"system": "Shinrarta Dezhra", "station": "Jameson Memorial", "light_seconds": "348",
             "arrival": "Jameson Memorial is 348 light seconds from the star. "}),
    # ---- road to riches ------------------------------------------------------------------------
    LineDef("riches.planning", "Road to Riches", "Planning a route",
            '"Plot a road to riches", while the route is planned.', "voice",
            ("Plotting a road to riches, sir. This can take a minute.",)),
    LineDef("riches.ready", "Road to Riches", "Route ready",
            "The route has been planned.", "voice",
            ("Route ready, sir. {systems} systems worth about {value}. First stop is {first}. "
             "Say next riches system when you're ready.",),
            {"systems": "12", "value": "84 million credits", "first": "Col 285 Sector AB-C d13-2"}),
    LineDef("riches.failed", "Road to Riches", "Route failed",
            "The route couldn't be planned.", "voice",
            ("I couldn't plot that route, sir. {error}",),
            {"error": "Spansh didn't answer."}),
    LineDef("riches.no_start", "Road to Riches", "Don't know where you are",
            "There's no start system (Elite hasn't been run, and none was typed).", "voice",
            ("I don't know where we are, sir. Start Elite, or type a start system.",)),
    LineDef("riches.no_route", "Road to Riches", "No route yet",
            '"Next riches system" before a route is planned.', "voice",
            ("There's no road to riches route yet, sir. Say plot a road to riches.",)),
    LineDef("riches.done", "Road to Riches", "Route finished",
            '"Next riches system" when every stop has been reached.', "voice",
            ("That's the whole route done, sir. Time to cash in.",)),
    LineDef("riches.next", "Road to Riches", "Plotting to the next stop",
            '"Next riches system": VoxPilot plots a course to it. (Clicking Plot on the Road to Riches page says '
            '"Plotting a course" instead.)', "voice",
            ("Plotting a course to {system}, sir. Stop {stop} of {stops}, {bodies} bodies worth about {value}.",),
            {"system": "Col 285 Sector AB-C d13-2", "stop": "3", "stops": "12", "bodies": "4",
             "value": "9 million credits"}),
    LineDef("riches.arrived", "Road to Riches", "Arrived at a stop",
            "You jump into a system on your route that has bodies worth scanning.", "auto",
            ("Road to riches stop {stop}, sir. {bodies_text} to {task}: {kinds}. Worth about {value}.",),
            {"stop": "3", "bodies": "4", "bodies_text": "4 bodies", "task": "map",
             "kinds": "earthlike body, water world", "value": "9 million credits"}),
)

BY_KEY = {d.key: d for d in CATALOGUE}


class _Keep(dict):
    """Leaves unknown {placeholders} as they are instead of failing."""
    def __missing__(self, k):
        return "{" + k + "}"


def fill(text: str, values: dict) -> str:
    """Put the values into a line's {placeholders}. A line with broken braces is said as typed."""
    try:
        out = string.Formatter().vformat(text, (), _Keep({k: "" if v is None else v for k, v in values.items()}))
    except (ValueError, IndexError, KeyError, AttributeError):
        out = text
    return " ".join(out.split())


def _saved(settings: dict, key: str) -> dict:
    return (settings.get("voice_lines") or {}).get(key) or {}


def lines(settings: dict, key: str) -> list[str]:
    """The lines a key can say (yours, or the defaults)."""
    s = _saved(settings, key)
    if "lines" in s:
        return [l for l in s["lines"] if l.strip()]
    return list(BY_KEY[key].defaults)


def is_custom(settings: dict, key: str) -> bool:
    return "lines" in _saved(settings, key)


def enabled(settings: dict, key: str) -> bool:
    return bool(_saved(settings, key).get("enabled", True))


def set_lines(settings: dict, key: str, new: list[str]):
    new = [l.strip() for l in new if l.strip()]
    vl = settings.setdefault("voice_lines", {})
    s = vl.setdefault(key, {})
    if new == list(BY_KEY[key].defaults):
        s.pop("lines", None)
    else:
        s["lines"] = new
    if not s:
        vl.pop(key, None)


def set_enabled(settings: dict, key: str, on: bool):
    vl = settings.setdefault("voice_lines", {})
    s = vl.setdefault(key, {})
    if on:
        s.pop("enabled", None)
    else:
        s["enabled"] = False
    if not s:
        vl.pop(key, None)


def reset(settings: dict, key: str):
    (settings.get("voice_lines") or {}).pop(key, None)


def allowed(settings: dict, key: str, voiced: bool = True) -> bool:
    """Should this line be said at all? voiced: the action came from something you said."""
    if not enabled(settings, key):
        return False
    return voiced or bool(settings.get("speak_unprompted", True))


def pick(settings: dict, picker, key: str, voiced: bool = True, **values) -> str | None:
    """The line to say for `key`, filled in, or None for silence. picker: a replies.ReplyPicker (avoids
    saying the same line twice in a row)."""
    if not allowed(settings, key, voiced):
        return None
    options = lines(settings, key)
    if not options:
        return None
    text = picker._choose("vl/" + key, options) if picker is not None else options[0]
    text = fill(text or "", values)
    return text or None


def example(key: str, text: str | None = None) -> str:
    """A line filled in with example values, for previews."""
    d = BY_KEY[key]
    return fill(text if text is not None else d.defaults[0], d.fields)


def search_summary(settings: dict, picker, res, voiced: bool = True) -> str | None:
    """What the crew says about station search results (the "search.*" lines)."""
    notes = " ".join(getattr(res.query, "notes", []) or [])
    if res.error:
        if "reach" in res.error:
            line = pick(settings, picker, "search.offline", voiced)
        else:
            line = res.error if allowed(settings, "search.offline", voiced) else None
    elif not res.stations:
        line = pick(settings, picker, "search.none", voiced, item=res.query.describe())
    else:
        s = res.stations[0]
        dist = "right here" if s.distance < 0.05 else f"{s.distance:.1f} light years away" if s.distance < 10 else \
            f"{s.distance:.0f} light years away"
        vals = dict(station=s.name, system=s.system, distance=dist, count=len(res.stations),
                    item=res.query.describe())
        line = pick(settings, picker, "search.nearest", voiced, **vals)
        if line and len(res.stations) > 1:
            more = pick(settings, picker, "search.more", voiced, **vals)
            if more:
                line = f"{line} {more}"
    if not line:
        return None
    return (notes + " " if notes else "") + line
