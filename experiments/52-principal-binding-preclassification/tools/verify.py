from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
EXPERIMENT = ROOT / "experiments/52-principal-binding-preclassification"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    spec_path = EXPERIMENT / "spec/principal-binding-risk-class-v1.json"
    selection_path = EXPERIMENT / "selection/principal-binding-cohort-v1.json"
    manifest_path = EXPERIMENT / "manifest.json"
    prior_path = ROOT / "misc/writing/semantic-preclassification.json"

    spec = load_json(spec_path)
    selection = load_json(selection_path)
    manifest = load_json(manifest_path)
    prior = load_json(prior_path)

    if sha256(prior_path) != selection["source_preclassification"]["sha256"]:
        raise AssertionError("source preclassification hash mismatch")
    if sha256(spec_path) != selection["risk_class_spec"]["sha256"]:
        raise AssertionError("risk class spec hash mismatch")
    if spec["class_id"] != "principal_binding":
        raise AssertionError("unexpected risk class id")

    prior_by_id = {
        (record["case_id"], record["finding_id"]): record
        for record in prior["records"]
    }
    if len(prior_by_id) != len(prior["records"]):
        raise AssertionError("prior classification contains duplicate identities")

    proposed = selection["proposed_in_class"]
    boundaries = selection["boundary_review"]
    controls = selection["separation_controls"]

    proposed_ids = [(record["case_id"], record["finding_id"]) for record in proposed]
    boundary_ids = [(record["case_id"], record["finding_id"]) for record in boundaries]
    control_ids = [(record["case_id"], record["finding_id"]) for record in controls]

    if len(proposed_ids) != len(set(proposed_ids)):
        raise AssertionError("duplicate proposed identity")
    if len(boundary_ids) != len(set(boundary_ids)):
        raise AssertionError("duplicate boundary identity")
    if set(proposed_ids) & set(boundary_ids):
        raise AssertionError("proposed and boundary sets overlap")

    for identity in proposed_ids + boundary_ids + control_ids:
        if identity not in prior_by_id:
            raise AssertionError(f"unknown finding identity: {identity}")

    for record in proposed:
        prior_record = prior_by_id[(record["case_id"], record["finding_id"])]
        expected = {
            "ordinal": prior_record["ordinal"],
            "legacy_primary": prior_record["primary"],
            "legacy_direction": prior_record["control_direction"],
            "legacy_confidence": prior_record["confidence"],
        }
        for field, value in expected.items():
            if record[field] != value:
                raise AssertionError(
                    f"inherited field mismatch for {(record['case_id'], record['finding_id'])}: "
                    f"{field} expected={value!r} actual={record[field]!r}"
                )
        if record["proposed_primary_risk_class"] != "principal_binding":
            raise AssertionError("non-principal proposal in principal cohort")

    directions: dict[str, int] = {}
    confidences: dict[str, int] = {}
    families: set[str] = set()
    for record in proposed:
        directions[record["legacy_direction"]] = directions.get(record["legacy_direction"], 0) + 1
        confidences[record["legacy_confidence"]] = confidences.get(record["legacy_confidence"], 0) + 1
        families.add(record["semantic_family"])

    summary = selection["summary"]
    expected_summary = {
        "proposed_records": len(proposed),
        "proposed_semantic_families": len(families),
        "escape_records": directions.get("escape", 0),
        "blocked_records": directions.get("blocked", 0),
        "high_legacy_confidence_records": confidences.get("high", 0),
        "medium_legacy_confidence_records": confidences.get("medium", 0),
        "boundary_records": len(boundaries),
        "separation_controls": len(controls),
    }
    if summary != expected_summary:
        raise AssertionError(f"summary mismatch: expected={expected_summary} actual={summary}")

    dataset_manifest = ROOT / manifest["dataset_binding"]["manifest_path"]
    if sha256(dataset_manifest) != manifest["dataset_binding"]["manifest_sha256"]:
        raise AssertionError("dataset manifest hash mismatch")
    predecessor = ROOT / manifest["predecessor_freeze"]["path"]
    if sha256(predecessor) != manifest["predecessor_freeze"]["sha256"]:
        raise AssertionError("experiment 51 predecessor hash mismatch")

    for artifact in manifest["freeze_artifacts"]:
        path = ROOT / artifact["path"]
        if sha256(path) != artifact["sha256"]:
            raise AssertionError(f"freeze artifact hash mismatch: {artifact['path']}")

    print(
        json.dumps(
            {
                "status": "pass",
                "prior_records": len(prior["records"]),
                "proposed_records": len(proposed),
                "proposed_semantic_families": len(families),
                "boundary_records": len(boundaries),
                "separation_controls": len(controls),
                "directions": directions,
                "legacy_confidence": confidences,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
