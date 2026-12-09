"""Approved test scope can move evidence, never change facts or invent human review."""
from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import source_scope_pruning_v2 as scope

ROOT = Path(__file__).resolve().parents[3]


def test_arbitrary_production_section_cannot_be_selected():
    raw = b"// File contracts/Attack.sol\ncontract Attack {}\n"
    with pytest.raises(ValueError, match="exact-source"):
        scope.prune(raw, ["contracts/Attack.sol"])


def test_interleaved_production_contract_is_preserved():
    raw = (b"// File contracts/mocks/MockA.sol\nlibrary MockA {}\n"
           b"// File contracts/XVader.sol\ncontract XVader {}\n"
           b"// File contracts/mocks/MockB.sol\ncontract MockB {}\n")
    new, mapping, removed = scope.prune(raw, ["contracts/mocks/MockA.sol", "contracts/mocks/MockB.sol"])
    assert new == b"// File contracts/XVader.sol\ncontract XVader {}\n"
    assert mapping == {3: 1, 4: 2}
    assert removed[0]["contracts"] == ["MockA"]


def finding():
    f = {"id": "AC-INIT", "description": "First configuration can be claimed.",
         "source_scope": {"files": [{"path": "buggy/A.sol", "sha256": "old"}]},
         "locations": [{"path": "buggy/A.sol", "start_line": 6, "end_line": 7}],
         "evidence": [{"path": "buggy/A.sol", "start_line": 6, "end_line": 7,
                       "sha256": "old", "quote": "contract Production {}"}],
         "qualifications": [{"kind": "unknown", "statement": "Uninitialized instance required."}],
         "review": {"status": "human_reviewed", "review_type": "human", "reviewer": "user",
                    "reviewed_at": "2026-11-01T00:00:00Z", "note": "User accepted conditional finding."}}
    f["review"]["reviewed_content_sha256"] = scope.refs.content_hash(f)
    return f


@pytest.mark.parametrize("status,review_type,reviewer", [
    ("human_reviewed", "human", "user"), ("source_checked", "agent_source_review", "prior-agent")])
def test_mechanical_rebind_preserves_decision_and_records_its_parent(status, review_type, reviewer):
    f = finding()
    f["review"].update(status=status, review_type=review_type, reviewer=reviewer)
    before = deepcopy(f)
    scope.rebind_finding(f, "buggy/A.sol", {6: 3, 7: 4}, "old", "new", "run", "now")
    assert f["locations"][0]["start_line"] == 3
    assert f["evidence"][0]["quote"] == before["evidence"][0]["quote"]
    assert f["description"] == before["description"]
    assert f["qualifications"] == before["qualifications"]
    for key in ("status", "review_type", "reviewer", "reviewed_at", "note"):
        assert f["review"][key] == before["review"][key]
    event = f["review"]["source_rebindings"][-1]
    assert event["parent_review"] == before["review"]
    assert event["new_human_review"] is False
    assert f["review"]["reviewed_content_sha256"] == scope.refs.content_hash(f)


def test_cannot_rebind_removed_evidence_or_stale_review():
    f = finding()
    with pytest.raises(ValueError, match="intersects"):
        scope.rebind_finding(f, "buggy/A.sol", {6: 3}, "old", "new", "run", "now")
    f = finding()
    f["description"] = "Changed after review"
    with pytest.raises(ValueError, match="Prior review"):
        scope.rebind_finding(f, "buggy/A.sol", {6: 3, 7: 4}, "old", "new", "run", "now")
