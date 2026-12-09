"""Count public function reuse on a fixed source cohort. Output units are projects."""

import argparse
import gzip
import hashlib
import json
import math
import random
import statistics
import sys
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
METRICS = ("entries", "mutable_entries", "any_to_any", "mutable_to_any",
           "any_to_mutable", "mutable_to_mutable")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def walk(value):
    if isinstance(value, dict):
        if "nodeType" in value:
            yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def edges_for(function, definitions):
    edges = set()
    for node in walk([function["body"], function.get("modifiers", [])]):
        if node["nodeType"] == "ModifierInvocation":
            ref = node["modifierName"].get("referencedDeclaration")
        elif node["nodeType"] == "FunctionCall":
            expr = node["expression"]
            if expr["nodeType"] == "FunctionCallOptions":
                expr = expr["expression"]
            receiver = expr.get("expression", {})
            if expr["nodeType"] != "Identifier" and not (
                expr["nodeType"] == "MemberAccess" and receiver.get("name") == "this"
            ):
                continue
            ref = expr.get("referencedDeclaration")
        else:
            continue
        if ref in definitions:
            edges.add(ref)
    return edges


def reachable(start, edges):
    seen = {start}
    queue = list(edges[start])
    while queue:
        node = queue.pop()
        if node in seen:
            continue
        seen.add(node)
        queue.extend(edges[node] - seen)
    return seen - {start}


def contract_entries(contract, source):
    definitions = {n["id"]: n for n in contract["nodes"]
                   if n["nodeType"] in {"FunctionDefinition", "ModifierDefinition"}
                   and n.get("body") is not None}
    edges = {i: edges_for(fn, definitions) for i, fn in definitions.items()}
    public = {i for i, n in definitions.items()
              if n["nodeType"] == "FunctionDefinition" and n["visibility"] in {"public", "external"}
              and n.get("kind") != "constructor" and not n.get("isConstructor")}
    mutable = {i for i in public if definitions[i].get("stateMutability") not in {"view", "pure"}
               and not definitions[i].get("constant", False)}
    parents = defaultdict(set)
    for parent in public:
        for substep in reachable(parent, edges) & public:
            parents[substep].add(parent)

    for i in public:
        f = definitions[i]
        offset, length, _ = map(int, f["src"].split(":"))
        unique = sha(source[offset:offset + length])
        from_any = bool(parents[i])
        from_mutable = bool(parents[i] & mutable)
        metrics = (True, i in mutable, from_any, from_mutable,
                   from_any and i in mutable, from_mutable and i in mutable)
        parent_names = {definitions[j]["name"] for j in parents[i] & mutable}
        yield (unique, set(k for k, yes in zip(METRICS, metrics, strict=True) if yes),
               f["name"], parent_names, source.count(b"\n", 0, offset) + 1)


def census(manifest, cache):
    projects = {"active": {}, "active_with_bases": {}, "full": {}}
    sampled = {}
    # Used only for retrospective checks on pre-recorded examples after counting.
    observations = defaultdict(set)
    for unit in manifest["units"]:
        src = (ROOT / unit["path"]).read_bytes()
        ast_bytes = (cache / (unit["sha"] + ".json")).read_bytes()
        if sha(src) != unit["sha"] or sha(ast_bytes) != unit["ast_sha256"]:
            raise ValueError(f"Input hash mismatch: {unit['path']}")
        contracts = {n["name"]: n for n in json.loads(ast_bytes)["nodes"]
                     if n["nodeType"] == "ContractDefinition" and n.get("contractKind") == "contract"}
        selected = set(unit["names"])
        base_ids = {i for n in selected for i in contracts[n]["linearizedBaseContracts"]}
        inherited = {n for n, c in contracts.items() if c["id"] in base_ids}
        inherited.difference_update(unit["dependency_only_contracts"])
        for name in sorted(selected | inherited):
            groups = []
            if name in selected:
                groups.append("full")
                if unit["active_scope"]:
                    groups.append("active")
            if unit["active_scope"] and name in inherited:
                groups.append("active_with_bases")
            if not groups:
                continue
            targets = [projects[g].setdefault(unit["project"], {}).setdefault(name, {})
                       for g in groups]
            for unique, metrics, symbol, parents, line in contract_entries(contracts[name], src):
                for table in targets:
                    table.setdefault(unique, set()).update(metrics)
                if "mutable_to_mutable" in metrics:
                    for g in groups:
                        observations[(g, unit["sha"], unit["project"], name, symbol)].update(parents)
                    if "active_with_bases" in groups:
                        key = sha("|".join(("exp67-controls-v1", unit["project"], name, unique)).encode())
                        sampled.setdefault(key, dict(project=unit["project"], contract=name, function=symbol,
                                                     path=unit["path"], line=line, parents=sorted(parents)))
    return projects, observations, [sampled[k] for k in sorted(sampled)[:12]]


def distribution(values):
    ordered = sorted(values)
    def nearest_rank(p):
        return ordered[math.ceil(p * len(ordered)) - 1]
    return dict(n=len(ordered), total=sum(ordered), mean=round(statistics.mean(ordered), 4),
                median=statistics.median(ordered), p90=nearest_rank(.90), p95=nearest_rank(.95),
                maximum=max(ordered), zeros=ordered.count(0),
                histogram={str(k): v for k, v in sorted(Counter(ordered).items())})


def summarize(projects):
    by_project = {}
    per_contract = []
    for project, contracts in sorted(projects.items()):
        counts = Counter()
        for entries in contracts.values():
            partial = Counter(metric for flags in entries.values() for metric in flags)
            per_contract.append(partial["mutable_to_mutable"])
            counts.update(partial)
        by_project[project] = {metric: counts[metric] for metric in METRICS}
    distributions = {m: distribution([p[m] for p in by_project.values()]) for m in METRICS}
    sizes = {}
    for label, lo, hi in [("0-9", 0, 10), ("10-24", 10, 25), ("25+", 25, math.inf)]:
        selected = [p["mutable_to_mutable"] for p in by_project.values()
                    if lo <= p["mutable_entries"] < hi]
        if selected:
            sizes[label] = distribution(selected)
    values = [p["mutable_to_mutable"] for p in by_project.values()]
    rng = random.Random(6701)
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(10000))
    return dict(projects=by_project, distributions=distributions, size_bands=sizes,
                per_contract=distribution(per_contract),
                bootstrap_project_mean_95=[round(means[249], 4), round(means[9749], 4)])


def measure(manifest, ast_cache):
    projects, observations, sample = census(manifest, ast_cache)
    result = {group: summarize(rows) for group, rows in projects.items()}
    result["review_sample"] = sample
    checks = json.loads((HERE / "reference-cases.json").read_bytes())
    result["reference_cases"] = {}
    for r in checks:
        paths = {}
        for g in ("active", "active_with_bases"):
            parents = set()
            for digest in r["case_source_hashes"]:
                parents.update(observations.get((g, digest, r["project"], r["contract"], r["function"]), ()))
            paths[g] = dict(substep_observed=bool(parents),
                            registered_path_observed=(r["relation"] == "same_declaration"
                                                      and r["parent"] in parents))
        result["reference_cases"][r["id"]] = paths
    leet = result["active"]["projects"]["LeetSwapV2Pair"]
    assert [leet[k] for k in METRICS[2:]] == [9, 4, 2, 2]
    for group in projects:
        fields = result[group]["distributions"]
        assert fields["mutable_to_mutable"]["total"] == result[group]["per_contract"]["total"]
        for p in result[group]["projects"].values():
            assert p["mutable_to_mutable"] <= p["mutable_to_any"] <= p["any_to_any"] <= p["entries"]
            assert p["mutable_to_mutable"] <= p["any_to_mutable"] <= p["mutable_entries"]
    return result


def main():
    arg = argparse.ArgumentParser()
    arg.add_argument("ast_cache", type=Path, nargs="?", help="Use existing hash-locked ASTs instead of recompiling.")
    arg.add_argument("--output", type=Path, help="Write a result file. Default: verify the frozen results.")
    args = arg.parse_args()
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    snap = gzip.decompress((HERE / manifest["registry_snapshot"]).read_bytes())
    if sha(snap) != manifest["registry_sha256"]:
        raise ValueError("Registry snapshot hash mismatch")
    if args.ast_cache:
        result = measure(manifest, args.ast_cache)
    else:
        sys.path.insert(0, str(ROOT / "experiments/66-shared-scalar-frequency"))
        from cohort import compile_unit
        with tempfile.TemporaryDirectory() as temp, ThreadPoolExecutor(max_workers=3) as pool:
            cache = Path(temp)
            states = list(pool.map(lambda u: compile_unit(u, cache), manifest["units"]))
            if set(states) != {"ok"}:
                raise ValueError(f"Compilation failures: {Counter(states)}")
            result = measure(manifest, cache)
    if args.output:
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    elif result != json.loads((HERE / "results.json").read_text()):
        raise ValueError("Frozen results differ")
    print("Active project distribution:", result["active"]["distributions"]["mutable_to_mutable"])


if __name__ == "__main__":
    main()
