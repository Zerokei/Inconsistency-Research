"""Materialize every directed review item from the complete frozen detector output."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import subprocess

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "203-guarded-write-pair-volume"
ROOT = HERE.parents[1]
DETECT = HERE.parent / "202-intercontract-guarded-writes/detect.cjs"


def read(path):
    return json.loads(path.read_bytes())


def extract(batch):
    receipt = read(BASE / "receipts" / (batch["key"] + ".json"))
    assert receipt["status"] == "ok"
    if not any(c["pairs"] for c in receipt["contracts"]):
        return []
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for spec, origin in zip(batch["units"], batch["origins"], strict=True):
            raw = (ROOT / origin).read_bytes()
            assert sha256(raw).hexdigest() == spec["sha256"]
            (folder / spec["path"]).write_bytes(raw)
        (folder / "units.json").write_text(json.dumps(batch["units"]))
        raw = subprocess.check_output(["node", str(DETECT), str(folder)])
    assert sha256(raw).hexdigest() == receipt["output_sha256"]
    sources = {s["path"]: f for s, f in zip(batch["units"], batch["origins"], strict=True)}
    rows = []
    for contract in json.loads(raw):
        for rank, candidate in enumerate(contract["candidates"], 1):
            for direction in candidate["directions"]:
                locations = {k: [sources[u], line] for k, (u, line) in direction["locations"].items()}
                rows.append(dict(cases=batch["cases"], bundle=batch["key"], contract=contract["contract"],
                                 rank=rank, a=direction["a"], b=direction["b"],
                                 locations=locations, evidence=direction["evidence"]))
    return rows


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--out", type=Path, help="Write to a new path; default verifies frozen queue")
    args = cli.parse_args()
    manifest = read(BASE / "manifest.json")
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = [row for batch in pool.map(extract, manifest["bundles"]) for row in batch]
    assert len(rows) == read(BASE / "summary.json")["unique_inputs"]["directions"]
    if args.out:
        with args.out.open("x") as out:
            json.dump(rows, out, ensure_ascii=False, indent=2)
            out.write("\n")
    else:
        assert rows == read(HERE / "queue.json")


if __name__ == "__main__":
    main()
