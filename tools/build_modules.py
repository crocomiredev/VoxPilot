"""Rebuild voxpilot/modules.json: every ship module in Elite, from EDCD's FDevIDs list (the names Spansh and
other Elite tools use), with the sizes, grades and mounts each one comes in. The station finder and its autofill
read it, so new modules (like the SCO frame shift drives) only need this run again:

    python tools/build_modules.py                  # downloads EDCD/FDevIDs outfitting.csv
    python tools/build_modules.py outfitting.csv   # or from a file you have
"""
from __future__ import annotations

import csv
import io
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "voxpilot" / "modules.json"
URL = "https://raw.githubusercontent.com/EDCD/FDevIDs/master/outfitting.csv"
CORE = ("Int_Powerplant", "Int_PowerDistributor", "Int_Engine", "Int_MkIIAgileBoost_Engine", "Int_Hyperdrive",
        "Int_LifeSupport", "Int_Sensors", "Int_FuelTank", "Int_GuardianPowerplant")
GRADES = "ABCDEFGHI"


def kind_of(row: dict) -> str:
    sym, cat = row["symbol"], row["category"]
    if "_Armour_" in sym:
        return "armour"
    if sym.startswith("Hpt_"):
        return "utility" if row["class"] == "0" else "weapon"
    if sym.startswith(CORE) or cat == "standard":
        return "core"
    return "optional"


def build(text: str, source: str) -> dict:
    mods: dict = {}
    for r in csv.DictReader(io.StringIO(text)):
        if r.get("entitlement") == "removed" or not r.get("name"):
            continue
        k = kind_of(r)
        m = mods.setdefault(r["name"], {"name": r["name"], "kind": k, "symbol": r["symbol"], "sizes": {},
                                        "ships": []})
        mount = r.get("mount") or ""
        grades = m["sizes"].setdefault(r["class"], {}).setdefault(mount, "")
        if r["rating"] and r["rating"] not in grades:
            m["sizes"][r["class"]][mount] = "".join(sorted(grades + r["rating"], key=GRADES.index))
        if k == "armour" and r.get("ship") and r["ship"] not in m["ships"]:
            m["ships"].append(r["ship"])
    for m in mods.values():
        m["sizes"] = dict(sorted(m["sizes"].items(), key=lambda kv: int(kv[0])))
        if not m["ships"]:
            del m["ships"]
    return {"source": source, "built": time.strftime("%Y-%m-%d"),
            "modules": sorted(mods.values(), key=lambda m: (m["kind"], m["name"]))}


def main(argv: list[str]) -> int:
    if argv:
        text, source = Path(argv[0]).read_text(encoding="utf-8"), f"EDCD/FDevIDs ({Path(argv[0]).name})"
    else:
        req = urllib.request.Request(URL, headers={"User-Agent": "VoxPilot build_modules"})
        text, source = urllib.request.urlopen(req, timeout=30).read().decode("utf-8"), "EDCD/FDevIDs master"
    data = build(text, source)
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(data['modules'])} modules -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
