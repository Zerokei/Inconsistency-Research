#!/usr/bin/env python3
"""Verify the current semantic preclassification and its 176-record migration."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from build_semantic_preclassification import (
    CANDIDATE_IDENTITIES,
    CATEGORIES,
    MANIFEST,
    OUTPUT_JSON,
    PARTS,
    ROOT,
    expected_inventory,
    load_json,
    validate,
)


ARCHIVE = (
    ROOT
    / "misc"
    / "writing"
    / "archive"
    / "semantic-preclassification-2026-11-10-176-records"
)
ARCHIVE_PARTS = [
    ARCHIVE / "semantic-preclassification-part-a.json",
    ARCHIVE / "semantic-preclassification-part-b.json",
    ARCHIVE / "semantic-preclassification-part-c.json",
]

EXCLUDED_IDENTITIES = {
    (
        "dc-bsc-0x274b3e185c9c8f4ddef79cb9a8dc0d94f73a7675-01-report",
        "V-1",
    ),
    ("salty-h1", "H1"),
    ("stader-m11", "M11"),
}
OVERRIDDEN_IDENTITIES = {
    ("malt-m5", "M-05"),
    ("mimo-m6", "M-06"),
    ("vader-m1", "M-01"),
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def records_from(paths: list[Path]) -> list[dict]:
    records = [record for path in paths for record in load_json(path)]
    return sorted(records, key=lambda row: row["ordinal"])


def main() -> None:
    manifest = load_json(MANIFEST)
    categories = load_json(CATEGORIES)
    category_names = {
        value["id"]: name
        for name, value in categories.items()
        if name != "_retired" and isinstance(value, dict)
    }
    expected = expected_inventory(manifest, category_names)
    records = records_from(PARTS)
    validate(records, expected)

    assert len({row["case_id"] for row in records}) == 117
    assert len(records) == 173
    assert [len(load_json(path)) for path in PARTS] == [58, 59, 56]
    assert [(part[0]["ordinal"], part[-1]["ordinal"]) for part in map(load_json, PARTS)] == [
        (1, 58),
        (59, 117),
        (118, 173),
    ]

    archived = records_from(ARCHIVE_PARTS)
    archived_by_identity = {
        (row["case_id"], row["finding_id"]): row for row in archived
    }
    current_by_identity = {
        (row["case_id"], row["finding_id"]): row for row in records
    }
    assert set(archived_by_identity) - set(current_by_identity) == EXCLUDED_IDENTITIES
    assert not (set(current_by_identity) - set(archived_by_identity))

    ignored_fields = {"ordinal", "old_categories"}
    for identity in set(current_by_identity) - OVERRIDDEN_IDENTITIES:
        archived_record = archived_by_identity[identity]
        current_record = current_by_identity[identity]
        assert {
            key: value
            for key, value in archived_record.items()
            if key not in ignored_fields
        } == {
            key: value
            for key, value in current_record.items()
            if key not in ignored_fields
        }, identity

    expected_targets = {
        ("malt-m5", "M-05"): (103, "high"),
        ("mimo-m6", "M-06"): (109, "medium"),
        ("vader-m1", "M-01"): (144, "high"),
    }
    for identity, (ordinal, confidence) in expected_targets.items():
        row = current_by_identity[identity]
        assert (
            row["ordinal"],
            row["primary"],
            row["control_direction"],
            row["confidence"],
            row["secondary"],
        ) == (ordinal, "relation_only", "escape", confidence, [])

    primary_counts = Counter(row["primary"] for row in records)
    assert primary_counts == Counter(
        {
            "governance_control": 83,
            "ownership_consent": 41,
            "issuance_credential": 15,
            "trusted_source": 14,
            "delegated_execution": 10,
            "relation_only": 10,
        }
    )
    assert Counter(row["control_direction"] for row in records) == Counter(
        {"escape": 167, "blocked": 6}
    )
    assert Counter(row["confidence"] for row in records) == Counter(
        {"high": 148, "medium": 25}
    )
    assert Counter(
        item for row in records for item in row["secondary"]
    ) == Counter(
        {
            "issuance_credential": 6,
            "delegated_execution": 4,
            "trusted_source": 3,
            "ownership_consent": 1,
            "governance_control": 1,
        }
    )

    unique_groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for record, source in zip(records, expected, strict=True):
        unique_groups[(source["finding_id"], source["description"])].append(record)
    assert len(unique_groups) == 153
    unique_primary = Counter(group[0]["primary"] for group in unique_groups.values())
    assert unique_primary == Counter(
        {
            "governance_control": 67,
            "ownership_consent": 37,
            "issuance_credential": 15,
            "trusted_source": 14,
            "delegated_execution": 10,
            "relation_only": 10,
        }
    )
    repeated = [group for group in unique_groups.values() if len(group) > 1]
    assert len(repeated) == 10
    assert all(len(group) == 3 for group in repeated)
    assert all(
        {row["case_id"] for row in group} == {"vader-h14", "vader-m1", "vader-m11"}
        for group in repeated
    )

    payload = load_json(OUTPUT_JSON)
    assert payload["records"] == records
    assert payload["record_count"] == 173
    assert payload["unique_finding_count"] == 153
    candidate_refs = payload["candidate_extensions"]["eligibility_policy"]
    for group, identities in CANDIDATE_IDENTITIES.items():
        assert [
            (entry["case_id"], entry["finding_id"])
            for entry in candidate_refs[group]
        ] == identities
        assert [entry["ordinal"] for entry in candidate_refs[group]] == [
            current_by_identity[identity]["ordinal"] for identity in identities
        ]

    print(
        json.dumps(
            {
                "cases": 117,
                "records": 173,
                "unique_findings": 153,
                "primary": primary_counts,
                "direction": Counter(
                    row["control_direction"] for row in records
                ),
                "confidence": Counter(row["confidence"] for row in records),
                "manifest_sha256": sha256(MANIFEST),
                "categories_sha256": sha256(CATEGORIES),
                "combined_json_sha256": sha256(OUTPUT_JSON),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
