"""Census of local and interface-linked forwarding evidence on the frozen project list."""

import argparse
from collections import defaultdict
import gc
import gzip
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
ROOT = BASE.parents[1]
sys.path[:0] = [str(BASE), str(ROOT)]
census = import_module("experiments.71-forwarding-census.census")
flow = import_module("experiments.71-forwarding-census.v4.flows")
v3 = flow.v3
POLICIES = ("v3_original", "v4_original", "v3_all_sources", "v4_context", "v4_all_sources")


def encoded(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def digest(raw):
    return sha256(raw).hexdigest()


def bundles(units):
    groups = defaultdict(set)
    for u in units:
        for cid in u["cases"]:
            groups["case", cid].add(u["sha"])
        for version in u["revisions"]:
            groups["revision", version].add(u["sha"])
    return set(tuple(sorted(g)) for g in groups.values())


def eligible(function, sections):
    fn = function["fn"]
    return (function["decl_kind"] == "contract" and fn["kind"] not in {"constructor", "modifier"}
            and not fn["readonly"] and fn["visibility"] in {"public", "external"}
            and not census._is_dependency_entry(fn["start_line"], fn["end_line"], sections))


def entry_info(project, src, function):
    fn = function["fn"]
    entry = {k: fn[k] for k in ("signature", "start_line", "end_line", "start_offset", "end_offset")}
    entry["declaration"] = function["declaration"]
    entry_hash = digest(census._entry_source(src.text, entry).encode())
    key = census._candidate_key(project, function["declaration"], entry_hash)
    return {**entry, "candidate_key": key, "project": project, "source_sha256": src.sha}


def local_witness(fact, sha):
    return {**{k: fact[k] for k in ("selector", "target_constraints", "target_sources")},
            "call": {**fact["call"], "source_sha256": sha},
            "call_path": [{"source_sha256": sha, **f} for f in fact["call_path"]]}


class Inventory:
    def __init__(self):
        self.records = {}
        self.policies = {name: set() for name in POLICIES}
        self.matched_sites = defaultdict(set)
        self.cross_file_sites = defaultdict(set)

    def add(self, entry, witness, policies):
        record = {"entry": entry, "witness": witness}
        identity = digest(encoded(record))
        self.records[identity] = record
        for name in policies:
            self.policies[name].add(identity)

    def profile(self, name, projects):
        by_project = {p: set() for p in projects}
        counts = defaultdict(int)
        crossed = set()
        cross_count = 0
        for wid in self.policies[name]:
            row = self.records[wid]
            entry = row["entry"]
            by_project[entry["project"]].add(entry["candidate_key"])
            counts[entry["project"]] += 1
            if any("dispatch" in f for f in row["witness"]["call_path"]):
                crossed.add(entry["candidate_key"])
                cross_count += 1
        return {"distribution": census._project_distribution(projects, by_project),
                "paths": len(self.policies[name]), "interface_paths": cross_count,
                "entries_with_interface_paths": len(crossed),
                "projects": {p: {"candidate_keys": sorted(by_project[p]), "candidates": len(by_project[p]),
                                 "paths": counts[p]} for p in projects}}


def scan_project(project, units, inventory):
    sources = {}
    entries = {}
    by_sha = {u["sha"]: u for u in units}
    for u in units:
        raw = (ROOT / u["paths"][0]).read_bytes()
        if any(digest((ROOT / path).read_bytes()) != u["sha"] for path in u["paths"]):
            raise ValueError(f"registered source changed: {u['paths']}")
        sections = census._dependency_sections(u, raw)
        src = sources[u["sha"]] = flow.abi.Source(u["sha"], raw.decode())
        for i, function in enumerate(src.unit.functions):
            if not eligible(function, sections):
                continue
            entry = entries[src.sha, i] = entry_info(project, src, function)
            for fact in v3._entry_evidence(src.unit, i, False):
                policies = ("v3_all_sources", "v4_all_sources") if u["added"] else POLICIES
                inventory.add(entry, local_witness(fact, src.sha), policies)

    # Evaluate both source selections. Identical bundles do not require another traversal.
    old = bundles([u for u in units if not u["added"]])
    current = bundles(units)
    for bundle in sorted(old | current):
        graph = flow.Graph([sources[sha] for sha in bundle])
        if bundle in current:
            for node, edges in graph.edges.items():
                for edge in edges:
                    if edge.dispatch:
                        site = (node, edge.frame["start_offset"])
                        inventory.matched_sites[project].add(site)
                        if node[0] != edge.target[0]:
                            inventory.cross_file_sites[project].add(site)
        for node in sorted(graph.reaches_boundary.intersection(entries)):
            added_entry = by_sha[node[0]]["added"]
            policies = []
            if bundle in old and not added_entry:
                policies.append("v4_original")
            if bundle in current:
                policies.append("v4_all_sources")
                if not added_entry:
                    policies.append("v4_context")
            if policies:
                for witness in graph.cross_paths(node):
                    inventory.add(entries[node], witness, policies)
    gc.collect()


def run():
    scope = json.loads((HERE / "scope.json").read_bytes())
    corpus = json.loads((BASE.parent / "70-delegated-payer-census/manifest.json").read_bytes())
    if digest((BASE.parent / "70-delegated-payer-census/manifest.json").read_bytes()) != scope["frozen_corpus_sha256"]:
        raise ValueError("frozen project list changed")
    if digest(gzip.decompress((HERE / "registry-204.json.gz").read_bytes())) != scope["registry_sha256"]:
        raise ValueError("registry snapshot changed")
    projects = scope["projects"]
    if set(projects) != {u["project"] for u in corpus["sources"] if u["runtime_active"]}:
        raise ValueError("population changed")
    by_project = defaultdict(list)
    for u in scope["units"]:
        by_project[u["project"]].append(u)
    inventory = Inventory()
    for i, project in enumerate(projects, 1):
        scan_project(project, by_project[project], inventory)
        if i % 10 == 0 or i == len(projects):
            print(f"{i}/{len(projects)} projects", flush=True)

    profiles = {p: inventory.profile(p, projects) for p in POLICIES}
    # Evaluation starts here. GT and prior candidates are never inputs to the reader.
    baseline = json.loads((BASE / "v3/results.json").read_bytes())
    old = profiles["v3_original"]
    if (old["paths"] != 80 or old["distribution"] != baseline["distribution"]
            or any(r["candidate_keys"] != old["projects"][p]["candidate_keys"] for p, r in baseline["projects"].items())):
        raise ValueError("isolated-source replay differs from frozen v3")
    if not inventory.policies["v3_original"] <= inventory.policies["v4_context"]:
        raise ValueError("lost baseline path")
    results = {"experiment": 71, "revision": "v4", "projects": len(projects),
               "scope_sha256": digest((HERE / "scope.json").read_bytes()), "profiles": profiles,
               "interface_match_sites_by_project": {
                   p: {"matched_call_sites": len(inventory.matched_sites[p]),
                       "with_other_source_implementation": len(inventory.cross_file_sites[p])}
                   for p in projects}}
    evidence = [{"id": wid, **inventory.records[wid],
                 "policies": [p for p in POLICIES if wid in inventory.policies[p]]} for wid in sorted(inventory.records)]
    return {"results.json": census.encode(results).encode(),
            "paths.json.gz": gzip.compress(encoded(evidence), mtime=0)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    dest = parser.add_mutually_exclusive_group(required=True)
    dest.add_argument("--output", type=Path)
    dest.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.output and args.output.resolve() in {BASE, BASE/"v2", BASE/"v3"}:
        parser.error("output would replace a historical experiment")
    artifacts = run()
    for name, data in artifacts.items():
        if args.check:
            if (HERE / name).read_bytes() != data:
                raise ValueError(f"changed output: {name}")
        else:
            args.output.mkdir(parents=True, exist_ok=True)
            (args.output / name).write_bytes(data)
    for name, profile in json.loads(artifacts["results.json"])["profiles"].items():
        print(name, profile["distribution"]["total"], "entries", profile["paths"], "paths")


if __name__ == "__main__":
    main()
