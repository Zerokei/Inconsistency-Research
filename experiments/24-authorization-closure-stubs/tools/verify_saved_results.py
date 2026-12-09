#!/usr/bin/env python3
"""Read-only verification of saved experiment-24 artifacts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from common import EXP_DIR, load_json, repo_path, sha256_file


MANIFEST = EXP_DIR / "manifest.json"
FINAL_RUN = EXP_DIR / "results/development-v2/run-index.json"
FINAL_EVALUATION = EXP_DIR / "evaluation/development-evaluation-v3.json"
FINAL_STABILITY = EXP_DIR / "evaluation/order-stability-v2.json"
FINAL_ISOLATION = EXP_DIR / "evaluation/production-isolation-audit-v1.json"


def check_binding(binding: dict[str, Any]) -> None:
    path = repo_path(binding["path"])
    assert path.is_file(), binding["path"]
    assert sha256_file(path) == binding["sha256"], binding["path"]
    if "bytes" in binding:
        assert path.stat().st_size == binding["bytes"], binding["path"]


def check_run(path: Path) -> None:
    run = load_json(path)
    assert run["sample_count"] == 9
    assert run["status_counts"] == {"success": 9}
    assert run["production_isolation"]["oracle_inputs"] == 0
    assert run["production_isolation"]["model_calls"] == 0
    check_binding(run["bindings"]["config"])
    check_binding(run["bindings"]["selection"])
    for row in run["samples"]:
        assert row["status"] == "success"
        check_binding(row["output"])
        payload = load_json(repo_path(row["output"]["path"]))
        check_binding(payload["bindings"]["config"])
        check_binding(payload["bindings"]["selection"])
        check_binding(payload["bindings"]["project_catalog"])
        assert payload["production_isolation"]["model_calls"] == 0
        assert not any(
            payload["production_isolation"][key]
            for key in (
                "reads_gt",
                "reads_reports",
                "reads_fixed",
                "reads_categories",
                "reads_known_focus",
                "reads_evaluation_facts",
            )
        )


def main() -> int:
    manifest = load_json(MANIFEST)
    assert manifest["status"] == "complete"
    assert manifest["dataset_manifest"]["registry_version"] == 203
    check_binding(manifest["dataset_manifest"])
    for artifact in manifest["artifacts"]:
        check_binding(artifact)

    for path in (
        EXP_DIR / "results/development-v1/run-index.json",
        EXP_DIR / "results/development-v1-reversed/run-index.json",
        FINAL_RUN,
        EXP_DIR / "results/development-v2-reversed/run-index.json",
    ):
        check_run(path)

    evaluation = load_json(FINAL_EVALUATION)
    summary = evaluation["summary"]
    assert summary["cases"] == summary["passing_cases"] == 9
    assert summary["focuses"] == summary["resolved_focuses"] == 10
    assert summary["resolved_roots"] == summary["expandable_roots"] == 19
    assert summary["filtered_oracle_roots"] == 0
    assert evaluation["compression"]["experiment_24"]["relation_stubs"] == 5711
    assert (
        evaluation["compression"]["experiment_24"][
            "relation_stub_payload_bytes"
        ]
        == 4405981
    )

    stability = load_json(FINAL_STABILITY)
    assert stability["all_equal"] is True
    assert stability["sample_count"] == stability["equal_samples"] == 9
    isolation = load_json(FINAL_ISOLATION)
    assert isolation["passed"] is True
    assert isolation["violation_count"] == 0

    print(
        {
            "experiment": manifest["experiment"],
            "artifacts": len(manifest["artifacts"]),
            "runs": 4,
            "samples_per_run": 9,
            "focuses": 10,
            "roots": 19,
            "status": "verified",
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
