"""Versioned rule-consistent Judge route; no automatic retry or continuation."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

import judge_local_read_v4 as parent
import judge_binary_screen_v1 as binary
import judge_rules_v1 as rules
import judge_matching_consensus_v1 as consensus

PROTOCOL_ID = "actaint-local-read-rules-v1"
PROMPT = parent.EXPERIMENT / "evaluation/prompts/screen-local-read-v5.txt"
SCHEMA = parent.EXPERIMENT / "evaluation/schemas-screen-v5/screen.json"
PROTOCOL = parent.EXPERIMENT / "evaluation/protocol-judge-rules-v1.json"
RULE_PROMPTS = {stage: parent.EXPERIMENT / f"evaluation/prompts/{stage}-rules-v1.txt"
                for stage in ("normalize", "align")}
RULE_SCHEMAS = {stage: parent.EXPERIMENT / f"evaluation/schemas-rules-v1/{stage}.json"
                for stage in RULE_PROMPTS}


def validate_read_screening(reply: dict, sources: list[dict], audit: Path) -> dict:
    binary.validate_screening(reply, sources)
    # Keep v4's byte/range/source-access gate. Its insufficient-evidence branch
    # accepts only a candidate, and its decisive-negative branch rejects read caps.
    parent.validate_read_screening(binary._as_legacy_reply(reply), sources, audit)
    return reply


class LocalReadJudge(parent.LocalReadJudge):
    """New normalization/attribution contract, unchanged matching and source access."""

    def __call__(self, stage: str, payload: dict) -> dict:
        parent._require(self.blocked_reason is None, f"Judge dispatch stopped: {self.blocked_reason}")
        parent._require(self.attempted < self.settings["max_requests"], "Judge task budget exhausted")
        parent._require(stage in {*parent.STAGES, "screen"}, "Unknown Judge stage")
        settings = dict(self.settings)
        if stage == "screen":
            parent.verify_source_workspace(self.workspace)
            initial = parent.screen_input(payload, self.sources, settings.get("_forbidden_screen_markers", ()))
            prompt = PROMPT.read_text()
            schema_path = SCHEMA
            tool_remaining = settings.get("max_case_tool_calls", 2048) - self.case_tool_calls
            chars_remaining = settings.get("max_case_returned_chars", 10000000) - self.case_returned_chars
            parent._require(min(tool_remaining, chars_remaining) > 0, "Case source-reading budget exhausted")
        else:
            initial = payload
            prompt_path = RULE_PROMPTS.get(stage, parent.BASELINE / "evaluation/prompts" / parent.STAGES[stage])
            prompt = prompt_path.read_text()
            schema_path = RULE_SCHEMAS.get(stage, parent.BASELINE / "evaluation/schemas-v9" / f"{stage}.json")
        text = json.dumps(initial, ensure_ascii=False, indent=2)
        parent._require(len(prompt) + len(text) <= settings.get("max_input_chars", 500000),
                        "Judge initial input too long; no silent truncation")
        self.attempted += 1
        prefix = self.output / "calls" / f"{self.attempted:04d}"
        job = prefix.with_suffix(".codex-job.json")
        parent._new_json(job, {"number": self.attempted, "output_schema": json.loads(schema_path.read_text()),
                              "payload": {"messages": [
                                  {"role": "system", "content": prompt},
                                  {"role": "user", "content": text},
                                  {"role": "assistant", "content": "Return exactly the requested JSON object."}]}})
        parent._new_json(prefix.with_suffix(".stage.json"), {
            "stage": stage, "protocol_id": PROTOCOL_ID,
            "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            "schema_sha256": parent.digest(schema_path), "initial_input_chars": len(prompt) + len(text),
            "full_sources_in_initial_input": False})
        audit = prefix.with_suffix(".source-reads.jsonl")
        if stage == "screen":
            settings["screen_local_read"] = {
                "reader_script": str((parent.TOOLS / "judge_source_reader_v2.py").resolve()),
                "catalog": str((self.workspace / "catalog.json").resolve()), "audit": str(audit.resolve()),
                "max_tool_calls": min(settings.get("max_tool_calls", 128), tool_remaining),
                "max_returned_chars": min(settings.get("max_returned_chars", 1000000), chars_remaining),
                "max_lines_per_read": settings.get("max_lines_per_read", 300)}
        settings["_before_cli_spawn"] = lambda spawn_error=None: self.guard.wait_ready(
            context="judge_cli_spawn", spawn_error=spawn_error)
        try:
            with tempfile.TemporaryDirectory(prefix="actaint-judge-rules-") as directory:
                parent.transport.run_job(job, settings, Path(directory))
        except parent.ResourceUnavailable:
            self.blocked_reason = "resource_unavailable"
            raise
        finally:
            if audit.is_file():
                rows = parent.read_audit(audit)
                self.case_tool_calls += len(rows)
                self.case_returned_chars += sum(r.get("returned_chars", 0) for r in rows if r.get("ok"))
        response = json.loads(prefix.with_suffix(".codex-reply.json").read_text())
        if response.get("error_category") == "resource_unavailable":
            self.blocked_reason = "resource_unavailable"
        parent._require(response.get("ok") is True, "Judge transport failed; original diagnostics retained")
        reply = json.loads(response["content"])
        if stage == "screen":
            parent.verify_source_workspace(self.workspace)
            validate_read_screening(reply, self.sources, audit)
        parent._new_json(prefix.with_suffix(".parsed.json"), reply)
        return reply


def run_prepared(prepared: Path, output: Path, settings: dict) -> Path:
    """Future explicitly budgeted single-case entry; importing never dispatches."""
    from llm_judge_v9 import verify_prepared

    bundle = verify_prepared(prepared.resolve())
    parent._require(type(settings.get("max_requests")) is int and settings["max_requests"] > 0,
                    "An explicit, separate Judge task budget is required")
    parent._require(not output.exists() and not output.resolve().is_relative_to(prepared.resolve()),
                    "Judge output must be new and outside its frozen input")
    output.mkdir(parents=True)
    shutil.copytree(prepared, output / "input")
    parent._new_json(output / "rules-protocol.json", json.loads(PROTOCOL.read_text()))
    effective = output / "effective-rules"
    effective.mkdir()
    for stage in RULE_PROMPTS:
        shutil.copyfile(RULE_PROMPTS[stage], effective / f"{stage}.txt")
        shutil.copyfile(RULE_SCHEMAS[stage], effective / f"{stage}.json")
    parent._new_json(output / "manifest.json", {
        "runtime_protocol_id": PROTOCOL_ID, "screen_protocol_id": "actaint-screen-local-read-v5",
        "rules_protocol_id": rules.PROTOCOL_ID, "scoring_protocol_id": binary.PROTOCOL_ID,
        "matching_protocol_id": "actaint-evaluation-v9", "prepared_sha256": parent.digest(prepared / "prepared.json"),
        "settings": settings, "automatic_model_retries": 0,
        "source_workspace_protocol": parent.PROTOCOL_ID,
        "code_sha256": {name: parent.digest(parent.TOOLS / name) for name in (
            "judge_binary_screen_v1.py", "judge_rules_v1.py", "judge_local_read_v6.py",
            "judge_matching_consensus_v1.py", "judge_local_read_v4.py",
            "judge_source_reader_v2.py", "judge_codex_transport_v4.py")},
        "prompt_sha256": parent.digest(PROMPT), "schema_sha256": parent.digest(SCHEMA),
        "rule_prompt_sha256": {stage: parent.digest(path) for stage, path in RULE_PROMPTS.items()},
        "rule_schema_sha256": {stage: parent.digest(path) for stage, path in RULE_SCHEMAS.items()},
        "consensus_policy_sha256": parent.digest(consensus.DEFAULT_POLICY),
        "protocol_sha256": parent.digest(PROTOCOL)})
    judge = LocalReadJudge(bundle["sources"], output,
                          dict(settings, _forbidden_screen_markers=(bundle["case_id"],)))
    result = rules.evaluate(bundle, judge)
    if result.get("gt_readiness_status") == "ready":
        result, audit = consensus.apply_consensus(result, json.loads(consensus.DEFAULT_POLICY.read_text()))
        parent._new_json(output / "matching-consensus.json", audit)
    result["execution"] = {
        "runtime_protocol_id": PROTOCOL_ID, "screen_protocol_id": "actaint-screen-local-read-v5",
        "rules_protocol_id": rules.PROTOCOL_ID, "cli_tasks_attempted": judge.attempted,
        "case_tool_calls": judge.case_tool_calls, "case_returned_chars": judge.case_returned_chars,
        "dispatch_stopped_reason": judge.blocked_reason,
        "model": settings["model"], "reasoning_effort": settings["reasoning_effort"]}
    parent._new_json(output / "result.json", result)
    binary.write_queues(output, result)
    return output
