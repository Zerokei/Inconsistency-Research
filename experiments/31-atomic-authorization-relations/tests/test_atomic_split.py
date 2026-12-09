from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/31-atomic-authorization-relations"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_v2_counts_and_budget() -> None:
    index = load(EXP / "results/index-v2.json")
    assert index["model_calls"] == 0
    assert index["production_isolation"]["violation_count"] == 0
    assert index["totals"] == {
        "atoms": 28,
        "estimated_source_tokens": 17132,
        "model_input_bytes": 102403,
        "oversized_packets": 0,
        "packet_source_bytes": 68516,
        "packets": 10,
        "projects": 4,
    }
    counts = {row["sample_id"]: (row["atoms"], row["packets"]) for row in index["projects"]}
    assert counts == {
        "sample-002": (7, 3),
        "sample-041": (7, 2),
        "sample-054": (13, 4),
        "sample-30": (1, 1),
    }
    for project in index["projects"]:
        assigned = [atom_id for packet in project["packet_index"] for atom_id in packet["atom_ids"]]
        expected = [atom["atom_id"] for atom in project["atom_index"]]
        assert sorted(assigned) == sorted(expected)
        assert len(assigned) == len(set(assigned))
        assert all(len(packet["atom_ids"]) <= 4 for packet in project["packet_index"])
        assert all(not packet["oversized"] for packet in project["packet_index"])


def test_exposed_relations_complete_in_one_atom_and_packet() -> None:
    evidence = load(EXP / "evaluation/evidence-v2.json")
    assert evidence["summary"] == {
        "complete_in_single_atom": 4,
        "complete_in_single_packet": 4,
        "relations": 4,
    }
    assert all(row["matching_atom_ids"] for row in evidence["relations"])
    assert all(row["matching_packet_ids"] for row in evidence["relations"])


def test_manifest_and_artifact_hashes() -> None:
    manifest = load(EXP / "manifest.json")
    bindings = [
        manifest["dataset_manifest"],
        *manifest["production"].values(),
        *manifest["evaluation"].values(),
        *manifest["measurements"].values(),
    ]
    for binding in bindings:
        path = ROOT / binding["path"]
        assert path.is_file()
        assert digest(path) == binding["sha256"]
    index = load(EXP / "results/index-v2.json")
    for project in index["projects"]:
        for atom in project["atom_index"]:
            assert digest(ROOT / atom["path"]) == atom["sha256"]
        for packet in project["packet_index"]:
            assert digest(ROOT / packet["packet"]["path"]) == packet["packet"]["sha256"]
            assert digest(ROOT / packet["model_input"]["path"]) == packet["model_input"]["sha256"]


def test_registered_project_sizes() -> None:
    result = load(EXP / "results/project-size-v1.json")
    rows = {row["project"]: row for row in result["projects"]}
    expected = {
        "BendDAO": (6, 6733, 3666, 5, 8, 19, 332, 7, 3),
        "TIME / TokenERC20": (7, 1333, 684, 8, 2, 1, 80, 7, 2),
        "Holograph": (1, 17231, 5569, 39, 36, 4, 835, 13, 4),
        "MIMO": (1, 697, 287, 4, 1, 2, 33, 1, 1),
    }
    for project, values in expected.items():
        row = rows[project]
        kinds = row["unique_named_types_by_kind"]
        actual = (
            row["physical_source_files"],
            row["physical_lines"],
            row["code_lines_without_comments"],
            kinds["contracts"],
            kinds["interfaces"],
            kinds["libraries"],
            row["callable_declaration_occurrences"],
            row["atomic_split"]["atoms"],
            row["atomic_split"]["packets"],
        )
        assert actual == values
