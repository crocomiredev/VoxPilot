"""Build voxpilot/exoenv.json (where each exobiology species grows: planet type, atmosphere, gravity,
temperature, pressure, volcanism), used to rank unlogged planets for a species.

The conditions are read (as data, nothing is run) from a checkout of the EDMC-BioScan plugin's rulesets
(https://github.com/Silarn/EDMC-BioScan), which collect the Elite community's (Canonn's) research.

    git clone --depth 1 https://github.com/Silarn/EDMC-BioScan
    python tools/build_exoenv.py EDMC-BioScan/src/bio_scan/bio_data/rulesets
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "voxpilot" / "exoenv.json"
PLACE_KEYS = ("regions", "region", "tuber", "guardian", "nebula", "bodies", "distance", "parent_star",
              "atmosphere_component")


def rulesets(src: Path) -> dict:
    cat = {}
    for f in sorted(src.glob("*.py")):
        for node in ast.parse(f.read_text(encoding="utf-8")).body:
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and getattr(node, "value", None) is not None:
                tgt = node.targets[0] if isinstance(node, ast.Assign) else node.target
                if getattr(tgt, "id", "") == "catalog":
                    for _genus, species in ast.literal_eval(node.value).items():
                        for s in species.values():
                            cat[s["name"]] = s["rulesets"]
    return cat


def environment(r: dict) -> dict:
    e = {}
    if "atmosphere" in r:
        e["atm"] = sorted(set(r["atmosphere"]))
    if "body_type" in r:
        e["body"] = sorted(set(r["body_type"]))
    for k, short in (("gravity", "g"), ("temperature", "t"), ("pressure", "p")):
        lo, hi = r.get("min_" + k), r.get("max_" + k)
        if lo is not None or hi is not None:
            e[short] = [lo, hi]
    if "volcanism" in r:
        v = r["volcanism"]
        e["volc"] = v if isinstance(v, str) else sorted(set(v))
    if "star" in r:
        e["star"] = sorted({s if isinstance(s, str) else s[0] for s in r["star"]})
    also = [k for k in PLACE_KEYS if k in r]
    if also:
        e["also"] = also
    return e


def main(src: Path):
    out = {name: [environment(r) for r in rs] for name, rs in sorted(rulesets(src).items())}
    OUT.write_text(json.dumps({
        "source": "Species environments as researched by the Elite community (Canonn, compiled in the EDMC-BioScan "
                  "rulesets). Planet types, atmospheres, gravity (g), temperature (K), pressure (atm) and "
                  "volcanism each species has been found with.",
        "species": out}, separators=(",", ":")), encoding="utf-8")
    print(f"{len(out)} species -> {OUT}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
