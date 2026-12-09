#!/usr/bin/env python3
"""Read-only verification for experiment 29."""

from __future__ import annotations

from common29 import EXP_DIR, canonical_bytes, load_json, verify
from evaluate import POSTRUN_AUDIT, SUMMARY, build_summary


def main() -> int:
    manifest = load_json(EXP_DIR / "manifest.json")
    if manifest["status"] != "complete_development_smoke_query_augmentation_not_supported":
        raise RuntimeError("manifest status changed")
    for artifact in manifest["artifacts"]:
        verify(artifact["path"], artifact["sha256"])

    run_config = load_json(EXP_DIR / "config/run-v1.json")
    freeze = load_json(EXP_DIR / "evaluation/run-freeze-v1.json")
    if freeze["status"] != "frozen_before_first_model_turn":
        raise RuntimeError("run freeze status changed")
    for key in ("run_config", "evaluation_protocol", "selected_oracle"):
        verify(freeze[key]["path"], freeze[key]["sha256"])
    for request in freeze["requests"]:
        verify(request["path"], request["sha256"])

    index_binding = run_config["bindings"]["input_index"]
    index_path = verify(index_binding["path"], index_binding["sha256"])
    index = load_json(index_path)
    if index["production_isolation"]["violation_count"] != 0:
        raise RuntimeError("production isolation violation")
    for row in index["inputs"]:
        verify(row["path"], row["sha256"])

    computed = build_summary()
    if not SUMMARY.exists() or SUMMARY.read_bytes() != canonical_bytes(computed):
        raise RuntimeError("saved summary differs from deterministic recomputation")

    audit = load_json(POSTRUN_AUDIT)
    issue = next(
        item
        for item in audit["issues"]
        if item["issue_id"] == "holograph-task-evidence-closure"
    )
    source_path = verify(
        issue["registered_source"]["path"], issue["registered_source"]["sha256"]
    )
    source = source_path.read_text(encoding="utf-8")
    for marker in issue["missing_markers"]:
        if marker not in source:
            raise RuntimeError(f"registered Holograph source lost marker: {marker}")
    for binding in issue["input_bindings"]:
        task = verify(binding["path"], binding["sha256"]).read_text(encoding="utf-8")
        for marker in issue["missing_markers"]:
            if marker in task:
                raise RuntimeError(f"post-run evidence audit is stale for {binding['arm']}")

    attempts = list((EXP_DIR / "results/raw").glob("*/metadata.json"))
    if len(attempts) != run_config["planned_main_tasks"]:
        raise RuntimeError("unexpected retry or missing model attempt")
    print(
        "experiment 29 verified: 6/6 valid turns; nominal 2/3 hits per arm; "
        "evidence-calibrated 2 hits + 1 unknown per arm"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
