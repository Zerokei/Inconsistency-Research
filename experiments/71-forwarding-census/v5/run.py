"""Rerun experiment 71 on the frozen 94 projects and verify fixed CALL prefixes."""

import argparse
from collections import defaultdict
from dataclasses import asdict
import gzip
from importlib import import_module
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
BASE = HERE.parent
ROOT = BASE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
v4 = import_module("experiments.71-forwarding-census.v4.run")
selector = import_module("experiments.71-forwarding-census.v5.selectors")


def read_pinned(path, expected):
    raw = path.read_bytes()
    if v4.digest(raw) != expected:
        raise ValueError(f"frozen artifact changed: {path}")
    return raw


def load_scope(manifest):
    registry = read_pinned(BASE / "v4/registry-204.json.gz", manifest["registry_archive_sha256"])
    scope = json.loads(read_pinned(BASE / "v4/scope.json", manifest["scope_sha256"]))
    if (v4.digest(gzip.decompress(registry)) != scope["registry_sha256"]
            or scope["registry_sha256"] != manifest["registry_sha256"]
            or scope["registry_version"] != manifest["registry_version"]):
        raise ValueError("registry mismatch")
    if len(scope["units"]) != manifest["budget"]["source_units"] or len(scope["projects"]) != manifest["budget"]["projects"]:
        raise ValueError("frozen denominator mismatch")
    return scope


def check_reader(manifest):
    parent = json.loads(read_pinned(BASE / "v4/manifest.json", manifest["parent_manifest_sha256"]))
    for name in ("69-token-debit-census/accounting.py", "69-token-debit-census/solidity.py",
                 "71-forwarding-census/census.py", "71-forwarding-census/flows.py",
                 "71-forwarding-census/v2/flows.py", "71-forwarding-census/v3/flows.py",
                 "71-forwarding-census/v4/flows.py", "71-forwarding-census/v4/run.py",
                 "71-forwarding-census/v4/interface_index.py"):
        relative = f"experiments/{name}"
        read_pinned(ROOT / relative, parent["artifacts_sha256"][relative])
    if selector.MAX_DERIVATION_DEPTH != manifest["budget"]["helper_hops"]:
        raise ValueError("selector derivation budget mismatch")


def project_proofs(units, records):
    if not records:
        return {}
    by_sha = {u["sha"]: u for u in units}
    bundles = sorted(map(frozenset, v4.bundles(units)), key=lambda bundle: tuple(sorted(bundle)))
    sources, analyses = {}, {}
    proofs = {}
    for identity, record in records.items():
        witness = record["witness"]
        call = witness["call"]
        required_sources = {frame["source_sha256"] for frame in witness["call_path"]}
        found = []
        for bundle in bundles:
            if not required_sources <= bundle:
                continue
            if bundle not in analyses:
                for digest in sorted(bundle):
                    if digest not in sources:
                        path = ROOT / by_sha[digest]["paths"][0]
                        sources[digest] = selector.abi.Source(digest, read_pinned(path, digest).decode())
                analyses[bundle] = selector.Analysis([sources[digest] for digest in sorted(bundle)],
                                                     {d: by_sha[d]["paths"] for d in bundle})
            proof = analyses[bundle].prove_call(call["source_sha256"], call["declaration"],
                                               call["function"], call["start_offset"])
            if proof is None:
                found = []
                break
            found.append(proof)
        prefix = selector.Analysis.agree([item.prefix for item in found])
        if prefix:
            proofs[identity] = asdict(selector.CallProof(prefix, found[0].receiver))
    return proofs


def run():
    inputs = {name: (HERE / name).read_bytes() for name in ("manifest.json", "selectors.py", "run.py")}
    manifest = json.loads(inputs["manifest.json"])
    check_reader(manifest)
    scope = load_scope(manifest)
    groups = defaultdict(list)
    for unit in scope["units"]:
        groups[unit["project"]].append(unit)
    inventory = v4.Inventory()
    proofs = {}
    policy = manifest["parent_policy"]
    for index, project in enumerate(scope["projects"], 1):
        local = v4.Inventory()
        v4.scan_project(project, groups[project], local)
        candidates = {i: local.records[i] for i in sorted(local.policies[policy])}
        proofs.update(project_proofs(groups[project], candidates))
        inventory.records.update(candidates)
        inventory.policies[policy].update(candidates)
        if index % 10 == 0 or index == len(scope["projects"]):
            print(f"{index}/{len(scope['projects'])} projects", flush=True)
    kept = inventory.policies[policy] - proofs.keys()
    inventory.policies["v5_context"] = kept
    if any((HERE / name).read_bytes() != raw for name, raw in inputs.items()):
        raise ValueError("reader changed during the scan")
    return {"experiment": 71, "revision": "v5", "registry_version": scope["registry_version"],
            "scope_sha256": manifest["scope_sha256"],
            "code_sha256": {name: v4.digest(raw) for name, raw in inputs.items()},
            "profiles": {p: inventory.profile(p, scope["projects"]) for p in (policy, "v5_context")},
            "retained_path_ids": sorted(kept), "fixed_prefix_proofs": proofs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument("--output", type=Path)
    destination.add_argument("--check", type=Path)
    args = parser.parse_args()
    result = run()
    raw = v4.census.encode(result).encode()
    folder = args.output or args.check
    path = folder / "results.json"
    if args.check:
        if path.read_bytes() != raw:
            raise ValueError("result changed")
    else:
        folder.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as output:
            output.write(raw)
    for name, profile in result["profiles"].items():
        print(name, profile["paths"], "paths,", profile["distribution"]["total"], "entries")


if __name__ == "__main__":
    main()
