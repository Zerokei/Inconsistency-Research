"""Offline, read-only verification of the saved partial study checkpoint.

Does not invoke inference, network, shell commands, or source adjudication.
Passing means checkpoint integrity, never completion of the six-hour objective.
"""
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    index_path = RUN / "reference/checkpoint-files.v1.json"
    index = load(index_path)
    for row in index["files"]:
        path = ROOT / row["path"]
        assert path.is_relative_to(RUN.parents[1]), "Checkpoint payload outside experiment 09"
        assert path.stat().st_size == row["bytes"] and sha(path) == row["sha256"], row["path"]
    final = load(RUN / "protocol/final-model.freeze.v1.json")
    for path, expected in final["files"].items():
        assert sha(ROOT / path) == expected, "Frozen final-model file changed: " + path
    protected = load(RUN / "reference/protected-files.start.json")
    for row in protected["files"]:
        path = ROOT / row["path"]
        assert path.stat().st_size == row["bytes"] and sha(path) == row["sha256"], "Protected original changed: " + row["path"]
    provenance = load(RUN / "reference/acquisition-provenance-index.v1.json")
    for row in provenance["records"]:
        assert sha(ROOT / row["preserved_manifest"]) == row["sha256"], "Provenance copy changed"
    raw = {}
    for path in (RUN / "results/raw").glob("*/metadata.json"):
        metadata = load(path)
        parsed_path = path.parent / "parsed.json"
        raw[metadata["request_id"]] = {"metadata": metadata,
                                      "parsed": load(parsed_path) if parsed_path.exists() else {}}
    assert Counter(x["metadata"]["status"] for x in raw.values()) == {"ok": 55, "failed": 84}
    spec = importlib.util.spec_from_file_location("aggregate_offline_checkpoint", RUN / "tools/aggregate_v2.py")
    aggregate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(aggregate)
    checks = [
        ("development-final.study.v2.json", "development-final.candidate-decisions.v2.json", "development-final.target-decisions.v2.json", "development-final.metrics.v2.json"),
        ("development-primary.study.v2.json", "development-final.candidate-decisions.v2.json", "development-final.target-decisions.v2.json", "development-primary.metrics.v2.json"),
        ("validation-primary.study.v1.json", "validation-partial.candidate-decisions.v1.json", "validation-partial.target-decisions.v1.json", "validation-primary.accounting.v1.json"),
    ]
    for study, candidates, targets, result in checks:
        computed = aggregate.evaluate(load(RUN / "evaluation" / study), load(RUN / "evaluation" / candidates),
                                      load(RUN / "evaluation" / targets), raw)
        saved = load(RUN / "results" / result)
        for key in ["summaries", "target_rows", "candidate_precision", "deduplicated_candidates", "paired_differences"]:
            assert computed[key] == saved[key], result + ": " + key
    validation = load(RUN / "results/validation-closeout.v1.json")
    assert validation["status_counts"] == {"ok": 10, "failed": 84}
    assert validation["adjudicated_target_rows"] == 0 and validation["unique_inputs_completed_both_arms"] == 0
    assert all(x["reported"] is None for x in load(RUN / "evaluation/validation-partial.target-decisions.v1.json"))
    assert all(x["verdict"] == "unresolved" for x in load(RUN / "evaluation/validation-partial.candidate-decisions.v1.json"))
    completion = load(RUN / "results/goal-requirements-audit.v1.json")
    assert completion["goal_achieved"] is False
    print(json.dumps({"checkpoint_integrity_passed": True, "payload_files_checked": len(index["files"]),
                      "protected_original_files_unchanged": len(protected["files"]),
                      "provenance_records_verified": len(provenance["records"]),
                      "result_tables_recomputed": len(checks) * 5,
                      "goal_achieved": False, "validation_status": "incomplete_quota_limited"}))


if __name__ == "__main__":
    main()
