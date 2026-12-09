"""Three-way, target-bound local-read Judge; no inference without a new budget."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

import judge_local_read_v4 as parent
import judge_binary_screen_v1 as binary
import judge_scoped_screen_v1 as target_rules
import judge_scope_screen_v2 as rules
import judge_matching_consensus_v1 as consensus
import judge_screen_compat_v2 as compat

PROTOCOL_ID = "actaint-local-read-scope-aware-v2"
PROMPT = parent.EXPERIMENT / "evaluation/prompts/screen-local-read-v7.txt"
SCHEMA = parent.EXPERIMENT / "evaluation/schemas-screen-v7/screen.json"
PROTOCOL = parent.EXPERIMENT / "evaluation/protocol-screen-scope-v2.json"
RULE_PROMPTS = {stage: parent.EXPERIMENT / f"evaluation/prompts/{stage}-rules-v1.txt"
                for stage in ("normalize", "align")}
RULE_SCHEMAS = {stage: parent.EXPERIMENT / f"evaluation/schemas-rules-v1/{stage}.json"
                for stage in RULE_PROMPTS}


def screen_input(payload: dict, sources: list[dict], forbidden_markers=()) -> dict:
    parent._require(set(payload) == {"finding", "sources", "neutral_context", "report_scope"},
                    "Unexpected scoped screen fields")
    initial = parent.screen_input({k: payload[k] for k in ("finding", "sources", "neutral_context")},
                                  sources, forbidden_markers)
    by_path = {s["path"]: s for s in sources}
    scope = payload["report_scope"]
    parent._require(isinstance(scope, list) and bool(scope), "Missing report target scope")
    seen = set()
    for row in scope:
        parent._require(set(row) == {"target_id", "block_id", "source_path", "source_sha256",
                         "contract_name", "start_line", "end_line", "reported_functions", "report_kind"},
                        "Unexpected target metadata")
        parent._require(re.fullmatch(r"T-[1-9][0-9]*", row["target_id"]) and row["target_id"] not in seen,
                        "Invalid or duplicate target ID")
        seen.add(row["target_id"])
        parent._require(re.fullmatch(r"B-[1-9][0-9]*", row["block_id"])
                        and re.fullmatch(target_rules.IDENT, row["contract_name"]), "Invalid target identity")
        parent._require(row["source_path"] in by_path and row["source_sha256"] == by_path[row["source_path"]]["sha256"],
                        "Target source identity mismatch")
        source = by_path[row["source_path"]]
        lo, hi = row["start_line"], row["end_line"]
        parent._require(type(lo) is int and type(hi) is int and 1 <= lo <= hi <= len(source["text"].splitlines()),
                        "Invalid target range")
        functions = target_rules._functions(source["text"], row["contract_name"], lo, hi)
        parent._require(isinstance(row["reported_functions"], list)
                        and all(f in functions for f in row["reported_functions"]), "Invalid target function range")
        parent._require(row["report_kind"] in {"static_tx_origin", "detector_report"}, "Unknown report kind")
    initial["report_scope"] = scope
    encoded = json.dumps(initial, ensure_ascii=False)
    parent._require(not any(m and m in encoded for m in (*forbidden_markers,
                        "datasets/test_cases/", "datasets/excluded_cases/", "buggy/", "fixed/",
                        "/Users/", "/home/", "/private/", "evaluation_reference", "ground_truth")),
                    "Private path or evaluation metadata in scoped screen")
    return initial


def validate_read_screening(reply: dict, sources: list[dict], audit: Path, scope: list[dict]) -> dict:
    rules.validate_screening(reply, sources, scope)
    # Keep v4's byte/range/source-access gate. Its insufficient-evidence branch
    # accepts only a candidate, and its decisive-negative branch rejects read caps.
    parent.validate_read_screening(binary._as_legacy_reply(rules.compatibility_base(reply)), sources, audit)
    return reply


def completed_screen_response(prefix: Path, sources: list[dict]) -> tuple[dict, dict]:
    """Retain adopted formatting/tool-parameter compatibility, never semantics."""
    meta = json.loads(prefix.with_suffix(".cli-meta.json").read_text())
    envelope = json.loads(prefix.with_suffix(".codex-reply.json").read_text())
    events, errors = parent.transport._read_events(prefix.with_suffix(".cli-events.jsonl"))
    analysis = parent.transport._analyze(events)
    parent._require(not errors and meta.get("exit_code") == 0 and analysis["completed_turns"] == 1
                    and not analysis["failed_turns"] and not any(analysis[k] for k in (
                        "startup_notices", "disallowed_activity", "unexplained_item_errors", "transport_errors")),
                    "Source host, model turn or transport failure remains fatal")
    parent._require(isinstance(meta.get("usage"), dict) and isinstance(envelope.get("usage"), dict),
                    "Missing model usage")
    audit_path = prefix.with_suffix(".source-reads.jsonl")
    audit = parent.read_audit(audit_path)
    pairs = compat.tool_pairs(events, audit)
    failures = [item for item, _ in pairs if item["status"] == "failed"]
    parameters = []
    if failures:
        parent._require(meta.get("status") == "failed" and meta.get("error_category") == "mcp_tool_failed"
                        and envelope.get("ok") is False and envelope.get("error_category") == "mcp_tool_failed",
                        "Only recorded recovered tool-parameter errors are compatible")
        if all(item["tool"] == "read_lines" for item in failures):
            parameters = [{"rule": "recovered_read_line_limit", "arguments": a}
                          for a in compat.previous.recovered_line_limit(events, audit, sources)]
        else:
            parameters = compat.recover_search_mode(events, audit, sources)
    else:
        parent._require(meta.get("status") == "completed" and envelope.get("ok") is True,
                        "Judge transport failed; original diagnostics retained")
    reply = parent.transport._validate_final(prefix.with_suffix(".cli-final.txt").read_text())
    if envelope.get("ok") is True:
        parent._require(reply == json.loads(envelope["content"]), "Final answer and envelope differ")
    # Validate the full response keys before projecting the compatibility fields.
    rules.validate_shape(reply)
    fixed, changes = compat.canonical_citations(rules.compatibility_base(reply), sources, audit_path,
                                               allow_missing_end_line=True)
    native = dict(reply, source_evidence=fixed["source_evidence"])
    return native, {"protocol_id": PROTOCOL_ID, "new_model_calls": 0,
                   "parameter_recoveries": parameters, "citation_changes": changes,
                   "raw_final_sha256": parent.digest(prefix.with_suffix(".cli-final.txt"))}


class LocalReadJudge(parent.LocalReadJudge):
    """New normalization/attribution contract, unchanged matching and source access."""

    def __call__(self, stage: str, payload: dict) -> dict:
        parent._require(self.blocked_reason is None, f"Judge dispatch stopped: {self.blocked_reason}")
        parent._require(self.attempted < self.settings["max_requests"], "Judge task budget exhausted")
        parent._require(stage in {*parent.STAGES, "screen"}, "Unknown Judge stage")
        settings = dict(self.settings)
        if stage == "screen":
            parent.verify_source_workspace(self.workspace)
            initial = screen_input(payload, self.sources, settings.get("_forbidden_screen_markers", ()))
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
        if stage == "screen":
            reply, proof = completed_screen_response(prefix, self.sources)
            parent.verify_source_workspace(self.workspace)
            validate_read_screening(reply, self.sources, audit, payload["report_scope"])
            if proof["parameter_recoveries"] or proof["citation_changes"]:
                parent._new_json(prefix.with_suffix(".scoped-format-compat.json"), proof)
        else:
            parent._require(response.get("ok") is True, "Judge transport failed; original diagnostics retained")
            reply = json.loads(response["content"])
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
        "runtime_protocol_id": PROTOCOL_ID, "screen_protocol_id": rules.SCREEN_PROTOCOL_ID,
        "rules_protocol_id": target_rules.rules.PROTOCOL_ID, "scoring_protocol_id": rules.PROTOCOL_ID,
        "matching_protocol_id": "actaint-evaluation-v9", "prepared_sha256": parent.digest(prepared / "prepared.json"),
        "settings": settings, "automatic_model_retries": 0,
        "source_workspace_protocol": parent.PROTOCOL_ID,
        "code_sha256": {name: parent.digest(parent.TOOLS / name) for name in (
            "judge_binary_screen_v1.py", "judge_rules_v1.py", "judge_scoped_screen_v1.py", "judge_local_read_v7.py",
            "judge_scope_screen_v2.py", "judge_local_read_v8.py",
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
    result["summary"] = rules.summarize(result)
    result["execution"] = {
        "runtime_protocol_id": PROTOCOL_ID, "screen_protocol_id": rules.SCREEN_PROTOCOL_ID,
        "rules_protocol_id": target_rules.rules.PROTOCOL_ID, "cli_tasks_attempted": judge.attempted,
        "case_tool_calls": judge.case_tool_calls, "case_returned_chars": judge.case_returned_chars,
        "dispatch_stopped_reason": judge.blocked_reason,
        "model": settings["model"], "reasoning_effort": settings["reasoning_effort"]}
    parent._new_json(output / "result.json", result)
    rules.write_queues(output, result)
    return output
