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


def identity(record: dict[str, Any]) -> tuple[str, str]:
    return record["case_id"], record["finding_id"]


def main() -> None:
    selection_path = EXPERIMENT / "selection/principal-binding-roadmap-v3.json"
    manifest_path = EXPERIMENT / "manifest-v3.json"
    selection = load_json(selection_path)
    manifest = load_json(manifest_path)

    source_path = ROOT / selection["source_cohort_v1"]["path"]
    if sha256(source_path) != selection["source_cohort_v1"]["sha256"]:
        raise AssertionError("source cohort v1 hash mismatch")
    source = load_json(source_path)

    source_family_records: dict[str, set[tuple[str, str]]] = {}
    for record in source["proposed_in_class"]:
        source_family_records.setdefault(record["semantic_family"], set()).add(identity(record))

    milestones = selection["milestones"]
    expected_ids = ["PB-0", "PB-1", "PB-2", "PB-3"]
    if [milestone["id"] for milestone in milestones] != expected_ids:
        raise AssertionError("unexpected milestone order")

    target_families: list[dict[str, Any]] = []
    seen_families: set[str] = set()
    seen_records: set[tuple[str, str]] = set()
    for milestone in milestones:
        added = milestone["added_families"]
        for family in added:
            family_id = family["semantic_family"]
            if family_id in seen_families:
                raise AssertionError(f"duplicate target family: {family_id}")
            if family_id not in source_family_records:
                raise AssertionError(f"target family absent from v1: {family_id}")
            records = {identity(record) for record in family["records"]}
            if records != source_family_records[family_id]:
                raise AssertionError(f"record projection mismatch: {family_id}")
            if seen_records & records:
                raise AssertionError(f"record identity reused across families: {family_id}")
            seen_families.add(family_id)
            seen_records.update(records)
            target_families.append(family)

        if milestone["cumulative_family_count"] != len(target_families):
            raise AssertionError(f"cumulative family count mismatch: {milestone['id']}")
        if milestone["cumulative_record_count"] != len(seen_records):
            raise AssertionError(f"cumulative record count mismatch: {milestone['id']}")

    deferred = selection["deferred_to_other_detectors"]
    deferred_ids = [record["semantic_family"] for record in deferred]
    if len(deferred_ids) != len(set(deferred_ids)):
        raise AssertionError("duplicate deferred family")
    if seen_families & set(deferred_ids):
        raise AssertionError("target and deferred families overlap")
    if seen_families | set(deferred_ids) != set(source_family_records):
        raise AssertionError("target plus deferred does not partition v1 semantic families")

    prior = load_json(ROOT / "misc/writing/semantic-preclassification.json")
    prior_ids = {identity(record) for record in prior["records"]}
    sentinel_ids: set[tuple[str, str]] = set()
    for records in selection["cross_class_sentinels"].values():
        for record in records:
            item = identity(record)
            if item not in prior_ids:
                raise AssertionError(f"unknown sentinel identity: {item}")
            sentinel_ids.add(item)
    if sentinel_ids & seen_records:
        raise AssertionError("sentinel overlaps positive target")

    counts = selection["final_counts"]
    computed_counts = {
        "semantic_families": len(target_families),
        "records": len(seen_records),
        "projects": len({family["project_group"] for family in target_families}),
        "escape_families": sum(family["direction"] == "escape" for family in target_families),
        "blocked_families": sum(family["direction"] == "blocked" for family in target_families),
        "deferred_semantic_families": len(deferred_ids),
    }
    if counts != computed_counts:
        raise AssertionError(f"final counts mismatch: {computed_counts}")

    validation = selection["external_validation_target"]
    if validation["minimum_independent_projects"] < 6:
        raise AssertionError("external validation target was weakened")
    if validation["minimum_required_hits"] > validation["minimum_independent_projects"]:
        raise AssertionError("external validation hit target exceeds sample count")

    for artifact in manifest["freeze_artifacts"]:
        path = ROOT / artifact["path"]
        if sha256(path) != artifact["sha256"]:
            raise AssertionError(f"freeze artifact hash mismatch: {artifact['path']}")

    print(
        json.dumps(
            {
                "status": "pass",
                "milestones": {
                    milestone["id"]: {
                        "added": len(milestone["added_families"]),
                        "cumulative": milestone["cumulative_family_count"],
                    }
                    for milestone in milestones
                },
                "final_counts": computed_counts,
                "sentinels": len(sentinel_ids),
                "external_validation_minimum": validation["minimum_independent_projects"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
