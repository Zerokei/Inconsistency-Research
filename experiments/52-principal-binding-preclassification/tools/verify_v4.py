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
    selection_path = EXPERIMENT / "selection/principal-binding-roadmap-v4.json"
    manifest_path = EXPERIMENT / "manifest-v4.json"
    selection = load_json(selection_path)
    manifest = load_json(manifest_path)
    predecessor_path = ROOT / selection["predecessor_v3"]["path"]
    if sha256(predecessor_path) != selection["predecessor_v3"]["sha256"]:
        raise AssertionError("v3 predecessor hash mismatch")
    predecessor = load_json(predecessor_path)

    v3_families: dict[str, dict[str, Any]] = {}
    v3_milestone: dict[str, str] = {}
    for milestone in predecessor["milestones"]:
        for family in milestone["added_families"]:
            family_id = family["semantic_family"]
            v3_families[family_id] = family
            v3_milestone[family_id] = milestone["id"]

    routed = selection["routed_out"]
    if len(routed) != 1 or routed[0]["semantic_family"] != "malt-m5/M-05":
        raise AssertionError("v4 must route exactly Malt M-05 out of the active family")
    malt = routed[0]
    if malt["disposition"] != "retain_gt_not_a_negative":
        raise AssertionError("Malt must not become a clean negative")
    if malt["destination_detector"] != "workflow_temporal_invariant":
        raise AssertionError("Malt destination changed")
    if {identity(item) for item in malt["records"]} != {identity(item) for item in v3_families["malt-m5/M-05"]["records"]}:
        raise AssertionError("Malt record projection changed")
    required = {
        "multi_entry_ordered_composition",
        "protected_object_identity_across_entries",
        "state_key_domain_comparison",
        "same_block_or_transaction_context",
        "external_contract_orchestration",
        "downstream_state_and_economic_effect_closure",
    }
    if set(malt["handoff"]["required_capabilities"]) != required:
        raise AssertionError("Malt handoff capabilities changed")

    active_ids = selection["active_family_ids"]
    if len(active_ids) != len(set(active_ids)):
        raise AssertionError("duplicate active family")
    expected_active = set(v3_families) - {"malt-m5/M-05"}
    if set(active_ids) != expected_active:
        raise AssertionError("active scope is not exactly v3 minus Malt")

    seen: list[str] = []
    seen_records: set[tuple[str, str]] = set()
    expected_milestones = ["PB-0", "PB-1", "PB-2", "PB-3"]
    projection = selection["milestone_projection"]
    if [item["id"] for item in projection] != expected_milestones:
        raise AssertionError("milestone order changed")
    for milestone in projection:
        for family_id in milestone["active_added_family_ids"]:
            if family_id not in expected_active:
                raise AssertionError(f"inactive family in milestone: {family_id}")
            if v3_milestone[family_id] != milestone["id"]:
                raise AssertionError(f"family moved milestones: {family_id}")
            seen.append(family_id)
            seen_records.update(identity(item) for item in v3_families[family_id]["records"])
        if milestone["cumulative_family_count"] != len(seen):
            raise AssertionError(f"family count mismatch: {milestone['id']}")
        if milestone["cumulative_record_count"] != len(seen_records):
            raise AssertionError(f"record count mismatch: {milestone['id']}")
    if seen != active_ids:
        raise AssertionError("active family order differs from milestone projection")

    active_families = [v3_families[family_id] for family_id in active_ids]
    computed = {
        "semantic_families": len(active_families),
        "records": len(seen_records),
        "projects": len({item["project_group"] for item in active_families}),
        "escape_families": sum(item["direction"] == "escape" for item in active_families),
        "blocked_families": sum(item["direction"] == "blocked" for item in active_families),
        "deferred_or_routed_semantic_families": predecessor["final_counts"]["deferred_semantic_families"] + len(routed),
    }
    if computed != selection["final_counts"]:
        raise AssertionError(f"final count mismatch: {computed}")
    if selection["external_validation_target"]["minimum_independent_projects"] < 6:
        raise AssertionError("external validation target weakened")
    if any(selection["historical_preservation"].values()):
        raise AssertionError("historical preservation flags must all remain false")

    for artifact in manifest["freeze_artifacts"]:
        path = ROOT / artifact["path"]
        if sha256(path) != artifact["sha256"]:
            raise AssertionError(f"freeze artifact hash mismatch: {artifact['path']}")
    print(json.dumps({
        "status": "pass",
        "active_families": len(active_families),
        "active_records": len(seen_records),
        "active_projects": computed["projects"],
        "routed_out": [item["semantic_family"] for item in routed],
        "destination": malt["destination_detector"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
