from __future__ import annotations

import importlib.util
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parents[1]


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_adjudication_template_covers_frozen_validation_and_controls():
    score = load("ac14_test_score", HERE / "tools" / "score.py")
    value = score.make_template()
    assert len(value["samples"]) == 18
    assert len(value["benign_controls"]) == 12
    assert sum(item["cross_boundary"] for item in value["samples"]) == 8
    rabbit = next(item for item in value["samples"] if item["sample_id"] == "sample-22")
    assert len(rabbit["oracle_claims"]) == 2
    assert all(set(item["dimensions"]) == set(score.DIMENSIONS) for sample in value["samples"] for item in sample["oracle_claims"])
