from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path


EXPERIMENT = Path(__file__).resolve().parents[1]
ROOT = EXPERIMENT.parents[1]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


prepare_module = load_module("ac12_prepare", EXPERIMENT / "tools" / "prepare.py")


def test_prepared_index_and_hashes_are_consistent():
    index = prepare_module.prepare(ROOT, EXPERIMENT)
    assert index["sample_count"] == 5
    assert index["registered_case_count"] == 7
    assert index["canonical_gt_count"] == 8
    for group in index["groups"]:
        bundle = ROOT / group["bundle_path"]
        assert hashlib.sha256(bundle.read_bytes()).hexdigest() == group["bundle_sha256"]
        for source in group["sources"]:
            path = ROOT / source["registered_path"]
            assert hashlib.sha256(path.read_bytes()).hexdigest() == source["sha256"]


def test_model_bundles_do_not_expose_case_or_finding_ids():
    forbidden = [
        "mimo-h2", "maia-2023-09-h1", "maia-2023-09-h2", "traitforge-h6",
        "traitforge-m17", "yield-m7", "connext-h1", "AC-ROUTER-ALLOWANCE-01",
    ]
    for bundle in (EXPERIMENT / "inputs").glob("sample-*/bundle.txt"):
        text = bundle.read_text(encoding="utf-8")
        for value in forbidden:
            assert value not in text


def test_duplicate_sources_are_content_deduplicated():
    index = json.loads((EXPERIMENT / "inputs" / "index.json").read_text())
    groups = {item["sample_id"]: item for item in index["groups"]}
    assert groups["sample-02"]["source_count_registered"] == 7
    assert groups["sample-02"]["source_count_unique"] == 6
    assert groups["sample-03"]["source_count_registered"] == 3
    assert groups["sample-03"]["source_count_unique"] == 1


def test_yield_dependency_only_scope_is_bound_and_model_visible():
    scope = json.loads((EXPERIMENT / "inputs" / "sample-04" / "scope.json").read_text())
    sections = scope["sources"][0]["target_scope"]["dependency_only_sections"]
    assert len(sections) == 4
    assert all(section["sha256"] for section in sections)
    bundle = (EXPERIMENT / "inputs" / "sample-04" / "bundle.txt").read_text()
    assert "dependency_only_sections" in bundle
    assert "not independent audit targets" in bundle


def test_outline_covers_public_functions_and_relational_signals():
    mimo = (EXPERIMENT / "inputs" / "sample-01" / "bundle.txt").read_text()
    traitforge = (EXPERIMENT / "inputs" / "sample-03" / "bundle.txt").read_text()
    connext = (EXPERIMENT / "inputs" / "sample-05" / "bundle.txt").read_text()
    assert '"name":"setAutomation"' in mimo
    assert '"msg_sender"' in mimo
    assert '"name":"nuke"' in traitforge
    assert '"approval_for_all"' in traitforge
    assert '"name":"addLiquidity"' in connext
    assert '"transfer_from"' in connext

