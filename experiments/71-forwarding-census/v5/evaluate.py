"""Check v5 decisions against the independent frozen path and control identities."""

import argparse
from collections import defaultdict
import gzip
from importlib import import_module
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
reader = import_module("experiments.71-forwarding-census.v5.run")
BASE = reader.BASE
EXPERIMENTS = BASE.parent


def score(directory):
    if not __debug__:
        raise RuntimeError("run evaluation with Python assertions enabled")
    manifest = json.loads((HERE / "manifest.json").read_bytes())
    saved_results = (directory / "results.json").read_bytes()
    result = json.loads(saved_results)
    for path, digest in result["code_sha256"].items():
        reader.read_pinned(HERE / path, digest)
    scope = reader.load_scope(manifest)
    assert result["scope_sha256"] == manifest["scope_sha256"]
    assert result["registry_version"] == scope["registry_version"]
    pinned = manifest["evaluation_only"]

    def bound(relative, key, zipped=False):
        data = reader.read_pinned(EXPERIMENTS / relative, pinned[key])
        return json.loads(gzip.decompress(data) if zipped else data)

    baseline = bound("71-forwarding-census/v4/paths.json.gz", "paths_sha256", True)
    old = {r["id"]: r for r in baseline if manifest["parent_policy"] in r["policies"]}
    kept = set(result["retained_path_ids"])
    proofs = result["fixed_prefix_proofs"]
    gone = set(proofs)
    assert not kept & gone and kept | gone == old.keys()

    proof_sources = {}
    source_paths = {u["sha"]: u["paths"][0] for u in scope["units"]}

    def confirm_span(ref):
        digest = ref["sha256"]
        if digest not in proof_sources:
            proof_sources[digest] = reader.read_pinned(ROOT / source_paths[digest], digest).decode()
        source = proof_sources[digest]
        start, end = ref["start_offset"], ref["end_offset"]
        assert 0 <= start < end <= len(source)
        assert source.count("\n", 0, start) + 1 == ref["line"]

    sites = defaultdict(list)
    for path_id, evidence in proofs.items():
        row = old[path_id]
        call = row["witness"]["call"]
        receiver = evidence["receiver"]
        assert receiver["sha256"] == call["source_sha256"] and receiver["end_offset"] <= call["start_offset"]
        confirm_span(receiver)
        prefix = evidence["prefix"]
        assert prefix["value"] and prefix["encodings"]
        for encoding in prefix["encodings"]:
            confirm_span(encoding["selector"])
            for argument in encoding["arguments"]:
                confirm_span(argument)
                assert argument["sha256"] == encoding["selector"]["sha256"]
                assert argument["start_offset"] >= encoding["selector"]["end_offset"]
        for ref in prefix["bindings"]:
            confirm_span(ref)
        sites[(row["entry"]["project"], source_paths[call["source_sha256"]], call["line"], prefix["value"])].append(path_id)

    frozen_gt = bound("71-forwarding-census/v4/evaluation.json", "v4_evaluation_sha256")
    oracle = bound("73-smt-path-feasibility/oracle.json", "completion_oracle_sha256")
    raw_smt = bound("74-smt-normal-return/run-1/results.json.gz", "completion_results_sha256", True)
    assert len(raw_smt["paths"]) == len(old)
    assert {r["id"] for r in raw_smt["paths"]} == old.keys()
    exclusions = {r["id"] for r in raw_smt["paths"] if r["status"] == "infeasible"}
    assert exclusions == {r["id"] for r in oracle["known_infeasible"]} and len(exclusions) == 26
    smt_before = old.keys() - exclusions
    smt_after = kept - exclusions
    registered = frozen_gt["baseline"]["original_registered_business_branches"]
    original_branches = set().union(*map(set, registered.values()))
    assert original_branches == set().union(*map(set, oracle["registered_branches"].values()))
    siblings = {r["id"] for r in oracle["compatible_siblings"]}
    assert len(original_branches) == 5 and len(siblings) == 10 and not (original_branches & siblings)
    assert (original_branches | siblings) <= smt_before
    utb = {r["witness_id"] for r in frozen_gt["case_081"]["paths"]
           if r["branch_review"] == "source_consistent_if_configured"}
    assert len(utb) == 2 and utb <= siblings

    gt = bound("71-forwarding-census/oracle.json", "selector_oracle_sha256")["composite_gt"]
    terminal = gt["required_call_trace"][-1]
    converter = {i for i, row in old.items()
                 if row["witness"]["call"]["source_sha256"] == terminal["source"]["sha256"]
                 and row["witness"]["call"]["line"] == terminal["selector_callsite"]}
    composite = {i for i in converter if old[i]["entry"]["source_sha256"] == gt["entry"]["source"]["sha256"]
                 and old[i]["entry"]["signature"] == gt["entry"]["signature"]
                 and any(f.get("kind") == "delegatecall" for f in old[i]["witness"]["call_path"])}

    def count(ids):
        return {"paths": len(ids), "entries": len({old[i]["entry"]["candidate_key"] for i in ids})}

    def report_controls(ids):
        return {"total": len(ids), "retained": len(ids & smt_after), "lost": sorted(ids - smt_after)}

    projects = scope["projects"]
    changes = {}
    for project in projects:
        all_ids = {i for i, row in old.items() if row["entry"]["project"] == project}
        keep_ids = all_ids & kept
        for label, ids in [(manifest["parent_policy"], all_ids), ("v5_context", keep_ids)]:
            record = result["profiles"][label]["projects"][project]
            assert record["paths"] == len(ids)
            assert record["candidate_keys"] == sorted({old[i]["entry"]["candidate_key"] for i in ids})
        if all_ids != keep_ids:
            changes[project] = {"before": count(all_ids), "after": count(keep_ids)}

    return {"experiment": 71, "revision": "v5", "projects": len(projects), "registry_version": scope["registry_version"],
            "results_sha256": reader.v4.digest(saved_results),
            "enumeration": {"before": count(old.keys()), "after": count(kept)},
            "after_frozen_smt": {"registry_version": raw_smt["registry_version"], "before": count(smt_before),
                                 "after": count(smt_after), "known_infeasible_kept_by_selector": len(exclusions & kept)},
            "controls": {"all_preservation": report_controls(original_branches | siblings),
                         "registered_business_paths": report_controls(original_branches), "siblings": report_controls(siblings),
                         "case_081": report_controls(utb)},
            "original_gt": {case: report_controls(set(ids)) for case, ids in registered.items()},
            "composite_056": {"terminal": report_controls(converter), "connected_before": len(composite),
                              "connected_after": len(composite & smt_after)},
            "project_changes": changes,
            "fixed_sites": [{"project": p, "source": f, "line": line, "selector": sig, "ids": sorted(ids)}
                            for (p, f, line, sig), ids in sorted(sites.items())]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    evaluation = score(args.directory)
    data = reader.v4.census.encode(evaluation).encode()
    path = args.directory / "evaluation.json"
    if args.write:
        with path.open("xb") as output:
            output.write(data)
    elif path.read_bytes() != data:
        raise ValueError("evaluation changed")
    print(json.dumps({k: evaluation[k] for k in ("enumeration", "after_frozen_smt", "controls", "composite_056")},
                     ensure_ascii=False))
    if evaluation["controls"]["all_preservation"]["lost"]:
        raise SystemExit("frozen preservation control lost")


if __name__ == "__main__":
    main()
