#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/52-principal-binding-preclassification"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    selection = load(EXP / "selection/atomic-binding-replacement-roadmap-v5.json")
    predecessor = ROOT / selection["predecessor"]["path"]
    assert sha256(predecessor) == selection["predecessor"]["sha256"]

    current = selection["current_e2e"]
    future = selection["future_roadmap"]
    assert current["semantic_family_count"] == len(current["semantic_family_ids"]) == 4
    assert current["record_count"] == 4
    assert current["project_count"] == 3
    assert future["semantic_family_count"] == len(future["semantic_family_ids"]) == 8
    assert future["record_count"] == 12
    assert future["project_count"] == 6
    assert set(current["semantic_family_ids"]).issubset(future["semantic_family_ids"])

    routed = {item["semantic_family"]: item for item in selection["routed_out"]}
    assert routed["ethena-m1/M-01"]["destination_detector"] == "authorization_coverage_omission"
    assert routed["malt-m5/M-05"]["destination_detector"] == "workflow_temporal_invariant"
    assert all(item["disposition"] == "retain_gt_not_a_negative" for item in routed.values())
    assert not set(routed).intersection(future["semantic_family_ids"])

    assert selection["detector_scope"]["included_delta_kinds"] == ["replace"]
    assert selection["historical_preservation"] == {
        "rewrite_experiment_54": False,
        "rewrite_experiment_55": False,
        "rewrite_experiment_56": False,
        "rewrite_gt_or_taxonomy": False,
    }

    manifest = load(EXP / "manifest-v5.json")
    for artifact in manifest["artifacts"].values():
        path = ROOT / artifact["path"]
        assert sha256(path) == artifact["sha256"], artifact["path"]
    print(
        json.dumps(
            {
                "status": "pass",
                "current_e2e_families": current["semantic_family_count"],
                "future_replacement_families": future["semantic_family_count"],
                "future_records": future["record_count"],
                "routed_out": sorted(routed),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
