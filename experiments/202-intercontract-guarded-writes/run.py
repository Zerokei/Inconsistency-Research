"""Replay the registered source snapshots without labels; evaluate only saved rankings."""
import argparse
import gzip
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def bundle(sample, folder):
    folder.mkdir()
    units = []
    for source in sample["sources"]:
        path = ROOT / source["path"]
        data = path.read_bytes()
        assert sha(data) == source["sha256"], path
        (folder / source["neutral"]).write_bytes(data)
        units.append(dict(path=source["neutral"], unit=source["path"].split("/buggy/")[1],
                          sha256=sha(data), target_scope=source["target_scope"]))
    (folder / "units.json").write_text(json.dumps(units))


def detect(folder):
    return subprocess.check_output(["node", str(HERE / "detect.cjs"), str(folder)])


def evaluate(manifest):
    baseline = ROOT / "experiments/176-common-write-pairs"
    reference = {i: (c, targets, refs) for i, c, targets, refs in read(baseline / "reference.json")}
    for sample in manifest["samples"]:
        case = sample["mechanism"]
        runtime, targets, refs = reference[case]
        contracts = read(HERE / "rankings" / (sample["sample"] + ".json"))
        contract, = [c for c in contracts if c["contract"] == runtime]
        ranks = {}
        for a in targets:
            matches = []
            for rank, candidate in enumerate(contract["candidates"], 1):
                for d in candidate["directions"]:
                    if d["a"].split("(")[0] != a or d["b"].split("(")[0] not in refs:
                        continue
                    if case == 7 and a == "mint" and d["a"] != "mint(uint256,address)":
                        continue
                    # Function names alone need not identify the GT's authorization predicate.
                    if any(target_evidence(case, e) for e in d["evidence"]):
                        matches.append(rank)
            ranks[a] = min(matches, default=None)
        print(case, ranks)
        yield {"mechanism": case, "ranks": ranks, "contracts": [
            {"name": c["contract"], "count": len(c["candidates"])} for c in contracts]}


def target_evidence(case, evidence):
    if case == 7:
        return (evidence.get("obligation") == "caller == receiver" and
                evidence["b"]["subject"] == "owner" and evidence["a"]["field"] == "orderbook" and
                evidence["b"]["keyPattern"] == ["holder", "entry.contract"])
    if case == 89:
        return evidence.get("kind") == "binding" and ".initposid==" in evidence["predicate"]
    if case == 171:
        return ".allowedvaults(vault)" in evidence.get("predicate", "")
    if case == 97:
        # The static field IDs are neutral unit and declaration offsets from the AST.
        token_pred = evidence.get("predicate", "")
        if not token_pred.endswith("(token)"):
            return False
        unit, pos = token_pred.split("/")[-1].split("(")[0].split(":")
        sample, = [s for s in read(HERE / "manifest.json")["samples"] if s["mechanism"] == case]
        source, = [s for s in sample["sources"] if s["neutral"] == unit]
        declaration = (ROOT / source["path"]).read_text()[int(pos):].split(";", 1)[0]
        return declaration.split()[-1] == "isStrategyToken"
    return False


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--rebuild", type=Path, help="write rankings into a new directory")
    cli.add_argument("--replay", action="store_true", help="regenerate all outputs in temporary storage")
    args = cli.parse_args()
    manifest = read(HERE / "manifest.json")
    assert sha(gzip.decompress((ROOT / manifest["registry_snapshot"]).read_bytes())) == manifest["registry_sha256"]
    for sample in manifest["samples"]:
        for source in sample["sources"]:
            assert sha((ROOT / source["path"]).read_bytes()) == source["sha256"]
    if args.rebuild:
        args.rebuild.mkdir(exist_ok=False)
    if args.rebuild or args.replay:
        with TemporaryDirectory() as tmp:
            for sample in manifest["samples"]:
                with TemporaryDirectory(dir=tmp) as parent:
                    folder = Path(parent) / "source"
                    bundle(sample, folder)
                    result = detect(folder)
                name = sample["sample"] + ".json"
                if args.rebuild:
                    (args.rebuild / name).write_bytes(result)
                if args.replay:
                    assert result == (HERE / "rankings" / name).read_bytes()
    if not args.rebuild:
        for path, digest in read(HERE / "lock.json").items():
            assert sha((ROOT / path).read_bytes()) == digest, path
        assert list(evaluate(manifest)) == read(HERE / "scores.json")


if __name__ == "__main__":
    main()
