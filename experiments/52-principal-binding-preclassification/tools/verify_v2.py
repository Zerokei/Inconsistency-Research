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


def identities(records: list[dict[str, Any]]) -> list[tuple[str, str]]:
    return [(record["case_id"], record["finding_id"]) for record in records]


def main() -> None:
    selection_path = EXPERIMENT / "selection/principal-binding-core-v2.json"
    spec_path = EXPERIMENT / "spec/principal-binding-core-v2.json"
    manifest_path = EXPERIMENT / "manifest-v2.json"

    selection = load_json(selection_path)
    spec = load_json(spec_path)
    manifest = load_json(manifest_path)

    source_v1_path = ROOT / selection["source_cohort_v1"]["path"]
    if sha256(source_v1_path) != selection["source_cohort_v1"]["sha256"]:
        raise AssertionError("source cohort v1 hash mismatch")
    source_v1 = load_json(source_v1_path)

    if sha256(spec_path) != selection["risk_class_spec"]["sha256"]:
        raise AssertionError("v2 risk class spec hash mismatch")
    if spec["class_id"] != "principal_binding_core":
        raise AssertionError("unexpected v2 class id")

    active = selection["active_development"]
    checkpoint = selection["frozen_checkpoint"]
    neighbors = selection["legal_neighbor_requirements"]
    sentinels = selection["cross_class_sentinels"]

    active_ids = identities(active)
    checkpoint_ids = identities(checkpoint)
    sentinel_ids = identities(sentinels)
    v1_ids = set(identities(source_v1["proposed_in_class"]))

    if len(active_ids) != len(set(active_ids)):
        raise AssertionError("duplicate active identity")
    if len(checkpoint_ids) != len(set(checkpoint_ids)):
        raise AssertionError("duplicate checkpoint identity")
    if set(active_ids) & set(checkpoint_ids):
        raise AssertionError("active and checkpoint overlap")
    if not set(active_ids + checkpoint_ids).issubset(v1_ids):
        raise AssertionError("v2 focus contains an identity outside frozen v1 proposal")

    prior = load_json(ROOT / "misc/writing/semantic-preclassification.json")
    prior_ids = {(record["case_id"], record["finding_id"]) for record in prior["records"]}
    if not set(sentinel_ids).issubset(prior_ids):
        raise AssertionError("unknown cross-class sentinel")

    neighbor_ids = [(record["case_id"], next(item["finding_id"] for item in active if item["case_id"] == record["case_id"])) for record in neighbors]
    if set(neighbor_ids) != set(active_ids):
        raise AssertionError("legal-neighbor requirements do not cover active set exactly")

    expected_counts = {
        "active_development": len(active),
        "frozen_checkpoint": len(checkpoint),
        "legal_neighbor_requirements": len(neighbors),
        "cross_class_sentinels": len(sentinels),
    }
    if selection["counts"] != expected_counts:
        raise AssertionError("v2 count summary mismatch")

    if {record["direction"] for record in active} != {"escape", "blocked"}:
        raise AssertionError("active set must preserve both escape and blocked directions")
    if {record["predicate_kind"] for record in active} != {
        "guard_subject_binding",
        "authorization_query_subject_binding",
    }:
        raise AssertionError("active set contains a deferred subtype")

    for artifact in manifest["freeze_artifacts"]:
        path = ROOT / artifact["path"]
        if sha256(path) != artifact["sha256"]:
            raise AssertionError(f"freeze artifact hash mismatch: {artifact['path']}")

    print(
        json.dumps(
            {
                "status": "pass",
                "active_development": active_ids,
                "frozen_checkpoint": checkpoint_ids,
                "cross_class_sentinels": sentinel_ids,
                "v1_proposed_records_preserved": len(source_v1["proposed_in_class"]),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
