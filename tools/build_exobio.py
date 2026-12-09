"""Build voxpilot/exobio.json (exobiology species, payouts and clonal colony ranges).

Species names and Vista Genomics payouts are read (as data, nothing is run) from a checkout of the
EDMC-BioScan plugin's species tables (https://github.com/Silarn/EDMC-BioScan). Colony ranges are the
minimum distances between samples that the in-game Codex gives for each genus.

    git clone --depth 1 https://github.com/Silarn/EDMC-BioScan
    python tools/build_exobio.py EDMC-BioScan/src/bio_scan/bio_data/rulesets
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "voxpilot" / "exobio.json"

GENUS = {"shard": "Crystalline Shards", "brain_tree": "Brain Tree", "tubers": "Sinuous Tubers", "anemone": "Anemone"}

# minimum distance between samples of one species (metres), from the Codex
RANGE = {"Aleoida": 150, "Bacterium": 500, "Cactoida": 300, "Clypeus": 150, "Concha": 150, "Electricae": 1000,
         "Fonticulua": 500, "Frutexa": 150, "Fumerola": 100, "Fungoida": 300, "Osseus": 800, "Recepta": 150,
         "Stratum": 500, "Tubus": 800, "Tussock": 200,
         # the older (Horizons) types: 100 m
         "Anemone": 100, "Brain Tree": 100, "Crystalline Shards": 100, "Sinuous Tubers": 100, "Bark Mound": 100,
         "Amphora Plant": 100}


def build(src: Path) -> dict:
    species = {}
    for f in sorted(src.glob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, (ast.AnnAssign, ast.Assign)):
                tgt = node.target if isinstance(node, ast.AnnAssign) else node.targets[0]
                if getattr(tgt, "id", "") != "catalog":
                    continue
                for _gkey, entries in ast.literal_eval(node.value).items():
                    for skey, info in entries.items():
                        species[skey.lower()] = {"name": info["name"], "value": int(info["value"]),
                                                 "genus": GENUS.get(f.stem, f.stem.replace("_", " ").title())}
    return {"source": "species values: EDMC-BioScan tables; colony ranges: in-game Codex",
            "species": species, "range": RANGE}


if __name__ == "__main__":
    data = build(Path(sys.argv[1]))
    OUT.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(f"{len(data['species'])} species -> {OUT}")
