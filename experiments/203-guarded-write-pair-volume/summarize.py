"""Verify completed input accounting and report volume with explicit denominators."""
from collections import Counter
from statistics import mean, median
import gzip
import json
import math

from run import HERE, ROOT, digest, read, serialized, validate, write


def volume(contracts):
    counts = [c["pairs"] for c in contracts]
    return dict(contracts=len(counts), entries=sum(c["entries"] for c in contracts),
                nonzero=sum(n > 0 for n in counts), pairs=sum(counts),
                directions=sum(c["directions"] for c in contracts),
                k1=sum(min(n, 1) for n in counts), k2=sum(min(n, 2) for n in counts),
                mean=round(mean(counts), 3) if counts else None,
                median=median(counts) if counts else None,
                p95=sorted(counts)[math.ceil(len(counts)*.95)-1] if counts else None,
                max=max(counts, default=0), histogram={str(n): v for n, v in sorted(Counter(counts).items())})


def summarize():
    manifest = read(HERE / "manifest.json")
    snapshot = gzip.decompress((HERE / "registry.json.gz").read_bytes())
    assert digest(snapshot) == manifest["registry_sha256"]
    registry = json.loads(snapshot)
    assert registry["registry_version"] == manifest["registry_version"]
    registered = {c["case_id"]: c for c in registry["cases"] if c["directory"].startswith("datasets/test_cases/")}
    excluded = {f["path"] for f in manifest["excluded_files"]}
    expanded, unique, zero_leaf, failure, nonzero_cases, development, other = [], [], [], [], [], [], []
    roots, sha_files, cases = set(), set(), []
    equivalence = {}
    snapshots_with_output = 0
    compat_cases = {}
    assert {p.stem for p in (HERE / "receipts").glob("*.json")} == {b["key"] for b in manifest["bundles"]}
    previous = HERE.parent / "202-intercontract-guarded-writes"
    old = {s["case"]: s for s in read(previous / "manifest.json")["samples"]}
    for path, h in manifest["detector_hashes"].items():
        assert digest((ROOT / path).read_bytes()) == h
    for batch in manifest["bundles"]:
        key = batch["key"]
        assert digest(serialized(batch["units"])) == key
        for case_id in batch["cases"]:
            case = registered[case_id]
            sources = [s for s in case["source_files"] if s["path"] not in excluded]
            assert len(sources) == len(batch["units"])
            for s, u in zip(sources, batch["units"], strict=True):
                assert s["path"].split("/buggy/")[1] == u["unit"]
                assert s["sha256"] == u["sha256"] and s.get("target_scope") == u["target_scope"]
                validate(u, (ROOT / s["path"]).read_bytes())
                sha_files.add(s["sha256"])
            cases.append(case_id)
        receipt = read(HERE / "receipts" / (key + ".json"))
        assert receipt["key"] == key
        if receipt["status"] != "ok":
            failure.extend(batch["cases"])
            continue
        rows = receipt["contracts"]
        if receipt.get("compatibility"):
            for case_id in batch["cases"]:
                compat_cases[case_id] = sum(c["pairs"] for c in rows)
        if not rows:
            zero_leaf.extend(batch["cases"])
        if any(c["pairs"] for c in rows):
            snapshots_with_output += 1
            nonzero_cases.extend(batch["cases"])
        for c in rows:
            assert sum(c["kinds"].values()) == c["pairs"] and c["directions"] >= c["pairs"]
            u = next(s for s in batch["units"] if s["path"] == c["unit"])
            roots.add((u["sha256"], c["start"], c["name"]))
        unique.extend(rows)
        expanded.extend(rows * len(batch["cases"]))
        if any(case in old for case in batch["cases"]):
            development.extend(rows)
            for case in set(batch["cases"]) & old.keys():
                raw = (previous / "rankings" / (old[case]["sample"] + ".json")).read_bytes()
                equivalence[case] = digest(raw) == receipt["output_sha256"]
        else:
            other.extend(rows)
    assert sorted(cases) == sorted(registered)
    return dict(registry_version=manifest["registry_version"], cases=len(cases), bundles=len(manifest["bundles"]),
                compatibility_cases=compat_cases, distinct_source_files=len(sha_files), distinct_root_locations=len(roots), failures=failure,
                zero_leaf_cases=zero_leaf, cases_with_candidates=len(nonzero_cases),
                bundles_with_candidates=snapshots_with_output, unique_inputs=volume(unique), per_case=volume(expanded),
                generation_counts=dict(sum((Counter(c["kinds"]) for c in unique), Counter())),
                roots_with_unresolved_calls=sum(c["unresolved_calls"] > 0 for c in unique),
                syntax_only_roots=sum(c["syntax_only"] for c in unique),
                development_replay=equivalence, development=volume(development), other_inputs=volume(other))


if __name__ == "__main__":
    import sys
    data = summarize()
    if "--save" in sys.argv:
        write(HERE / "summary.json", data)
    else:
        for path, h in read(HERE / "lock.json").items():
            assert digest((HERE / path).read_bytes()) == h, path
        assert read(HERE / "summary.json") == data
    print(data)
