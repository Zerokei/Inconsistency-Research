"""Offline regression checks for the explicitly authorized retry adapter."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

import judge_rejudge7_v1 as retry
from test_judge_binary_screen_v1 import sources, reply, screen_payload

EXP = Path(__file__).resolve().parents[1]
PREPARED = EXP / "evaluation/judge-tranches/20261031-remaining-all-v1-prepared/inputs"
RUN = EXP / "evaluation/judge-tranches/20261031-remaining-all-v1-run/cases"


@pytest.mark.parametrize("sid", retry.ORDER)
def test_real_cached_calls_are_successful_hash_bound_and_do_not_include_old_alignment(sid):
    bundle = retry.verify_prepared(PREPARED / sid)
    cached, proof = retry.build_replay(RUN / sid, bundle, sid in retry.RENORMALIZE)
    assert sum(r["stage"] in {"match", "match_lenient"} for r in cached.values()) == 2
    assert all(r["stage"] != "align" for r in cached.values())
    assert any(r["stage"] == "normalize" for r in cached.values()) == (sid not in retry.RENORMALIZE)
    for k, row in cached.items():
        assert k == retry.key(row["stage"], row["payload"])
        assert all(retry.sha(path) == digest for path, digest in row["artifacts"].items())
    if sid == "sample-473ac5573bb5ebcda86c":
        screens = [r for r in cached.values() if r["stage"] == "screen"]
        assert len(screens) == 1 and screens[0]["payload"]["finding"]["id"] == "F-2"


def test_failed_astrid_response_cannot_be_reused():
    case = RUN / "sample-473ac5573bb5ebcda86c"
    bundle = retry.verify_prepared(PREPARED / case.name)
    failed = [p for p in (case / "calls").glob("*.codex-reply.json") if retry.read(p).get("ok") is not True]
    assert failed
    for path in failed:
        prefix = path.with_name(path.name.replace(".codex-reply.json", ""))
        with pytest.raises(ValueError):
            retry.valid_completed_call(prefix, bundle["sources"])


def test_stage_identity_includes_payload_and_stage():
    base = {"finding": {"id": "F-1", "evidence": ["exact quote"]}}
    modified = deepcopy(base); modified["finding"]["evidence"] = ["different quote"]
    assert retry.key("screen", base) != retry.key("screen", modified)
    assert retry.key("screen", base) != retry.key("align", base)


def test_retry_does_not_mask_transport_failure_or_retry_model(tmp_path, monkeypatch):
    attempts = []

    def fail(self, stage, payload):
        attempts.append(stage)
        raise ValueError("Judge transport failed; original diagnostics retained")

    monkeypatch.setattr(retry.local.LocalReadJudge, "__call__", fail)
    monkeypatch.setattr(retry, "valid_completed_call", lambda *a, **k: (_ for _ in ()).throw(ValueError("not completed")))
    judge = retry.RetryJudge(sources(), tmp_path / "case", {"max_requests": 1})
    with pytest.raises(ValueError, match="not completed"):
        judge("screen", screen_payload())
    assert attempts == ["screen"]
