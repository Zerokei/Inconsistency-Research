#!/usr/bin/env python3
"""Private, deterministic evidence-sufficiency audit for decision packet v2.

This evaluator may use development GT identities.  Its output is never model
visible; it verifies that the general packet changes actually preserve the
evidence shapes that motivated the v2 iteration.
"""

from __future__ import annotations

from typing import Any

from exp27_support import EXP_DIR, load_json, rel, sha256_file, write_json


INDEX = EXP_DIR / "inputs/decision-v2/index.json"
OUTPUT = EXP_DIR / "evaluation/decision-v2-evidence-audit.json"

PROJECTS = {
    "holograph-m1": "project27-1f8d093be98a4e030415",
    "rabbithole-h1": "project27-20d73a4477b23829c00b",
    "benddao-h7": "project27-6c13bccea28b0ae7796f",
    "basin-h1": "project27-7504caac2fcdba6cb68c",
    "malt-m5": "project27-88ab0fa957bf5837721b",
    "pooltogether-draw-h2": "project27-fce3e78c2fdb9f0b63f4",
}


def _handles(value: Any, prefix: str) -> set[str]:
    output: set[str] = set()
    if isinstance(value, str) and value.startswith(prefix):
        output.add(value)
    elif isinstance(value, dict):
        for child in value.values():
            output.update(_handles(child, prefix))
    elif isinstance(value, list):
        for child in value:
            output.update(_handles(child, prefix))
    return output


def _payloads() -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    index = load_json(INDEX)
    payloads = {
        row["opaque_project_id"]: load_json(EXP_DIR.parents[1] / row["path"])
        for row in index["inputs"]
    }
    return index, payloads


def _closure_names(payload: dict[str, Any], entry_ref: str) -> set[str]:
    return {
        row["target_facts"]["canonical_name"]
        for row in payload["authorization_closures"]
        if row["entry_ref"] == entry_ref
    }


def audit() -> dict[str, Any]:
    index, payloads = _payloads()

    source_checks = []
    for row in index["inputs"]:
        payload = payloads[row["opaque_project_id"]]
        catalog = {
            item["source_ref_id"] for item in payload["source_ref_catalog"]
        }
        used = _handles(payload, "src27-")
        source_checks.append({
            "opaque_project_id": row["opaque_project_id"],
            "input_bytes": row["bytes"],
            "below_transport_ceiling": row["bytes"] < 1_048_000,
            "source_refs_closed": used <= catalog,
            "missing_source_refs": sorted(used - catalog),
        })

    basin = payloads[PROJECTS["basin-h1"]]
    basin_names = _closure_names(basin, "entry-3d940d259ab23a3951db")
    bend = payloads[PROJECTS["benddao-h7"]]
    bend_names = _closure_names(bend, "entry-904e49ee9be5e16c2518")
    rabbit = payloads[PROJECTS["rabbithole-h1"]]
    rabbit_entries = [
        "entry-ee1dddc1cbb065c9d037",
        "entry-9fa1d05e6a00d55bf1a4",
        "entry-7362f23d9c427474410c",
    ]
    closure_checks = [
        {
            "case_id": "basin-h1",
            "finding_id": "H-01",
            "entry_ref": "entry-3d940d259ab23a3951db",
            "required_name_fragment": "_authorizeUpgrade",
            "observed_names": sorted(basin_names),
            "sufficient": any("_authorizeUpgrade" in name for name in basin_names),
        },
        {
            "case_id": "benddao-h7",
            "finding_id": "H-07",
            "entry_ref": "entry-904e49ee9be5e16c2518",
            "required_name_fragment": "executeIsolateLiquidate",
            "observed_names": sorted(bend_names),
            "sufficient": any("executeIsolateLiquidate" in name for name in bend_names),
        },
        {
            "case_id": "rabbithole-h1",
            "finding_id": "H-01",
            "entry_refs": rabbit_entries,
            "required_name_fragment": "onlyMinter",
            "observed_by_entry": {
                entry: sorted(_closure_names(rabbit, entry))
                for entry in rabbit_entries
            },
            "sufficient": all(
                any("onlyMinter" in name for name in _closure_names(rabbit, entry))
                for entry in rabbit_entries
            ),
        },
    ]

    holograph = payloads[PROJECTS["holograph-m1"]]
    holograph_entry = "entry-1449c73b411979eb191b"
    selected = {item["entry_ref"]: item for item in holograph["entries"]}
    holograph_names = _closure_names(holograph, holograph_entry)
    caller_context_check = {
        "case_id": "holograph-m1",
        "finding_id": "M-01",
        "entry_ref": holograph_entry,
        "selected": holograph_entry in selected,
        "selection_source": selected.get(holograph_entry, {}).get("selection_source"),
        "hook_closures": sorted(holograph_names),
        "sufficient": (
            holograph_entry in selected
            and selected[holograph_entry]["selection_source"] == "caller_context_lane_v2"
            and any("beforeSafeTransfer" in name for name in holograph_names)
        ),
    }

    malt = payloads[PROJECTS["malt-m5"]]
    malt_pair = {
        "entry-8999cdaf87c5fe7ba3b9",
        "entry-d0c1305762a6c838d391",
    }
    matching_relations = [
        row for row in malt["relation_packets"]
        if set(row["entry_refs"]) == malt_pair
    ]
    relation_check = {
        "case_id": "malt-m5",
        "finding_id": "M-05",
        "entry_refs": sorted(malt_pair),
        "matching_relation_refs": [row["relation_ref"] for row in matching_relations],
        "relation_kinds": sorted({
            kind for row in matching_relations for kind in row["relation_kinds"]
        }),
        "sufficient": bool(matching_relations),
    }

    pool = payloads[PROJECTS["pooltogether-draw-h2"]]
    pool_authorities = [
        row for row in pool["authority_candidates"]
        if row["name"] == "rngAuctionRelayer"
    ]
    authority_check = {
        "case_id": "pooltogether-draw-h2",
        "finding_id": "H-02",
        "entry_ref": "entry-25ef0a46463277f02d2d",
        "candidate_name": "rngAuctionRelayer",
        "candidate_refs": [row["authority_candidate_ref"] for row in pool_authorities],
        "associated": any(
            any(
                item["entry_ref"] == "entry-25ef0a46463277f02d2d"
                for item in row["associated_entries"]
            )
            for row in pool_authorities
        ),
    }
    authority_check["sufficient"] = authority_check["associated"]

    all_checks = [
        *(item["below_transport_ceiling"] and item["source_refs_closed"] for item in source_checks),
        *(item["sufficient"] for item in closure_checks),
        caller_context_check["sufficient"],
        relation_check["sufficient"],
        authority_check["sufficient"],
    ]
    return {
        "schema_version": "semantic-decision-v2-evidence-audit-v1",
        "status": "pass" if all(all_checks) else "fail",
        "model_visible": False,
        "input_index": {
            "path": rel(INDEX),
            "sha256": sha256_file(INDEX),
        },
        "transport_and_source_checks": source_checks,
        "authorization_closure_checks": closure_checks,
        "caller_context_lane_check": caller_context_check,
        "relation_packet_check": relation_check,
        "authority_candidate_check": authority_check,
        "summary": {
            "projects": len(source_checks),
            "projects_below_transport_ceiling": sum(
                item["below_transport_ceiling"] for item in source_checks
            ),
            "projects_with_closed_source_refs": sum(
                item["source_refs_closed"] for item in source_checks
            ),
            "authorization_closure_checks_passed": sum(
                item["sufficient"] for item in closure_checks
            ),
            "caller_context_lane_passed": caller_context_check["sufficient"],
            "relation_packet_passed": relation_check["sufficient"],
            "authority_candidate_passed": authority_check["sufficient"],
        },
    }


def main() -> None:
    result = audit()
    write_json(OUTPUT, result, replace=True)
    print(
        f"v2 evidence audit {result['status']}: "
        f"projects={result['summary']['projects']} "
        f"closures={result['summary']['authorization_closure_checks_passed']}/3"
    )


if __name__ == "__main__":
    main()
