"""Offline regressions. Fabricated replies below are test fixtures, not verdicts."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest

import judge_scoped_screen_v1 as scoped
import judge_local_read_v7 as local

EXP = Path(__file__).resolve().parents[1]
CASE = EXP / "evaluation/judge-tranches/20261031-rule-rejudge7-v1-run/cases/sample-2d4c7953cec60102b02e"


@pytest.fixture
def parent():
    return json.loads((CASE / "result.json").read_text())


def finding(parent, fid):
    return next(f for f in parent["findings"] if f["id"] == fid)


def fixture_reply(payload, parent, decision="fp"):
    """Synthetic source-bound reply; NOT a review of the real Vader case."""
    scope = payload["report_scope"]
    evidence, checks = [], []
    for t in scope:
        f = t["reported_functions"][0] if t["reported_functions"] else t
        source = next(s for s in parent["sources"] if s["path"] == t["source_path"])
        lines = source["text"].splitlines()
        evidence.append({"source_path": t["source_path"], "start_line": f["start_line"],
                         "end_line": f["end_line"], "quote": "\n".join(lines[f["start_line"] - 1:f["end_line"]])})
        checks.append({"target_id": t["target_id"], "contract_name": t["contract_name"],
                       "function_name": f.get("name", ""), "source_evidence_indices": [len(evidence) - 1],
                       "reason": "SYNTHETIC TEST ONLY, not a vulnerability verdict."})
    return {"decision": decision, **{k: "SYNTHETIC TEST ONLY" for k in (
        "reason", "authorization_boundary", "guard_analysis", "attack_path", "impact")},
        "preconditions": [], "source_evidence": evidence, "target_checks": checks}


def test_all_19_pending_have_exact_report_contract_and_function(parent):
    pending = [f for f in parent["findings"] if f["status"] in scoped.PENDING]
    assert len(pending) == 19
    for f in pending:
        payload = scoped.screen_payload(parent, f)
        initial = local.screen_input(payload, parent["sources"], (parent["case_id"],))
        assert "sources" not in initial and "source_files" in initial
        assert "references" not in initial and "alignment" not in initial
        assert all(t["reported_functions"] for t in initial["report_scope"])
    t = scoped.screen_payload(parent, finding(parent, "F-36"))["report_scope"][0]
    assert t["contract_name"] == "Vader"
    assert t["reported_functions"] == [{"name": "transferTo", "start_line": 3801, "end_line": 3804}]


def test_real_f36_quote_error_is_not_format_compatibility(parent):
    reply = json.loads((CASE / "calls/0022.cli-final.txt").read_text())
    with pytest.raises(ValueError):
        scoped.binary.validate_screening(reply, parent["sources"])
    # Correct the quote ONLY in this synthetic in-memory test to isolate the
    # second, independent wrong-contract defect. The stored reply stays frozen.
    quote = reply["source_evidence"][-1]
    source = next(s for s in parent["sources"] if s["path"] == quote["source_path"])
    quote["quote"] = "\n".join(source["text"].splitlines()[quote["start_line"] - 1:quote["end_line"]])
    scoped.binary.validate_screening(reply, parent["sources"])
    payload = scoped.screen_payload(parent, finding(parent, "F-36"))
    reply["target_checks"] = [{"target_id": "T-1", "contract_name": "Vader", "function_name": "transferTo",
                              "source_evidence_indices": [2], "reason": "SYNTHETIC wrong-target regression"}]
    with pytest.raises(ValueError, match="outside the reported"):
        scoped.validate_screening(reply, parent["sources"], payload["report_scope"])


@pytest.mark.parametrize("change,expected", [
    (lambda r: r["target_checks"][0].update(contract_name="Synth"), "switched reported contract"),
    (lambda r: r["target_checks"][0].update(function_name="transferFrom"), "switched reported function"),
    (lambda r: r["target_checks"][0].update(source_evidence_indices=[]), "primary source evidence"),
    (lambda r: r["target_checks"].clear(), "every reported target"),
    (lambda r: r["target_checks"][0].update(source_evidence_indices=[99]), "citation index"),
])
def test_target_identity_fails_closed(parent, change, expected):
    payload = scoped.screen_payload(parent, finding(parent, "F-36"))
    reply = fixture_reply(payload, parent)
    change(reply)
    with pytest.raises(ValueError, match=expected):
        scoped.validate_screening(reply, parent["sources"], payload["report_scope"])


def test_unresolved_attribution_still_screens_without_rewriting_gt(parent):
    before = deepcopy(parent)
    calls = []
    def ask(stage, payload):
        calls.append((stage, payload))
        return fixture_reply(payload, parent, "possible_tp")
    out = scoped.recover_findings(parent, ["F-18"], ask)
    assert len(calls) == 1 and calls[0][0] == "screen"
    assert finding(out, "F-18")["status"] == "possible_tp"
    assert out["summary"]["attribution_pending_finding_ids"] == ["F-18"]
    for key in ("references", "lenient_references", "raw_matching", "matching_metrics", "alignment"):
        assert out[key] == parent[key]
    assert parent == before
    assert [f for f in out["findings"] if f["id"] != "F-18"] == [f for f in parent["findings"] if f["id"] != "F-18"]


def test_recover_exactly_19_keeps_25_results_and_archives_error(parent):
    before = deepcopy(parent)
    ids = [f["id"] for f in parent["findings"] if f["status"] in scoped.PENDING]
    calls = []
    def ask(stage, payload):
        calls.append(payload["finding"]["id"])
        return fixture_reply(payload, parent)
    out = scoped.recover_findings(parent, ids, ask)
    assert calls == ids
    assert len(out["screen_recovery_history"][-1]["succeeded"]) == 19
    assert out["errors"] == [] and out["resolved_error_history"] == parent["errors"]
    assert out["summary"]["source_screening_complete"] is True
    assert out["summary"]["known_tp"] == 1 and out["summary"]["known_fn"] == 0
    assert [f for f in out["findings"] if f["id"] not in ids] == [f for f in parent["findings"] if f["id"] not in ids]
    assert parent == before
    # The legacy summary intentionally still exposes unresolved attribution;
    # source completion must never be advertised as a new GT match decision.
    assert out["alignment"] == before["alignment"]


@pytest.mark.parametrize("fid", ["F-1", "F-2", "F-999"])
def test_completed_or_unknown_findings_never_dispatch(parent, fid):
    with pytest.raises(ValueError):
        scoped.recover_findings(parent, [fid], lambda *_: pytest.fail("must not dispatch"))


def test_bad_provenance_stops_before_any_dispatch(parent):
    parent["report_blocks"][7]["contract"] = "root::Pools.sol::Synth"
    with pytest.raises(ValueError, match="contract"):
        scoped.recover_findings(parent, ["F-18", "F-36"], lambda *_: pytest.fail("must preflight all"))


def test_failed_screen_is_retained_without_retry(parent):
    calls = []
    def ask(stage, payload):
        calls.append(payload["finding"]["id"])
        raise ValueError("synthetic malformed model response")
    out = scoped.recover_findings(parent, ["F-36"], ask)
    assert calls == ["F-36"]
    assert parent["errors"][0] in out["errors"]
    assert finding(out, "F-36")["status"] == "evaluation_incomplete"


def test_global_block_preserves_remaining_pending(parent):
    class Ask:
        blocked_reason = None
        def __call__(self, stage, payload):
            self.blocked_reason = "unknown_usage"
            raise RuntimeError("synthetic missing accounting")
    out = scoped.recover_findings(parent, ["F-18", "F-19"], Ask())
    assert out["screen_recovery_history"][-1]["attempted"] == ["F-18"]
    assert finding(out, "F-19") == finding(parent, "F-19")


def test_valid_quote_must_also_be_actually_read(parent, tmp_path):
    payload = scoped.screen_payload(parent, finding(parent, "F-36"))
    reply = fixture_reply(payload, parent)
    source = next(s for s in parent["sources"] if s["path"] == "Pools.sol")
    def audit(lo, hi):
        text = "".join(source["text"].splitlines(keepends=True)[lo - 1:hi])
        row = {"tool": "read_lines", "ok": True, "path": source["path"], "source_sha256": source["sha256"],
               "start_line": lo, "end_line": hi, "returned_text_sha256": hashlib.sha256(text.encode()).hexdigest()}
        path = tmp_path / "reads.jsonl"
        path.write_text(json.dumps(row) + "\n")
        return path
    with pytest.raises(ValueError, match="never returned"):
        local.validate_read_screening(reply, parent["sources"], audit(489, 501), payload["report_scope"])
    local.validate_read_screening(reply, parent["sources"], audit(3801, 3804), payload["report_scope"])


def test_initial_prompt_rejects_hidden_metadata(parent):
    payload = scoped.screen_payload(parent, finding(parent, "F-36"))
    payload["report_scope"][0]["ground_truth"] = "poison"
    with pytest.raises(ValueError, match="Unexpected target metadata"):
        local.screen_input(payload, parent["sources"])


def test_fresh_route_uses_scoped_screen_and_recovers_unresolved(parent, monkeypatch):
    # Exercise the fresh-run boundary without repeating matching/normalization.
    parent["neutral_context"] = "Solidity compiler version used by the detector: 0.8.3."
    base = deepcopy(parent)
    base["findings"] = [finding(base, "F-18"), finding(base, "F-36")]
    def legacy_evaluate(bundle, ask):
        p = {k: v for k, v in scoped.screen_payload(bundle, finding(bundle, "F-36")).items() if k != "report_scope"}
        reply = ask("screen", p)
        assert "target_checks" not in reply
        out = deepcopy(base)
        finding(out, "F-36")["status"] = reply["decision"]
        return out
    monkeypatch.setattr(scoped.rules, "evaluate", legacy_evaluate)
    calls = []
    def ask(stage, payload):
        calls.append(payload["finding"]["id"])
        assert "report_scope" in payload
        return fixture_reply(payload, parent)
    out = scoped.evaluate(base, ask)
    assert calls == ["F-36", "F-18"]
    assert all(f["screen_target_checks"] for f in out["findings"])
