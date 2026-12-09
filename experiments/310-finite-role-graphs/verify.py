"""Check the source/policy counterexample and the finite guard language offline."""
import argparse
from collections import Counter
from dataclasses import dataclass
import gzip
import hashlib
from itertools import combinations_with_replacement, product
import json
from pathlib import Path
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ARCHIVE = ROOT / "experiments/303-scanner-037-full-rescan"
PAIRS = ((0, 1), (0, 2), (1, 2))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def hash_graph(edges):
    return digest(json.dumps(edges, separators=(",", ":")).encode())


def consistent(tests):
    """A conjunction of equalities/disequalities admits a valuation."""
    classes = {value: {value} for _, left, right in tests for value in (left, right)}
    for kind, left, right in tests:
        if kind == "EQ":
            merged = classes[left] | classes[right]
            for value in merged:
                classes[value] = merged
        elif kind != "NE":
            raise ValueError(kind)
    return all(kind == "EQ" or right not in classes[left] for kind, left, right in tests)


DECISION_POSITION = {
    "CALL_AS_SELF": 3, "ATTEST": 1, "ENTRUST": 2, "DEBIT": 2,
    "INSTRUCT": 3, "CREDIT": 2, "MARK": 2,
}


def classify(paths, edge, permitted):
    # Each path is one alternative for a committing effect; None discards the effect.
    # A missing policy and an explicitly public decision have different meanings.
    if permitted is None:
        return "unknown"
    if permitted == "public":
        return "legal"
    actual = edge[DECISION_POSITION[edge[0]]]
    contrary = ("NE", actual, permitted)
    if any(path is not None and consistent((*path, contrary)) for path in paths):
        return "violation"
    return "legal"


def compiler_witnesses(compiler):
    compiled = json.loads(subprocess.check_output(["node", HERE / "lower.cjs"]))
    assert compiled["compiler"] == compiler
    graphs = compiled["functions"]
    assert set(graphs) == {"note", "first", "second", "afterWrite"}
    outcomes = {}
    for name, edges in graphs.items():
        writes = [e for e in edges if e[0] == "MARK"]
        assert len(writes) == 1
        path = [e for e in edges if e[0] == "EQ"]
        outcomes[name] = {}
        for policy, permitted in (("public", "public"), ("self_only", "caller")):
            symbolic = classify([path], writes[0], permitted)
            # Separate concrete interpreter for the emitted instructions, including
            # rollback of a write if a subsequent require fails.
            concrete = False
            for caller, a, b in product(range(3), repeat=3):
                state = {"caller": caller, "arg[0]": a, "arg[1]": b}
                recorded = None
                for op, left, right in edges:
                    if op == "EQ" and state[left] != state[right]:
                        recorded = None
                        break
                    if op == "MARK":
                        recorded = state[right]
                if recorded is not None and policy == "self_only" and recorded != caller:
                    concrete = True
            assert symbolic == ("violation" if concrete else "legal")
            outcomes[name][policy] = symbolic
        outcomes[name]["unspecified"] = classify([path], writes[0], None)

    def erase_indices(edges):
        return [[value.split("[")[0] for value in edge] for edge in edges]

    assert outcomes["note"] == {"public": "legal", "self_only": "violation", "unspecified": "unknown"}
    assert outcomes["first"]["self_only"] == outcomes["afterWrite"]["self_only"] == "legal"
    assert outcomes["second"]["self_only"] == "violation"
    assert graphs["first"] != graphs["second"]
    collapsed = erase_indices(graphs["first"])
    assert collapsed == erase_indices(graphs["second"])
    return {
        "compiler": compiler, "graphs": graphs, "outcomes": outcomes,
        "same_program_graph_sha256": hash_graph(graphs["note"]),
        "arg_class_only_collision_sha256": hash_graph(collapsed),
    }


@dataclass(frozen=True)
class Binding:
    edge: tuple[str, ...]
    actual: str
    permitted: str
    other: str


# Each row freezes a single decision after the other execution premises have
# been fixed. The first and fourth rows additionally exercise non-address values.
BINDINGS = {
    "C1.selector": Binding(("CALL_AS_SELF", "self", "ref[0]", "?"), "arg[0].selector", "ref[1].selector", "arg[1].selector"),
    "C2.attester": Binding(("ATTEST", "?", "self"), "arg[0]", "ref[0]", "arg[1]"),
    "C2.delegate": Binding(("ENTRUST", "self", "?"), "arg[0]", "ref[0]", "arg[1]"),
    "E2.order_object": Binding(("INSTRUCT", "caller", "self", "?"), "arg[0].object", "ref[0].object", "arg[1].object"),
    "E1.holder": Binding(("DEBIT", "self", "?"), "arg[0]", "caller", "arg[1]"),
    "E3.beneficiary": Binding(("CREDIT", "self", "?"), "arg[0]", "ref[0]", "arg[1]"),
}


def bounded_comparison(binding):
    # Inputs independently select either branch. For each of the three pairs,
    # a branch has no constraint, equality, or disequality. It may also roll back.
    terms = (binding.actual, binding.permitted, binding.other)
    programs = [None, *product(("any", "equal", "different"), repeat=len(PAIRS))]
    symbolic_branches = {}
    concrete_states = {}
    for program in programs:
        if program is None:
            symbolic_branches[program] = None
            concrete_states[program] = set()
            continue
        symbolic_branches[program] = [
            ("EQ" if test == "equal" else "NE", terms[i], terms[j])
            for test, (i, j) in zip(program, PAIRS, strict=True) if test != "any"
        ]
        successful = set()
        for state in product(range(3), repeat=3):
            commits = True
            for test, (i, j) in zip(program, PAIRS, strict=True):
                if test == "equal" and state[i] != state[j]:
                    commits = False
                if test == "different" and state[i] == state[j]:
                    commits = False
            if commits:
                successful.add(state)
        concrete_states[program] = successful

    counts = Counter()
    for position, selected in enumerate(terms):
        edge = tuple(selected if field == "?" else field for field in binding.edge)
        for first, second in combinations_with_replacement(programs, 2):
            successful = concrete_states[first] | concrete_states[second]
            concrete = any(state[position] != state[1] for state in successful)
            verdict = classify((symbolic_branches[first], symbolic_branches[second]), edge, binding.permitted)
            assert verdict in ("legal", "violation")
            symbolic = verdict == "violation"
            counts["violation" if concrete else "legal"] += 1
            counts["fp" if symbolic else "fn"] += int(symbolic != concrete)
    assert counts["legal"] and counts["violation"] and counts["fp"] == counts["fn"] == 0
    return {"effect_edge": binding.edge, "binding": terms, "counts": dict(counts)}


def check_source_anchors(plan):
    cohort = read(ROOT / plan["cohort"])
    snapshot = gzip.decompress((ROOT / plan["registry_snapshot"]).read_bytes())
    assert digest(snapshot) == cohort["registry_sha256"]
    assert cohort["registry_version"] == plan["registry_version"]
    jobs = read(ARCHIVE / "projects.json")
    checked = {}
    for family, case in plan["source_examples"].items():
        finding, job, unit = case["finding"], case["job"], case["unit"]
        assert finding in cohort["included"][case["root"]]["findings"]
        assert "test_cases/" + finding.rsplit("/", 1)[0] in jobs[job]["cases"]
        profile = read(ARCHIVE / "runs" / job / "profile-1.json.gz")
        assert any(s["path"] == unit and s["role"] == "production" and s["sha256"] == case["sha256"]
                   for s in profile["sources"])
        sha = case["sha256"]
        source = gzip.decompress((ARCHIVE / "sources" / sha[:2] / (sha + ".gz")).read_bytes())
        assert digest(source) == sha
        lines = source.decode().splitlines()
        for line, fragment in case["anchors"]:
            assert fragment in lines[line - 1], (family, unit, line)
        checked[family] = {"root": case["root"], "production_unit": unit, "lines_checked": len(case["anchors"])}
    return checked


def shared_credit_effect(plan):
    case = plan["source_examples"]["E3"]
    profile = read(ARCHIVE / "runs" / case["job"] / "profile-1.json.gz")
    entries = ("mintYieldFee(uint256,address)", "deposit(uint256,address)")
    common = {}
    for entry in entries:
        row, = [row for row in profile["detectors"]["E3"]["items"]
                if (row["path"], row["contract"], row["entry"]) == (case["unit"], "Vault", entry)]
        # Project only neutral static facts. The recorded answer is never consulted.
        effect, = [e for e in row["evidence"]["effects"] if e["kind"] == "external_issuance"]
        common[entry] = effect
    assert common[entries[0]] == common[entries[1]]
    return {"entries": entries, "same_static_issuance_effect": common[entries[0]]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="write results.json instead of verifying it")
    args = parser.parse_args()
    plan = read(HERE / "manifest.json")
    for name, sha in plan["input_sha256"].items():
        assert digest((ROOT / name).read_bytes()) == sha, name
    results = {
        "compiler_witnesses": compiler_witnesses(plan["compiler"]),
        "bounded_comparison": {name: bounded_comparison(binding) for name, binding in BINDINGS.items()},
        "source_anchors_only": check_source_anchors(plan),
        "vault_credit_projection": shared_credit_effect(plan),
    }
    output = json.dumps(results, ensure_ascii=False, indent=2) + "\n"
    result_file = HERE / "results.json"
    if args.write:
        result_file.write_text(output)
    else:
        assert output == result_file.read_text(), "results.json differs from replay"
    print("Verified the source/policy collision, role projection, bounded decisions and five source anchors.")
    print(next(iter(results["bounded_comparison"].values()))["counts"], "per binding;", len(BINDINGS), "bindings")


if __name__ == "__main__":
    main()
