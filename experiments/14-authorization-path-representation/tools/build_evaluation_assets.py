#!/usr/bin/env python3
"""Freeze the read-only five-type baseline projection and 12 legal controls."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]


class AssetError(ValueError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def frozen(path: Path, value: Any) -> None:
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() != data:
        raise AssetError(f"frozen artifact differs: {path}")
    path.write_bytes(data)


def build(root: Path = ROOT, here: Path = HERE) -> dict[str, Any]:
    root, here = Path(root).resolve(), Path(here).resolve()
    manifest = read(here / "manifest.json")
    registry = read(here / "evaluation" / "sample-registry.json")["samples"]
    pre_path = root / manifest["dataset"]["preclassification_snapshot_path"]
    if sha256(pre_path.read_bytes()) != manifest["dataset"]["preclassification_snapshot_sha256"]:
        raise AssetError("preclassification snapshot differs from frozen identity")
    pre = read(pre_path)
    records = {(item["case_id"], item["finding_id"]): item for item in pre["records"]}
    projection = []
    for sample in registry:
        key = (sample["case_id"], sample["finding_id"])
        item = records.get(key)
        if item is None:
            raise AssetError(f"preclassification record missing: {key}")
        if item["primary"] != sample["preclassification_primary"]:
            raise AssetError(f"registry baseline drift: {sample['sample_id']}")
        projection.append({
            "sample_id": sample["sample_id"],
            "case_id": sample["case_id"],
            "finding_id": sample["finding_id"],
            "primary": item["primary"],
            "secondary": item.get("secondary", []),
            "control_direction": item["control_direction"],
            "protected_state_or_effect": item["protected_state_or_effect"],
            "rightful_controller": item["rightful_controller"],
            "authorization_basis": item["authorization_basis"],
            "effective_actor": item["effective_actor"],
            "concrete_effect": item["concrete_effect"],
            "confidence": item["confidence"],
        })
    baseline = {
        "schema_version": 1,
        "source_path": manifest["dataset"]["preclassification_snapshot_path"],
        "source_sha256": manifest["dataset"]["preclassification_snapshot_sha256"],
        "read_only": True,
        "definitions": pre["definitions"],
        "records": projection,
    }
    baseline_path = here / "evaluation" / "baseline" / "five-type-projection-v1.json"
    frozen(baseline_path, baseline)

    controls = read(here / "evaluation" / "benign-controls-v1.json")
    if len(controls["controls"]) != manifest["evaluation"]["benign_control_total"]:
        raise AssetError("control count differs from protocol")
    expanded = []
    registry_ids = {item["sample_id"] for item in registry}
    for control in controls["controls"]:
        if control["sample_id"] not in registry_ids:
            raise AssetError(f"unknown control sample: {control['sample_id']}")
        oracle_path = here / "evaluation" / "frozen" / "oracles" / f"{control['sample_id']}.json"
        oracle = read(oracle_path)
        claims = {item["claim_id"]: item for item in oracle["claims"]}
        if any(identity not in claims for identity in control["claim_ids"]):
            raise AssetError(f"control references unknown oracle claim: {control['control_id']}")
        refs = []
        seen = set()
        for identity in control["claim_ids"]:
            for ref in claims[identity]["benign_boundary"]["source_refs"]:
                key = (ref["file"], ref["start_line"], ref["end_line"])
                if key not in seen:
                    seen.add(key)
                    refs.append(ref)
        expanded.append({**control, "source_refs": refs})
    frozen_controls = {
        "schema_version": 1,
        "control_count": len(expanded),
        "false_positive_max": manifest["evaluation"]["benign_control_false_positive_max"],
        "controls": expanded,
    }
    controls_path = here / "evaluation" / "frozen" / "benign-controls-v1.json"
    frozen(controls_path, frozen_controls)
    return {
        "baseline_records": len(projection),
        "control_count": len(expanded),
        "baseline_sha256": sha256(baseline_path.read_bytes()),
        "controls_sha256": sha256(controls_path.read_bytes()),
    }


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False))
