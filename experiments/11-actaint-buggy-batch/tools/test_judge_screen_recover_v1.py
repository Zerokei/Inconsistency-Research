from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile

import pytest

import judge_screen_recover_v1 as recovery


ROOT = Path(__file__).resolve().parents[3]
EXPERIMENT = ROOT / "experiments/11-actaint-buggy-batch"
RUN = EXPERIMENT / "evaluation/judge-pilots/20261030-cost10-v3"
SEAL = EXPERIMENT / "results/judge-cost-pilot-v3-finalization/stopped-run-seal.json"
REVIEW = EXPERIMENT / "results/judge-cost-pilot-v3-finalization/second-screen-review.json"
CASE = RUN / "cases/sample-213c65db8aa8a3546304"


def test_cache_only_ask_fails_closed_on_any_noncanonical_or_missing_key():
    cache = {"stages": {"normalize:abc": {"status": "completed", "response": {"x": 1},
              "response_sha256": recovery.canonical_sha({"x": 1})}}}
    ask = recovery._cache_only_ask(cache, "screen:screenhash", {"decision": "insufficient_evidence"},
                                   lambda stage, payload: "abc", [])
    assert ask("normalize", {}) == {"x": 1}
    with pytest.raises(recovery.RecoveryError, match="inference is forbidden"):
        ask("match", {})


def test_cached_stage_raw_artifact_tampering_is_rejected():
    with tempfile.TemporaryDirectory(prefix="screen-recovery-raw-tamper-") as td:
        case_copy = Path(td) / "case"
        shutil.copytree(CASE, case_copy)
        cache = recovery.read_json(case_copy / "stage-cache.json")
        row = cache["stages"]["match:9c2d3ed51cc970f1a5b5384f434609b40009e77e36c02f3f0d4c0b7d48593047"]
        final = next(ref for ref in row["raw_artifacts"] if ref["path"].endswith(".cli-final.txt"))
        (case_copy / final["path"]).write_text("{}\n", encoding="utf-8")
        with pytest.raises(recovery.RecoveryError, match="Cached raw artifact changed"):
            recovery.verify_cached_rows(case_copy, cache, recovery.STAGE_KEY)


def test_screen_citation_tampering_is_rejected(monkeypatch):
    with tempfile.TemporaryDirectory(prefix="screen-recovery-citation-tamper-") as td:
        case_copy = Path(td) / "case"
        shutil.copytree(CASE, case_copy)
        monkeypatch.setattr(recovery, "verify_review", lambda *_args: {"sha256": "review-fixture"})
        final = case_copy / "attempts/attempt-002/calls/0005.cli-final.txt"
        value = json.loads(final.read_text(encoding="utf-8"))
        value["source_evidence"][0]["quote"] = "tampered source claim"
        final.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        with pytest.raises((recovery.RecoveryError, ValueError), match="citation|quote|source|read"):
            recovery.validate_screen_call(RUN, case_copy, REVIEW)


def test_full_case_replay_uses_only_exact_cached_payloads_and_preserves_source_run():
    with tempfile.TemporaryDirectory(prefix="screen-recovery-full-replay-") as td:
        output = Path(td) / "offline-case-recovery"
        outcome = recovery.replay_case(RUN, SEAL, REVIEW, output)
        assert outcome["status"] == "offline_replay_complete"
        assert outcome["model_calls"] == outcome["docker_calls"] == 0
        assert outcome["stage_requests"] == 6
        manifest = recovery.read_json(output / "recovery-manifest.json")
        assert manifest["screen_decision"] == "insufficient_evidence"
        assert "pending human review" in manifest["manual_semantic_adjudication"]
        attestation = recovery.read_json(output / manifest["attestation"]["path"])
        assert attestation["validation"]["passed"] is True
        assert attestation["validation"]["successful_read_lines"] == 3
        assert attestation["validation"]["citation_count"] == 5
        assert attestation["raw_cli_status_preserved"] == "failed"
        journal = [json.loads(line) for line in (output / "case/request-replay.jsonl").read_text().splitlines()]
        assert len(journal) == 6 and all(row["model_call"] is False for row in journal)
        assert {row["stage_key"] for row in journal} == set(recovery.read_json(CASE / "stage-cache.json")["stages"])
        recovery.verify_stopped_run(RUN, SEAL)
