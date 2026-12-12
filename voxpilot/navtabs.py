"""The pages VoxPilot can show and which of them get a tab in the nav bar (no tkinter here)."""

PAGES = [("home", "HOME"), ("board", "CREW BOARD"), ("finder", "STATIONS"), ("voice", "VOICE"),
         ("riches", "ROAD TO RICHES"), ("hud", "HUD COLOUR"), ("loadout", "LOADOUT"), ("materials", "MATERIALS"),
         ("mining", "MINING"), ("trade", "TRADE"), ("earnings", "EARNINGS"), ("carrier", "CARRIER"),
         ("colony", "COLONISATION"), ("exobio", "EXOBIOLOGY"), ("aliens", "ALIENS"), ("combat", "COMBAT"),
         ("exploration", "EXPLORATION"),
         ("settings", "SETTINGS")]
NAV_TABS = [("home", "HOME"), ("voice", "VOICE"), ("board", "CREW BOARD"), ("finder", "STATIONS"),
            ("settings", "SETTINGS")]
DEFAULT_NAV = [n for n, _l in NAV_TABS]
MAX_NAV = 9                     # Ctrl+1 … Ctrl+9


def nav_tabs(names) -> list[tuple]:
    """The nav bar's tabs, from the names saved in settings ("nav_tabs"), in that order. Unknown names and
    repeats are dropped, at most MAX_NAV, and SETTINGS is always there (so the bar can always be changed back)."""
    labels = dict(PAGES)
    out = []
    for n in (names if isinstance(names, list) else DEFAULT_NAV):
        if n in labels and n not in out:
            out.append(n)
    out = out[:MAX_NAV]
    if "settings" not in out:
        out = out[:MAX_NAV - 1] + ["settings"]
    return [(n, labels[n]) for n in out]
