"""Where each exobiology species grows: the planet types, atmospheres, gravity, temperature, pressure and
volcanism it has been found with (exoenv.json, from the Elite community's research). Used to rank planets
nobody has logged yet by how likely they are to hold a species.

All local: works on the body rows a Spansh search returns (or anything with the same fields)."""
from __future__ import annotations

import json
import re
from pathlib import Path

_ENV = None

# Spansh's atmosphere names for the atmosphere keys in exoenv.json
SPANSH_ATM = {
    "CarbonDioxide": "Thin Carbon dioxide", "CarbonDioxideRich": "Thin Carbon dioxide-rich",
    "Ammonia": "Thin Ammonia", "Water": "Thin Water", "WaterRich": "Thin Water-rich", "Argon": "Thin Argon",
    "ArgonRich": "Thin Argon-rich", "SulphurDioxide": "Thin Sulphur dioxide", "Methane": "Thin Methane",
    "MethaneRich": "Thin Methane-rich", "Oxygen": "Thin Oxygen", "Nitrogen": "Thin Nitrogen", "Neon": "Thin Neon",
    "NeonRich": "Thin Neon-rich", "Helium": "Thin Helium", "None": "No atmosphere",
}
NICE_BODY = {"rocky": "rocky", "highmetalcontent": "high metal content", "icy": "icy", "rockyice": "rocky ice",
             "metalrich": "metal-rich"}


def data() -> dict:
    global _ENV
    if _ENV is None:
        _ENV = json.loads(Path(__file__).with_name("exoenv.json").read_text(encoding="utf-8"))["species"]
    return _ENV


def environments(species: str) -> list[dict]:
    d = data()
    return d.get(species) or next((v for k, v in d.items() if k.lower() == str(species).lower()), [])


def _key(s) -> str:
    """'Thin Carbon dioxide-rich atmosphere' / 'CarbonDioxideRich' -> 'carbondioxiderich'."""
    s = str(s or "").lower()
    s = re.sub(r"\b(thin|thick|hot|atmosphere)\b", "", s)
    return re.sub(r"[^a-z]", "", s) or "none"


def _body_key(s) -> str:
    """'High metal content world' / 'High metal content body' -> 'highmetalcontent'."""
    return re.sub(r"[^a-z]", "", re.sub(r"\b(body|world)\b", "", str(s or "").lower()))


def _num(row, *names):
    for n in names:
        v = row.get(n)
        if v is not None:
            try:
                return float(v)
            except (TypeError, ValueError):
                pass
    return None


def _volc_ok(rule, volc: str) -> bool:
    v = volc.lower().strip()
    none = not v or v.startswith("no volcanism") or v == "none"
    if rule == "None":
        return none
    if rule == "Any":
        return not none
    if none:
        return False
    for want in (rule if isinstance(rule, list) else [rule]):
        w = str(want).lower()
        if w.startswith("="):
            if re.sub(r"^(minor|major)\s+", "", v) == w[1:]:
                return True
        elif w in v:
            return True
    return False


def _fmt_range(r, unit, nd=0) -> str:
    lo, hi = r
    f = (lambda x: f"{x:.{nd}f}")
    if lo is not None and hi is not None:
        return f"{f(lo)}–{f(hi)}{unit}"
    return f"over {f(lo)}{unit}" if lo is not None else f"under {f(hi)}{unit}"


def check(row: dict, env: dict) -> tuple[int, list[str], list[str]]:
    """How a planet compares with one environment: (conditions met, the ones it fails (as text), the ones its data
    can't tell)."""
    met, fail, unknown = 0, [], []
    if "atm" in env:
        atm = row.get("atmosphere", row.get("atmosphere_type"))
        if atm is None:
            unknown.append("atmosphere")
        elif _key(atm) in {_key(a) for a in env["atm"]}:
            met += 1
        else:
            fail.append(f"atmosphere ({', '.join(SPANSH_ATM.get(a, a).replace('Thin ', '') for a in env['atm'])})")
    if "body" in env:
        sub = row.get("subtype", row.get("sub_type"))
        if not sub:
            unknown.append("planet type")
        elif _body_key(sub) in {_body_key(b) for b in env["body"]}:
            met += 1
        else:
            fail.append("planet type (" + ", ".join(NICE_BODY.get(_body_key(b), b) for b in env["body"]) + ")")
    for key, names, label, unit, nd in (("g", ("gravity", "surface_gravity"), "gravity", " g", 2),
                                        ("t", ("surface_temperature", "surfaceTemperature", "temperature"),
                                         "temperature", " K", 0),
                                        ("p", ("surface_pressure", "surfacePressure", "pressure"), "pressure",
                                         " atm", 3)):
        if key not in env:
            continue
        v = _num(row, *names)
        lo, hi = env[key]
        if v is None:
            unknown.append(label)
        elif (lo is None or v >= lo) and (hi is None or v <= hi):
            met += 1
        else:
            fail.append(f"{label} {v:.{nd}f}{unit} (needs {_fmt_range(env[key], unit, nd)})")
    if "volc" in env:
        volc = row.get("volcanism_type", row.get("volcanism"))
        if volc is None:
            unknown.append("volcanism")
        elif _volc_ok(env["volc"], str(volc)):
            met += 1
        else:
            want = env["volc"]
            fail.append("volcanism (" + ("none" if want == "None" else "any" if want == "Any" else
                                         ", ".join(str(w).lstrip("=") for w in want)) + ")")
    return met, fail, unknown


def best_match(row: dict, species: str) -> tuple[int, list[str], dict] | None:
    """The species' environment this planet comes closest to: (conditions failed, what fails, environment).
    None if there's no environment data for the species."""
    best = None
    for env in environments(species):
        met, fail, _unknown = check(row, env)
        key = (len(fail), -met)
        if best is None or key < best[0]:
            best = (key, fail, env)
    if best is None:
        return None
    return best[0][0], best[1], best[2]


def describe(species: str) -> str:
    """One line on where the species grows (its first environment, plus a count of the others)."""
    envs = environments(species)
    if not envs:
        return ""
    e = envs[0]
    bits = []
    if "body" in e:
        bits.append("/".join(NICE_BODY.get(_body_key(b), b) for b in e["body"]) + " planets")
    if "atm" in e:
        bits.append("thin " + "/".join(SPANSH_ATM.get(a, a).replace("Thin ", "") for a in e["atm"]) + " atmosphere")
    if "t" in e:
        bits.append(_fmt_range(e["t"], " K"))
    if "g" in e:
        bits.append(_fmt_range(e["g"], " g", 2))
    if e.get("volc") == "None":
        bits.append("no volcanism")
    elif e.get("volc") == "Any":
        bits.append("any volcanism")
    elif "volc" in e:
        bits.append(", ".join(str(w).lstrip("=") for w in e["volc"]) + " volcanism")
    more = f" (or {len(envs) - 1} other environment{'s' if len(envs) > 2 else ''})" if len(envs) > 1 else ""
    return ", ".join(bits) + more


def spansh_atmospheres(species: str) -> list[str]:
    """Spansh atmosphere names covering every environment of the species ([] if any environment allows any)."""
    out = set()
    for e in environments(species):
        if "atm" not in e:
            return []
        out |= {SPANSH_ATM.get(a, a) for a in e["atm"]}
    return sorted(out)


SPANSH_BODY = {"rocky": "Rocky body", "highmetalcontent": "High metal content world", "icy": "Icy body",
               "rockyice": "Rocky Ice world", "metalrich": "Metal-rich body"}


def spansh_filters(species: str) -> list[dict]:
    """Spansh body-search filters for each of the species' environments (planet types, atmospheres, gravity,
    surface temperature; no-volcanism where it needs none). Pressure and the volcanism types are checked
    locally (best_match). Environments that ask for the same filters are only listed once."""
    out = []
    for e in environments(species):
        f = {}
        if "body" in e:
            f["subtype"] = {"value": sorted({SPANSH_BODY.get(_body_key(b), b) for b in e["body"]})}
        if "atm" in e:
            f["atmosphere"] = {"value": sorted({SPANSH_ATM.get(a, a) for a in e["atm"]})}
        for k, name in (("g", "gravity"), ("t", "surface_temperature")):
            if k in e:
                lo, hi = e[k]
                rng = {}
                if lo is not None:
                    rng["min"] = str(lo)
                if hi is not None:
                    rng["max"] = str(hi)
                f[name] = rng
        if e.get("volc") == "None":
            f["volcanism_type"] = {"value": ["No volcanism"]}
        if f and f not in out:
            out.append(f)
    return out


def needs_place(species: str) -> bool:
    """True when every environment also depends on where in the galaxy the planet is (region, nebula, Guardian
    ruins, ...): environment alone can't place it."""
    envs = environments(species)
    return bool(envs) and all(e.get("also") for e in envs)
