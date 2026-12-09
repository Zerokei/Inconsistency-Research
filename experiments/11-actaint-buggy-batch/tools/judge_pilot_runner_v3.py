"""Append-only compatibility resume for one v2 screen transport misclassification.

This wrapper preserves the frozen v2 runner and all raw call artifacts. It turns
one audited CLI final into a replayable screen response only after binding and
revalidating the original metadata, reply, final output, source catalog and read
audit. It never starts inference unless `run --execute` is explicitly supplied.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import time
from typing import Any

sys.dont_write_bytecode = True
TOOLS = Path(__file__).resolve().parent
EXPERIMENT = TOOLS.parent
RUNNER_V2 = TOOLS / "judge_pilot_runner_v2.py"
PARENT_RUN_DEFAULT = EXPERIMENT / "evaluation/judge-pilots/20261030-cost10-v2"
SEAL_DEFAULT = EXPERIMENT / "results/judge-cost-pilot-v2-finalization/stopped-run-seal.json"
REVIEW_DEFAULT = EXPERIMENT / "results/judge-cost-pilot-v2-finalization/screen-recovery-review.json"
SAMPLE = "sample-527232f672b606605ca1"
STAGE_KEY = "screen:70419e5ee5620d1b05e7b7e10ca4d7838e008ef8a7dae04e07bda576308637ce"
PROTOCOL = "actaint-judge-pilot-v3-compat-resume"
ATTESTATION_PROTOCOL = "actaint-screen-compat-recovery-v1"


class RecoveryError(RuntimeError):
    pass


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_new(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def load_v2():
    spec = importlib.util.spec_from_file_location("judge_pilot_runner_v2_frozen", RUNNER_V2)
    if spec is None or spec.loader is None:
        raise RecoveryError("Frozen v2 runner cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify_stopped_run(parent: Path, seal_path: Path) -> dict:
    parent, seal_path = parent.resolve(strict=True), seal_path.resolve(strict=True)
    seal = read(seal_path)
    if seal.get("state") != "stopped_recoverable_search_validation_error" \
            or seal.get("run_path") != str(parent) or seal.get("cumulative_cli_started") != 12 \
            or seal.get("cumulative_tokens_known") != 185324 or seal.get("unknown_usage_count") != 1 \
            or seal.get("new_cli_started") != 1 or seal.get("new_tokens_known") != 104843:
        raise RecoveryError("Stopped v2 run does not match the authorized 12-task/185324-token lineage")
    rows = seal.get("files_sha256")
    if not isinstance(rows, dict) or len(rows) != 400:
        raise RecoveryError("Stopped v2 seal must bind its full 400-file inventory")
    repo = EXPERIMENT.parent.parent.resolve()
    for rel, expected in rows.items():
        candidate = (repo / rel).resolve(strict=True)
        try:
            candidate.relative_to(repo)
        except ValueError as error:
            raise RecoveryError("Stopped-run seal path escaped repository") from error
        if sha(candidate) != expected:
            raise RecoveryError(f"Stopped v2 artifact changed: {rel}")
    parent_rel = parent.relative_to(repo)
    expected_parent_files = {Path(rel).relative_to(parent_rel).as_posix()
                             for rel in rows if Path(rel).is_relative_to(parent_rel)}
    actual_parent_files = {p.relative_to(parent).as_posix() for p in parent.rglob("*")
                           if p.is_file() and p.name != ".runner.lock"}
    if actual_parent_files != expected_parent_files:
        raise RecoveryError("Stopped v2 run inventory contains unsealed or missing files")
    progress = read(parent / "progress.json")
    if progress.get("plan_sha256") != seal.get("plan_sha256") \
            or progress.get("cli_tasks_started") != 12 or progress.get("tokens_observed") != 185324 \
            or progress.get("token_usage_complete") is not False \
            or progress.get("accepted_parent_unknown_usage_tasks") != 1:
        raise RecoveryError("Stopped v2 progress differs from the sealed cumulative accounting")
    return {"parent_run": str(parent), "seal_path": str(seal_path), "seal_sha256": sha(seal_path),
            "parent_progress_sha256": sha(parent / "progress.json"),
            "inherited_plan_sha256": sha(parent / "plan.snapshot.json"),
            "execution_code_sha256": seal["judge_runner_sha256"],
            "base_cli_tasks": 12, "base_known_tokens": 185324,
            "accepted_unknown_usage_tasks": 1, "max_new_cli_tasks": 48,
            "max_total_cli_tasks": 60, "total_token_soft_stop": 300000}


def _load_v3_tools(output: Path):
    runtime = output / "runtime"
    sys.path[:0] = [str(runtime / "11-actaint-buggy-batch/tools"),
                    str(runtime / "10-actaint-baseline/tools")]
    from judge_local_read_v3 import validate_read_screening, verify_source_workspace
    return validate_read_screening, verify_source_workspace


def build_attestation(case_dir: Path, parent_run_id: str, plan_sha256: str) -> tuple[dict, dict]:
    """Validate raw call artifacts; return immutable attestation and accepted response."""
    attempt = case_dir / "attempts/attempt-002"
    calls = attempt / "calls"
    paths = {
        "meta": calls / "0001.cli-meta.json", "reply": calls / "0001.codex-reply.json",
        "final": calls / "0001.cli-final.txt", "audit": calls / "0001.source-reads.jsonl",
        "events": calls / "0001.cli-events.jsonl", "catalog": attempt / "source-workspace/catalog.json",
        "workspace_manifest": attempt / "source-workspace/manifest.json",
        "job": calls / "0001.codex-job.json", "prompt": calls / "0001.cli-prompt.txt",
        "system": calls / "0001.cli-system.txt",
        "stage": calls / "0001.stage.json",
    }
    if any(not path.is_file() or path.is_symlink() for path in paths.values()):
        raise RecoveryError("Compatibility source call is missing a required regular artifact")
    meta, reply, final = read(paths["meta"]), read(paths["reply"]), read(paths["final"])
    stage_record = read(paths["stage"])
    output = case_dir.parent.parent
    screen_prompt = output / "runtime/11-actaint-buggy-batch/evaluation/prompts/screen-local-read-v3.txt"
    screen_schema = output / "runtime/10-actaint-baseline/evaluation/schemas-v9/screen.json"
    expected_schema = read(screen_schema)
    job = read(paths["job"])
    if stage_record.get("stage") != "screen" or stage_record.get("protocol_id") != "actaint-screen-local-read-v3" \
            or stage_record.get("schema_sha256") != sha(screen_schema) \
            or stage_record.get("prompt_sha256") != sha(screen_prompt) \
            or job.get("output_schema") != expected_schema:
        raise RecoveryError("Raw stage/job schema or prompt is not the frozen v3 screen contract")
    if meta.get("cli_process_started") is not True or meta.get("number") != 1 \
            or meta.get("stage") != "screen" or meta.get("exit_code") != 0 \
            or meta.get("status") != "failed" or meta.get("failed_turns") != 0 \
            or meta.get("completed_turns") != 1 \
            or meta.get("error_category") != "mcp_tool_failed" or not isinstance(meta.get("usage"), dict):
        raise RecoveryError("Raw CLI metadata does not match the one recoverable screen call")
    for field in ("transport_errors", "startup_notices", "unexplained_item_errors", "disallowed_activity"):
        if meta.get(field) != []:
            raise RecoveryError(f"Raw CLI metadata contains nonrecoverable {field}")
    if meta.get("websocket_fallback_notices"):
        raise RecoveryError("Raw CLI metadata contains unexpected transport fallback notices")
    if reply.get("ok") is not False or reply.get("error_category") != "mcp_tool_failed" \
            or reply.get("usage") != meta["usage"]:
        raise RecoveryError("Raw transport reply/usage no longer matches the recoverable failure")
    events = [json.loads(line) for line in paths["events"].read_text().splitlines() if line.strip()]
    failures = []
    successes: list[tuple[str, dict]] = []
    for event in events:
        item = event.get("item", {})
        if event.get("type") != "item.completed" or item.get("type") != "mcp_tool_call":
            continue
        result = item.get("result") or {}
        content = result.get("content", []) if isinstance(result, dict) else []
        tool_json = {}
        if content and isinstance(content[0].get("text"), str):
            try:
                tool_json = json.loads(content[0]["text"])
            except json.JSONDecodeError:
                pass
        if item.get("status") == "failed":
            failures.append((item.get("tool"), item.get("arguments"), tool_json.get("error_code")))
        elif item.get("status") == "completed":
            successes.append((item.get("tool"), item.get("arguments", {})))
    expected_failed = [("search_code", {"query": "initialize", "max_results": 60}, "invalid_params"),
                       ("search_code", {"query": "contract ", "max_results": 60}, "invalid_params")]
    if failures != expected_failed:
        raise RecoveryError("Only the two exact max_results=60 invalid_params calls are recoverable")
    audit_rows = [json.loads(line) for line in paths["audit"].read_text().splitlines() if line.strip()]
    failed_audit = [row for row in audit_rows if row.get("ok") is False]
    expected_audit_failures = [
        {"tool": tool, "error_code": code}
        for tool, _arguments, code in expected_failed
    ]
    if [{"tool": row.get("tool"), "error_code": row.get("error_code")} for row in failed_audit] \
            != expected_audit_failures:
        raise RecoveryError("Reader audit failures do not match the two exact transport failures")
    meta_calls = meta.get("mcp_calls")
    if not isinstance(meta_calls, list) or len(meta_calls) != len(audit_rows) \
            or any(row.get("server") != "case_sources" or row.get("tool") not in {"search_code", "read_lines", "list_files"}
                   for row in meta_calls):
        raise RecoveryError("Recorded MCP activity differs from the restricted local source tools")
    if sum(row.get("statuses", [])[-1:] == ["failed"] for row in meta_calls) != 2 \
            or any(row.get("statuses", [])[-1:] not in (["failed"], ["completed"]) for row in meta_calls):
        raise RecoveryError("MCP event summary contains unclassified or nonrecoverable tool failures")
    successful_searches = [args for tool, args in successes if tool == "search_code"]
    for query in ("initialize", "contract "):
        if not any(x.get("query") == query and x.get("max_results") == 50 for x in successful_searches):
            raise RecoveryError("Each invalid search must have a later successful bounded correction")
    if [r.get("error_code") for r in audit_rows if r.get("ok") is False] != ["invalid_params", "invalid_params"]:
        raise RecoveryError("Reader audit contains a nonrecoverable or unexplained error")
    reads = [r for r in audit_rows if r.get("tool") == "read_lines" and r.get("ok") is True]
    if len(reads) != 9:
        raise RecoveryError("Expected exactly nine successful audited read_lines calls")
    if not any(row.get("tool") == "read_lines" and row.get("ok") is True for row in reads):
        raise RecoveryError("No successful source read")
    response = final
    source_workspace = attempt / "source-workspace"
    _, verify_workspace = _load_v3_tools(output)
    source_rows = verify_workspace(source_workspace)
    validate_response, _ = _load_v3_tools(output)
    validate_response(response, source_rows, paths["audit"])
    artifacts = {name: {"path": path.relative_to(case_dir).as_posix(), "sha256": sha(path),
                        "bytes": path.stat().st_size} for name, path in paths.items()}
    if not REVIEW_DEFAULT.is_file():
        raise RecoveryError("Independent screen recovery review is missing")
    artifacts["review"] = {"path": "compatibility-recoveries/screen-recovery-review.json",
                           "sha256": sha(REVIEW_DEFAULT), "bytes": REVIEW_DEFAULT.stat().st_size}
    failed_tool_rows = [{"tool": tool, "arguments": args, "error_code": code}
                        for tool, args, code in failures]
    runtime_hashes = {
        "runtime_tree_sha256": read(output / "runtime-overlay.json")["runtime_sha256"],
        "protocol_sha256": sha(output / "runtime/11-actaint-buggy-batch/evaluation/protocol-screen-local-read-v3.json"),
        "prompt_sha256": sha(output / "runtime/11-actaint-buggy-batch/evaluation/prompts/screen-local-read-v3.txt"),
        "reader_sha256": sha(output / "runtime/11-actaint-buggy-batch/tools/judge_local_read_v3.py"),
        "schema_sha256": read(calls / "0001.stage.json")["schema_sha256"],
        "transport_v3_source_sha256": sha(TOOLS / "judge_codex_transport_v3.py"),
    }
    attestation = {
        "schema_version": 1, "protocol_id": ATTESTATION_PROTOCOL, "status": "validated_compatibility_recovery",
        "sample_id": SAMPLE, "stage": "screen", "stage_key": STAGE_KEY,
        "payload_sha256": STAGE_KEY.split(":", 1)[1], "origin_run_id": parent_run_id,
        "inherited_plan_sha256": plan_sha256, "artifacts": artifacts,
        "review_source_path": str(REVIEW_DEFAULT.resolve()),
        "validation": {"validator": "actaint-screen-local-read-v3.validate_read_screening",
                       "passed": True, "decision": response["decision"],
                       "successful_read_lines": len(reads), "failed_tools": failed_tool_rows,
                       "nonrecoverable_errors": [], "final_citation_count": len(response["source_evidence"])},
        "usage": meta["usage"], "raw_transport_status_preserved": reply["error_category"],
        "runtime_hashes": runtime_hashes,
        "recovery_does_not_claim_tool_calls_succeeded": True,
    }
    return attestation, response


def prepare(parent: Path, seal: Path, inherited_plan: Path, output: Path) -> dict:
    parent = parent.resolve(strict=True)
    output = output.resolve()
    if output.exists() or output.is_relative_to(parent):
        raise RecoveryError("Output must be new and outside the stopped v2 run")
    lineage = verify_stopped_run(parent, seal)
    plan = read(inherited_plan)
    if sha(inherited_plan) != lineage["inherited_plan_sha256"] or plan != read(parent / "plan.snapshot.json"):
        raise RecoveryError("Inherited v2 plan differs from the stopped run snapshot")
    v2 = load_v2()
    package = Path(plan["input_package"]["path"]).resolve(strict=True)
    manifest, index, _ = v2.package_context(package)
    v2.validate_plan(plan, package, index, manifest)
    v2.verify_parent(plan)
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(parent, output, ignore=shutil.ignore_patterns(".runner.lock"))
    shutil.copytree(parent, output / "v3-parent-snapshot", ignore=shutil.ignore_patterns(".runner.lock", "v3-parent-snapshot"))
    runtime_dir = output / "runtime"
    transport_alias = runtime_dir / "11-actaint-buggy-batch/tools/judge_codex_transport_v2.py"
    transport_source = TOOLS / "judge_codex_transport_v3.py"
    runtime_manifest_path = output / "runtime-overlay.json"
    runtime_manifest = read(runtime_manifest_path)
    parent_runtime_sha = runtime_manifest["runtime_sha256"]
    parent_transport_sha = sha(transport_alias)
    shutil.copyfile(transport_source, transport_alias)
    runtime_manifest["compatibility_transport_alias"] = {
        "protocol_id": "actaint-screen-transport-v3-invalid-param-recovery",
        "source_path": str(transport_source.resolve()), "source_sha256": sha(transport_source),
        "destination": "runtime/11-actaint-buggy-batch/tools/judge_codex_transport_v2.py",
        "parent_destination_sha256": parent_transport_sha, "parent_runtime_sha256": parent_runtime_sha,
    }
    runtime_manifest["runtime_sha256"] = v2.tree_sha256(runtime_dir)
    runtime_manifest["compatibility_transport_alias"]["adapted_runtime_sha256"] = runtime_manifest["runtime_sha256"]
    v2.write_json(runtime_manifest_path, runtime_manifest)
    case_dir = output / "cases" / SAMPLE
    att_dir = case_dir / "compatibility-recoveries"
    att_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REVIEW_DEFAULT, att_dir / "screen-recovery-review.json")
    attestation, response = build_attestation(case_dir, parent.name, lineage["inherited_plan_sha256"])
    att_path = att_dir / f"screen-{attestation['payload_sha256']}.json"
    write_new(att_path, attestation)
    cache_path = case_dir / "stage-cache.json"
    cache = read(cache_path)
    row = cache.get("stages", {}).get(STAGE_KEY)
    if not isinstance(row, dict) or row.get("status") != "failed" or row.get("stage") != "screen":
        raise RecoveryError("Stopped v2 cache does not contain the expected failed screen stage")
    response_sha = canonical_sha(response)
    raw_artifacts = list(attestation["artifacts"].values())
    cache["stages"][STAGE_KEY] = {
        "status": "completed", "stage": "screen", "payload_sha256": attestation["payload_sha256"],
        "response": response, "response_sha256": response_sha, "raw_artifacts": raw_artifacts,
        "compatibility_attestation": att_path.relative_to(case_dir).as_posix(),
        "compatibility_attestation_sha256": sha(att_path), "provenance": "validated_raw_final_and_source_audit",
    }
    v2.write_json(cache_path, cache)
    v2.write_effective_stage_map(case_dir, SAMPLE, parent.name, output.name,
                                 read(output / "invalidated-parent-stages.json")["invalidations"],
                                 output / "parent-run-snapshot/cases" / SAMPLE)
    _bind_compatibility_map(case_dir, att_path)
    progress = read(output / "progress.json")
    queue_row = next(row for row in progress["queue"] if row["sample_id"] == SAMPLE)
    queue_row["status"] = "pending_repair"
    queue_row["reason"] = "Screen CLI final validated through append-only compatibility attestation; no new model task"
    progress["first_screen_verified"] = True
    progress["first_screen_verified_by"] = "v3 compatibility attestation with nine audited read_lines and cited-range validation"
    queue_row["stage_effective_map_sha256"] = sha(case_dir / "stage-effective-map.json")
    progress["stop_reason"] = "prepared_v3_compatibility_resume"
    v2.write_json(output / "progress.json", progress)
    wrapper_plan = {"schema_version": 1, "protocol_id": PROTOCOL,
        "parent_run": lineage, "inherited_plan": {"path": str(inherited_plan.resolve()),
        "sha256": sha(inherited_plan)}, "output_path": str(output),
        "compatibility_attestation": {"path": str(att_path.relative_to(output)), "sha256": sha(att_path)},
        "limits": {"base_cli_tasks": 12, "max_new_cli_tasks": 48, "max_total_cli_tasks": 60,
                   "base_known_tokens": 185324, "total_token_soft_stop": 300000,
                   "request_timeout_seconds": 300, "per_case_cli_cap": 12},
        "effective_inherited_plan_sha256": sha(output / "plan.snapshot.json"),
        "effective_code_sha256": sha(RUNNER_V2),
        "wrapper_code_sha256": sha(Path(__file__).resolve()),
        "transport_v3_source_sha256": sha(transport_source),
        "runtime_adaptation": runtime_manifest["compatibility_transport_alias"],
        "new_model_calls_during_prepare": 0}
    write_new(output / "v3-wrapper-plan.json", wrapper_plan)
    write_new(output / "v3-wrapper-lineage.json", {"schema_version": 1, "protocol_id": PROTOCOL,
        "parent_run": str(parent), "parent_snapshot": "v3-parent-snapshot",
        "parent_seal_sha256": sha(seal), "compatibility_attestation": att_path.relative_to(output).as_posix(),
        "compatibility_attestation_sha256": sha(att_path), "historical_transport_failure_preserved": True,
        "new_cli_tasks_at_prepare": 0, "base_cli_tasks": 12, "base_known_tokens": 185324,
        "accepted_unknown_usage_tasks": 1, "remaining_cli_task_budget": 48,
        "outer_wrapper_plan_sha256": sha(output / "v3-wrapper-plan.json"),
        "effective_inherited_plan_sha256": sha(output / "plan.snapshot.json")})
    return {"prepared": True, "output": str(output), "compatibility_attestation_sha256": sha(att_path),
            "base_cli_tasks": 12, "base_known_tokens": 185324, "new_model_calls": 0}


def verify_prepared(output: Path) -> dict:
    output = output.resolve(strict=True)
    plan = read(output / "v3-wrapper-plan.json")
    lineage_doc = read(output / "v3-wrapper-lineage.json")
    if plan.get("protocol_id") != PROTOCOL or plan.get("output_path") != str(output):
        raise RecoveryError("v3 wrapper plan identity mismatch")
    if lineage_doc.get("outer_wrapper_plan_sha256") != sha(output / "v3-wrapper-plan.json") \
            or lineage_doc.get("effective_inherited_plan_sha256") != sha(output / "plan.snapshot.json"):
        raise RecoveryError("Outer/effective inherited plan lineage hashes changed")
    parent = Path(plan["parent_run"]["parent_run"])
    seal = Path(plan["parent_run"]["seal_path"])
    lineage = verify_stopped_run(parent, seal)
    if lineage != plan["parent_run"]:
        raise RecoveryError("Stopped v2 lineage changed")
    seal_doc = read(seal)
    repository_root = EXPERIMENT.parent.parent.resolve()
    parent_rel = parent.relative_to(repository_root)
    snapshot = output / "v3-parent-snapshot"
    expected_snapshot_files = set()
    for rel, expected_hash in seal_doc["files_sha256"].items():
        relpath = Path(rel)
        try:
            local_rel = relpath.relative_to(parent_rel)
        except ValueError:
            continue
        target = snapshot / local_rel
        expected_snapshot_files.add(local_rel.as_posix())
        if not target.is_file() or target.is_symlink() or sha(target) != expected_hash:
            raise RecoveryError("v3 parent snapshot no longer matches the stopped-run seal")
    actual_snapshot_files = {p.relative_to(snapshot).as_posix() for p in snapshot.rglob("*") if p.is_file()}
    if actual_snapshot_files != expected_snapshot_files:
        raise RecoveryError("v3 parent snapshot inventory differs from its stopped-run seal")
    adaptation = plan.get("runtime_adaptation", {})
    runtime_manifest = read(output / "runtime-overlay.json")
    transport_alias = output / adaptation.get("destination", "")
    if adaptation.get("source_sha256") != sha(TOOLS / "judge_codex_transport_v3.py") \
            or adaptation.get("adapted_runtime_sha256") != runtime_manifest.get("runtime_sha256") \
            or adaptation.get("adapted_runtime_sha256") != runtime_manifest.get("compatibility_transport_alias", {}).get("adapted_runtime_sha256") \
            or sha(transport_alias) != adaptation.get("source_sha256"):
        raise RecoveryError("v3 transport runtime alias or tree hash changed")
    if plan.get("wrapper_code_sha256") != sha(Path(__file__).resolve()) \
            or plan.get("transport_v3_source_sha256") != sha(TOOLS / "judge_codex_transport_v3.py") \
            or plan.get("effective_code_sha256") != sha(RUNNER_V2):
        raise RecoveryError("v3 wrapper or inherited runner code hash changed")
    old_alias = output / "v3-parent-snapshot/runtime/11-actaint-buggy-batch/tools/judge_codex_transport_v2.py"
    if sha(old_alias) != adaptation.get("parent_destination_sha256"):
        raise RecoveryError("v2 transport source hash in preserved parent snapshot changed")
    inner_ref = plan["inherited_plan"]
    inner = Path(inner_ref["path"])
    inner_plan = read(inner) if inner.is_file() else {}
    inner_limits = inner_plan.get("limits", {})
    if not inner.is_file() or sha(inner) != inner_ref["sha256"] \
            or sha(output / "plan.snapshot.json") != plan["effective_inherited_plan_sha256"]:
        raise RecoveryError("Inherited v2 plan changed")
    if inner_limits.get("max_total_cli_tasks") != 60 or inner_limits.get("max_new_cli_tasks") != 49 \
            or inner_limits.get("total_token_soft_stop") != 300000 \
            or inner_limits.get("request_timeout_seconds") != 300 \
            or inner_limits.get("per_case_cli_cap") != 12 \
            or inner_plan.get("authorization", {}).get("live_execution_authorized") is not True:
        raise RecoveryError("Inherited v2 plan limits or authorization differ from the current approval")
    att_ref = plan["compatibility_attestation"]
    att_path = output / att_ref["path"]
    if sha(att_path) != att_ref["sha256"]:
        raise RecoveryError("Compatibility attestation changed")
    att = read(att_path)
    case_dir = output / "cases" / att["sample_id"]
    for artifact in att["artifacts"].values():
        path = case_dir / artifact["path"]
        if sha(path) != artifact["sha256"] or path.stat().st_size != artifact["bytes"]:
            raise RecoveryError("A raw compatibility source artifact changed")
    recomputed, response = build_attestation(case_dir, att["origin_run_id"], att["inherited_plan_sha256"])
    if canonical_sha(recomputed) != canonical_sha(att):
        raise RecoveryError("Compatibility attestation failed raw event/audit/schema revalidation")
    runtime_hashes = att.get("runtime_hashes", {})
    if runtime_hashes.get("runtime_tree_sha256") != read(output / "runtime-overlay.json").get("runtime_sha256") \
            or runtime_hashes.get("protocol_sha256") != sha(output / "runtime/11-actaint-buggy-batch/evaluation/protocol-screen-local-read-v3.json") \
            or runtime_hashes.get("prompt_sha256") != sha(output / "runtime/11-actaint-buggy-batch/evaluation/prompts/screen-local-read-v3.txt") \
            or runtime_hashes.get("reader_sha256") != sha(output / "runtime/11-actaint-buggy-batch/tools/judge_local_read_v3.py") \
            or runtime_hashes.get("transport_v3_source_sha256") != sha(TOOLS / "judge_codex_transport_v3.py"):
        raise RecoveryError("Compatibility attestation runtime/protocol identity changed")
    cache = read(case_dir / "stage-cache.json")["stages"][STAGE_KEY]
    if cache.get("compatibility_attestation_sha256") != sha(att_path) \
            or cache.get("response_sha256") != canonical_sha(response) or cache.get("response") != response:
        raise RecoveryError("Recovered screen cache is not bound to the validated attestation")
    stage_map = read(case_dir / "stage-effective-map.json")
    map_entry = stage_map.get("effective", {}).get(STAGE_KEY)
    expected_ref = {"path": att_path.relative_to(case_dir).as_posix(), "sha256": sha(att_path),
                    "protocol_id": ATTESTATION_PROTOCOL}
    if not isinstance(map_entry, dict) or map_entry.get("compatibility_recovery") != expected_ref:
        raise RecoveryError("Effective stage map does not bind the compatibility attestation")
    return {"valid": True, "base_cli_tasks": 12, "base_known_tokens": 185324,
            "max_new_cli_tasks": 48, "total_token_soft_stop": 300000,
            "compatibility_screen": "validated", "new_model_calls": 0}


def run(output: Path, execute: bool = False) -> dict:
    verified = verify_prepared(output)
    if not execute:
        return verified
    outer = read(output / "v3-wrapper-plan.json")
    if outer["limits"]["max_new_cli_tasks"] != 48 or outer["limits"]["base_cli_tasks"] != 12:
        raise RecoveryError("Outer v3 task budget is not the authorized 48 remaining after 12 started")
    v2 = load_v2()
    inner = Path(outer["inherited_plan"]["path"])
    inner_plan = read(inner)
    stats = v2.recovery_meta_stats(output / "cases", inner_plan["parent_run"]["waiver"])
    if stats["cli_tasks_started_upper_bound"] > 60 \
            or stats["cli_tasks_started_upper_bound"] - 12 >= 48 \
            or stats["tokens_observed"] >= 300000 \
            or stats["unknown_usage_count"] != 1 \
            or stats["waiver_match_count"] != 1 \
            or not stats["dispatch_usage_known_except_accepted_parent_waiver"]:
        raise RecoveryError("Cumulative v3 budget or unknown-usage gate blocks further dispatch")
    original = v2.StageReplay
    original_map_writer = v2.write_effective_stage_map

    def compatibility_map_writer(case_dir, sample_id, parent_run_id, new_run_id, invalidated, parent_case):
        mapping = original_map_writer(case_dir, sample_id, parent_run_id, new_run_id, invalidated, parent_case)
        if sample_id == SAMPLE:
            att_path = case_dir / "compatibility-recoveries" / f"screen-{STAGE_KEY.split(':', 1)[1]}.json"
            if att_path.is_file():
                _bind_compatibility_map(case_dir, att_path)
                mapping = read(case_dir / "stage-effective-map.json")
        return mapping

    v2.write_effective_stage_map = compatibility_map_writer

    class CompatibilityReplay(original):
        def invoke(self, stage, payload, judge, budget_gate, validate_response=None):
            if stage != "screen":
                return super().invoke(stage, payload, judge, budget_gate, validate_response)
            key = f"{stage}:{v2.canonical_payload_hash(stage, payload)}"
            cache_row = self.cache["stages"].get(key)
            if not isinstance(cache_row, dict) or not cache_row.get("compatibility_attestation"):
                return super().invoke(stage, payload, judge, budget_gate, validate_response)
            att_path = self.case_dir / cache_row["compatibility_attestation"]
            att = read(att_path)
            if sha(att_path) != cache_row.get("compatibility_attestation_sha256") \
                    or key != att.get("stage_key") or att.get("status") != "validated_compatibility_recovery":
                raise v2.ManualRecovery("Compatibility attestation does not match this exact screen payload")
            case_dir = self.case_dir
            recomputed, response = build_attestation(case_dir, att["origin_run_id"],
                                                     att["inherited_plan_sha256"])
            if canonical_sha(recomputed) != canonical_sha(att):
                raise v2.ManualRecovery("Compatibility raw tool errors or source-read proof failed revalidation")
            for artifact in att["artifacts"].values():
                artifact_path = case_dir / artifact["path"]
                if sha(artifact_path) != artifact["sha256"]:
                    raise v2.ManualRecovery("Compatibility raw artifact changed")
            if validate_response is not None:
                validate_response(stage, payload, response)
            self._journal({"event": "compatibility_recovered", "stage_key": key,
                           "attestation_sha256": sha(att_path), "time_unix": time.time()})
            return response

    v2.StageReplay = CompatibilityReplay
    try:
        return v2.run_pilot(inner_plan, inner, output, execute=True)
    finally:
        plan = read(inner)
        stats = v2.recovery_meta_stats(output / "cases", plan["parent_run"]["waiver"])
        lineage_path = output / "v3-wrapper-lineage.json"
        lineage = read(lineage_path)
        lineage["last_observed"] = {
            "cli_tasks_started": stats["cli_tasks_started"],
            "new_cli_tasks_since_v3_base": max(0, stats["cli_tasks_started"] - 12),
            "tokens_observed": stats["tokens_observed"],
            "new_tokens_since_v3_base": max(0, stats["tokens_observed"] - 185324),
            "token_usage_complete": stats["token_usage_complete"],
            "accepted_unknown_usage_tasks": stats["waiver_match_count"],
            "unwaived_unknown_usage_tasks": max(0, stats["unknown_usage_count"] - stats["waiver_match_count"]),
            "remaining_cli_task_budget": max(0, 60 - stats["cli_tasks_started"]),
            "current_progress_status": read(output / "progress.json").get("status"),
        }
        v2.write_json(lineage_path, lineage)


def _bind_compatibility_map(case_dir: Path, att_path: Path) -> None:
    path = case_dir / "stage-effective-map.json"
    mapping = read(path)
    row = mapping.get("effective", {}).get(STAGE_KEY)
    if not isinstance(row, dict):
        raise RecoveryError("Effective stage map is missing the recovered screen stage")
    row["compatibility_recovery"] = {"path": att_path.relative_to(case_dir).as_posix(),
                                     "sha256": sha(att_path), "protocol_id": ATTESTATION_PROTOCOL}
    for grouped in mapping.get("stages", {}).get("screen", []):
        if grouped.get("stage_key") == STAGE_KEY:
            grouped["compatibility_recovery"] = row["compatibility_recovery"]
    v2 = load_v2()
    v2.write_json(path, mapping)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--parent-run", type=Path, default=PARENT_RUN_DEFAULT)
    p.add_argument("--stopped-seal", type=Path, default=SEAL_DEFAULT)
    p.add_argument("--inherited-plan", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    c = sub.add_parser("check")
    c.add_argument("--output", type=Path, required=True)
    r = sub.add_parser("run")
    r.add_argument("--output", type=Path, required=True)
    r.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "prepare":
        result = prepare(args.parent_run, args.stopped_seal, args.inherited_plan, args.output)
    elif args.command == "check":
        result = verify_prepared(args.output)
    else:
        result = run(args.output, args.execute)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RecoveryError as error:
        print(json.dumps({"error": type(error).__name__, "message": str(error)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2)
