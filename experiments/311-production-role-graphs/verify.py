"""Recompile the source graphs and check their frozen, policy-scoped outcomes."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import subprocess

from decisions import assess
from lowering import term
from solver import judge
from sources import ARCHIVE, HERE, ROOT, digest, paths, read


def pack(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def display(expr):
    if isinstance(expr, str):
        return expr
    op, *args = expr
    if op == "index":
        return f"{display(args[0])}[{display(args[1])}]"
    if op == "field":
        return f"{display(args[0])}.{args[1]}"
    if op == "call":
        name, base, *args = args
        prefix = display(base) + " · " if base and not (isinstance(base, str) and base.startswith("type:")) else ""
        return f"{prefix}{name}({', '.join(map(display, args))})"
    return f"{op}({', '.join(map(display, args))})"


def graph(path, claim):
    # Local integer references keep common values identical across call frames.
    terms, index = [], {}

    def ref(expr):
        if expr not in index:
            node = ["atom", expr] if isinstance(expr, str) else [expr[0], *[ref(x) for x in expr[1:]]]
            index[expr] = len(terms)
            terms.append(node)
        return index[expr]

    events = []
    for e in path.events:
        row = dict(e)
        for key in ("at", "sender", "condition", "value", "target", "receiver"):
            if key in row:
                row[key] = ref(row[key])
        if "args" in row:
            row["args"] = [ref(arg) for arg in row["args"]]
            row["options"] = {k: ref(v) for k, v in row["options"].items()}
        events.append(row)
    return dict(terms=terms, events=events, effect=claim.edge,
                operands={k: ref(v) for k, v in claim.operands.items()},
                policy=ref(claim.allowed) if claim.allowed is not None else None,
                evidence=[path.events.index(e) for e in claim.evidence],
                subsidiary={k: ref(v) for k, v in claim.details.items()})


def run():
    sources, slices, policies = (read(HERE / name) for name in ("inputs.json", "slices.json", "policies.json"))
    assert set(sources) == set(slices) == set(policies)
    rows, graphs, controls = {}, {}, {}
    for project, build in sources.items():
        for key, p in paths(build, slices[project]):
            claim, verdict, detail = assess(p, policies[project])
            assert key not in rows
            graphs[key] = graph(p, claim)
            rows[key] = dict(effect=claim.edge, verdict=verdict, operands={k: display(v) for k, v in claim.operands.items()},
                             evidence=[f"{e['unit']}:{e['line']}" for e in claim.evidence], secondary=detail)
            if claim.missing:
                rows[key]["missing"] = claim.missing
            if key == "maia.call":
                all_guards = [e for e in p.events if e["kind"] == "guard"]
                guards = [e["condition"] for e in all_guards if "VirtualAccount.requiresApprovedCaller" not in e["frames"]]
                assert len(guards) + 1 == len(all_guards)
                controls["maia_without_role_guard"] = judge(guards, claim.allowed)
            if key == "pool.fee":
                controls["fee_policy_withheld"] = judge(p.guards, None)
            if key == "anyswap.token.relay":
                roles = [claim.operands[k] for k in ("relayer", "holder", "destination")]
                distinct = [term("!=", x, y) for i, x in enumerate(roles) for y in roles[:i]]
                controls["relay_three_distinct_addresses"] = judge(distinct + p.guards, claim.allowed)
    return rows, graphs, controls


def provenance(manifest, reference):
    for name, expected in manifest["sha256"].items():
        assert digest((ROOT / name).read_bytes()) == expected, name
    cohort = read(ROOT / manifest["cohort"])
    raw_registry = gzip.decompress((ROOT / manifest["registry_snapshot"]).read_bytes())
    assert digest(raw_registry) == manifest["registry_sha256"] == cohort["registry_sha256"]
    assert cohort["registry_version"] == manifest["registry_version"]
    projects = read(HERE / "inputs.json")
    for project, item in manifest["development_cases"].items():
        included = cohort["included"][item["root"]]["findings"]
        assert item["finding"] in included
        build = projects[project]
        assert build["job"] == item["job"] and any(
            u["path"] == item["unit"] and u["role"] == "production" and u["sha256"] == item["sha256"]
            for u in build["sources"])
        profile = read(ARCHIVE / "runs" / build["job"] / "profile-1.json.gz")
        assert build["sources"] == profile["sources"] and set(profile["compiled"]) == {u["path"] for u in build["sources"]}
        assert build["settings"] == profile["run_config"]["settings"] and build["version"] == profile["compiler"]
    assert {x["root"] for x in reference["development"].values() if "root" in x} == {
        x["root"] for x in manifest["development_cases"].values()}
    control = manifest["separate_source_control"]
    record = read(ROOT / control["provenance"])
    file = next(f for f in record["files"] if f["upstream_path"] == control["unit"])
    single = projects[control["project"]]
    source = single["sources"][0]
    assert record["status"] == "verified" and file["commit"] == single["commit"] == control["commit"]
    assert source["path"] == control["unit"] and file["sha256"] == source["sha256"]
    schema = b'Transfer(address owner,address to,uint256 value,uint256 nonce,uint256 deadline)'
    assert (ROOT / source["source_path"]).read_bytes().splitlines()[124].strip() == (
        b'bytes32 public constant TRANSFER_TYPEHASH = keccak256("' + schema + b'");')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, help="Rebuild outputs in an empty directory")
    args = parser.parse_args()
    manifest = read(HERE / "manifest.json")
    version = subprocess.check_output(["z3", "--version"], text=True).split(" - ")[0]
    assert version == manifest["solver"]
    # Labels/old reports do not participate in compilation, graph construction or judgements.
    rows, graphs, controls = run()
    ref = read(HERE / "reference.json")
    provenance(manifest, ref)
    expected = ref["development"] | ref["separate_source_control"]
    assert rows.keys() == expected.keys()
    assert {k: v["verdict"] for k, v in rows.items()} == {k: v["expected"] for k, v in expected.items()}
    assert {k: v["secondary"] for k, v in rows.items() if v["secondary"]} == ref["secondary_checks"]
    assert controls == ref["graph_controls"]
    counts = dict(Counter(rows[k]["verdict"] for k in ref["development"]))
    roots = sorted({v["root"] for k, v in ref["development"].items() if "root" in v and rows[k]["verdict"] == "gap"})
    outputs = {"graphs.json": graphs, "results.json": dict(development_counts=counts, development_roots=roots,
                                                          separate_controls=len(ref["separate_source_control"]),
                                                          checks=controls, rows=rows)}
    if args.output_dir:
        args.output_dir.mkdir(exist_ok=True, parents=True)
        if any(args.output_dir.iterdir()):
            raise ValueError("Output directory must be empty")
    for name, data in outputs.items():
        raw = pack(data)
        assert digest(raw) == manifest["output_sha256"][name], name
        if args.output_dir:
            (args.output_dir / name).write_bytes(raw)
        else:
            assert raw == (HERE / name).read_bytes(), name
    print(json.dumps(dict(rows=len(rows), development=counts, roots=len(roots), graph_controls=controls), ensure_ascii=False))


if __name__ == "__main__":
    main()
