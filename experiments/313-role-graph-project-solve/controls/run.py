"""Rebuild the separate fixed-version and registered-component checks."""
import gzip
import json
from pathlib import Path
import subprocess
import sys

D = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(D))
from corpus import read, save
from run import CACHE, NODE
from solve import solve_build

for spec in read(D / "controls/inputs.json"):
    key = spec["key"]
    raw = subprocess.check_output([NODE, D / "controls/components.cjs", key, CACHE])
    build = json.loads(gzip.decompress(raw))
    out = solve_build(build, build["compiler"], [key, 1])
    save(D / "controls" / (key + ".json.gz"), {
        **{k:build[k] for k in ("input_sha256", "compiler", "objects")}, **out})
    print(key, len(out["groups"][0]["entries"]), "entries")
