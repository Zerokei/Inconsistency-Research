from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/62-protected-object-role-contrast-audit"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_final_denominators_and_metrics() -> None:
    result = load(EXP / "results/object-role-audit-v1.json")
    records = result["records"]
    assert [row["ordinal"] for row in records] == list(range(1, 174))
    assert len({(row["identity"]["case_id"], row["identity"]["finding_id"]) for row in records}) == 173
    raw = result["summary"]["raw_findings"]
    canonical = result["summary"]["canonical_mechanisms"]
    assert (raw["total"], raw["anchored"], raw["anchored_and_strong"], raw["direct"]) == (173, 145, 81, 31)
    assert (canonical["total"], canonical["anchored"], canonical["anchored_and_strong"], canonical["direct"]) == (153, 125, 77, 27)
    assert result["summary"]["root_adjudication_count"] == 28


def test_semantic_invariants() -> None:
    records = load(EXP / "results/object-role-audit-v1.json")["records"]
    anchored_kinds = {"local_storage", "external_state_effect"}
    for row in records:
        assert row["anchored"] is (row["anchor_kind"] in anchored_kinds)
        if row["formal_filter_fit"] == "direct":
            assert row["anchored"]
            assert row["comparison_kind"] == "strong_same_object"
        if row["comparison_kind"] == "strong_same_object":
            assert row["comparison_path"]
        assert row["review"]["source_expert_reviewed"] is True
        assert row["review"]["root_reviewed"] is True


def test_source_refs_are_real_and_bounded() -> None:
    records = load(EXP / "results/object-role-audit-v1.json")["records"]
    for row in records:
        assert row["source_refs"]
        for ref in row["source_refs"]:
            source = ROOT / ref["path"]
            assert source.is_file()
            line_count = len(source.read_text(encoding="utf-8", errors="replace").splitlines())
            assert 1 <= ref["start_line"] <= ref["end_line"] <= line_count


def test_boundary_adjudications_are_preserved() -> None:
    records = {row["ordinal"]: row for row in load(EXP / "results/object-role-audit-v1.json")["records"]}
    assert records[43]["anchor_kind"] == "local_storage"
    assert records[43]["comparison_kind"] == "strong_same_object"
    for ordinal in (6, 49, 86, 90, 94, 97, 107):
        assert records[ordinal]["comparison_kind"] == "weak_policy_only"
        assert records[ordinal]["review"]["root_adjudicated"] is True
    for ordinal in (11, 12, 14, 17, 19, 22, 29, 33, 38, 40, 42, 43, 47, 50, 55, 57, 62, 74, 125, 166, 169):
        assert records[ordinal]["comparison_kind"] == "strong_same_object"


def test_vader_duplicate_projection() -> None:
    records = {row["ordinal"]: row for row in load(EXP / "results/object-role-audit-v1.json")["records"]}
    duplicate_ordinals = [ordinal for ordinal, row in records.items() if not row["canonical_projection"]["is_canonical"]]
    assert len(duplicate_ordinals) == 20
    assert records[145]["canonical_projection"]["canonical_ordinal"] == 134
    assert records[165]["canonical_projection"]["canonical_ordinal"] == 143

