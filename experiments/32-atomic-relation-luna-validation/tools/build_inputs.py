#!/usr/bin/env python3
"""Freeze experiment 31 relation packets as experiment 32 model inputs."""

from __future__ import annotations

from common32 import EXP_DIR, load_json, rel, repo_path, sha256_file, verify, write_json


UPSTREAM = {
    "path": "experiments/31-atomic-authorization-relations/results/index-v2.json",
    "sha256": "872a796feda303fa768efa4c779c9fff183547cd953fd01c4c7e6dfd7ddca326",
}
OUTPUT = EXP_DIR / "inputs/index-v1.json"


def build() -> dict:
    upstream_path = verify(UPSTREAM["path"], UPSTREAM["sha256"])
    upstream = load_json(upstream_path)
    if upstream["production_isolation"]["violation_count"] != 0 or upstream["model_calls"] != 0:
        raise RuntimeError("upstream packet isolation gate failed")
    rows = []
    for project in upstream["projects"]:
        for packet_row in project["packet_index"]:
            input_path = repo_path(packet_row["model_input"]["path"])
            packet_path = repo_path(packet_row["packet"]["path"])
            if sha256_file(input_path) != packet_row["model_input"]["sha256"]:
                raise RuntimeError(f"input changed: {packet_row['packet_id']}")
            if sha256_file(packet_path) != packet_row["packet"]["sha256"]:
                raise RuntimeError(f"packet changed: {packet_row['packet_id']}")
            packet = load_json(packet_path)
            atoms = [
                {
                    "atom_id": atom["atom_id"],
                    "family": atom["family"],
                    "entry_refs": atom["entry_refs"],
                    "evidence_refs": atom["source_unit_refs"],
                }
                for atom in packet["atoms"]
            ]
            rows.append(
                {
                    "packet_id": packet_row["packet_id"],
                    "sample_id": project["sample_id"],
                    "opaque_project_id": project["opaque_project_id"],
                    "packet_family": packet_row["packet_family"],
                    "atoms": atoms,
                    "packet": packet_row["packet"],
                    "model_input": packet_row["model_input"],
                    "source_bytes": packet_row["source_bytes"],
                    "estimated_source_tokens": packet_row["estimated_source_tokens"],
                }
            )
    rows.sort(key=lambda item: (item["model_input"]["bytes"], item["packet_id"]))
    result = {
        "schema_version": "atomic-relation-model-input-index-v1",
        "status": "frozen_before_first_model_turn",
        "upstream": UPSTREAM,
        "packets": rows,
        "execution_order": [row["packet_id"] for row in rows],
        "totals": {
            "projects": len({row["sample_id"] for row in rows}),
            "packets": len(rows),
            "atoms": sum(len(row["atoms"]) for row in rows),
            "model_input_bytes": sum(row["model_input"]["bytes"] for row in rows),
        },
        "production_isolation": upstream["production_isolation"],
        "model_calls": 0,
    }
    write_json(OUTPUT, result)
    return result


def main() -> int:
    result = build()
    print(f"packets={result['totals']['packets']} atoms={result['totals']['atoms']} bytes={result['totals']['model_input_bytes']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
