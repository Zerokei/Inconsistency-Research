from __future__ import annotations

import json
from pathlib import Path


EXP = Path(__file__).resolve().parents[1]


def test_prepared_inputs_have_expected_counts() -> None:
    index = json.loads((EXP / "results/input-index-v1.json").read_text(encoding="utf-8"))
    assert index["summary"] == {
        "development_projects": 3,
        "validation_projects": 14,
        "project_packages": 17,
        "judgment_development": 3,
        "judgment_findings": 14,
        "judgment_legal_controls": 10,
    }


def test_model_visible_packages_do_not_expose_dataset_paths_or_oracle_claims() -> None:
    forbidden_text = ("datasets/test_cases", "ACTaint", "evaluation/oracle")

    def inspect(value: object, path: Path) -> None:
        if isinstance(value, dict):
            assert "claim" not in value, f"Oracle claim key leaked into {path}"
            assert "finding_id" not in value, f"finding ID leaked into {path}"
            for child in value.values():
                inspect(child, path)
        elif isinstance(value, list):
            for child in value:
                inspect(child, path)
        elif isinstance(value, str):
            for forbidden in forbidden_text:
                assert forbidden not in value, f"{forbidden!r} leaked into {path}"

    for root in (EXP / "inputs/projects-v1", EXP / "inputs/judgment-v1"):
        for path in root.rglob("*"):
            if not path.is_file() or path.suffix == ".sol":
                continue
            text = path.read_text(encoding="utf-8")
            if path.suffix == ".json":
                inspect(json.loads(text), path)
            else:
                inspect(text, path)


def test_all_project_sources_match_bound_hashes() -> None:
    index = json.loads((EXP / "results/input-index-v1.json").read_text(encoding="utf-8"))
    import hashlib

    for project in index["projects"]:
        for source in project["sources"]:
            path = EXP.parents[1] / source["input_path"]
            assert hashlib.sha256(path.read_bytes()).hexdigest() == source["sha256"]

