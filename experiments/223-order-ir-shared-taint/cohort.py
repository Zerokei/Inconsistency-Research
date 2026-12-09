"""Freeze only entry identities from the archived order census and its predefined controls."""
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.append(str(HERE.parent / "221-debit-taint"))
from prepare_batch import read, encode, digest, bind, require_scope_coverage, PREVIOUS

OLD = HERE.parent / "70-delegated-payer-census"
DEBIT = HERE.parent / "222-debit-taint-handoff"


def order_cohort():
    inv = read(PREVIOUS / "inventory.json")
    catalog = read(PREVIOUS / "static.json")["catalog"]
    scope = read(HERE.parent / "220-direct-debit/manifest.json")
    registry = gzip.decompress((HERE.parent / "220-direct-debit" / scope["registry"]).read_bytes())
    bind(digest(registry) == scope["registry_sha256"], "registry bytes")
    registered = {f["path"]: f for c in json.loads(registry)["cases"] for f in c["source_files"]}
    rows = {(v["source"], v["line"]): k for k, v in inv.items() if v["family"] == "order"}
    for c in read(OLD / "oracle.json")["controls"]:
        rows.setdefault((c["source"]["sha256"], c["entry"]["definition_line"]), None)
    result = []
    for (h, line), key in sorted(rows.items()):
        cat = catalog[h]
        path = cat["path"]
        raw = (ROOT / path).read_bytes()
        bind(path.startswith("datasets/test_cases/") and digest(raw) == h == registered[path]["sha256"], "source identity")
        spec = require_scope_coverage(raw, registered[path].get("target_scope")) or {}
        f, = (f for f in cat["functions"] if f["line"] == line and f["name"])
        bind(not any(s["start_line"] <= line <= s["end_line"] or f["contract"] in s["contracts"]
                     for s in spec.get("dependency_only_sections", [])), "dependency-only entry")
        result.append(dict(sha256=h, source=path, case_id=path.split("/")[2], line=line,
                           host=f["contract"], function=f["name"], prior_task=key))
    return result


def freeze(path, raw):
    if not path.exists():
        with path.open("xb") as stream:
            stream.write(raw)
    bind(path.read_bytes() == raw, "Frozen data changed: " + str(path))


if __name__ == "__main__":
    freeze(HERE / "order-cohort.json", encode(order_cohort()))
