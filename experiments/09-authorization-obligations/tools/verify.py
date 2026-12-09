"""Read-only validation of experiment 09; never updates references or calls a model."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


EXPERIMENT = Path(__file__).resolve().parents[1]
REPOSITORY = EXPERIMENT.parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-live-reference", action="store_true")
    args = parser.parse_args()
    errors = []

    def check(condition, message):
        if not condition:
            errors.append(message)

    def repo_path(relative):
        path = REPOSITORY / relative
        if Path(relative).is_absolute() or not path.resolve().is_relative_to(REPOSITORY):
            raise ValueError(f"Expected repository-relative path: {relative}")
        return path

    provenance = read_json(EXPERIMENT / "reference/provenance.json")
    source = provenance["classification_snapshot"]
    snapshot_path = repo_path(source["snapshot_path"])
    check(digest(snapshot_path) == source["sha256"], "Classification snapshot hash mismatch")
    snapshot = read_json(snapshot_path)
    decisions = snapshot["decisions"]
    check(snapshot["version"] == source["version"], "Classification version mismatch")
    check(len(decisions) == source["record_count"], "Classification record count mismatch")
    counts = dict(Counter(row["status"] for row in decisions.values()))
    check(counts == source["status_counts"], "Classification status counts mismatch")

    model = read_json(EXPERIMENT / "model/v1/obligations.json")
    ids = [item["id"] for item in model["obligations"]]
    check(len(ids) == len(set(ids)), "Duplicate obligation identifiers")
    check(set(ids) == {f"B{i}" for i in range(1, 8)}, "Unexpected v1 obligation identifiers")
    for item in model["obligations"]:
        check(all(item.get(key) for key in ("name", "interface", "condition", "exclusion")),
              f"Incomplete obligation: {item['id']}")

    seeds = read_json(EXPERIMENT / "evaluation/seed-cases-v1.json")
    check(seeds.get("known_target") is True, "Seeds must disclose known targets")
    check(bool(seeds.get("purpose")), "Seeds must disclose purpose")
    seen = set()
    allowed_statuses = {"candidate", "outside_core", "scope_review", "policy_unresolved"}
    direct_coverage = set()
    for case in seeds["cases"]:
        case_id = case["caseId"]
        check(case_id in decisions, f"Unknown reference case: {case_id}")
        check(case_id not in seen, f"Duplicate seed case: {case_id}")
        seen.add(case_id)
        check(case["research_status"] in allowed_statuses, f"Unknown research status: {case_id}")
        direct = set(case["direct_obligations"])
        propagation = set(case["propagation_obligations"])
        check((direct | propagation).issubset(ids), f"Unknown obligation: {case_id}")
        check(not direct & propagation, f"Ambiguous direct/propagation assignment: {case_id}")
        if case["research_status"] == "candidate":
            check(bool(direct), f"Candidate lacks direct hypothesis: {case_id}")
            direct_coverage.update(direct)
        if case["research_status"] in {"outside_core", "policy_unresolved"}:
            check(not direct, f"Unqualified direct assignment on unresolved/outside case: {case_id}")
        check(bool(case.get("rationale")), f"Missing rationale: {case_id}")
        check(bool(case.get("review_questions")), f"Missing review questions: {case_id}")
        check(source["snapshot_path"] in case["evidence_refs"], f"Missing fixed reference: {case_id}")
        for relative in case["evidence_refs"]:
            check(repo_path(relative).is_file(), f"Missing evidence: {relative}")
    check(direct_coverage == set(ids), "Seed candidates do not cover every v1 obligation")

    manifest = read_json(EXPERIMENT / "manifest.json")
    check(manifest["id"] == EXPERIMENT.name, "Manifest identity mismatch")
    check(manifest["status"] == "research_setup", "Verifier applies to the setup checkpoint")
    check(not manifest["models"] and not manifest["headline_metrics"], "Setup must not claim model results")
    check(manifest["reference"]["provenance"] == str((EXPERIMENT / "reference/provenance.json").relative_to(REPOSITORY)),
          "Manifest provenance mismatch")
    for relative in manifest["results_paths"].values():
        check(repo_path(relative).resolve().is_relative_to(EXPERIMENT), f"Result path escapes experiment: {relative}")

    live_summary = {"checked": False}
    if args.check_live_reference:
        expected = {item["path"]: item for item in provenance["protected_files"]}
        current = set()
        for relative in provenance["protected_roots"]:
            current.update(str(path.relative_to(REPOSITORY))
                           for path in repo_path(relative).rglob("*") if path.is_file())
        check(current == set(expected), "Protected reference file inventory changed")
        for relative, item in expected.items():
            path = repo_path(relative)
            check(path.is_file() and digest(path) == item["sha256"], f"Live reference changed: {relative}")
        for item in provenance["additional_evidence_files"]:
            path = repo_path(item["path"])
            check(path.is_file() and digest(path) == item["sha256"], f"Live evidence changed: {item['path']}")
        live_summary = {
            "checked": True,
            "protected_file_count": len(expected),
            "additional_evidence_file_count": len(provenance["additional_evidence_files"]),
            "comparison": "Against snapshot capture; later legitimate reference edits must not be reverted",
        }

    result = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "ok": not errors,
        "classification_version": snapshot["version"],
        "reference_records": len(decisions),
        "reference_status_counts": counts,
        "research_seed_count": len(seeds["cases"]),
        "research_status_counts": dict(Counter(case["research_status"] for case in seeds["cases"])),
        "candidate_direct_obligations": sorted(direct_coverage),
        "live_reference": live_summary,
        "model_calls": 0,
        "errors": errors,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
