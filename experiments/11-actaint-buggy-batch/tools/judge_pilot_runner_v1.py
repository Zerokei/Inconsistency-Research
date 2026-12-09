"""Budgeted, resumable runner for the frozen experiment-11 Judge case package.

No inference occurs unless both --execute and an explicit authorization in the
plan are present. Pilot output is kept separate from the sealed input package.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from typing import Any

PROTOCOL_ID = "actaint-judge-pilot-v1"
PACKAGE_PROTOCOL = "actaint-case-inputs-v1"
MAX_CASES = 10
MAX_TASKS = 60
MAX_CASE_TASKS = 12
MAX_TIMEOUT = 300
MAX_TOKEN_SOFT_STOP = 300_000
EXPECTED_MODEL = "gpt-6-astra"
EXPECTED_EFFORT = "high"
TOOLS = Path(__file__).resolve().parent
EXPERIMENT = TOOLS.parent
DEFAULT_PACKAGE = EXPERIMENT / "evaluation/case-inputs/20261030-case-inputs-v1"


class PilotError(RuntimeError):
    pass


class PilotAbort(BaseException):
    """Escapes v9's per-stage Exception handlers so a pilot stop is global."""


class ManualRecovery(PilotError):
    pass


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest_file(path: Path) -> str:
    return digest_bytes(path.read_bytes())


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".tmp-{os.getpid()}")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)


def canonical_payload_hash(stage: str, payload: dict) -> str:
    wire = json.dumps({"stage": stage, "payload": payload}, ensure_ascii=False,
                      sort_keys=True, separators=(",", ":")).encode("utf-8")
    return digest_bytes(wire)


def validate_plan(plan: dict, package: Path, index: dict, package_manifest: dict) -> dict:
    """Validate a plan strictly against the sealed host-only package index."""
    if not isinstance(plan, dict) or plan.get("schema_version") != 1 or plan.get("protocol_id") != PROTOCOL_ID:
        raise PilotError("Unsupported pilot plan schema/protocol")
    if plan.get("input_package") != {
        "path": str(package),
        "prepared_sha256": digest_file(package / "prepared.json"),
    }:
        raise PilotError("Plan input package identity/hash differs from the verified package")
    if plan.get("model") != {"name": EXPECTED_MODEL, "reasoning_effort": EXPECTED_EFFORT}:
        raise PilotError("Pilot must use the package-selected Astra High model")
    limits = plan.get("limits")
    expected_limits = {"max_cli_tasks", "per_case_cli_cap", "request_timeout_seconds",
                       "total_token_soft_stop", "max_input_chars"}
    if not isinstance(limits, dict) or set(limits) != expected_limits:
        raise PilotError("Plan limits must contain exactly the five supported budget fields")
    for key, ceiling in (("max_cli_tasks", MAX_TASKS), ("per_case_cli_cap", MAX_CASE_TASKS),
                         ("request_timeout_seconds", MAX_TIMEOUT), ("total_token_soft_stop", MAX_TOKEN_SOFT_STOP)):
        value = limits[key]
        if type(value) is not int or value <= 0 or value > ceiling:
            raise PilotError(f"{key} must be an integer in [1, {ceiling}]")
    if type(limits["max_input_chars"]) is not int or not 1 <= limits["max_input_chars"] <= 500_000:
        raise PilotError("max_input_chars must be an integer in [1, 500000]")
    authorization = plan.get("authorization")
    if not isinstance(authorization, dict) or set(authorization) != {"live_execution_authorized"} \
            or type(authorization["live_execution_authorized"]) is not bool:
        raise PilotError("Plan requires explicit authorization.live_execution_authorized boolean")
    selection_manifest = plan.get("selection_manifest")
    if selection_manifest is not None:
        if not isinstance(selection_manifest, dict) or set(selection_manifest) != {"path", "sha256"}:
            raise PilotError("selection_manifest must bind path and sha256")
        manifest_path = Path(selection_manifest["path"])
        if not manifest_path.is_absolute() or not manifest_path.is_file() \
                or digest_file(manifest_path) != selection_manifest["sha256"]:
            raise PilotError("Selection manifest is missing or its hash differs")
    rows = index.get("cases") if isinstance(index, dict) else None
    if not isinstance(rows, list):
        raise PilotError("Package host-only case index is malformed")
    actual = {row["sample_id"]: row for row in rows}
    selected = plan.get("selected_cases")
    if not isinstance(selected, list) or not 1 <= len(selected) <= MAX_CASES:
        raise PilotError(f"Pilot must select between 1 and {MAX_CASES} cases")
    aliases = [row.get("sample_id") if isinstance(row, dict) else None for row in selected]
    if any(not isinstance(alias, str) for alias in aliases) or len(set(aliases)) != len(aliases):
        raise PilotError("Selected case sample IDs must be unique strings")
    for row in selected:
        if not {"sample_id", "prepared_sha256"} <= set(row) or set(row) - {
                "sample_id", "prepared_sha256", "stratum", "selection_reason"}:
            raise PilotError("Each selected case must bind its sample and hash; only stratum/reason metadata are optional")
        if any(key in row and (not isinstance(row[key], str) or not row[key].strip())
               for key in ("stratum", "selection_reason")):
            raise PilotError("Optional selection stratum/reason metadata must be nonempty text")
        frozen = actual.get(row["sample_id"])
        if frozen is None or row["prepared_sha256"] != frozen["prepared_sha256"]:
            raise PilotError("Selected case is absent from or differs from the sealed package")
    if package_manifest.get("protocol_id") != PACKAGE_PROTOCOL:
        raise PilotError("Input package protocol mismatch")
    return deepcopy(plan)


def package_context(package: Path) -> tuple[dict, dict, dict]:
    """Verify package once and return its immutable manifest, index, and runtime paths."""
    package = package.resolve(strict=True)
    # The package is sealed input: importing its verifier must never create
    # __pycache__ files that invalidate the inventory being checked.
    sys.dont_write_bytecode = True
    manifest = read_json(package / "prepared.json")
    runtime_tools = package / "runtime/11-actaint-buggy-batch/tools"
    baseline_tools = package / "runtime/10-actaint-baseline/tools"
    if not (runtime_tools / "judge_local_read_v2.py").is_file() or not (baseline_tools / "judge_core_v9.py").is_file():
        raise PilotError("Frozen v9/local-read runtime is incomplete")
    # Load the frozen package verifier under an isolated module name. It replays
    # all source, membership, evidence, lineage, and runtime byte bindings.
    sys.path[:0] = [str(runtime_tools), str(baseline_tools)]
    spec = importlib.util.spec_from_file_location("pilot_frozen_batch_inputs",
            runtime_tools / "judge_batch_inputs_v1.py")
    if spec is None or spec.loader is None:
        raise PilotError("Could not load the frozen package verifier")
    verifier = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = verifier
    spec.loader.exec_module(verifier)
    summary = verifier.verify_batch(package)
    index = read_json(package / "index.host-only.json")
    if summary.get("status") != "verified" or summary.get("case_count") != len(index.get("cases", [])):
        raise PilotError("Frozen package verification did not cover the complete case index")
    paths = {"package": package, "runtime_tools": runtime_tools, "baseline_tools": baseline_tools,
             "verifier": verifier, "verification": summary}
    return manifest, index, paths


def selected_rows(plan: dict, index: dict) -> list[dict]:
    by_alias = {row["sample_id"]: row for row in index["cases"]}
    return [by_alias[row["sample_id"]] for row in plan["selected_cases"]]


def summarize_cli_meta(directory: Path) -> dict:
    metas = []
    invalid_meta_count = 0
    for path in sorted(directory.rglob("*.cli-meta.json")) if directory.exists() else []:
        try:
            meta = read_json(path)
        except Exception:
            invalid_meta_count += 1
            metas.append({"meta_invalid": True, "path": str(path)})
            continue
        if not isinstance(meta, dict) or type(meta.get("cli_process_started")) is not bool:
            invalid_meta_count += 1
            metas.append({"meta_invalid": True, "path": str(path)})
            continue
        usage = meta.get("usage")
        invalid_usage = usage is not None and (not isinstance(usage, dict) or any(
            type(value) is not int or value < 0 for key, value in usage.items()
            if key in {"total_tokens", "input_tokens", "output_tokens", "prompt_tokens",
                       "completion_tokens", "cached_input_tokens"}))
        if invalid_usage:
            invalid_meta_count += 1
            metas.append({"meta_invalid": True, "path": str(path)})
            continue
        metas.append(meta)
    started = sum(meta.get("cli_process_started") is True for meta in metas)
    token_total = 0
    token_known = True
    usage_rows = 0
    for meta in metas:
        if meta.get("meta_invalid"):
            token_known = False
            continue
        usage = meta.get("usage")
        if not isinstance(usage, dict):
            if meta.get("cli_process_started"):
                token_known = False
            continue
        usage_rows += 1
        total = usage.get("total_tokens")
        if type(total) is int:
            token_total += total
        else:
            prompt = usage.get("input_tokens", usage.get("prompt_tokens"))
            completion = usage.get("output_tokens", usage.get("completion_tokens"))
            if type(prompt) is int and type(completion) is int:
                token_total += prompt + completion
            else:
                token_known = False
    return {"cli_task_attempts": len(metas), "cli_tasks_started": started,
            "cli_tasks_started_upper_bound": started + invalid_meta_count,
            "invalid_cli_meta_count": invalid_meta_count,
            "tokens_observed": token_total, "token_usage_complete": token_known,
            "meta_count_with_usage": usage_rows, "metas": metas}


def summarize_source_reads(case_dir: Path) -> dict:
    tool_calls = returned_chars = 0
    for path in sorted(case_dir.rglob("*.source-reads.jsonl")) if case_dir.exists() else []:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            tool_calls += 1
            if row.get("ok") is True:
                returned_chars += int(row.get("returned_chars", 0))
    return {"tool_calls": tool_calls, "returned_chars": returned_chars}


class StageReplay:
    """Exact-payload response replay; dangling reservations require manual recovery."""
    def __init__(self, case_dir: Path):
        self.case_dir = case_dir
        self.cache_path = case_dir / "stage-cache.json"
        self.journal_path = case_dir / "stage-journal.jsonl"
        self.cache = read_json(self.cache_path) if self.cache_path.exists() else {"schema_version": 1, "stages": {}}
        if self.cache.get("schema_version") != 1 or not isinstance(self.cache.get("stages"), dict):
            raise ManualRecovery("Stage cache is invalid; manual recovery required")
        self.pending: set[str] = set()
        if self.journal_path.exists():
            for line in self.journal_path.read_text().splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                key = row["stage_key"]
                if row["event"] == "reserved":
                    self.pending.add(key)
                elif row["event"] in {"completed", "failed"}:
                    self.pending.discard(key)
        if self.pending:
            raise ManualRecovery("A prior stage reservation has no terminal record; inspect raw call metadata manually")

    def _journal(self, row: dict) -> None:
        self.journal_path.parent.mkdir(parents=True, exist_ok=True)
        with self.journal_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())

    def _raw_artifacts(self, judge, number: int | None) -> list[dict]:
        directory = getattr(judge, "output", None)
        if not isinstance(directory, Path) or not directory.exists() or number is None:
            return []
        artifacts = []
        calls = directory / "calls"
        prefix = f"{number:04d}."
        for path in sorted(calls.glob(prefix + "*")) if calls.exists() else []:
            if path.is_file():
                artifacts.append({"path": path.relative_to(self.case_dir).as_posix(),
                                  "sha256": digest_file(path), "bytes": path.stat().st_size})
        return artifacts

    def invoke(self, stage: str, payload: dict, judge, budget_gate, validate_response=None) -> dict:
        payload_hash = canonical_payload_hash(stage, payload)
        stage_key = f"{stage}:{payload_hash}"
        row = self.cache["stages"].get(stage_key)
        if row:
            if row.get("payload_sha256") != payload_hash:
                raise ManualRecovery("Cached stage key/hash mismatch")
            if row.get("status") != "completed":
                raise ManualRecovery("Cached stage is terminal-failed; no automatic retry is permitted")
            if row.get("stage") != stage:
                raise ManualRecovery("Cached stage identity mismatch")
            if not isinstance(row.get("response"), dict):
                raise ManualRecovery("Cached stage response is missing")
            response_hash = digest_bytes(json.dumps(row["response"], ensure_ascii=False,
                sort_keys=True, separators=(",", ":")).encode())
            if row.get("response_sha256") != response_hash:
                raise ManualRecovery("Cached parsed response hash changed")
            raw = row.get("raw_artifacts")
            if not isinstance(raw, list) or not raw:
                raise ManualRecovery("Completed cache has no bound raw CLI artifacts")
            artifact_paths = []
            for artifact in raw:
                rel = Path(artifact.get("path", ""))
                if rel.is_absolute() or ".." in rel.parts or not artifact.get("path"):
                    raise ManualRecovery("Cached raw artifact path is unsafe")
                path = (self.case_dir / rel).resolve()
                try:
                    path.relative_to(self.case_dir.resolve())
                except ValueError as error:
                    raise ManualRecovery("Cached raw artifact escaped the case output") from error
                if not path.is_file() or digest_file(path) != artifact.get("sha256") \
                        or path.stat().st_size != artifact.get("bytes"):
                    raise ManualRecovery("Cached raw artifact hash changed")
                artifact_paths.append(path)
            replies = [path for path in artifact_paths if path.name.endswith(".codex-reply.json")]
            metas = [path for path in artifact_paths if path.name.endswith(".cli-meta.json")]
            parsed = [path for path in artifact_paths if path.name.endswith(".parsed.json")]
            if len(replies) != 1 or len(metas) != 1 or len(parsed) != 1:
                raise ManualRecovery("Cache must bind one reply, CLI metadata and parsed response")
            reply, meta, parsed_json = read_json(replies[0]), read_json(metas[0]), read_json(parsed[0])
            if reply.get("ok") is not True or meta.get("status") != "completed" \
                    or meta.get("cli_process_started") is not True \
                    or meta.get("stage") != stage or parsed_json != row["response"]:
                raise ManualRecovery("Raw response/meta/parsed artifact does not validate as a completed task")
            if not isinstance(meta.get("usage"), dict) or reply.get("usage") != meta["usage"]:
                raise ManualRecovery("Cached CLI reply and usage metadata do not agree")
            try:
                raw_content = json.loads(reply["content"])
            except (KeyError, TypeError, json.JSONDecodeError) as error:
                raise ManualRecovery("Raw CLI reply cannot be parsed") from error
            if raw_content != row["response"]:
                raise ManualRecovery("Raw CLI reply differs from the cached parsed response")
            if validate_response is not None:
                try:
                    validate_response(stage, payload, row["response"])
                except Exception as error:
                    raise ManualRecovery("Cached response no longer passes its frozen stage validator") from error
            return deepcopy(row["response"])
        if stage_key in self.pending:
            raise ManualRecovery("Stage is already reserved without a terminal response")
        budget_gate()
        self._journal({"event": "reserved", "stage_key": stage_key, "stage": stage,
                       "payload_sha256": payload_hash, "time_unix": time.time()})
        prior_attempts = getattr(judge, "attempted", 0)
        try:
            response = judge(stage, payload)
            if validate_response is not None:
                validate_response(stage, payload, response)
            call_number = getattr(judge, "attempted", 0) if getattr(judge, "attempted", 0) > prior_attempts else None
            record = {"status": "completed", "stage": stage, "payload_sha256": payload_hash,
                      "response": response, "response_sha256": digest_bytes(json.dumps(
                          response, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()),
                      "raw_artifacts": self._raw_artifacts(judge, call_number),
                      "completed_unix": time.time()}
            self.cache["stages"][stage_key] = record
            write_json(self.cache_path, self.cache)
            self._journal({"event": "completed", "stage_key": stage_key, "stage": stage,
                           "payload_sha256": payload_hash, "time_unix": time.time()})
            return response
        except BaseException as error:
            call_number = getattr(judge, "attempted", 0) if getattr(judge, "attempted", 0) > prior_attempts else None
            self._journal({"event": "failed", "stage_key": stage_key, "stage": stage,
                           "payload_sha256": payload_hash, "error_type": type(error).__name__,
                           "time_unix": time.time()})
            if isinstance(error, PilotAbort):
                raise
            if isinstance(error, KeyboardInterrupt):
                raise
            summary = summarize_cli_meta(self.case_dir)
            self.cache["stages"][stage_key] = {
                "status": "failed", "stage": stage, "payload_sha256": payload_hash,
                "error_type": type(error).__name__, "error": str(error),
                "cli_tasks_started_delta": summary["cli_tasks_started"],
                "raw_artifacts": self._raw_artifacts(judge, call_number),
            }
            write_json(self.cache_path, self.cache)
            raise PilotAbort(f"stage {stage} failed; result retained as evaluation error, no retry") from error


def _load_frozen_judge(package: Path):
    runtime_tools = package / "runtime/11-actaint-buggy-batch/tools"
    baseline_tools = package / "runtime/10-actaint-baseline/tools"
    sys.path[:0] = [str(runtime_tools), str(baseline_tools)]
    # Import by sibling layout expected by the frozen adapter. Package verify
    # loaded this exact path; do not import the live repository implementation.
    import judge_core_v9  # type: ignore
    import judge_local_read_v2  # type: ignore
    import llm_judge_v9  # type: ignore
    expected = {
        judge_core_v9: baseline_tools / "judge_core_v9.py",
        judge_local_read_v2: runtime_tools / "judge_local_read_v2.py",
        llm_judge_v9: baseline_tools / "llm_judge_v9.py",
    }
    for module, expected_path in expected.items():
        if Path(module.__file__).resolve() != expected_path.resolve():
            raise PilotError(f"Refusing non-package runtime module: {module.__name__}")
    return judge_core_v9, judge_local_read_v2, llm_judge_v9


def validate_case_input(package: Path, row: dict) -> tuple[Path, dict]:
    case = package / row["prepared"]
    prepared = read_json(case / "prepared.json")
    if digest_file(case / "prepared.json") != row["prepared_sha256"]:
        raise PilotError("Selected case prepared hash changed after package verification")
    if prepared.get("status") != "prepared_no_inference" or prepared.get("model_calls") != 0:
        raise PilotError("Case is not a frozen no-inference prepared input")
    return case, prepared


def _empty_result(bundle: dict, evaluation: dict) -> bool:
    return not bundle.get("report_blocks") and not evaluation


def _usage_delta(directory: Path, before: int) -> dict:
    now = summarize_cli_meta(directory)
    return {key: now[key] - before if key in {"cli_task_attempts", "cli_tasks_started", "tokens_observed"} else now[key]
            for key in now}


def run_pilot(plan: dict, plan_path: Path, output: Path, execute: bool = False,
              *, verifier_context: tuple[dict, dict, dict] | None = None) -> dict:
    package = Path(plan["input_package"]["path"]).resolve(strict=True)
    if verifier_context is None:
        manifest, index, paths = package_context(package)
    else:
        manifest, index, paths = verifier_context
    plan = validate_plan(plan, package, index, manifest)
    if execute and plan["authorization"]["live_execution_authorized"] is not True:
        raise PilotError("Live inference requires --execute and explicit plan authorization")
    plan_sha = digest_file(plan_path) if plan_path.exists() else digest_bytes(
        json.dumps(plan, sort_keys=True, ensure_ascii=False).encode())
    output.parent.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    lock = (output / ".runner.lock").open("a+")
    try:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as error:
        lock.close()
        raise PilotError("Another pilot runner already holds the output lock") from error
    if not (output / "plan.snapshot.json").exists():
        other_files = [p.name for p in output.iterdir() if p.name != ".runner.lock"]
        if other_files:
            raise PilotError("Output directory is nonempty but has no pilot plan snapshot")
        write_json(output / "plan.snapshot.json", plan)
        write_json(output / "runtime-verification.json", {
            "package_status": paths["verification"]["status"],
            "package_manifest_sha256": digest_file(package / "prepared.json"),
            "verification_counts": {key: paths["verification"].get(key) for key in
                ("case_count", "root_count", "screen_source_count", "report_block_count", "model_calls", "judge_calls")},
            "frozen_runtime": "package runtime/10-actaint-baseline + runtime/11-actaint-buggy-batch",
            "pilot_runner_sha256": digest_file(Path(__file__).resolve()),
        })
        queue = [{**{key: row[key] for key in ("sample_id", "prepared_sha256", "stratum", "selection_reason")
                    if key in row}, "status": "pending"} for row in plan["selected_cases"]]
        write_json(output / "progress.json", {"protocol_id": PROTOCOL_ID, "plan_sha256": plan_sha,
                    "mode": "execute" if execute else "prepare_only", "queue": queue,
                    "cli_tasks_started": 0, "cli_tasks_started_upper_bound": 0,
                    "tokens_observed": 0, "soft_stop_tokens": plan["limits"]["total_token_soft_stop"],
                    "token_soft_stop_may_overshoot_one_task": True,
                    "aggregate_metrics": "not_computed_until_case_results_are_terminal"})
    else:
        if not (output / "plan.snapshot.json").is_file() or read_json(output / "plan.snapshot.json") != plan:
            raise PilotError("Resume requires byte-equivalent plan identity")
        progress = read_json(output / "progress.json")
        if progress.get("plan_sha256") != plan_sha or progress.get("mode") != ("execute" if execute else "prepare_only"):
            raise PilotError("Resume plan hash/mode differs from the existing run")
    if not execute:
        return read_json(output / "progress.json")
    core, localread, v9 = _load_frozen_judge(package)
    progress = read_json(output / "progress.json")
    rows = selected_rows(plan, index)
    queue_by_alias = {row["sample_id"]: row for row in progress["queue"]}
    initial_usage = summarize_cli_meta(output)
    total_cli = initial_usage["cli_tasks_started_upper_bound"]
    total_tokens = initial_usage["tokens_observed"]
    token_complete = True
    for row in rows:
        alias = row["sample_id"]
        queue_row = queue_by_alias[alias]
        case_result_path = output / "cases" / alias / "result.json"
        if queue_row["status"] in {"completed", "completed_zero_task_no_report"}:
            continue
        if queue_row["status"] not in {"pending", "pending_budget_stop", "running", "manual_recovery_required"}:
            continue
        prepared, _ = validate_case_input(package, row)
        # Reverify this case's standard v9 bundle and source hashes immediately
        # before evaluating. The package-level proof is not a substitute for it.
        bundle = v9.verify_prepared(prepared)
        case_dir = output / "cases" / alias
        try:
            replay = StageReplay(case_dir)
        except ManualRecovery as error:
            queue_row["status"] = "manual_recovery_required"
            queue_row["reason"] = str(error)
            progress["stop_reason"] = "manual_recovery_required"
            progress["manual_recovery_sample_id"] = alias
            write_json(output / "progress.json", progress)
            break
        before_usage = summarize_cli_meta(output)
        total_cli = before_usage["cli_tasks_started_upper_bound"]
        total_tokens = before_usage["tokens_observed"]
        if total_cli >= plan["limits"]["max_cli_tasks"] or total_tokens >= plan["limits"]["total_token_soft_stop"] \
                or (total_cli > 0 and not before_usage["token_usage_complete"]):
            queue_row["status"] = "pending_budget_stop"
            queue_row["reason"] = "Global budget reached before this case"
            progress["stop_reason"] = "global_budget_reached_before_case"
            write_json(output / "progress.json", progress)
            break
        queue_row["status"] = "running"
        write_json(output / "progress.json", progress)
        attempts = sorted((case_dir / "attempts").glob("attempt-*")) if (case_dir / "attempts").exists() else []
        attempt_number = len(attempts) + 1
        attempt_dir = case_dir / "attempts" / f"attempt-{attempt_number:03d}"
        prior_read_usage = summarize_source_reads(case_dir)
        local_judge = localread.LocalReadJudge(bundle["sources"], attempt_dir, {
            "model": plan["model"]["name"], "reasoning_effort": plan["model"]["reasoning_effort"],
            "max_requests": max(1, plan["limits"]["per_case_cli_cap"]),
            "request_timeout_seconds": plan["limits"]["request_timeout_seconds"],
            "max_input_chars": plan["limits"]["max_input_chars"], "max_tool_calls": 128,
            "max_returned_chars": 1_000_000, "max_lines_per_read": 300,
            "resource_reserve_processes": 256, "resource_wait_seconds": 120,
            "max_case_tool_calls": 2048, "max_case_returned_chars": 10_000_000,
            "_forbidden_screen_markers": (bundle["case_id"],),
        })
        local_judge.case_tool_calls = prior_read_usage["tool_calls"]
        local_judge.case_returned_chars = prior_read_usage["returned_chars"]
        before = summarize_cli_meta(case_dir)["cli_tasks_started"]
        case_token_before = summarize_cli_meta(case_dir)["tokens_observed"]

        def gate() -> None:
            stats = summarize_cli_meta(output)
            case_stats = summarize_cli_meta(case_dir)
            if stats["cli_tasks_started_upper_bound"] >= plan["limits"]["max_cli_tasks"]:
                raise PilotAbort("global CLI task budget reached; remaining cases stay pending")
            if case_stats["cli_tasks_started_upper_bound"] >= plan["limits"]["per_case_cli_cap"]:
                raise PilotAbort("per-case CLI task cap reached; case remains evaluation-incomplete")
            if stats["cli_tasks_started_upper_bound"] and not stats["token_usage_complete"]:
                raise PilotAbort("token usage is unknown after a started CLI task; global dispatch stopped")
            if stats["tokens_observed"] >= plan["limits"]["total_token_soft_stop"]:
                raise PilotAbort("global token soft stop reached; remaining cases stay pending")

        def validate_stage(stage: str, payload: dict, response: dict) -> None:
            if stage in {"match", "match_lenient"}:
                core.v6.validate_raw_matching(response, payload["reference"], payload["report_blocks"])
            elif stage == "normalize":
                core.v6.validate_extraction(response, payload["report_blocks"])
            elif stage == "align":
                known = {row["reference_id"]: row for row in payload["known_matches"]}
                strict_rows = []
                for reference in bundle["references"]:
                    matched = known.get(reference["id"])
                    strict_rows.append({"reference_id": reference["id"],
                        "decision": "matched" if matched else "not_matched",
                        "report_evidence": matched["report_evidence"] if matched else []})
                core.v6.validate_alignment(response, payload["findings"], strict_rows,
                                           payload["report_blocks"])
            elif stage == "screen":
                core.v6.validate_screening(response, bundle["sources"])

        def ask(stage: str, payload: dict) -> dict:
            refresh_progress(stage, alias)
            try:
                response = replay.invoke(stage, payload, local_judge, gate, validate_stage)
            finally:
                refresh_progress(stage, alias)
            return response

        def refresh_progress(stage: str, sample_id: str) -> None:
            snapshot = summarize_cli_meta(output)
            progress.update({"active_sample_id": sample_id, "active_stage": stage,
                             "cli_task_attempts": snapshot["cli_task_attempts"],
                             "cli_tasks_started": snapshot["cli_tasks_started"],
                             "cli_tasks_started_upper_bound": snapshot["cli_tasks_started_upper_bound"],
                             "invalid_cli_meta_count": snapshot["invalid_cli_meta_count"],
                             "tokens_observed": snapshot["tokens_observed"],
                             "token_usage_complete": snapshot["token_usage_complete"],
                             "last_progress_unix": time.time()})
            write_json(output / "progress.json", progress)

        try:
            result = core.evaluate(bundle, ask)
            stage_error = bool(result.get("errors")) or result.get("summary", {}).get("status") == "evaluation_incomplete"
            if stage_error:
                queue_row["status"] = "evaluation_incomplete"
                queue_row["reason"] = "Frozen v9 returned evaluation errors/incomplete status; not counted as FP/FN"
            else:
                queue_row["status"] = "completed_zero_task_no_report" if not bundle["report_blocks"] else "completed"
            write_json(case_result_path, result)
            v9.write_queues(case_dir, result)
            cli_delta = summarize_cli_meta(case_dir)["cli_tasks_started"] - before
            token_stats = summarize_cli_meta(case_dir)
            queue_row.update({"cli_tasks_started": cli_delta,
                              "tokens_observed": max(0, token_stats["tokens_observed"] - case_token_before),
                              "token_usage_complete": token_stats["token_usage_complete"],
                              "result_sha256": digest_file(case_result_path)})
        except ManualRecovery as error:
            queue_row["status"] = "manual_recovery_required"
            queue_row["reason"] = str(error)
            progress["stop_reason"] = "manual_recovery_required"
            write_json(output / "progress.json", progress)
            break
        except PilotAbort as error:
            queue_row["status"] = "evaluation_incomplete"
            queue_row["reason"] = str(error)
            queue_row["cli_tasks_started"] = summarize_cli_meta(case_dir)["cli_tasks_started"] - before
            queue_row["tokens_observed"] = max(0, summarize_cli_meta(case_dir)["tokens_observed"] - case_token_before)
            progress["stop_reason"] = str(error)
            write_json(case_dir / "incomplete.json", {"status": "evaluation_incomplete",
                         "reason": str(error), "metric_effect": "exclude from FP/FN and completed-case denominators"})
            write_json(output / "progress.json", progress)
            break
        except KeyboardInterrupt:
            queue_row["status"] = "manual_recovery_required"
            queue_row["reason"] = "Interrupted; inspect stage journal and raw CLI metadata before resuming"
            progress["stop_reason"] = "keyboard_interrupt_manual_recovery"
            snapshot = summarize_cli_meta(output)
            progress.update({"cli_task_attempts": snapshot["cli_task_attempts"],
                             "cli_tasks_started": snapshot["cli_tasks_started"],
                             "cli_tasks_started_upper_bound": snapshot["cli_tasks_started_upper_bound"],
                             "invalid_cli_meta_count": snapshot["invalid_cli_meta_count"],
                             "tokens_observed": snapshot["tokens_observed"],
                             "token_usage_complete": snapshot["token_usage_complete"]})
            write_json(output / "progress.json", progress)
            raise
        except Exception as error:
            queue_row["status"] = "evaluation_incomplete"
            queue_row["reason"] = f"Runner exception: {type(error).__name__}: {error}"
            progress["stop_reason"] = "runner_exception_manual_review"
            write_json(case_dir / "incomplete.json", {"status": "evaluation_incomplete",
                         "reason": queue_row["reason"],
                         "metric_effect": "exclude from FP/FN and completed-case denominators"})
            snapshot = summarize_cli_meta(output)
            progress.update({"cli_task_attempts": snapshot["cli_task_attempts"],
                             "cli_tasks_started": snapshot["cli_tasks_started"],
                             "cli_tasks_started_upper_bound": snapshot["cli_tasks_started_upper_bound"],
                             "invalid_cli_meta_count": snapshot["invalid_cli_meta_count"],
                             "tokens_observed": snapshot["tokens_observed"],
                             "token_usage_complete": snapshot["token_usage_complete"]})
            write_json(output / "progress.json", progress)
            break
        global_stats = summarize_cli_meta(output)
        total_cli = global_stats["cli_tasks_started_upper_bound"]
        total_tokens = global_stats["tokens_observed"]
        token_complete = token_complete and global_stats["token_usage_complete"]
        if total_tokens >= plan["limits"]["total_token_soft_stop"]:
            progress["stop_reason"] = "token_soft_stop_after_completed_task"
            progress["soft_stop_overshoot_tasks"] = 1
        write_json(output / "progress.json", progress)
        if queue_row["status"] == "evaluation_incomplete":
            progress["stop_reason"] = progress.get("stop_reason") or "case_evaluation_incomplete"
            write_json(output / "progress.json", progress)
            break

    stats = summarize_cli_meta(output)
    summary = {
        "protocol_id": PROTOCOL_ID, "plan_sha256": plan_sha,
        "selected_case_count": len(rows),
        "completed_case_count": sum(r["status"] == "completed" for r in progress["queue"]),
        "completed_zero_task_no_report_count": sum(r["status"] == "completed_zero_task_no_report" for r in progress["queue"]),
        "evaluation_incomplete_count": sum(r["status"] == "evaluation_incomplete" for r in progress["queue"]),
        "manual_recovery_required_count": sum(r["status"] == "manual_recovery_required" for r in progress["queue"]),
        "pending_case_count": sum(r["status"].startswith("pending") for r in progress["queue"]),
        "cli_tasks_attempted": stats["cli_task_attempts"], "cli_tasks_started": stats["cli_tasks_started"],
        "cli_tasks_started_upper_bound": stats["cli_tasks_started_upper_bound"],
        "invalid_cli_meta_count": stats["invalid_cli_meta_count"],
        "tokens_observed": stats["tokens_observed"], "token_usage_complete": stats["token_usage_complete"],
        "token_soft_stop": plan["limits"]["total_token_soft_stop"],
        "token_soft_stop_overshoot_max": "one completed CLI task",
        "automatic_model_retries": 0,
        "aggregate_detector_metrics": "not computed by pilot runner; incomplete/error cases are never TP/FP/FN",
        "stop_reason": progress.get("stop_reason"),
    }
    write_json(output / "aggregate.json", summary)
    progress.update({"cli_task_attempts": stats["cli_task_attempts"],
                     "cli_tasks_started": stats["cli_tasks_started"],
                     "cli_tasks_started_upper_bound": stats["cli_tasks_started_upper_bound"],
                     "invalid_cli_meta_count": stats["invalid_cli_meta_count"],
                     "tokens_observed": stats["tokens_observed"],
                     "token_usage_complete": stats["token_usage_complete"],
                     "status": "completed" if summary["pending_case_count"] == 0
                         and summary["evaluation_incomplete_count"] == 0
                         and summary["manual_recovery_required_count"] == 0 else "stopped",
                     "finished_unix": time.time()})
    write_json(output / "progress.json", progress)
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("check", "run"):
        child = sub.add_parser(command)
        child.add_argument("--plan", type=Path, required=True)
        child.add_argument("--output", type=Path, required=True)
        child.add_argument("--execute", action="store_true", help="Perform live inference; requires plan authorization")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    plan = read_json(args.plan)
    package = Path(plan.get("input_package", {}).get("path", DEFAULT_PACKAGE)).resolve(strict=True)
    manifest, index, paths = package_context(package)
    validate_plan(plan, package, index, manifest)
    if args.command == "check":
        print(json.dumps({"valid": True, "protocol_id": PROTOCOL_ID,
                          "verified_cases": paths["verification"].get("case_count"),
                          "selected_cases": len(plan["selected_cases"]), "model_calls": 0,
                          "authorized": plan["authorization"]["live_execution_authorized"]}, ensure_ascii=False))
        return 0
    result = run_pilot(plan, args.plan, args.output, args.execute,
                       verifier_context=(manifest, index, paths))
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PilotError as error:
        print(json.dumps({"error": type(error).__name__, "message": str(error)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2)
