"""Continue Pool and the remaining three cases into an isolated v7 run.

The prepared bundle is read-only. Live dispatch requires --execute and an
authorization file bound to the exact prepared bundle, output path, model,
runner code and cumulative budget. This module is not used by offline tests to
start Codex or Docker.
"""
from __future__ import annotations

import argparse
import copy
import fcntl
import hashlib
import importlib
import json
from pathlib import Path
import sys
import time

sys.dont_write_bytecode = True
import judge_pilot_runner_v4 as prep

PROTOCOL = "actaint-judge-pilot-v7-authorized-execution"
AUTH_PROTOCOL = "actaint-judge-pilot-v7-live-authorization"
TERMINAL_CASE = {"completed", "completed_zero_task_no_report"}
MODEL_REFERENCE = {"name": "gpt-6.1-sol", "reasoning_effort": "high", "scope": "five_pending_cases_only"}
V5_RUN = prep.EXPERIMENT / "evaluation/judge-pilots/20261030-cost10-v5-sol"
V5_SEAL = prep.EXPERIMENT / "results/judge-cost-pilot-v5-finalization/stopped-run-seal.json"
V5_AUTH = prep.EXPERIMENT / "results/judge-cost-pilot-v4-preparation/execution-authorization-v5.json"
V7_PENDING = tuple(prep.PENDING[1:])
BASE_CLI_TASKS = 29
BASE_KNOWN_TOKENS = 915748
MAX_TOTAL_TASKS = 60
MAX_NEW_TASKS = MAX_TOTAL_TASKS - BASE_CLI_TASKS
PER_CASE_CAP = 12
TOKEN_SOFT_CHECKPOINT = 1_200_000


class ExecutionStop(RuntimeError):
    pass


def digest_json(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def _response_sha(response: dict) -> str:
    return hashlib.sha256(json.dumps(response, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode("utf-8")).hexdigest()


class InheritedResponseReplay:
    """Return only hash-bound exact-payload responses from the offline Pool snapshot."""
    def __init__(self, snapshot_ref: dict, budget_state: Path):
        self.snapshot_path = _bound_file(snapshot_ref, "Pool inherited-response snapshot")
        self.snapshot = prep.read_json(self.snapshot_path)
        self.expected = set(self.snapshot["stages"])
        self.used: set[str] = set()
        self.audit_path = budget_state

    def invoke(self, stage: str, payload: dict, validate_response, payload_hash_fn) -> dict | None:
        payload_hash = payload_hash_fn(stage, payload)
        key = f"{stage}:{payload_hash}"
        row = self.snapshot["stages"].get(key)
        if row is None:
            return None
        if row.get("payload_sha256") != payload_hash or row.get("stage") != stage \
                or row.get("stage_key") != key or row.get("response_sha256") != _response_sha(row["response"]):
            raise ExecutionStop("Inherited Pool response does not match the exact requested payload")
        if key in self.used:
            raise ExecutionStop("An inherited Pool stage response was requested more than once")
        try:
            validate_response(stage, payload, row["response"])
        except Exception as error:
            raise ExecutionStop("Inherited Pool response fails the frozen stage validator") from error
        record = {"event": "inherited_response_replayed", "stage_key": key,
            "payload_sha256": payload_hash, "response_sha256": row["response_sha256"],
            "snapshot_sha256": prep.sha(self.snapshot_path), "time_unix": time.time()}
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        with self.audit_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
            stream.flush()
            import os
            os.fsync(stream.fileno())
        self.used.add(key)
        return copy.deepcopy(row["response"])

    def assert_all_replayed(self) -> None:
        if self.used != self.expected:
            missing = sorted(self.expected - self.used)
            raise ExecutionStop(f"Pool replay did not consume all inherited responses: {missing}")


def _bound_file(ref: dict, label: str) -> Path:
    if not isinstance(ref, dict) or not isinstance(ref.get("path"), str) \
            or not isinstance(ref.get("sha256"), str):
        raise ExecutionStop(f"{label} must bind an absolute path and SHA-256")
    path = Path(ref["path"])
    if not path.is_absolute() or not path.is_file() or path.is_symlink() or prep.sha(path) != ref["sha256"]:
        raise ExecutionStop(f"{label} is missing or changed")
    return path


def verify_v5_parent(parent_ref: dict, original_auth_ref: dict) -> tuple[Path, dict, dict]:
    parent_path = Path(parent_ref.get("path", "")).resolve(strict=True)
    if parent_path != V5_RUN.resolve(strict=True):
        raise ExecutionStop("v7 must extend the fixed, sealed v5 run")
    seal_path = _bound_file(parent_ref.get("stopped_seal", {}), "v5 stopped-run seal")
    if seal_path != V5_SEAL.resolve(strict=True):
        raise ExecutionStop("v5 seal path differs from the fixed stopped-run record")
    seal = prep.read_json(seal_path)
    expected_seal = {"run_path": str(parent_path), "status": "stopped",
        "cumulative_cli_tasks": BASE_CLI_TASKS, "cumulative_known_tokens": BASE_KNOWN_TOKENS,
        "new_usage_complete": True, "accepted_old_unknown_usage_tasks": 1}
    if any(seal.get(key) != value for key, value in expected_seal.items()):
        raise ExecutionStop("v5 sealed totals or stopped state differ from the approved continuation base")
    files = seal.get("files")
    if not isinstance(files, dict) or len(files) != seal.get("file_count"):
        raise ExecutionStop("v5 seal does not contain its complete file inventory")
    observed = {p.relative_to(parent_path).as_posix() for p in parent_path.rglob("*") if p.is_file()}
    if observed != set(files):
        raise ExecutionStop("v5 run files differ from the sealed file inventory")
    for relative, expected in files.items():
        path = parent_path / prep.safe_relative(relative)
        if not path.is_file() or path.is_symlink() or prep.sha(path) != expected.get("sha256") \
                or path.stat().st_size != expected.get("bytes"):
            raise ExecutionStop(f"v5 sealed artifact changed: {relative}")
    old_auth_path = _bound_file(original_auth_ref, "original v5 authorization")
    if old_auth_path != V5_AUTH.resolve(strict=True):
        raise ExecutionStop("Original authorization differs from the fixed v5 authorization")
    old_auth = prep.read_json(old_auth_path)
    if old_auth.get("protocol_id") != "actaint-judge-pilot-v5-live-authorization" \
            or old_auth.get("user_approved") is not True \
            or old_auth.get("pending_sample_ids") != list(prep.PENDING) \
            or old_auth.get("max_total_cli_tasks") != MAX_TOTAL_TASKS \
            or old_auth.get("max_new_cli_tasks") != 43 \
            or old_auth.get("cumulative_token_soft_checkpoint") != TOKEN_SOFT_CHECKPOINT \
            or old_auth.get("model") != MODEL_REFERENCE:
        raise ExecutionStop("Original authorization does not bind the previously approved five-case budget")
    return parent_path, seal, old_auth


def verify_pool_recovery(recovery: dict, parent_seal_sha: str) -> tuple[Path, dict, Path, dict, dict]:
    manifest_path = _bound_file(recovery.get("manifest", {}), "Pool offline-recovery manifest")
    effective_path = _bound_file(recovery.get("effective_stage_map", {}), "Pool effective-stage map")
    manifest = prep.read_json(manifest_path)
    snapshot_ref = recovery.get("responses_snapshot") or manifest.get("artifacts", {}).get("responses_snapshot")
    if isinstance(snapshot_ref, dict) and isinstance(snapshot_ref.get("path"), str) \
            and not Path(snapshot_ref["path"]).is_absolute():
        if snapshot_ref.get("root_id") != "pool_offline_recovery":
            raise ExecutionStop("Pool response snapshot references an unknown root")
        relative = prep.safe_relative(snapshot_ref["path"])
        snapshot_path = (manifest_path.parent / relative).resolve(strict=True)
        try:
            snapshot_path.relative_to(manifest_path.parent.resolve(strict=True))
        except ValueError as error:
            raise ExecutionStop("Pool response snapshot escaped its recovery root") from error
        if snapshot_path.is_symlink() or prep.sha(snapshot_path) != snapshot_ref.get("sha256") \
                or snapshot_path.stat().st_size != snapshot_ref.get("bytes"):
            raise ExecutionStop("Pool response snapshot is missing or changed")
    else:
        snapshot_path = _bound_file(snapshot_ref, "Pool inherited-response snapshot")
    effective = prep.read_json(effective_path)
    snapshot = prep.read_json(snapshot_path)
    if manifest.get("protocol_id") != "actaint-pool-partial-cache-recovery-v3" \
            or manifest.get("status") != "partial_replay_ready" \
            or manifest.get("case_is_complete") is not False \
            or manifest.get("sample_id") != prep.PENDING[1] \
            or manifest.get("model_calls") != 0 or manifest.get("docker_calls") != 0 \
            or manifest.get("parent_v5_stopped_seal_sha256") != parent_seal_sha \
            or manifest.get("effective_stage_map_sha256") != prep.sha(effective_path) \
            or manifest.get("responses_snapshot_sha256") != prep.sha(snapshot_path):
        raise ExecutionStop("Pool recovery is incomplete or not bound to the sealed v5 run")
    recovery_root = manifest_path.parent
    result_path = recovery_root / "case/result.incomplete.json"
    index_path = recovery_root / "case/effective-stage-index.json"
    attestation_path = recovery_root / "case/screen-attestation.json"
    result_digest_key = "result_incomplete_sha256" if manifest.get("result_incomplete_sha256") else "result_sha256"
    for artifact, digest_key in ((result_path, result_digest_key),
            (index_path, "effective_stage_index_sha256"),
            (attestation_path, "compatibility_attestation_sha256")):
        if not artifact.is_file() or artifact.is_symlink() or prep.sha(artifact) != manifest.get(digest_key):
            raise ExecutionStop(f"Pool recovery artifact is missing or changed: {artifact.name}")
    if snapshot.get("schema_version") != 1 \
            or snapshot.get("protocol_id") != "actaint-pool-partial-cache-recovery-v3" \
            or snapshot.get("sample_id") != prep.PENDING[1] \
            or snapshot.get("case_is_complete") is not False:
        raise ExecutionStop("Pool inherited-response snapshot identity is invalid")
    missing = manifest.get("missing_stage_keys")
    stages_snapshot = snapshot.get("stages")
    if not isinstance(missing, list) or len(missing) != 2 or len(set(missing)) != 2 \
            or not isinstance(stages_snapshot, dict) or len(stages_snapshot) != 6 \
            or snapshot.get("missing_stage_keys") != missing:
        raise ExecutionStop("Pool recovery must preserve six exact responses and two missing screen keys")
    for key, stage in stages_snapshot.items():
        if not isinstance(stage, dict) or stage.get("stage_key") != key \
                or not isinstance(stage.get("response"), dict) \
                or stage.get("response_sha256") != _response_sha(stage["response"]) \
                or key != f"{stage.get('stage')}:{stage.get('payload_sha256')}" \
                or stage.get("status") not in {"completed", "validated_offline_recovery"}:
            raise ExecutionStop("Pool inherited response key/hash/status does not validate")
        artifacts = stage.get("raw_artifacts")
        raw_meta = stage.get("raw_meta")
        if not isinstance(artifacts, list) or not artifacts or not isinstance(raw_meta, dict):
            raise ExecutionStop("Pool inherited response is missing its original call artifacts")
        resolved_artifacts = []
        for ref in artifacts:
            if not isinstance(ref, dict) or ref.get("root_id") != "v5_run":
                raise ExecutionStop("Pool inherited stage raw artifacts must resolve to the sealed v5 run")
            rel = prep.safe_relative(ref.get("path", ""))
            artifact_path = (V5_RUN / rel).resolve(strict=True)
            try:
                artifact_path.relative_to(V5_RUN.resolve(strict=True))
            except ValueError as error:
                raise ExecutionStop("Pool inherited stage artifact escaped v5") from error
            if artifact_path.is_symlink() or prep.sha(artifact_path) != ref.get("sha256") \
                    or artifact_path.stat().st_size != ref.get("bytes"):
                raise ExecutionStop("Pool inherited stage raw artifact changed")
            resolved_artifacts.append(artifact_path)
        if raw_meta.get("root_id") != "v5_run" or not any(
                Path(ref.get("path", "")).name.endswith(".cli-meta.json")
                and ref.get("path") == raw_meta.get("path")
                and ref.get("sha256") == raw_meta.get("sha256") for ref in artifacts):
            raise ExecutionStop("Pool inherited stage metadata is not bound to its raw artifacts")
        if stage.get("status") == "completed":
            parsed = [path for path in resolved_artifacts if path.name.endswith(".parsed.json")]
            if len(parsed) != 1 or prep.read_json(parsed[0]) != stage["response"]:
                raise ExecutionStop("Cached Pool response differs from its parsed raw artifact")
        elif not any(path.name.endswith(".cli-final.txt") for path in resolved_artifacts) \
                or not any(path.name.endswith(".source-reads.jsonl") for path in resolved_artifacts):
            raise ExecutionStop("Offline-recovered Pool screen lacks final text and source-read audit")
    if any(not isinstance(key, str) or not key.startswith("screen:") for key in missing) \
            or set(stages_snapshot).intersection(missing):
        raise ExecutionStop("Pool missing work must be exactly two non-cached screen payloads")
    recovery_identity = effective.get("roots", {}).get("pool_offline_recovery", {})
    identity_files = recovery_identity.get("identity_files")
    if recovery_identity.get("path") != str(recovery_root.resolve()) \
            or not isinstance(identity_files, list) or len(identity_files) != 4 \
            or recovery_identity.get("identity_sha256") != digest_json(identity_files):
        raise ExecutionStop("Pool recovery root identity is incomplete or inconsistent")
    expected_identity_paths = {"case/result.incomplete.json", "case/effective-stage-index.json",
        "case/screen-attestation.json", "case/responses.snapshot.json"}
    if {row.get("path") for row in identity_files} != expected_identity_paths:
        raise ExecutionStop("Pool recovery root identity does not enumerate its four required artifacts")
    for ref in identity_files:
        if ref.get("root_id") != "pool_offline_recovery":
            raise ExecutionStop("Pool recovery identity reference has an unexpected root")
        artifact = (recovery_root / prep.safe_relative(ref.get("path", ""))).resolve(strict=True)
        if artifact.is_symlink() or prep.sha(artifact) != ref.get("sha256") \
                or artifact.stat().st_size != ref.get("bytes"):
            raise ExecutionStop("Pool recovery root identity artifact changed")
    rows = {row.get("sample_id"): row for row in effective.get("effective_cases", [])}
    parent_effective = prep.read_json(V5_RUN / "effective-stage-map.live.json")
    if len(rows) != 10 or set(rows) != {row.get("sample_id") for row in parent_effective.get("effective_cases", [])}:
        raise ExecutionStop("Pool recovery map does not preserve the full original ten-case selection")
    first_completed = rows.get(prep.PENDING[0])
    if first_completed is None or first_completed.get("case_status") not in TERMINAL_CASE:
        raise ExecutionStop("The already completed first Sol case is not preserved in the recovery map")
    pool = rows.get(prep.PENDING[1])
    pool_stages = [] if pool is None else pool.get("effective_stages", [])
    if pool is None or pool.get("case_status") != "evaluation_incomplete" \
            or len(pool_stages) != 6 \
            or sum(stage.get("status") == "validated_offline_recovery" for stage in pool_stages) != 1 \
            or sum(stage.get("status") == "completed" for stage in pool_stages) != 5 \
            or pool.get("assigned_model", {}).get("name") != MODEL_REFERENCE["name"]:
        raise ExecutionStop("Pool partial recovery must contain five cached stages and one offline-validated screen")
    mapped_stages = {stage.get("stage_key"): stage for stage in pool_stages}
    if set(mapped_stages) != set(stages_snapshot) or any(
            mapped_stages[key].get("response_sha256") != stage.get("response_sha256")
            or mapped_stages[key].get("status") != stage.get("status")
            for key, stage in stages_snapshot.items()):
        raise ExecutionStop("Pool partial map and inherited-response snapshot disagree")
    if any(rows.get(sid, {}).get("case_status") not in {"pending", "pending_not_started"}
           for sid in V7_PENDING[1:]):
        raise ExecutionStop("The last three cases are not all still pending")
    result_ref = pool.get("result_ref") if isinstance(pool.get("result_ref"), dict) else {}
    if pool.get("result_sha256") != manifest.get("result_sha256") \
            or not result_ref.get("path", "").endswith("result.incomplete.json"):
        raise ExecutionStop("Pool partial-result identity differs from its recovery manifest")
    return manifest_path, manifest, effective_path, effective, snapshot


def inherited_screen_usage(snapshot: dict) -> tuple[int, int]:
    """Count already-used Pool read tools and returned characters from sealed audits."""
    calls = chars = 0
    for row in snapshot.get("stages", {}).values():
        if row.get("stage") != "screen":
            continue
        audits = [ref for ref in row.get("raw_artifacts", [])
                  if str(ref.get("path", "")).endswith(".source-reads.jsonl")]
        if len(audits) != 1:
            raise ExecutionStop("Pool screen snapshot must bind exactly one source-read audit")
        ref = audits[0]
        if ref.get("root_id") != "v5_run":
            raise ExecutionStop("Pool source-read audit must resolve to sealed v5")
        audit = V5_RUN / prep.safe_relative(ref["path"])
        if not audit.is_file() or prep.sha(audit) != ref.get("sha256") \
                or audit.stat().st_size != ref.get("bytes"):
            raise ExecutionStop("Pool source-read audit changed")
        try:
            rows = [json.loads(line) for line in audit.read_text(encoding="utf-8").splitlines() if line.strip()]
        except (OSError, UnicodeError, json.JSONDecodeError) as error:
            raise ExecutionStop("Pool source-read audit is unreadable") from error
        if any(type(item.get("returned_chars")) is not int or item["returned_chars"] < 0 for item in rows):
            raise ExecutionStop("Pool source-read audit has malformed character counts")
        calls += len(rows)
        chars += sum(item["returned_chars"] for item in rows)
    return calls, chars


def attempt_name(sample_id: str) -> str:
    return "attempt-002" if sample_id == prep.PENDING[1] else "attempt-001"


def verify_authorization(prepared: Path, run_output: Path, path: Path) -> tuple[dict, dict]:
    prepared = prepared.resolve(strict=True)
    run_output = run_output.resolve()
    try:
        run_output.relative_to(prepared)
    except ValueError:
        pass
    else:
        raise ExecutionStop("Live run output must be a sibling or external directory, never inside the immutable prepared bundle")
    prep.verify_prepared(prepared)
    plan = prep.read_json(prepared / "plan.snapshot.json")
    auth = prep.read_json(path)
    expected = {"protocol_id": AUTH_PROTOCOL, "user_approved": True,
        "prepared_path": str(prepared), "run_output_path": str(run_output),
        "prepared_plan_sha256": prep.sha(prepared / "plan.snapshot.json"),
        "pending_sample_ids": list(V7_PENDING), "original_pending_sample_ids": list(prep.PENDING),
        "model": plan["model"], "max_total_cli_tasks": MAX_TOTAL_TASKS,
        "max_new_cli_tasks": MAX_NEW_TASKS, "base_cli_tasks": BASE_CLI_TASKS,
        "base_known_tokens": BASE_KNOWN_TOKENS, "per_case_total_cap": PER_CASE_CAP,
        "request_timeout_seconds": 300,
        "other_110_cases_authorized": False,
        "execution_code_sha256": prep.sha(Path(__file__)),
        "preparation_code_sha256": prep.sha(Path(prep.__file__))}
    if any(auth.get(key) != value for key, value in expected.items()):
        raise ExecutionStop("Authorization differs from this exact plan, model, output path, code or five-case budget")
    cap = auth.get("cumulative_token_soft_checkpoint")
    if type(cap) is not int or cap != TOKEN_SOFT_CHECKPOINT \
            or cap > plan["limits"]["cumulative_token_soft_checkpoint"]:
        raise ExecutionStop("A user-approved cumulative token checkpoint is required")
    parent_path, seal, old_auth = verify_v5_parent(auth.get("parent_v5", {}),
                                                   auth.get("original_v5_authorization", {}))
    _, recovery_manifest, effective_path, _effective, _responses = verify_pool_recovery(
        auth.get("pool_recovery", {}), prep.sha(_bound_file(auth["parent_v5"]["stopped_seal"], "v5 stopped-run seal")))
    if old_auth.get("user_reply_record") != auth.get("user_reply_record"):
        raise ExecutionStop("v7 user authorization record differs from the original approved authorization")
    ref = auth.get("user_reply_record", {})
    record = Path(ref.get("path", ""))
    if not record.is_file() or record.is_symlink() or prep.sha(record) != ref.get("sha256"):
        raise ExecutionStop("The user authorization evidence is missing or changed")
    evidence = prep.read_json(record)
    if evidence.get("approved") is not True or evidence.get("model") != plan["model"] \
            or evidence.get("cumulative_token_soft_checkpoint") != cap \
            or evidence.get("max_total_cli_tasks") != 60 \
            or evidence.get("max_new_cli_tasks") != 43 \
            or evidence.get("pending_sample_ids") != list(prep.PENDING) \
            or not isinstance(evidence.get("user_reply"), str) or not evidence["user_reply"].strip():
        raise ExecutionStop("User evidence does not approve the same model and continuation budget")
    if prep.sha(effective_path) != auth["pool_recovery"]["effective_stage_map"]["sha256"]:
        raise ExecutionStop("Bound Pool recovery artifacts changed after authorization")
    return plan, auth


def load_components(prepared: Path):
    v2 = prep.load_v2()
    core, _old_local, v9 = v2._load_recovery_judge(prepared)
    tools = prepared / "runtime/11-actaint-buggy-batch/tools"
    for name in ("judge_local_read_v4", "judge_codex_transport_v4"):
        sys.modules.pop(name, None)
    sys.path.insert(0, str(tools))
    local = importlib.import_module("judge_local_read_v4")
    expected_modules = ((local, tools / "judge_local_read_v4.py"),
                        (local.transport, tools / "judge_codex_transport_v4.py"))
    for module, expected in expected_modules:
        if Path(module.__file__).resolve() != expected.resolve():
            raise ExecutionStop("Execution attempted to load a module outside the prepared v4 runtime")
    return v2, core, local, v9


def new_stats(v2, run_output: Path) -> dict:
    return v2.summarize_cli_meta(run_output / "cases")


def budget_gate(stats: dict, case_stats: dict, auth: dict, inherited_case_tasks: int = 0) -> None:
    new_upper = stats.get("cli_tasks_started_upper_bound", stats["cli_tasks_started"])
    case_upper = case_stats.get("cli_tasks_started_upper_bound", case_stats["cli_tasks_started"])
    if BASE_CLI_TASKS + new_upper >= MAX_TOTAL_TASKS or new_upper >= MAX_NEW_TASKS:
        raise ExecutionStop("Cumulative CLI task budget reached")
    if case_upper + inherited_case_tasks >= PER_CASE_CAP:
        raise ExecutionStop("Per-case CLI task budget reached")
    if stats.get("token_usage_complete") is not True:
        raise ExecutionStop("New CLI usage is unknown or malformed; dispatch stopped")
    if BASE_KNOWN_TOKENS + stats["tokens_observed"] >= auth["cumulative_token_soft_checkpoint"]:
        raise ExecutionStop("Cumulative token soft checkpoint reached")


def run_identity_refs(run_output: Path) -> tuple[list[dict], str]:
    refs = [prep.file_ref("v7_run", run_output, run_output / name) for name in
            ("run-manifest.json", "execution-plan.snapshot.json", "authorization.snapshot.json")]
    return refs, digest_json(refs)


def initialize_run_output(prepared: Path, run_output: Path, plan: dict, auth: dict,
                          authorization_path: Path) -> None:
    prepared, run_output = prepared.resolve(strict=True), run_output.resolve()
    if run_output.exists():
        raise ExecutionStop("Run output already exists; resume only a run with matching sealed lineage")
    if run_output.is_relative_to(prepared) or run_output == prepared.parent:
        raise ExecutionStop("Run output must be a new sibling or external directory")
    run_output.parent.mkdir(parents=True, exist_ok=True)
    run_output.mkdir()
    auth_sha = prep.sha(authorization_path)
    run_manifest = {"schema_version": 1, "protocol_id": PROTOCOL,
        "prepared_path": str(prepared), "prepared_plan_sha256": prep.sha(prepared / "plan.snapshot.json"),
        "authorization_sha256": auth_sha, "run_output_path": str(run_output),
        "model": plan["model"], "pending_sample_ids": list(V7_PENDING),
        "original_pending_sample_ids": list(prep.PENDING),
        "parent_v5_run_path": str(V5_RUN.resolve()), "parent_v5_stopped_seal_sha256": prep.sha(V5_SEAL),
        "parent_v5_authorization": auth["original_v5_authorization"],
        "pool_recovery": auth["pool_recovery"],
        "base_usage_ledger_sha256": prep.sha(V5_RUN / "usage-ledger.live.json"),
        "pool_recovery_manifest_sha256": auth["pool_recovery"]["manifest"]["sha256"],
        "base_cli_tasks": BASE_CLI_TASKS, "base_known_tokens": BASE_KNOWN_TOKENS,
        "accepted_old_unknown_usage_tasks": 1,
        "max_total_cli_tasks": MAX_TOTAL_TASKS, "max_new_cli_tasks": MAX_NEW_TASKS,
        "per_case_total_cap": PER_CASE_CAP,
        "request_timeout_seconds": 300,
        "cumulative_token_soft_checkpoint": auth["cumulative_token_soft_checkpoint"],
        "automatic_model_retries": 0, "created_unix": time.time()}
    prep.write_json(run_output / "run-manifest.json", run_manifest)
    shutil_plan = prepared / "plan.snapshot.json"
    (run_output / "execution-plan.snapshot.json").write_bytes(shutil_plan.read_bytes())
    auth_snapshot = {"authorization_sha256": auth_sha,
        "authorization_record": auth["user_reply_record"],
        "parent_v5": auth["parent_v5"], "original_v5_authorization": auth["original_v5_authorization"],
        "pool_recovery": auth["pool_recovery"], "verified": True}
    prep.write_json(run_output / "authorization.snapshot.json", auth_snapshot)
    progress = {"schema_version": 1, "protocol_id": PROTOCOL,
        "prepared_plan_sha256": run_manifest["prepared_plan_sha256"],
        "authorization_sha256": auth_sha, "model": plan["model"], "status": "prepared",
        "queue": [{"sample_id": sid, "status": "pending"} for sid in V7_PENDING],
        "max_total_cli_tasks": MAX_TOTAL_TASKS, "max_new_cli_tasks": MAX_NEW_TASKS,
        "per_case_total_cap": PER_CASE_CAP,
        "base_cli_tasks": BASE_CLI_TASKS, "base_known_tokens": BASE_KNOWN_TOKENS,
        "accepted_old_unknown_usage_tasks": 1,
        "cumulative_token_soft_checkpoint": auth["cumulative_token_soft_checkpoint"],
        "automatic_model_retries": 0, "model_calls": 0, "docker_calls": 0}
    prep.write_json(run_output / "run-progress.json", progress)
    effective_path = _bound_file(auth["pool_recovery"]["effective_stage_map"], "Pool effective-stage map")
    effective = prep.read_json(effective_path)
    effective["roots"]["v7_run"] = {"path": str(run_output), "identity_sha256": "pending_run_identity"}
    for case in effective["effective_cases"]:
        if case["sample_id"] in V7_PENDING:
            case["assigned_model"] = plan["model"]
        if case["sample_id"] == prep.PENDING[1]:
            case["case_status"] = "pending"
            case.pop("result_ref", None)
            case.pop("result_sha256", None)
            case["human_review_status"] = "pending_where_required_by_v9"
    effective["model_scope"] = plan["model_scope"]
    prep.write_json(run_output / "effective-stage-map.live.json", effective)
    for sid in V7_PENDING:
        case_dir = run_output / "cases" / sid
        case_dir.mkdir(parents=True)
        prep.write_json(case_dir / "stage-cache.json", {"schema_version": 1, "stages": {}})
    refs, identity = run_identity_refs(run_output)
    effective["roots"]["v7_run"] = {"path": str(run_output), "identity_sha256": identity,
                                     "identity_files": refs}
    prep.write_json(run_output / "effective-stage-map.live.json", effective)


def refresh_ledger(prepared: Path, run_output: Path, plan: dict, v2) -> dict:
    # Rebuild from the immutable parent ledger on every sync; this prevents
    # repeated progress writes from appending the same new tasks more than once.
    ledger = copy.deepcopy(prep.read_json(V5_RUN / "usage-ledger.live.json"))
    refs, identity = run_identity_refs(run_output)
    ledger["roots"]["v7_run"] = {"path": str(run_output), "identity_sha256": identity,
                                 "identity_files": refs}
    additions = []
    for meta_path in sorted((run_output / "cases").glob("*/attempts/*/calls/*.cli-meta.json")):
        meta = prep.read_json(meta_path)
        if meta.get("cli_process_started") is not True:
            continue
        rel = meta_path.relative_to(run_output / "cases")
        sid = rel.parts[0]
        if sid not in V7_PENDING:
            raise ExecutionStop("An unselected or completed case unexpectedly contains a new task")
        call_rel = Path(*rel.parts[1:]).as_posix()
        logical = call_rel.removeprefix("attempts/").replace("/calls/", "/call-").removesuffix(".cli-meta.json")
        cache_path = run_output / "cases" / sid / "stage-cache.json"
        stage_key = None
        if cache_path.is_file():
            for key, row in prep.read_json(cache_path).get("stages", {}).items():
                if any(ref.get("path") == call_rel for ref in row.get("raw_artifacts", [])):
                    stage_key = key
        usage = prep._usage(meta)
        additions.append({"sample_id": sid, "logical_call_id": logical,
            "stable_task_id": f"{sid}:{logical}", "stage": meta.get("stage"), "stage_key": stage_key,
            "origin_run_id": run_output.name, "started": True, "status": meta.get("status", "unknown_or_failed"),
            "raw_meta": prep.file_ref("v7_run", run_output, meta_path), "usage": usage,
            "usage_known": usage is not None and usage.get("known") is True,
            "model": {"name": plan["model"]["name"], "reasoning_effort": plan["model"]["reasoning_effort"]}})
    identities = {(x["sample_id"], x["stable_task_id"]): x["raw_meta"]["sha256"]
                  for x in ledger["entries"]}
    for entry in additions:
        key = (entry["sample_id"], entry["stable_task_id"])
        old = identities.get(key)
        if old is not None and old != entry["raw_meta"]["sha256"]:
            raise ExecutionStop("A stable live task identity has conflicting metadata hashes")
        identities[key] = entry["raw_meta"]["sha256"]
    ledger["entries"].extend(additions)
    stats = new_stats(v2, run_output)
    ledger["new_v7_tasks"] = stats["cli_tasks_started"]
    ledger["totals"] = {"started_cli_tasks": BASE_CLI_TASKS + stats["cli_tasks_started"],
        "known_tokens": BASE_KNOWN_TOKENS + stats["tokens_observed"],
        "accepted_old_unknown_usage_tasks": 1,
        "new_usage_complete": stats["token_usage_complete"]}
    prep.write_json(run_output / "usage-ledger.live.json", ledger)
    return stats


def validate_stage(core, bundle, stage: str, payload: dict, response: dict):
    if stage in {"match", "match_lenient"}:
        core.v6.validate_raw_matching(response, payload["reference"], payload["report_blocks"])
    elif stage == "normalize":
        core.v6.validate_extraction(response, payload["report_blocks"])
    elif stage == "align":
        known = {row["reference_id"]: row for row in payload["known_matches"]}
        strict = [{"reference_id": ref["id"],
            "decision": "matched" if ref["id"] in known else "not_matched",
            "report_evidence": known[ref["id"]]["report_evidence"] if ref["id"] in known else []}
            for ref in bundle["references"]]
        core.v6.validate_alignment(response, payload["findings"], strict, payload["report_blocks"])
    elif stage == "screen":
        core.v6.validate_screening(response, bundle["sources"])


def update_effective_case(prepared: Path, run_output: Path, plan: dict, alias: str,
                          status: str, result_path: Path | None) -> None:
    effective_path = run_output / "effective-stage-map.live.json"
    effective = prep.read_json(effective_path)
    row = next(case for case in effective["effective_cases"] if case["sample_id"] == alias)
    row["case_status"] = status
    row["assigned_model"] = plan["model"]
    case_dir = run_output / "cases" / alias
    if result_path is not None:
        row["result_ref"] = prep.file_ref("v7_run", run_output, result_path)
        row["result_sha256"] = prep.sha(result_path)
        row["human_review_status"] = "pending_where_required_by_v9"
    merged = {stage.get("stage_key"): stage for stage in row.get("effective_stages", [])
              if isinstance(stage, dict) and isinstance(stage.get("stage_key"), str)}
    cache_file = case_dir / "stage-cache.json"
    if cache_file.is_file():
        for key, stage in prep.read_json(cache_file).get("stages", {}).items():
            if stage.get("status") != "completed":
                continue
            artifacts = []
            for artifact in stage.get("raw_artifacts", []):
                rel = prep.safe_relative(artifact["path"])
                path = case_dir / rel
                if not path.is_file() or prep.sha(path) != artifact["sha256"]:
                    raise ExecutionStop("A completed stage references a missing/changed raw artifact")
                artifacts.append(prep.file_ref("v7_run", run_output, path))
            meta_ref = next((ref for ref in artifacts if ref["path"].endswith(".cli-meta.json")), None)
            item = {"stage": stage["stage"], "stage_key": key,
                "status": "completed", "origin_run_id": run_output.name,
                "response_sha256": stage["response_sha256"], "raw_meta": meta_ref,
                "raw_artifacts": artifacts,
                "usage": prep._usage(prep.read_json(run_output / meta_ref["path"])) if meta_ref else None,
                "model": {"name": plan["model"]["name"], "reasoning_effort": plan["model"]["reasoning_effort"]}}
            previous = merged.get(key)
            if previous is not None:
                if previous.get("response_sha256") != item["response_sha256"]:
                    raise ExecutionStop("New Pool stage conflicts with an inherited response for the same payload")
            else:
                merged[key] = item
    row["effective_stages"] = list(merged.values())
    effective["cost_estimability"] = {"available": False,
        "reason": "All ten cases must be terminal with complete usage; parent and pending model identities remain separate"}
    prep.write_json(effective_path, effective)


def save_case_outcome(case_dir: Path, queue_row: dict, result: dict, usage_known: bool, v9) -> bool:
    incomplete = bool(result.get("errors")) \
        or result.get("summary", {}).get("status") == "evaluation_incomplete" or not usage_known
    if incomplete:
        target = case_dir / "result.incomplete.json"
        prep.write_json(target, result)
        queue_row.update({"status": "evaluation_incomplete", "result_incomplete_sha256": prep.sha(target),
            "reason": "v9 result contains errors/incomplete status or has unknown CLI usage; excluded from metrics"})
        return False
    target = case_dir / "result.json"
    prep.write_json(target, result)
    v9.write_queues(case_dir, result)
    queue_row.update({"status": "completed", "result_sha256": prep.sha(target)})
    return True


def verify_run_artifacts(run_output: Path, progress: dict) -> None:
    for row in progress.get("queue", []):
        sid, status = row.get("sample_id"), row.get("status")
        case_dir = run_output / "cases" / sid
        if status in TERMINAL_CASE:
            result = case_dir / "result.json"
            if not result.is_file() or prep.sha(result) != row.get("result_sha256"):
                raise ExecutionStop(f"Completed run result is missing or changed: {sid}")
        elif status == "evaluation_incomplete" and row.get("result_incomplete_sha256"):
            result = case_dir / "result.incomplete.json"
            if not result.is_file() or prep.sha(result) != row["result_incomplete_sha256"]:
                raise ExecutionStop(f"Incomplete result artifact is missing or changed: {sid}")
        elif status == "running":
            raise ExecutionStop(f"Interrupted case requires manual recovery; automatic redispatch is blocked: {sid}")


def verify_run_lineage(prepared: Path, run_output: Path, authorization: Path,
                       manifest: dict) -> None:
    expected_plan = prep.sha(prepared / "plan.snapshot.json")
    expected_auth = prep.sha(authorization)
    plan_copy = run_output / "execution-plan.snapshot.json"
    auth_copy = run_output / "authorization.snapshot.json"
    if not plan_copy.is_file() or prep.sha(plan_copy) != expected_plan:
        raise ExecutionStop("Run output plan snapshot is missing or differs from the immutable prepared plan")
    if not auth_copy.is_file():
        raise ExecutionStop("Run output authorization snapshot is missing")
    snapshot = prep.read_json(auth_copy)
    current_auth = prep.read_json(authorization)
    if snapshot.get("authorization_sha256") != expected_auth \
            or snapshot.get("verified") is not True \
            or snapshot.get("authorization_record") != current_auth.get("user_reply_record") \
            or snapshot.get("parent_v5") != current_auth.get("parent_v5") \
            or snapshot.get("original_v5_authorization") != current_auth.get("original_v5_authorization") \
            or snapshot.get("pool_recovery") != current_auth.get("pool_recovery") \
            or manifest.get("authorization_sha256") != expected_auth:
        raise ExecutionStop("Run output authorization snapshot differs from the verified authorization")


def selected_case_inputs(plan: dict) -> dict[str, dict]:
    """Resolve frozen selection identities through the hash-bound input index."""
    package = Path(plan["input_package"]["path"]).resolve(strict=True)
    index_path = package / "index.host-only.json"
    if prep.sha(index_path) != plan["input_package"]["index_sha256"]:
        raise ExecutionStop("The sealed input index changed")
    index = prep.read_json(index_path)
    rows = index["cases"]
    by_id = {row["sample_id"]: row for row in rows}
    if len(by_id) != len(rows):
        raise ExecutionStop("Input index contains duplicate sample identities")
    selected = {}
    for identity in plan["selection"]:
        sid = identity["sample_id"]
        row = by_id.get(sid)
        if row is None or row.get("prepared_sha256") != identity["prepared_sha256"]:
            raise ExecutionStop("Selected input identity or prepared hash differs from the sealed index")
        prep.safe_relative(row["prepared"])
        selected[sid] = row
    return selected


def execute(prepared: Path, run_output: Path, authorization: Path, execute_live: bool = False) -> dict:
    prepared = prepared.resolve(strict=True)
    run_output = run_output.resolve()
    authorization = authorization.resolve(strict=True)
    plan, auth = verify_authorization(prepared, run_output, authorization)
    if not execute_live:
        return {"valid": True, "prepared": str(prepared), "run_output": str(run_output),
            "model": plan["model"], "pending_cases": len(V7_PENDING), "new_model_calls": 0,
            "effective_token_soft_checkpoint": auth["cumulative_token_soft_checkpoint"]}
    if run_output.exists():
        run_manifest_path = run_output / "run-manifest.json"
        if not run_manifest_path.is_file():
            raise ExecutionStop("Existing run output has no run manifest; refusing to adopt it")
        manifest = prep.read_json(run_manifest_path)
        if manifest.get("prepared_path") != str(prepared) \
                or manifest.get("prepared_plan_sha256") != prep.sha(prepared / "plan.snapshot.json") \
                or manifest.get("authorization_sha256") != prep.sha(authorization) \
                or manifest.get("run_output_path") != str(run_output):
            raise ExecutionStop("Existing run output belongs to a different plan, authorization or path")
        verify_run_lineage(prepared, run_output, authorization, manifest)
    else:
        initialize_run_output(prepared, run_output, plan, auth, authorization)
    lock = (run_output / ".execution.lock").open("a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as error:
        lock.close()
        raise ExecutionStop("Another executor already holds the run-output lock") from error
    try:
        progress_path = run_output / "run-progress.json"
        progress = prep.read_json(progress_path)
        if progress.get("status") in {"completed", "stopped"}:
            verify_run_artifacts(run_output, progress)
            for name, key in (("usage-ledger.live.json", "usage_ledger_sha256"),
                              ("effective-stage-map.live.json", "effective_stage_map_sha256")):
                if not (run_output / name).is_file() or prep.sha(run_output / name) != progress.get(key):
                    raise ExecutionStop(f"Terminal live artifact is missing or changed: {name}")
            return progress
        if progress.get("status") == "running":
            verify_run_artifacts(run_output, progress)
            raise ExecutionStop("Previous process stopped mid-run; inspect journal/raw calls before manual recovery")
        if progress.get("status") != "prepared":
            raise ExecutionStop("Run progress has an unsupported state")
        v2, core, local, v9 = load_components(prepared)
        progress["status"] = "running"
        prep.write_json(progress_path, progress)

        def sync(active=None, stage=None):
            stats = refresh_ledger(prepared, run_output, plan, v2)
            progress.update({"active_sample_id": active, "active_stage": stage,
                "new_cli_tasks_started": stats["cli_tasks_started"],
                "cli_tasks_started": BASE_CLI_TASKS + stats["cli_tasks_started"],
                "known_tokens": BASE_KNOWN_TOKENS + stats["tokens_observed"],
                "new_usage_complete": stats["token_usage_complete"],
                "last_progress_unix": time.time()})
            # The live effective map is updated by each completed/incomplete case.
            if not (run_output / "effective-stage-map.live.json").is_file():
                raise ExecutionStop("Live effective-stage map disappeared")
            progress["usage_ledger_sha256"] = prep.sha(run_output / "usage-ledger.live.json")
            progress["effective_stage_map_sha256"] = prep.sha(run_output / "effective-stage-map.live.json")
            prep.write_json(progress_path, progress)
            return stats

        selected = selected_case_inputs(plan)
        queue_by_id = {row["sample_id"]: row for row in progress["queue"]}
        try:
            for sid in V7_PENDING:
                queue = queue_by_id[sid]
                if queue["status"] in TERMINAL_CASE:
                    result = run_output / "cases" / sid / "result.json"
                    if not result.is_file() or prep.sha(result) != queue.get("result_sha256"):
                        raise ExecutionStop(f"Completed case result changed: {sid}")
                    continue
                if queue["status"] != "pending":
                    raise ExecutionStop("Prior in-flight or incomplete case needs manual review; no automatic retry")
                stats = sync(sid)
                case_dir = run_output / "cases" / sid
                case_stats = v2.summarize_cli_meta(case_dir)
                budget_gate(stats, case_stats, auth)
                package = Path(plan["input_package"]["path"]).resolve(strict=True)
                prepared_case, _ = v2.validate_case_input(package, selected[sid])
                bundle = v9.verify_prepared(prepared_case)
                replay = v2.StageReplay(case_dir)
                attempt_dir = case_dir / "attempts" / attempt_name(sid)
                inherited = None
                inherited_case_tasks = 0
                inherited_tool_calls = 0
                inherited_returned_chars = 0
                if sid == prep.PENDING[1]:
                    inherited = InheritedResponseReplay(
                        auth["pool_recovery"]["responses_snapshot"],
                        budget_state=run_output / "inherited-stage-replays.jsonl")
                    inherited_case_tasks = len(inherited.expected)
                    inherited_tool_calls, inherited_returned_chars = inherited_screen_usage(inherited.snapshot)
                    if inherited_tool_calls >= 2048 or inherited_returned_chars >= 10_000_000:
                        raise ExecutionStop("Pool has exhausted its per-case source-reading budget")
                settings = {"model": plan["model"]["name"],
                    "reasoning_effort": plan["model"]["reasoning_effort"],
                    "max_requests": min(PER_CASE_CAP - inherited_case_tasks,
                        MAX_NEW_TASKS - stats["cli_tasks_started"]),
                    "request_timeout_seconds": 300, "max_input_chars": 500000,
                    "max_tool_calls": 128, "max_returned_chars": 1000000,
                    "max_lines_per_read": 300,
                    "max_case_tool_calls": 2048 - inherited_tool_calls,
                    "max_case_returned_chars": 10000000 - inherited_returned_chars,
                    "resource_reserve_processes": 256,
                    "resource_wait_seconds": 120, "_forbidden_screen_markers": (bundle["case_id"],)}
                judge = local.LocalReadJudge(bundle["sources"], attempt_dir, settings)
                queue["status"] = "running"
                sync(sid)

                def gate():
                    current = new_stats(v2, run_output)
                    budget_gate(current, v2.summarize_cli_meta(case_dir), auth, inherited_case_tasks)

                def ask(stage, payload):
                    sync(sid, stage)
                    if inherited is not None:
                        inherited_value = inherited.invoke(stage, payload,
                            lambda s, p, r: validate_stage(core, bundle, s, p, r),
                            v2.canonical_payload_hash)
                        if inherited_value is not None:
                            return inherited_value
                    return replay.invoke(stage, payload, judge, gate,
                        lambda s, p, r: validate_stage(core, bundle, s, p, r))

                result = None
                try:
                    result = core.evaluate(bundle, ask)
                    if inherited is not None:
                        inherited.assert_all_replayed()
                    stats = sync(sid)
                    usage_known = stats["token_usage_complete"] is True
                    complete = save_case_outcome(case_dir, queue, result, usage_known, v9)
                    update_effective_case(prepared, run_output, plan, sid, queue["status"],
                        case_dir / ("result.json" if complete else "result.incomplete.json"))
                    if not complete:
                        progress["stop_reason"] = "case_has_errors_incomplete_status_or_unknown_usage"
                        sync(sid)
                        break
                except BaseException as error:
                    if result is not None and not (case_dir / "result.incomplete.json").exists():
                        prep.write_json(case_dir / "result.incomplete.json", result)
                        queue.update({"status": "evaluation_incomplete",
                            "result_incomplete_sha256": prep.sha(case_dir / "result.incomplete.json")})
                        update_effective_case(prepared, run_output, plan, sid, "evaluation_incomplete",
                                              case_dir / "result.incomplete.json")
                    else:
                        queue["status"] = "evaluation_incomplete"
                        queue["reason"] = f"{type(error).__name__}: {error}"
                    progress["stop_reason"] = f"{type(error).__name__}: {error}"
                    sync(sid)
                    break
                sync()
            else:
                progress["status"] = "completed"
        except BaseException as error:
            progress["status"] = "stopped"
            progress["stop_reason"] = f"{type(error).__name__}: {error}"
            if isinstance(error, (KeyboardInterrupt, SystemExit)):
                sync(progress.get("active_sample_id"), progress.get("active_stage"))
                prep.write_json(progress_path, progress)
                raise
        finally:
            if progress.get("status") != "completed":
                progress["status"] = "stopped"
            sync(None if progress.get("status") == "completed" else progress.get("active_sample_id"),
                 None if progress.get("status") == "completed" else progress.get("active_stage"))
        return progress
    finally:
        lock.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepared", type=Path, required=True)
    parser.add_argument("--run-output", type=Path, required=True)
    parser.add_argument("--authorization", type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    print(json.dumps(execute(args.prepared, args.run_output, args.authorization, args.execute), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except ExecutionStop as error:
        print(json.dumps({"error": type(error).__name__, "message": str(error)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2)
