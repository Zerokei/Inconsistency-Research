"""Offline full-corpus selection and entry-set comparison. No model client."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "183-business-config-corpus"


def read(path):
    return json.loads(path.read_bytes())


def batch(start, end):
    output = subprocess.check_output(["node", "--max-old-space-size=4096", HERE / "front.cjs",
                                      str(start), str(end)])
    return json.loads(output)


def run(freeze):
    manifest = read(HERE / "manifest.json")
    for name in ("scope", "baseline"):
        assert hashlib.sha256((HERE / manifest[name]).read_bytes()).hexdigest() == manifest[name + "_sha256"]
    registry = gzip.decompress((HERE / manifest["registry_snapshot"]).read_bytes())
    assert hashlib.sha256(registry).hexdigest() == manifest["registry_sha256"]
    units = read(HERE / manifest["scope"])
    original = read(HERE / manifest["baseline"])
    previous = {row["key"] for row in original}
    assert len(previous) == len(original)
    rows = []
    done = 0
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {pool.submit(batch, i, min(i+4, len(units))):min(4,len(units)-i)
                   for i in range(0, len(units), 4)}
        for f in as_completed(futures):
            rows.extend(f.result())
            done += futures[f]
            print(f"{done}/{len(units)}", flush=True)
    rows.sort(key=lambda r:r["record"]["key"])
    records = [r["record"] for r in rows]
    packets = {r["record"]["key"]:r["packet"] for r in rows}
    current = set(packets)
    assert len(current) == len(records)
    dev_shas = {r["sha256"] for r in read(HERE.parent / "180-business-config-address/inputs.json")}
    development = {u["project"] for u in units if u["sha"] in dev_shas}
    projects = {u["project"] for u in units}

    def compare(group):
        a = {r["key"] for r in original if r["project"] in group}
        b = {r["key"] for r in records if r["project"] in group}
        return dict(projects=len(group), baseline=len(a), receiver=len(b), common=len(a & b),
                    added=len(b - a), baseline_only=len(a - b), union=len(a | b))

    delta = dict(all=compare(projects), development=compare(development),
                 remaining=compare(projects-development), added=sorted(current-previous),
                 baseline_only=sorted(previous-current), common=sorted(current & previous))
    for name, data in [("inventory.json",records), ("delta.json",delta), ("inputs.json.gz",packets)]:
        raw = (json.dumps(data,ensure_ascii=False,indent=2)+"\n").encode()
        if name.endswith(".gz"):
            raw = gzip.compress(raw,mtime=0)
        output = HERE / name
        if freeze and not output.exists():
            output.write_bytes(raw)
        assert output.read_bytes() == raw, name
    print(json.dumps(delta["all"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["freeze","verify"])
    run(parser.parse_args().action == "freeze")
