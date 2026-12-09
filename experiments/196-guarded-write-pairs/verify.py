"""Verify frozen inputs and outputs, then score directed pairs against the existing reference."""
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = ROOT / "experiments/176-common-write-pairs"


def read(path):
    return json.loads(path.read_bytes())


def score():
    manifest = read(HERE / "manifest.json")
    registry = gzip.decompress((ROOT / manifest["registry_snapshot"]).read_bytes())
    assert hashlib.sha256(registry).hexdigest() == manifest["registry_sha256"]
    for path, digest in manifest["files"].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest, path
    refs = {case: (contract, targets, witnesses) for case, contract, targets, witnesses
            in read(BASE / "reference.json")}
    for sample in manifest["samples"]:
        case = sample["mechanism"]
        name, targets, witnesses = refs[case]
        contracts = read(HERE / "rankings" / (sample["sample"] + ".json"))
        contract, = [c for c in contracts if c["contract"] == name]
        matches = {}
        for target in targets:
            positions = []
            for rank, row in enumerate(contract["ranked"], 1):
                for direction in row["directions"]:
                    sig = direction["a"]
                    if sig.split("(")[0] != target or direction["b"].split("(")[0] not in witnesses:
                        continue
                    if case == 7 and target == "mint" and sig != "mint(uint256,address)":
                        continue
                    positions.append(rank)
            matches[target] = min(positions, default=None)
        print(case, matches)
        assert matches == sample["expected_ranks"]


if __name__ == "__main__":
    score()
