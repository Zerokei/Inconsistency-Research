#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/57-binding-direction-predicate-reprojection"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_project_module():
    path = EXP / "tools/project.py"
    spec = importlib.util.spec_from_file_location("experiment57_project", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    module = load_project_module()
    artifacts, _index, rebuilt_evaluation = module.build()
    for rel_path, payload in artifacts.items():
        assert (ROOT / rel_path).read_bytes() == payload, rel_path

    scope = load(EXP / "config/scope-v1.json")
    evaluation = load(EXP / "evaluation/evaluation-v1.json")
    assert evaluation == rebuilt_evaluation
    predicate = evaluation["comparison"]["current_scope_direction_predicates"]
    assert predicate["target_success"] == predicate["target_total"] == 4
    assert predicate["target_detection_rate"] == 1.0
    assert predicate["control_success"] == predicate["control_total"] == 4
    assert predicate["false_positives"] == 0

    scalar = evaluation["comparison"]["current_scope_scalar_direction"]
    assert scalar["strict_target_success"] == 3
    assert scalar["target_total"] == 4
    assert scalar["strict_target_rate"] == 0.75

    routed = {item["semantic_family"]: item for item in scope["routed_out"]}
    assert routed["ethena-m1/M-01"]["destination_detector"] == "authorization_coverage_omission"
    assert routed["malt-m5/M-05"]["destination_detector"] == "workflow_temporal_invariant"
    assert all(item["disposition"] == "retain_gt_not_a_negative" for item in routed.values())

    manifest_path = EXP / "manifest.json"
    if manifest_path.exists():
        manifest = load(manifest_path)
        for artifact in manifest["artifacts"].values():
            path = ROOT / artifact["path"]
            assert sha256(path) == artifact["sha256"], artifact["path"]

    print(
        json.dumps(
            {
                "status": "pass",
                "target_detection": "4/4",
                "control_success": "4/4",
                "false_positives": 0,
                "new_model_calls": 0,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
