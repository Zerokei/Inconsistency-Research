"""Test scope exclusion without erasing source, judgments, or matching results."""
from copy import deepcopy
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import judge_source_scope_v1 as scope


def fixture():
    source = "contract MockX {}\ncontract Real {}\n"
    digest = hashlib.sha256(source.encode()).hexdigest()
    plan = {"case_id": "sample", "source_path": "buggy/A.sol", "old_sha256": digest, "sha256": "new",
            "excluded_sections": [{"start_line": 1, "end_line": 1, "contracts": ["MockX"],
                                  "original_path": "contracts/mocks/MockX.sol"}]}
    result = {"case_id": "sample", "sources": [{"path": "A.sol", "sha256": digest, "text": source}],
        "report_blocks": [{"id": "B-1", "source": "A.sol", "source_mapping": "A.sol#1-1", "contract": "A.sol::MockX"},
                          {"id": "B-2", "source": "A.sol", "source_mapping": "A.sol#2-2", "contract": "A.sol::Real"}],
        "findings": [{"id": "F-1", "in_scope": True, "status": "evaluation_incomplete", "evidence": [{"block_id": "B-1"}]},
                     {"id": "F-2", "in_scope": True, "status": "known_tp", "evidence": [{"block_id": "B-2"}], "reference_ids": ["V-1"]}],
        "summary": {"known_tp": 1, "known_fn": 0, "known_reference_total": 1, "known_recall_status": "complete"},
        "gt_readiness_status": "ready", "extraction_status": "complete", "alignment_status": "complete",
        "errors": [{"finding_id": "F-1", "message": "failed"}], "alignment": []}
    return result, plan


def test_excluded_error_is_archived_and_known_gt_preserved():
    original, plan = fixture()
    snapshot = deepcopy(original)
    result = scope.project(original, plan)
    assert original == snapshot
    assert result["findings"][0]["status"] == "out_of_scope"
    assert result["errors"] == []
    assert result["source_scope_projection"]["historical_excluded_errors"] == snapshot["errors"]
    assert result["summary"]["known_tp"] == 1 and result["summary"]["fp"] == 0
    assert result["sources"] == original["sources"]


def test_mixed_report_cannot_be_silently_dropped():
    result, plan = fixture()
    result["findings"][0]["evidence"].append({"block_id": "B-2"})
    with pytest.raises(ValueError, match="Mixed"):
        scope.project(result, plan)


@pytest.mark.parametrize("field,value", [("status", "known_tp"), ("human_review", {"decision": "tp"})])
def test_known_gt_and_human_decisions_cannot_be_discarded(field, value):
    result, plan = fixture()
    result["findings"][0][field] = value
    with pytest.raises(ValueError, match="human decision"):
        scope.project(result, plan)
