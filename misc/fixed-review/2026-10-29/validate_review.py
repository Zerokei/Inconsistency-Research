"""Validate this immutable fixed-review run's coverage, hashes and evidence ranges."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--final", action="store_true")
    args = parser.parse_args()
    baseline = json.loads((HERE / "baseline.json").read_text())
    assignments = json.loads((HERE / "assignments.json").read_text())
    acceptance_path = HERE / "acceptance.json"
    accepted = json.loads(acceptance_path.read_text()) if acceptance_path.exists() else {}
    protected_changes = [p for p, sha in baseline["protected_files"].items() if not (ROOT / p).is_file() or digest(ROOT / p) != sha]
    concurrent_path = HERE / "concurrent_changes.json"
    concurrent = json.loads(concurrent_path.read_text()) if concurrent_path.exists() else {}
    acknowledged_concurrent = []
    # Only the independently inspected, concurrent README paragraph is exempt.
    # The original baseline remains immutable; any subsequent bytes fail again.
    for path in list(protected_changes):
        record = concurrent.get(path, {})
        if (
            path == "datasets/README.md"
            and record.get("before_sha256") == baseline["protected_files"][path]
            and record.get("after_sha256") == digest(ROOT / path)
            and (ROOT / record.get("evidence", "")).is_file()
            and record.get("reason")
        ):
            acknowledged_concurrent.append(path)
            protected_changes.remove(path)
    added = {str(p.relative_to(ROOT)) for p in (ROOT / "datasets").rglob("*") if p.is_file()} - baseline["protected_files"].keys()
    protected_changes += ["added:" + p for p in sorted(added)]
    errors = []
    completed = {}
    frozen_manifest = json.loads((HERE / "manifest.snapshot.json").read_text())
    assigned_fixed = {f["path"] for a in assignments for f in a["files"]}
    registered_fixed = {f["path"] for c in frozen_manifest["cases"] for f in c.get("fixed_source_files", [])}
    physical_fixed = {
        str(p.relative_to(ROOT))
        for base in ("test_cases", "excluded_cases")
        for case in (ROOT / "datasets" / base).iterdir() if case.is_dir()
        for p in (case / "fixed").rglob("*.sol")
    }
    if digest(HERE / "manifest.snapshot.json") != baseline["manifest_sha256"]:
        errors.append("frozen manifest hash mismatch")
    if assigned_fixed != registered_fixed or assigned_fixed != physical_fixed:
        errors.append("fixed source coverage mismatch")

    def evidence(item, case_id):
        path = (ROOT / item["path"]).resolve()
        if not path.is_relative_to(ROOT) or not path.is_file():
            errors.append(case_id + ": missing/outside evidence " + str(path))
            return
        lines = len(path.read_text().splitlines())
        if not 1 <= item["start_line"] <= item.get("end_line", item["start_line"]) <= lines:
            errors.append(case_id + ": invalid evidence range " + str(path))

    for assignment in assignments:
        cid = assignment["case_id"]
        path = HERE / "reviews" / (cid + ".json")
        if not path.exists():
            continue
        try:
            review = json.loads(path.read_text())
            if cid in accepted:
                assert accepted[cid]["review_sha256"] == digest(path), "accepted review changed"
                for capture in accepted[cid].get("additional_root_context", []):
                    assert digest(ROOT / capture["path"]) == capture["sha256"], capture["path"]
            assert review["schema_version"] == 1
            assert review["case_id"] == cid
            assert review["reviewer"].split("/")[-1] == assignment["agent_task"]
            assert review["manifest_sha256"] == baseline["manifest_sha256"]
            assert review["guaranteed_vulnerability_free"] is False
            fixed = {f["path"]: f["sha256"] for f in assignment["files"]}
            reviewed = {f["path"]: f for f in review["reviewed_files"]}
            for p, sha in fixed.items():
                assert reviewed[p]["sha256"] == sha and reviewed[p]["all_lines_read"] is True, p
                assert digest(ROOT / p) == sha, p
            context = review["context"]
            assert context["local_import_closure"] in {"complete", "incomplete", "not_applicable"}
            for item in context["additional_context"]:
                assert digest(ROOT / item["path"]) == item["sha256"], item["path"]
                assert item["url"].startswith(("https://", "http://"))
                assert item["version"] and item["read_ranges"]
            original = review["original_fix"]
            assert original["verdict"] in {"confirmed", "refuted", "inconclusive"}
            if original["verdict"] == "confirmed":
                assert original["buggy_evidence"] and original["fixed_evidence"]
            auth = review["authorization_review"]
            assert auth["entrypoints"]
            assert auth["result"] in {"issues_found", "no_additional_issue_found_in_reviewed_scope", "inconclusive"}
            assert bool(auth["findings"]) == (auth["result"] == "issues_found")
            assert review["negative_sample_recommendation"] in {"exclude_due_to_issue", "needs_more_context", "bounded_candidate_only"}
            for item in [*original["buggy_evidence"], *original["fixed_evidence"], *auth["entrypoints"], *auth["findings"]]:
                evidence(item, cid)
            for finding in auth["findings"]:
                assert finding["preconditions"] and finding["attack_path"] and finding["impact"] and finding["evidence"] and finding["validation"]
                assert finding["severity"] in {"high", "medium", "low"}
                assert finding["confidence"] in {"high", "medium"}
            completed[cid] = {"original_fix": original["verdict"], "authorization_result": auth["result"], "findings": len(auth["findings"]), "local_import_closure": context["local_import_closure"], "broader_context_sufficient": context["sufficient_for_broader_access_control"], "negative_sample_recommendation": review["negative_sample_recommendation"], "root_accepted": cid in accepted}
        except (AssertionError, KeyError, TypeError, ValueError) as exc:
            errors.append(cid + ": " + repr(exc))
    progress = {"total": len(assignments), "reviews_validated": len(completed), "root_accepted": sum(r["root_accepted"] for r in completed.values()), "original_fix": dict(Counter(r["original_fix"] for r in completed.values())), "authorization_result": dict(Counter(r["authorization_result"] for r in completed.values())), "local_import_closure": dict(Counter(r["local_import_closure"] for r in completed.values())), "negative_sample_recommendation": dict(Counter(r["negative_sample_recommendation"] for r in completed.values())), "protected_dataset_changes": protected_changes, "acknowledged_concurrent_changes": acknowledged_concurrent, "errors": errors, "cases": completed, "remaining": [r["case_id"] for r in assignments if r["case_id"] not in completed]}
    (HERE / "progress.json").write_text(json.dumps(progress, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: v for k, v in progress.items() if k not in {"cases", "remaining"}}, ensure_ascii=False))
    if errors or protected_changes or (args.final and (len(completed) != len(assignments) or len(accepted) != len(assignments))):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
