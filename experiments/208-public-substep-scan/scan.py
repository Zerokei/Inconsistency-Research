"""Select all registered production declarations and enumerate public substeps offline."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "misc/dataset-workbench"))
from source_target_scope import require_scope_coverage

NON_PRODUCTION = {"reconstructed", "public-reproduction"}


def inventory(registry, case_id=None):
    cases, omitted = [], []
    for case in registry["cases"]:
        directory = Path(case["directory"])
        if directory.parent != Path("datasets/test_cases") or (case_id and case["case_id"] != case_id):
            continue
        files = []
        for record in case["source_files"]:
            path = Path(record["path"])
            base = (ROOT / directory / "buggy").resolve()
            if not (ROOT / path).resolve().is_relative_to(base):
                raise ValueError(f"Source outside case: {path}")
            raw = (ROOT / path).read_bytes()
            if sha256(raw).hexdigest() != record["sha256"]:
                raise ValueError(f"Source hash differs: {path}")
            flags = sorted(NON_PRODUCTION.intersection(record.get("source_flags", [])))
            if flags:
                omitted.append({"path": str(path), "reason": flags})
                continue
            scope = require_scope_coverage(raw, record.get("target_scope"))
            files.append({"path": str(path), "sha256": record["sha256"], "target_scope": scope})
        cases.append({"case_id": case["case_id"], "project": case["project"], "source_files": files})
    if case_id and not cases:
        raise ValueError(f"Unknown included case: {case_id}")
    return cases, omitted


def scan_batch(cases):
    proc = subprocess.run(["node", str(HERE / "scan.cjs")], input=json.dumps(cases),
                          text=True, stdout=subprocess.PIPE, check=True)
    results = json.loads(proc.stdout)
    for case, result in zip(cases, results, strict=True):
        if (result["case_id"], result["project"]) != (case["case_id"], case["project"]):
            raise ValueError(f"Unexpected scan result for {case['case_id']}")
        expected = Counter(record["path"] for record in case["source_files"])
        accounted = Counter(unit["path"] for unit in result["units"])
        accounted.update(item["path"] for item in result["unresolved"])
        if accounted != expected:
            raise ValueError(f"Incomplete source inventory for {case['case_id']}")
    return results


def summarize(results):
    queues = {"typed": {}, "syntax": {}}
    for case in results:
        for unit in case["units"]:
            for contract in unit["contracts"]:
                for fn in contract["candidates"]:
                    identity = ["substep", case["project"], [contract["name"], fn["body_sha256"]]]
                    key = sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()[:20]
                    row = queues[unit["mode"]].setdefault(key, {
                        "family": "substep", "project": case["project"], "source": unit["sha256"],
                        "contract": contract["name"], "line": fn["line"], "name": fn["name"],
                        "refs": [], "occurrences": []})
                    row["occurrences"].append({"case_id": case["case_id"], "path": unit["path"],
                                               "line": fn["line"], "parents": fn["parents"]})
                    for parent in fn["parents"]:
                        ref = [unit["sha256"], parent["line"]]
                        if ref not in row["refs"]:
                            row["refs"].append(ref)
    return queues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=ROOT/"datasets/manifest.json")
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    parser.add_argument("--case", help="Optionally restrict a diagnostic run to one included case")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("output directory already exists")
    raw = args.registry.read_bytes()
    if args.registry.suffix == ".gz":
        raw = gzip.decompress(raw)
    registry = json.loads(raw)
    cases, omitted = inventory(registry, args.case)
    # Release solc-js caches between batches to bound memory on a full corpus.
    batches = [cases[i:i+4] for i in range(0,len(cases),4)]
    results = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for batch in pool.map(scan_batch, batches):
            results.extend(batch)
    queues = summarize(results)
    manifest = {"registry_version": registry["registry_version"], "registry_sha256": sha256(raw).hexdigest(),
                "case_filter": args.case, "cases": cases, "omitted": omitted,
                "selection": "Registered test_cases production sources; all contract declarations outside dependency-only sections.",
                "question": "Which distinct mutable public entries are reachable from another such entry in the same declaration?",
                "evaluation": "Typed declaration edges use the experiment 67 predicate; syntax-only hypotheses are separate.",
                "budget": "Local static analysis; zero model calls.", "model": None, "prompt": None}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out.parent) as tmp:
        stage = Path(tmp)/"output"
        stage.mkdir()
        for name, value in [("manifest",manifest), ("sources",results), ("inventory",queues["typed"]),
                            ("syntax-review",queues["syntax"])]:
            (stage/(name+".json")).write_text(json.dumps(value, ensure_ascii=False,indent=2)+"\n")
        if args.out.exists():
            raise FileExistsError(args.out)
        stage.rename(args.out)
    print(f"{len(cases)} cases, {len(queues['typed'])} resolved candidates, {len(queues['syntax'])} syntax-only candidate identities")


if __name__ == "__main__":
    main()
