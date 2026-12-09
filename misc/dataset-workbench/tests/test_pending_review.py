"""The expansion archive must stay outside the active benchmark and its frozen scores."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

import pytest

WORKBENCH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKBENCH))
import coverage_matrix
import pending_review
import workbench


def test_candidate_is_disjoint_from_the_active_registry(tmp_path, monkeypatch):
    monkeypatch.setattr(workbench, "ROOT", tmp_path)
    monkeypatch.setattr(workbench, "DATA", tmp_path / "datasets")
    folder = workbench.DATA / "pending_review"
    path = folder / "manifest.json"
    case = folder / "new"
    ref = {"findings": [{"id": "M-01"}]}
    workbench.atomic_write(case / "description/assets/ref.json", workbench.json_bytes(ref))
    meta = {"case_id": "new", "evaluation_reference": {"details": "assets/ref.json"}, "sources": []}
    workbench.atomic_write(case / "description/case.json", workbench.json_bytes(meta))
    row = {"case_id": "new", "directory": workbench.rel(case), "findings": [
        {"scope": "window", "review_status": "pending_human_review", "root_id": "new/M-01"}]}
    index = {"window_cases": 1, "window_roots": 1, "supplement_cases": 0, "supplement_roots": 0, "cases": [row]}
    workbench.atomic_write(path, workbench.json_bytes(index))
    registration = {"pending_review": {"manifest": workbench.rel(path)}}
    assert not pending_review.validate(workbench, registration, {"old"})
    assert pending_review.validate(workbench, registration, {"old", "new"})
    assert pending_review.validate(workbench, {}, {"old"})
    workbench.atomic_write(path, workbench.json_bytes({**index, "window_roots": 2}))
    assert pending_review.validate(workbench, registration, {"old"})


def test_frozen_scores_require_unchanged_registered_cases(tmp_path):
    original = {"registry_version": 17, "cases": [{"case_id": "old"}]}
    raw = json.dumps(original).encode()
    (tmp_path / "registry.gz").write_bytes(gzip.compress(raw))
    snapshot = {"path": "registry.gz", "sha256": sha256(raw).hexdigest(), "version": 17}
    (tmp_path / "receipt.json").write_text(json.dumps({"registry_after": 18, "active_case_snapshot": snapshot}))
    current = {**original, "registry_version": 18, "pending_review": {"transfer_receipt": "receipt.json"}}
    assert coverage_matrix.evaluation_manifest(tmp_path, current) == original
    with pytest.raises(ValueError):
        coverage_matrix.evaluation_manifest(tmp_path, {**current, "cases": original["cases"] + [{"case_id": "new"}]})
