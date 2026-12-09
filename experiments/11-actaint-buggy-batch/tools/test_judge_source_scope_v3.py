"""Cumulative scope changes must bind exact bytes and retain prior decisions."""
from copy import deepcopy
import pytest
import judge_source_scope_v3 as scope


def fixture():
    text = "// File contracts/mock/A.sol\ncontract A {}\n// File contracts/test/B.sol\ncontract B {}\n// File contracts/P.sol\ncontract P {}\n"
    first = text.splitlines(keepends=True)
    after_a = "".join(first[2:]); after_b = "".join(first[4:])
    def transition(old, new, name, start, end, mapping):
        section = "".join(old.splitlines(keepends=True)[start - 1:end])
        contract = "A" if name.endswith("A.sol") else "B"
        return {"plan": {"case_id": "case", "source_path": "buggy/Input.sol", "old_sha256": scope.sha(old),
            "sha256": scope.sha(new), "selected_sections": [name], "excluded_sections": [{"original_path": name,
            "start_line": start, "end_line": end, "sha256": scope.sha(section), "contracts": [contract]}]},
            "original_text": old, "filtered_text": new, "line_map": mapping, "run": name}
    a = transition(text, after_a, "contracts/mock/A.sol", 1, 2, {3: 1, 4: 2, 5: 3, 6: 4})
    b = transition(after_a, after_b, "contracts/test/B.sol", 1, 2, {3: 1, 4: 2})
    result = {"case_id": "case", "sources": [{"path": "Input.sol", "text": text, "sha256": scope.sha(text)}],
        "report_blocks": [], "findings": [], "summary": {"known_tp": 1, "known_fn": 0, "known_reference_total": 1}}
    return result, [a, b]


def test_multiple_cleanups_preserve_frozen_source_and_metrics():
    result, chain = fixture(); out = scope.project(result, chain)
    assert out["sources"] == result["sources"]
    assert out["summary"]["known_tp"] == 1
    assert len(out["source_scope_projection"]["source_chains"]["Input.sol"]["transitions"]) == 2


def test_skipping_a_prior_cleanup_fails_closed():
    result, chain = fixture()
    with pytest.raises(Exception, match="discontinuous"):
        scope.project(result, chain[1:])


def test_rewriting_retained_bytes_fails_closed():
    result, chain = fixture(); chain[-1]["filtered_text"] += "// changed\n"
    chain[-1]["plan"]["sha256"] = scope.sha(chain[-1]["filtered_text"])
    with pytest.raises(Exception, match="retained bytes"):
        scope.project(result, chain)


def test_existing_scope_decision_is_preserved():
    result, chain = fixture()
    result["source_scope_projection"] = {"excluded_findings": [{"finding_id": "old"}], "user_request": "prior decision"}
    out = scope.project(result, chain)
    assert out["source_scope_projection"]["parent_source_scope_projection"] == result["source_scope_projection"]
    assert out["source_scope_projection"]["excluded_findings"] == [{"finding_id": "old"}]


def test_new_exclusion_does_not_rewrite_an_old_scope_verdict(monkeypatch):
    result, chain = fixture()
    result["report_blocks"] = [{"id": "a", "source": "Input.sol", "source_mapping": "Input.sol#2-2", "contract": "A"},
        {"id": "b", "source": "Input.sol", "source_mapping": "Input.sol#4-4", "contract": "B"}]
    old = {"id": "F-old", "status": "out_of_scope", "in_scope": False, "evidence": [{"block_id": "a"}], "scope_review": {"reviewer": "user", "reason": "prior"}}
    result["findings"] = [deepcopy(old), {"id": "F-new", "status": "fp", "in_scope": True, "evidence": [{"block_id": "b"}]}]
    result["source_scope_projection"] = {"excluded_findings": [{"finding_id": "F-old"}]}
    monkeypatch.setattr(scope.binary, "summarize", lambda value: deepcopy(result["summary"]))
    out = scope.project(result, chain)
    assert out["findings"][0] == old
    assert out["findings"][1]["status"] == "out_of_scope"
    assert [r["finding_id"] for r in out["source_scope_projection"]["newly_excluded_findings"]] == ["F-new"]


def test_known_gt_cannot_be_removed():
    result, chain = fixture()
    result["report_blocks"] = [{"id": "b", "source": "Input.sol", "source_mapping": "Input.sol#4-4", "contract": "B"}]
    result["findings"] = [{"id": "F-known", "status": "known_tp", "evidence": [{"block_id": "b"}]}]
    with pytest.raises(Exception, match="conflicts"):
        scope.project(result, chain)


def test_dependency_role_without_byte_deletion_is_supported():
    result,_=fixture();text=result['sources'][0]['text']
    row={'original_path':'contracts/test/B.sol','start_line':3,'end_line':4,
        'sha256':scope.sha('// File contracts/test/B.sol\ncontract B {}\n'),'contracts':['B']}
    role={'schema_version':1,'source_sha256':scope.sha(text),'dependency_only_sections':[row]}
    out=scope.project(result,[],{'Input.sol':role})
    assert out['source_scope_projection']['dependency_only_scopes']=={'Input.sol':role}
    assert out['sources']==result['sources']


def test_dependency_role_cannot_bind_another_source_version():
    result,_=fixture()
    with pytest.raises(Exception,match='Dependency role binding'):
        scope.project(result,[],{'Input.sol':{'schema_version':1,'source_sha256':'0'*64,'dependency_only_sections':[]}})
