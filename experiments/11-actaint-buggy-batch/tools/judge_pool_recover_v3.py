"""Offline, hash-bound replay of the stopped PoolTogether v5 case.

The only non-completed screen cache row is accepted after checking its exact
typed line-limit error and validating the final response against the frozen v4
source catalog and successful read audit. Every other request is cache-only.
This module never launches Codex, Docker, a compiler, or a source-reading host.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sys
import tempfile
from typing import Any

sys.dont_write_bytecode = True

TOOLS = Path(__file__).resolve().parent
EXPERIMENT = TOOLS.parent
REPO = EXPERIMENT.parents[1]
DEFAULT_RUN = EXPERIMENT / "evaluation/judge-pilots/20261030-cost10-v5-sol"
DEFAULT_SEAL = EXPERIMENT / "results/judge-cost-pilot-v5-finalization/stopped-run-seal.json"
DEFAULT_REVIEW = EXPERIMENT / "results/judge-cost-pilot-v5-finalization/pooltogether-screen-recovery-review.json"
DEFAULT_OUTPUT = EXPERIMENT / "results/judge-cost-pilot-v5-finalization/pool-partial-recovery-v3"
SAMPLE = "sample-7df6670605862b5b51c1"
RECOVERY_PROTOCOL = "actaint-pool-partial-cache-recovery-v3"
ATTESTATION_PROTOCOL = "actaint-pool-screen-offline-recovery-v2"
SPECIAL_ERROR = {
    "tool": "read_lines", "error_code": "line_limit_exceeded", "path": "RngRelayAuction.sol",
    "start_line": 9380, "end_line": 9685, "requested_lines": 306, "max_lines": 300,
}


class RecoveryError(RuntimeError):
    pass


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def canonical_sha(value: Any) -> str:
    return sha_bytes(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                separators=(",", ":")).encode("utf-8"))


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_new(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def safe_relative(value: str) -> str:
    p = PurePosixPath(value)
    if not isinstance(value, str) or not value or p.is_absolute() or ".." in p.parts \
            or "\\" in value or p.as_posix() != value:
        raise RecoveryError(f"Expected canonical contained relative path: {value!r}")
    return value


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RecoveryError(f"Could not load frozen module {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _load_preparer():
    return _load_module("judge_pilot_runner_v4_pool_recovery", TOOLS / "judge_pilot_runner_v4.py")


def verify_stopped_run(run: Path, seal_path: Path) -> dict:
    run = run.resolve(strict=True)
    seal_path = seal_path.resolve(strict=True)
    seal = read_json(seal_path)
    expected = {
        "run_path": str(run), "status": "stopped", "cumulative_cli_tasks": 29,
        "cumulative_known_tokens": 915748, "new_usage_complete": True,
        "accepted_old_unknown_usage_tasks": 1, "file_count": 145,
    }
    if any(seal.get(k) != v for k, v in expected.items()):
        raise RecoveryError("v5 stopped seal differs from the authorized PoolTogether stop state")
    files = seal.get("files")
    if not isinstance(files, dict) or len(files) != 145:
        raise RecoveryError("Expected the exact 145-file v5 stopped-run inventory")
    expected_names = set()
    for rel, ref in files.items():
        rel = safe_relative(rel)
        path = (run / rel).resolve(strict=True)
        try:
            path.relative_to(run)
        except ValueError as error:
            raise RecoveryError("Stopped-run inventory path escapes the run") from error
        if path.is_symlink() or not path.is_file() or sha(path) != ref.get("sha256") \
                or path.stat().st_size != ref.get("bytes"):
            raise RecoveryError(f"Sealed v5 run artifact changed: {rel}")
        expected_names.add(rel)
    actual_names = {p.relative_to(run).as_posix() for p in run.rglob("*")
                    if p.is_file() and not p.is_symlink()}
    if actual_names != expected_names:
        raise RecoveryError("v5 run has missing, changed or unsealed files")
    progress = read_json(run / "run-progress.json")
    if progress.get("status") != "stopped" or progress.get("new_cli_tasks_started") != 12 \
            or progress.get("cli_tasks_started") != 29 or progress.get("known_tokens") != 915748 \
            or progress.get("new_usage_complete") is not True \
            or progress.get("stop_reason") != "PilotAbort: stage screen failed; result retained as evaluation error, no retry":
        raise RecoveryError("v5 progress does not match its stopped-seal task/token totals")
    return {"run_path": str(run), "seal_path": str(seal_path), "seal_sha256": sha(seal_path),
            "file_count": len(files), "progress_sha256": sha(run / "run-progress.json"),
            "plan_sha256": sha(run / "execution-plan.snapshot.json"),
            "cumulative_cli_tasks": 29, "cumulative_known_tokens": 915748,
            "accepted_old_unknown_usage_tasks": 1, "new_unknown_usage_tasks": 0}


def verify_prepared_lineage(run: Path, stopped: dict):
    run_manifest = read_json(run / "run-manifest.json")
    prepared = Path(run_manifest.get("prepared_path", "")).resolve(strict=True)
    prep = _load_preparer()
    prep.verify_prepared(prepared)
    plan_path = prepared / "plan.snapshot.json"
    run_plan = run / "execution-plan.snapshot.json"
    if run_manifest.get("prepared_plan_sha256") != sha(plan_path) or sha(run_plan) != sha(plan_path) \
            or read_json(run_plan) != read_json(plan_path):
        raise RecoveryError("v5 run plan differs from the prepared immutable v4 plan")
    plan = read_json(plan_path)
    if plan.get("model") != {"name": "gpt-6.1-sol", "reasoning_effort": "high",
                               "scope": "five_pending_cases_only"} \
            or plan.get("limits", {}).get("cumulative_token_soft_checkpoint") != 1200000 \
            or plan.get("pending_sample_ids") != [
                "sample-76fcf44267f163240fd0", SAMPLE, "sample-eb858a1c1285ea31a9e1",
                "sample-5efa56adbcb75193f37b", "sample-fb2881d3d91ff0fb8a62"]:
        raise RecoveryError("Prepared plan does not match the v5 five-case Sol High pilot")
    auth_snapshot = read_json(run / "authorization.snapshot.json")
    if run_manifest.get("authorization_sha256") != auth_snapshot.get("authorization_sha256") \
            or auth_snapshot.get("verified") is not True:
        raise RecoveryError("v5 authorization snapshot is absent or inconsistent")
    if run_manifest.get("run_output_path") != str(run) or run_manifest.get("prepared_path") != str(prepared):
        raise RecoveryError("v5 run manifest path identity differs")
    return prep, prepared, plan, run_manifest


def verify_review(review_path: Path, run: Path) -> dict:
    review_path = review_path.resolve(strict=True)
    review = read_json(review_path)
    identity = review.get("call_identity", {})
    if review.get("review") != "v5_pooltogether_failed_screen_transport_compatibility" \
            or review.get("live_or_model_called_by_reviewer") is not False \
            or identity.get("run") != run.name or identity.get("sample_id") != SAMPLE \
            or identity.get("call") != "0006" \
            or identity.get("stage", {}).get("protocol_id") != "actaint-screen-local-read-v4":
        raise RecoveryError("Independent review is not bound to the exact v5 Pool call")
    observed, assessment = review.get("observed", {}), review.get("assessment", {})
    if observed.get("all_citations_covered_and_exact") is not True \
            or assessment.get("offline_recovery_possible_without_new_model_call") is not True \
            or assessment.get("failure_type") != "typed read-range parameter error only" \
            or assessment.get("evidence_of_quota_or_budget_error") is not False \
            or assessment.get("evidence_of_source_integrity_or_hash_error") is not False \
            or assessment.get("evidence_of_host_startup_or_transport_environment_error") is not False:
        raise RecoveryError("Independent review did not affirm exact citation/error recovery criteria")
    expected = {
        "0006.cli-final.txt", "0006.source-reads.jsonl", "0006.codex-reply.json",
        "0006.cli-meta.json", "0006.cli-events.jsonl", "0006.stage.json",
        "catalog.json", "manifest.json",
    }
    refs = review.get("artifacts")
    if not isinstance(refs, list) or len(refs) != 8 \
            or {Path(x.get("path", "")).name for x in refs} != expected:
        raise RecoveryError("Review must bind the exact eight raw source-screen artifacts")
    for ref in refs:
        path = (REPO / safe_relative(ref["path"])).resolve(strict=True)
        try:
            path.relative_to(run)
        except ValueError as error:
            raise RecoveryError("Review evidence references an artifact outside the sealed v5 run") from error
        if path.is_symlink() or sha(path) != ref.get("sha256") or path.stat().st_size != ref.get("bytes"):
            raise RecoveryError("A review-bound raw artifact changed")
    return {"path": review_path.relative_to(REPO).as_posix(), "sha256": sha(review_path),
            "bytes": review_path.stat().st_size, "artifact_count": len(refs),
            "citations": observed.get("citation_checks", [])}


def _raw_ref(run: Path, path: Path) -> dict:
    path = path.resolve(strict=True)
    try:
        rel = path.relative_to(run.resolve(strict=True)).as_posix()
    except ValueError as error:
        raise RecoveryError("Raw stage artifact is outside v5 run root") from error
    if path.is_symlink() or not path.is_file():
        raise RecoveryError("Raw stage artifact is not a regular file")
    return {"root_id": "v5_run", "path": safe_relative(rel), "sha256": sha(path), "bytes": path.stat().st_size}


def _resolve_artifact(case_dir: Path, ref: dict) -> Path:
    rel = safe_relative(ref.get("path"))
    path = case_dir / rel
    resolved = path.resolve(strict=True)
    try:
        resolved.relative_to(case_dir.resolve(strict=True))
    except ValueError as error:
        raise RecoveryError("Stage-cache raw artifact escapes case directory") from error
    if path.is_symlink() or not resolved.is_file() or sha(resolved) != ref.get("sha256") \
            or resolved.stat().st_size != ref.get("bytes"):
        raise RecoveryError(f"Stage-cache artifact changed: {rel}")
    return resolved


def _raw_paths(case_dir: Path, row: dict) -> tuple[dict[str, Path], list[dict]]:
    refs = row.get("raw_artifacts")
    if not isinstance(refs, list) or not refs:
        raise RecoveryError("Cached stage lacks raw artifact references")
    paths: dict[str, Path] = {}
    resolved_refs = []
    for ref in refs:
        path = _resolve_artifact(case_dir, ref)
        name = path.name
        if name in paths:
            raise RecoveryError(f"Duplicate stage raw artifact basename: {name}")
        paths[name] = path
        resolved_refs.append(_raw_ref(case_dir.parents[1], path))
    for suffix in ("cli-final.txt", "cli-meta.json", "codex-reply.json", "stage.json", "codex-job.json"):
        if not any(name.endswith(suffix) for name in paths):
            raise RecoveryError(f"Stage raw artifacts lack {suffix}")
    return paths, resolved_refs


def verify_typed_line_limit_failure(failures: list[dict]) -> dict:
    if len(failures) != 1:
        raise RecoveryError("Expected exactly one failed source tool call")
    row = failures[0]
    expected_args = {"path": SPECIAL_ERROR["path"], "start_line": SPECIAL_ERROR["start_line"],
                     "end_line": SPECIAL_ERROR["end_line"]}
    if row.get("tool") != SPECIAL_ERROR["tool"] or row.get("error_code") != SPECIAL_ERROR["error_code"] \
            or row.get("path") != SPECIAL_ERROR["path"] or row.get("arguments") != expected_args \
            or SPECIAL_ERROR["end_line"] - SPECIAL_ERROR["start_line"] + 1 != SPECIAL_ERROR["requested_lines"] \
            or SPECIAL_ERROR["requested_lines"] <= SPECIAL_ERROR["max_lines"]:
        raise RecoveryError("Failed source read is not the exact single >300-line parameter error")
    return {**SPECIAL_ERROR, "source_audit_sequence": row.get("sequence"),
            "mcp_server_message": "A read may return at most 300 lines"}


def _validate_stage_row(case_dir: Path, key: str, row: dict, local_reader, core, *, special=False):
    if not isinstance(row, dict) or not isinstance(row.get("stage"), str):
        raise RecoveryError("Malformed cached stage row")
    try:
        stage, payload_hash = key.split(":", 1)
    except ValueError as error:
        raise RecoveryError("Malformed stage cache key") from error
    if row.get("stage") != stage or row.get("payload_sha256") != payload_hash:
        raise RecoveryError("Stage cache key/payload identity mismatch")
    paths, refs = _raw_paths(case_dir, row)
    final_path = next(path for name, path in paths.items() if name.endswith("cli-final.txt"))
    meta_path = next(path for name, path in paths.items() if name.endswith("cli-meta.json"))
    reply_path = next(path for name, path in paths.items() if name.endswith("codex-reply.json"))
    stage_path = next(path for name, path in paths.items() if name.endswith("stage.json"))
    job_path = next(path for name, path in paths.items() if name.endswith("codex-job.json"))
    final = read_json(final_path)
    meta, reply, stage_doc, job = map(read_json, (meta_path, reply_path, stage_path, job_path))
    call_number = int(final_path.name[:4]) if final_path.name[:4].isdigit() else None
    if meta.get("number") != call_number or meta.get("stage") != stage or stage_doc.get("stage") != stage \
            or job.get("number") != call_number:
        raise RecoveryError("Cached raw call metadata disagrees with stage identity")
    if special:
        if row.get("status") != "failed" or row.get("response") is not None \
                or row.get("response_sha256") is not None or stage != "screen" or call_number != 6 \
                or meta.get("status") != "failed" or meta.get("error_category") != "mcp_tool_failed" \
                or reply.get("ok") is not False or reply.get("error_category") != "mcp_tool_failed":
            raise RecoveryError("Special failed screen no longer matches exact v5 cache state")
        if meta.get("cli_process_started") is not True or meta.get("exit_code") != 0 \
                or meta.get("completed_turns") != 1 or meta.get("failed_turns") != 0 \
                or not isinstance(meta.get("usage"), dict) or meta.get("usage") != reply.get("usage"):
            raise RecoveryError("Special screen did not produce a completed, metered response turn")
        return final, meta, reply, stage_doc, paths, refs
    if row.get("status") != "completed" or not isinstance(row.get("response"), dict) \
            or row.get("response_sha256") != canonical_sha(row["response"]) \
            or meta.get("status") != "completed" or meta.get("cli_process_started") is not True \
            or reply.get("ok") is not True or json.loads(reply.get("content", "null")) != row["response"] \
            or final != row["response"]:
        raise RecoveryError(f"Completed cache row/raw response mismatch: {key}")
    if not isinstance(meta.get("usage"), dict):
        raise RecoveryError(f"Completed cached call has unknown usage: {key}")
    if stage == "screen":
        audit_path = next((path for name, path in paths.items() if name.endswith("source-reads.jsonl")), None)
        # calls/<attempt>/source-workspace is a sibling of calls/ under the attempt.
        workspace = final_path.parents[1] / "source-workspace"
        if audit_path is None:
            raise RecoveryError("Completed cached screen has no read audit")
        rows = local_reader.verify_source_workspace(workspace)
        local_reader.validate_read_screening(final, rows, audit_path)
    return final, meta, reply, stage_doc, paths, refs


def verify_screen_compatibility(run: Path, case_dir: Path, row: dict, review_ref: dict,
                               local_reader, transport) -> tuple[dict, dict, dict]:
    key = next(key for key, item in read_json(case_dir / "stage-cache.json")["stages"].items()
               if any(Path(ref.get("path", "")).name == "0006.cli-meta.json"
                      for ref in item.get("raw_artifacts", [])))
    cache = read_json(case_dir / "stage-cache.json")
    final, meta, reply, stage_doc, paths, refs = _validate_stage_row(
        case_dir, key, cache["stages"][key], local_reader, None, special=True)
    audit_path = next(path for name, path in paths.items() if name.endswith("source-reads.jsonl"))
    events_path = next(path for name, path in paths.items() if name.endswith("cli-events.jsonl"))
    source_workspace = case_dir / "attempts/attempt-001/source-workspace"
    catalog_path = source_workspace / "catalog.json"
    manifest_path = source_workspace / "manifest.json"
    job_path = next(path for name, path in paths.items() if name.endswith("codex-job.json"))
    job = read_json(job_path)
    system_path = next(path for name, path in paths.items() if name.endswith("cli-system.txt"))
    prompt_path = next(path for name, path in paths.items() if name.endswith("cli-prompt.txt"))
    job_path = next(path for name, path in paths.items() if name.endswith("codex-job.json"))
    catalog = local_reader.verify_source_workspace(source_workspace)
    event_rows = [json.loads(line) for line in events_path.read_text().splitlines() if line.strip()]
    analysis = transport._analyze(event_rows)
    audit_rows = local_reader.read_audit(audit_path)
    if analysis.get("completed_turns") != 1 or analysis.get("failed_turns") != 0 \
            or analysis.get("transport_errors") or analysis.get("startup_notices") \
            or analysis.get("websocket_fallback_notices") or analysis.get("unexplained_item_errors") \
            or analysis.get("disallowed_activity") or len(analysis.get("failed_mcp_calls", [])) != 1 \
            or len(analysis.get("mcp_calls", [])) != len(audit_rows):
        raise RecoveryError("Screen contains a nonrecoverable transport, host, or disallowed-tool issue")
    failures = [r for r in audit_rows if r.get("ok") is False]
    failed_error = verify_typed_line_limit_failure(failures)
    if any(r.get("error_code") in {"tool_budget_exhausted", "returned_chars_budget_exhausted",
                                   "read_budget_exhausted", "budget_exhausted", "source_hash_mismatch",
                                   "source_integrity_error", "invalid_path"} for r in audit_rows):
        raise RecoveryError("Screen encountered quota or source/path integrity failure")
    call_rows = [e["item"] for e in event_rows if e.get("type") == "item.completed"
                 and e.get("item", {}).get("type") == "mcp_tool_call"]
    if len(call_rows) != len(audit_rows):
        raise RecoveryError("Codex event calls and local audit calls do not align")
    for call, audit in zip(call_rows, audit_rows, strict=True):
        if call.get("server") != "case_sources" or call.get("tool") != audit.get("tool") \
                or call.get("arguments") != audit.get("arguments"):
            raise RecoveryError("MCP event and source audit call identities diverge")
        expected_status = "completed" if audit.get("ok") is True else "failed"
        if call.get("status") != expected_status:
            raise RecoveryError("MCP event status differs from source audit result")
    subsequent = [r for r in audit_rows if r.get("sequence", 0) > failures[0].get("sequence", 0)]
    successful_reads_after = [r for r in subsequent if r.get("tool") == "read_lines" and r.get("ok") is True]
    if len(audit_rows) != 19 or sum(r.get("ok") is True for r in audit_rows) != 18 \
            or len(successful_reads_after) < 1:
        raise RecoveryError("Expected 18 successful follow-up calls including source reads")
    failed_call_event = next(call for call in call_rows if call.get("status") == "failed")
    try:
        failure_detail = json.loads(failed_call_event["result"]["content"][0]["text"])
    except (KeyError, TypeError, IndexError, json.JSONDecodeError) as error:
        raise RecoveryError("Failed read event lacks its typed error response") from error
    if failure_detail != {"ok": False, "error_code": "line_limit_exceeded",
            "message": "A read may return at most 300 lines"}:
        raise RecoveryError("Failed read response is not the exact frozen v4 line-limit error")
    stage_protocol = stage_doc.get("protocol_id")
    prepared_runtime = Path(read_json(run / "run-manifest.json")["prepared_path"]) / "runtime"
    expected_prompt = prepared_runtime / "11-actaint-buggy-batch/evaluation/prompts/screen-local-read-v4.txt"
    expected_schema = prepared_runtime / "10-actaint-baseline/evaluation/schemas-v9/screen.json"
    schema_value = read_json(expected_schema)
    schema_meta_sha = sha_bytes(json.dumps(schema_value, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    if stage_protocol != "actaint-screen-local-read-v4" \
            or stage_doc.get("prompt_sha256") != sha(expected_prompt) \
            or stage_doc.get("schema_sha256") != sha(expected_schema) \
            or meta.get("schema_sha256") != schema_meta_sha or job.get("number") != 6 \
            or job.get("output_schema") != schema_value:
        raise RecoveryError("Failed screen is not bound to the prepared frozen v4 prompt/schema")
    system, prompt = system_path.read_text(), prompt_path.read_text()
    messages = job.get("payload", {}).get("messages", [])
    if [m.get("role") for m in messages] != ["system", "user", "assistant"] \
            or messages[0].get("content") != system \
            or messages[1].get("content", "") + "\n\n" + messages[2].get("content", "") != prompt:
        raise RecoveryError("Failed screen job differs from its saved prompt/system")
    # Frozen v4 performs both schema/source and successful-read-range checks.
    local_reader.validate_read_screening(final, catalog, audit_path)
    if len(final.get("source_evidence", [])) != 7:
        raise RecoveryError("Expected the exact seven cited source ranges in the Pool screen")
    if not review_ref.get("sha256"):
        raise RecoveryError("Independent citation review is not bound")
    source_workspace_refs = [_raw_ref(run, path) for path in (catalog_path, manifest_path)]
    refs.extend(source_workspace_refs)
    return key, final, {"key": key, "raw_artifacts": refs, "audit_rows": len(audit_rows),
        "successful_tool_calls": 18, "successful_read_lines": sum(
            r.get("tool") == "read_lines" and r.get("ok") is True for r in audit_rows),
        "failed_tool_calls": 1, "failed_call": failed_error, "citation_count": 7,
        "citations_verified_by_frozen_v4": True, "review_sha256": review_ref["sha256"]}


def load_frozen_v4(prepared: Path):
    runtime = prepared / "runtime"
    runtime_tools = runtime / "11-actaint-buggy-batch/tools"
    baseline_tools = runtime / "10-actaint-baseline/tools"
    sys.path[:0] = [str(runtime_tools), str(baseline_tools)]
    for name in ("judge_core_v9", "judge_local_read_v4", "judge_codex_transport_v4",
                 "llm_judge_v9", "judge_core", "judge_core_v6", "codex_transport_v6"):
        sys.modules.pop(name, None)
    core = _load_module("judge_core_v9", baseline_tools / "judge_core_v9.py")
    reader = _load_module("judge_local_read_v4", runtime_tools / "judge_local_read_v4.py")
    transport = sys.modules.get("judge_codex_transport_v4")
    if transport is None or Path(transport.__file__).resolve() != (runtime_tools / "judge_codex_transport_v4.py").resolve():
        raise RecoveryError("Local-read v4 did not import its paired frozen v4 transport")
    llm = _load_module("llm_judge_v9", baseline_tools / "llm_judge_v9.py")
    for module, path in ((core, baseline_tools / "judge_core_v9.py"),
                         (reader, runtime_tools / "judge_local_read_v4.py"),
                         (llm, baseline_tools / "llm_judge_v9.py")):
        if Path(module.__file__).resolve() != path.resolve():
            raise RecoveryError(f"Refusing non-frozen evaluation module: {module.__name__}")
    return core, reader, transport, llm


def verify_cache(case_dir: Path, cache: dict, special_key: str, reader, core,
                 bundle: dict, payload_hash) -> tuple[dict, dict, list[dict]]:
    stages = cache.get("stages")
    if not isinstance(stages, dict) or special_key not in stages or len(stages) != 6:
        raise RecoveryError("Pool case must contain exactly five completed stage rows plus the failed screen")
    effective, responses = {}, {}
    for key, row in sorted(stages.items()):
        special = key == special_key
        final, meta, reply, _stage_doc, _paths, refs = _validate_stage_row(
            case_dir, key, row, reader, core, special=special)
        if special:
            source_workspace = case_dir / "attempts/attempt-001/source-workspace"
            refs.extend(_raw_ref(case_dir.parents[1], source_workspace / name)
                        for name in ("catalog.json", "manifest.json"))
            response = final
            status = "validated_offline_recovery"
            response_sha = canonical_sha(response)
            origin = "exact raw cli-final response after frozen v4 source/citation validation"
        else:
            response = row["response"]
            status = "completed"
            response_sha = row["response_sha256"]
            origin = "completed exact stage-cache response"
        responses[key] = response
        effective[key] = {"stage": row["stage"], "stage_key": key, "status": status,
                          "payload_sha256": row["payload_sha256"], "response_sha256": response_sha,
                          "response_source": origin, "raw_artifacts": refs,
                          "raw_meta": next(ref for ref in refs if ref["path"].endswith(".cli-meta.json")),
                          "usage": meta.get("usage"),
                          "model": {"name": meta.get("requested_model"),
                                    "reasoning_effort": meta.get("reasoning_effort")}}
    return effective, responses, list(stages)


def cache_only_ask(case_dir: Path, cache: dict, special_key: str, special_response: dict,
                   payload_hash, validation, journal: list[dict]):
    def ask(stage: str, payload: dict) -> dict:
        key = f"{stage}:{payload_hash(stage, payload)}"
        row = cache.get("stages", {}).get(key)
        if key == special_key:
            if row is None or row.get("status") != "failed" or stage != "screen":
                raise RecoveryError(f"Special screen does not match failed cache identity: {key}")
            response, origin = copy.deepcopy(special_response), "validated raw response from failed screen call 0006"
        else:
            if row is None or row.get("status") != "completed" \
                    or row.get("response_sha256") != canonical_sha(row.get("response")):
                raise RecoveryError(f"Cache miss blocks offline replay; no inference is allowed: {key}")
            response, origin = copy.deepcopy(row["response"]), "verified completed v5 cache entry"
        validation(stage, payload, response)
        journal.append({"sequence": len(journal) + 1, "stage": stage, "stage_key": key,
                        "payload_sha256": key.split(":", 1)[1],
                        "response_sha256": canonical_sha(response), "source": origin,
                        "model_call": False, "docker_call": False})
        return response
    return ask


def _validate_replayed_stage(core, bundle, stage: str, payload: dict, response: dict) -> None:
    if stage in {"match", "match_lenient"}:
        core.v6.validate_raw_matching(response, payload["reference"], payload["report_blocks"])
    elif stage == "normalize":
        core.v6.validate_extraction(response, payload["report_blocks"])
    elif stage == "align":
        known = {row["reference_id"]: row for row in payload["known_matches"]}
        strict = [{"reference_id": ref["id"], "decision": "matched" if ref["id"] in known else "not_matched",
                   "report_evidence": known[ref["id"]]["report_evidence"] if ref["id"] in known else []}
                  for ref in bundle["references"]]
        core.v6.validate_alignment(response, payload["findings"], strict, payload["report_blocks"])
    elif stage == "screen":
        core.v6.validate_screening(response, bundle["sources"])
    else:
        raise RecoveryError(f"Unexpected evaluation stage requested: {stage}")


def replay_pool(run_path: Path = DEFAULT_RUN, seal_path: Path = DEFAULT_SEAL,
                review_path: Path = DEFAULT_REVIEW, output_path: Path = DEFAULT_OUTPUT) -> dict:
    run = run_path.resolve(strict=True)
    output = output_path.resolve()
    if output.exists() or output.is_relative_to(run):
        raise RecoveryError("Recovery output must be new and outside the sealed v5 run")
    stopped = verify_stopped_run(run, seal_path)
    prep, prepared, plan, run_manifest = verify_prepared_lineage(run, stopped)
    case_dir = run / "cases" / SAMPLE
    if case_dir.is_symlink() or not case_dir.is_dir():
        raise RecoveryError("Pool case directory missing or unsafe")
    package = Path(plan["input_package"]["path"]).resolve(strict=True)
    v2 = prep.load_v2()
    package_index = read_json(package / "index.host-only.json")
    if sha(package / "index.host-only.json") != plan["input_package"]["index_sha256"]:
        raise RecoveryError("Input index changed after preparation verification")
    selected = next((row for row in v2.selected_rows(plan, package_index) if row["sample_id"] == SAMPLE), None)
    if selected is None:
        raise RecoveryError("PoolTogether case is not in the fixed selected sample")
    prepared_case, _ = v2.validate_case_input(package, selected)
    core, reader, transport, llm = load_frozen_v4(prepared)
    review_ref = verify_review(review_path, run)
    cache_path = case_dir / "stage-cache.json"
    cache = read_json(cache_path)
    key, special_response, special_validation = verify_screen_compatibility(
        run, case_dir, {}, review_ref, reader, transport)
    bundle = llm.verify_prepared(prepared_case)
    effective, response_map, expected_keys = verify_cache(case_dir, cache, key, reader, core, bundle,
        lambda stage, payload: v2.canonical_payload_hash(stage, payload))
    journal: list[dict] = []
    ask = cache_only_ask(case_dir, cache, key, special_response,
        lambda stage, payload: v2.canonical_payload_hash(stage, payload),
        lambda stage, payload, response: _validate_replayed_stage(core, bundle, stage, payload, response), journal)
    result = core.evaluate(bundle, ask)
    missing_keys = {
        "screen:29d97157b136d99188ae8323e0ad7a33604454b1e1346946f1b3c915034a301d",
        "screen:1b2e0b872cf70e48e884a900cac71f84cb8818e1d7d63e5c891a93c865a6cab6",
    }
    errors = result.get("errors", [])
    if len(errors) != 2 or {e.get("finding_id") for e in errors} != {"F-3", "F-4"} \
            or any(e.get("stage") != "screen" or e.get("error_type") != "RecoveryError" \
                   or not any(e.get("message", "").endswith(k) for k in missing_keys) for e in errors) \
            or result.get("summary", {}).get("status") != "evaluation_incomplete":
        raise RecoveryError(f"Partial replay differs from the two expected unexecuted screens: {errors!r}")
    used = [entry["stage_key"] for entry in journal]
    if len(used) != len(set(used)) or set(used) != set(expected_keys):
        raise RecoveryError(f"Replay did not consume every exact cached row: unused={sorted(set(expected_keys)-set(used))}")
    result_sha = canonical_sha(result)
    effective_index = {"schema_version": 1, "protocol_id": RECOVERY_PROTOCOL,
        "sample_id": SAMPLE, "prepared_case_sha256": selected["prepared_sha256"],
        "stopped_run_seal_sha256": stopped["seal_sha256"], "stage_cache_sha256": sha(cache_path),
        "stages": effective, "replay_stage_keys": used, "model_calls": 0, "docker_calls": 0}
    attestation = {"schema_version": 1, "protocol_id": ATTESTATION_PROTOCOL,
        "status": "validated_offline_screen_recovery", "sample_id": SAMPLE,
        "stage_key": key, "payload_sha256": key.split(":", 1)[1],
        "raw_failed_call_artifacts": next(v["raw_artifacts"] for k, v in effective.items() if k == key),
        "independent_review": review_ref,
        "compatibility": special_validation,
        "runtime_hashes": {"prepared_runtime_tree_sha256": plan["runtime"]["prepared_runtime_sha256"],
            "local_read_v4_sha256": sha(prepared / "runtime/11-actaint-buggy-batch/tools/judge_local_read_v4.py"),
            "transport_v4_sha256": sha(prepared / "runtime/11-actaint-buggy-batch/tools/judge_codex_transport_v4.py"),
            "core_v9_sha256": sha(prepared / "runtime/10-actaint-baseline/tools/judge_core_v9.py"),
            "runner_v4_sha256": sha(TOOLS / "judge_pilot_runner_v4.py")},
        "citation_validation": {"validator": "frozen judge_local_read_v4.validate_read_screening",
            "citation_count": len(special_response["source_evidence"]),
            "all_citations_covered_by_successful_read_lines": True,
            "all_quotes_exact_source_substrings": True,
            "source_sha256": "45d878a5239108c77d4e8a6a3fc9dc401acbdd42250380db8083b1a9937901ef"},
        "validation": {"passed": True,
            "validator": "frozen judge_local_read_v4.validate_read_screening",
            "successful_tool_calls": special_validation["successful_tool_calls"],
            "successful_read_lines": special_validation["successful_read_lines"],
            "failed_tool_calls": special_validation["failed_tool_calls"],
            "citation_count": special_validation["citation_count"],
            "all_citations_covered_by_successful_read_lines": True,
            "all_quotes_exact_source_substrings": True,
            "source_sha256": "45d878a5239108c77d4e8a6a3fc9dc401acbdd42250380db8083b1a9937901ef"},
        "result_sha256_canonical": result_sha, "semantic_adjudication": "not performed",
        "model_calls": 0, "docker_calls": 0}

    tmp_parent = output.parent
    tmp_parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{output.name}.tmp-", dir=tmp_parent))
    try:
        case_out = tmp / "case"
        case_out.mkdir()
        write_new(case_out / "result.incomplete.json", result)
        with (case_out / "request-replay.jsonl").open("x", encoding="utf-8") as stream:
            for entry in journal:
                stream.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
        write_new(case_out / "effective-stage-index.json", effective_index)
        write_new(case_out / "screen-attestation.json", attestation)
        responses = {"schema_version": 1, "protocol_id": RECOVERY_PROTOCOL, "sample_id": SAMPLE,
            "case_is_complete": False, "missing_stage_keys": sorted(missing_keys),
            "stages": {k: {**effective[k], "response": response_map[k]} for k in used}}
        write_new(case_out / "responses.snapshot.json", responses)
        responses_ref = {"root_id": "pool_offline_recovery", "path": "case/responses.snapshot.json",
            "sha256": sha(case_out / "responses.snapshot.json"),
            "bytes": (case_out / "responses.snapshot.json").stat().st_size}

        result_ref = {"root_id": "pool_offline_recovery", "path": "case/result.incomplete.json",
                      "sha256": sha(case_out / "result.incomplete.json"), "bytes": (case_out / "result.incomplete.json").stat().st_size}
        att_ref = {"root_id": "pool_offline_recovery", "path": "case/screen-attestation.json",
                   "sha256": sha(case_out / "screen-attestation.json"),
                   "bytes": (case_out / "screen-attestation.json").stat().st_size}
        index_ref = {"root_id": "pool_offline_recovery", "path": "case/effective-stage-index.json",
                     "sha256": sha(case_out / "effective-stage-index.json"),
                     "bytes": (case_out / "effective-stage-index.json").stat().st_size}
        original_map_path = run / "effective-stage-map.live.json"
        effective_map = read_json(original_map_path)
        pool_row = next(row for row in effective_map["effective_cases"] if row["sample_id"] == SAMPLE)
        if pool_row.get("case_status") not in {"pending", "evaluation_incomplete"} \
                or pool_row.get("effective_stages"):
            raise RecoveryError("Pool row is not the exact uncommitted state in the stopped v5 effective map")
        pool_row["case_status"] = "evaluation_incomplete"
        pool_row["human_review_status"] = "pending_where_required_by_v9"
        pool_row["result_ref"] = result_ref
        pool_row["result_sha256"] = result_ref["sha256"]
        pool_row["partial_recovery_source"] = {"root_id": "pool_offline_recovery",
            "path": "recovery-manifest.json", "protocol_id": RECOVERY_PROTOCOL}
        pool_row["effective_stages"] = []
        for stage_key in used:
            row = effective[stage_key]
            item = {"stage": row["stage"], "stage_key": stage_key, "status": row["status"],
                "origin_run_id": run.name, "response_sha256": row["response_sha256"],
                "raw_meta": row["raw_meta"], "raw_artifacts": row["raw_artifacts"],
                "usage": row["usage"], "model": row["model"]}
            if stage_key == key:
                item["compatibility_attestation"] = {"path": "case/screen-attestation.json",
                    "sha256": att_ref["sha256"], "protocol_id": ATTESTATION_PROTOCOL,
                    "root_id": "pool_offline_recovery"}
            pool_row["effective_stages"].append(item)
        if len(pool_row["effective_stages"]) != 6:
            raise RecoveryError("Recovered Pool row does not include all six unique stage responses")
        identity_files = [result_ref, index_ref, att_ref]
        effective_map.setdefault("roots", {})["pool_offline_recovery"] = {
            "path": str(output), "protocol_id": RECOVERY_PROTOCOL,
            "identity_files": identity_files,
            "identity_sha256": canonical_sha(identity_files)}
        effective_map["roots"]["pool_offline_recovery"]["identity_sha256"] = canonical_sha([result_ref, index_ref, att_ref, responses_ref])
        write_new(tmp / "effective-stage-map.json", effective_map)
        map_ref = {"root_id": "pool_offline_recovery", "path": "effective-stage-map.json",
                   "sha256": sha(tmp / "effective-stage-map.json"),
                   "bytes": (tmp / "effective-stage-map.json").stat().st_size}
        write_new(tmp / "recovery-manifest.json", {
            "schema_version": 1, "protocol_id": RECOVERY_PROTOCOL,
            "status": "partial_replay_ready", "case_is_complete": False, "missing_stage_keys": sorted(missing_keys), "sample_id": SAMPLE,
            "run_id": run.name, "parent_v5_stopped_seal_sha256": stopped["seal_sha256"],
            "parent_v5_run_progress_sha256": stopped["progress_sha256"],
            "prepared_plan_sha256": sha(prepared / "plan.snapshot.json"),
            "v5_execution_plan_sha256": sha(run / "execution-plan.snapshot.json"),
            "runtime_tree_sha256": attestation["runtime_hashes"]["prepared_runtime_tree_sha256"],
            "cumulative_cli_tasks_before_recovery": 29,
            "cumulative_known_tokens_before_recovery": 915748,
            "accepted_old_unknown_usage_tasks": 1,
            "new_unknown_usage_tasks": 0,
            "result_sha256": result_ref["sha256"], "result_sha256_canonical": result_sha,
            "effective_stage_index_sha256": index_ref["sha256"],
            "effective_stage_map_sha256": map_ref["sha256"],
            "compatibility_attestation_sha256": att_ref["sha256"],
            "responses_snapshot_sha256": responses_ref["sha256"],
            "stage_cache_sha256": sha(cache_path), "screen_call_key": key,
            "completed_stages": len(used), "model_calls": 0, "docker_calls": 0,
            "semantic_adjudication": "not performed; screening label remains subject to human review",
            "artifacts": {"result": result_ref, "effective_stage_index": index_ref,
                "effective_stage_map": map_ref, "compatibility_attestation": att_ref, "responses_snapshot": responses_ref}})
        os.replace(tmp, output)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    manifest = read_json(output / "recovery-manifest.json")
    return {"status": manifest["status"], "output": str(output), "sample_id": SAMPLE,
            "result_sha256": manifest["result_sha256"],
            "effective_stage_index_sha256": manifest["effective_stage_index_sha256"],
            "effective_stage_map_sha256": manifest["effective_stage_map_sha256"],
            "compatibility_attestation_sha256": manifest["compatibility_attestation_sha256"],
            "model_calls": 0, "docker_calls": 0, "stages_replayed": len(used)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=DEFAULT_RUN)
    parser.add_argument("--seal", type=Path, default=DEFAULT_SEAL)
    parser.add_argument("--review", type=Path, default=DEFAULT_REVIEW)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    print(json.dumps(replay_pool(args.run, args.seal, args.review, args.output), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except RecoveryError as error:
        print(json.dumps({"error": type(error).__name__, "message": str(error)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2)
