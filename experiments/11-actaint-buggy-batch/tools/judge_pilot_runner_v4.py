"""Prepare and verify the offline continuation package for the five pending cases.

This version deliberately has no inference command.  It only verifies frozen
inputs and writes a hash-bound preparation bundle; live dispatch requires a
separately reviewed runner and explicit authorization.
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
from typing import Any

sys.dont_write_bytecode = True
TOOLS = Path(__file__).resolve().parent
EXPERIMENT = TOOLS.parent
REPO = EXPERIMENT.parent.parent
PROTOCOL = "actaint-judge-pilot-v4-offline-prepare"
PARENT_RUN = EXPERIMENT / "evaluation/judge-pilots/20261030-cost10-v3"
PARENT_SEAL = EXPERIMENT / "results/judge-cost-pilot-v3-finalization/stopped-run-seal.json"
V3_PLAN = PARENT_RUN / "plan.snapshot.json"
PARENT_PROGRESS = PARENT_RUN / "progress.json"
EFFECTIVE_STATE = EXPERIMENT / "results/search-fix-v1/effective-pilot-state.json"
OFFLINE_RECOVERY = EXPERIMENT / "results/search-fix-v1/offline-case-recovery-final"
RUNTIME_SOURCE = EXPERIMENT / "results/search-fix-v1/runtime"
RUNTIME_MANIFEST = EXPERIMENT / "results/search-fix-v1/runtime-manifest.json"
RESUME_REQUEST = EXPERIMENT / "results/judge-cost-pilot-v4-preparation/resume-request.json"
INPUT_PACKAGE = EXPERIMENT / "evaluation/case-inputs/20261030-case-inputs-v1"
PENDING = (
    "sample-76fcf44267f163240fd0", "sample-7df6670605862b5b51c1",
    "sample-eb858a1c1285ea31a9e1", "sample-5efa56adbcb75193f37b",
    "sample-fb2881d3d91ff0fb8a62",
)
MAX_TOTAL_TASKS = 60
MAX_NEW_TASKS = 43
PER_CASE_CAP = 12
TIMEOUT_SECONDS = 300
PROPOSED_SOFT_CHECKPOINT = 1_200_000
DEFAULT_MODEL = "gpt-6-astra"
ALLOWED_MODELS = {"gpt-6-astra", "gpt-6.1-sol", "gpt-6.1-terra"}


class PilotError(RuntimeError):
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


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".tmp-{os.getpid()}")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)


def safe_relative(path: str) -> str:
    p = Path(path)
    if p.is_absolute() or ".." in p.parts:
        raise PilotError(f"Artifact path must be relative and contained: {path}")
    return p.as_posix()


def file_ref(root_id: str, root: Path, path: Path) -> dict:
    root = root.resolve(strict=True)
    path = path.resolve(strict=True)
    try:
        relative = path.relative_to(root).as_posix()
    except ValueError as error:
        raise PilotError(f"Artifact escaped its declared root: {path}") from error
    return {"root_id": root_id, "path": safe_relative(relative),
            "sha256": sha(path), "bytes": path.stat().st_size}


def load_v2():
    runner = TOOLS / "judge_pilot_runner_v2.py"
    spec = importlib.util.spec_from_file_location("judge_pilot_runner_v2_v4_reader", runner)
    if spec is None or spec.loader is None:
        raise PilotError("Frozen v2 package verifier cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify_sealed_parent(parent: Path = PARENT_RUN, seal_path: Path = PARENT_SEAL) -> dict:
    parent, seal_path = parent.resolve(strict=True), seal_path.resolve(strict=True)
    seal = read_json(seal_path)
    expected = {"state": "stopped_search_validation_error_and_token_cap_exceeded",
                "cumulative_cli_started": 17, "cumulative_tokens_known": 330727,
                "unknown_usage_count": 1, "no_new_model_dispatch_authorized": True}
    if seal.get("run_path") != str(parent) or any(seal.get(k) != v for k, v in expected.items()):
        raise PilotError("The v3 parent seal does not match the stopped 17-task lineage")
    rows = seal.get("files_sha256")
    if not isinstance(rows, dict) or len(rows) != 865:
        raise PilotError("The v3 stopped-run seal must bind the complete 865-file inventory")
    for repo_rel, expected_sha in rows.items():
        target = (REPO / safe_relative(repo_rel)).resolve(strict=True)
        try:
            target.relative_to(REPO.resolve())
        except ValueError as error:
            raise PilotError("Stopped-run seal path escaped the repository") from error
        if sha(target) != expected_sha:
            raise PilotError(f"A sealed v3 parent artifact changed: {repo_rel}")
    parent_rel = parent.relative_to(REPO.resolve())
    expected_parent = {Path(rel).relative_to(parent_rel).as_posix()
                       for rel in rows if Path(rel).is_relative_to(parent_rel)}
    actual_parent = {p.relative_to(parent).as_posix() for p in parent.rglob("*")
                     if p.is_file() and p.name != ".runner.lock"}
    if expected_parent != actual_parent:
        raise PilotError("Parent run inventory differs from its sealed file list")
    return {"run_id": parent.name, "run_path": str(parent), "seal_path": str(seal_path),
            "seal_sha256": sha(seal_path), "progress_sha256": sha(parent / "progress.json"),
            "plan_sha256": sha(parent / "plan.snapshot.json"), "sealed_file_count": len(rows),
            "cli_tasks_started": 17, "known_tokens": 330727, "unknown_usage_tasks": 1}


def _load_package() -> tuple[dict, dict, dict]:
    v2 = load_v2()
    manifest, index, prepared = v2.package_context(INPUT_PACKAGE)
    if sha(INPUT_PACKAGE / "prepared.json") != read_json(V3_PLAN)["input_package"]["prepared_sha256"]:
        raise PilotError("The fixed v1 prepared input package hash changed")
    return manifest, index, prepared


def verify_runtime(source: Path = RUNTIME_SOURCE, manifest_path: Path = RUNTIME_MANIFEST) -> dict:
    source = source.resolve(strict=True)
    manifest = read_json(manifest_path)
    if manifest.get("protocol_id") != "actaint-screen-local-read-v4" \
            or manifest.get("entry_module") != "judge_local_read_v4" \
            or manifest.get("entry_function") != "run_prepared" \
            or manifest.get("live_execution_authorized") is not False \
            or manifest.get("model_calls") != 0:
        raise PilotError("Frozen replacement runtime manifest is not the expected offline v4 runtime")
    tree_hash = load_v2().tree_sha256(source)
    if tree_hash != manifest.get("runtime_sha256"):
        raise PilotError("Frozen replacement runtime tree hash mismatch")
    required = source / "11-actaint-buggy-batch/tools/judge_local_read_v4.py"
    if not required.is_file():
        raise PilotError("Runtime v4 entrypoint is missing")
    for entry in manifest.get("new_files", []):
        path = (source / safe_relative(entry["runtime_path"]).removeprefix("runtime/")).resolve(strict=True)
        if sha(path) != entry["sha256"] or path.stat().st_size != entry["bytes"]:
            raise PilotError(f"Runtime component changed: {entry.get('runtime_path')}")
    return {"protocol_id": manifest["protocol_id"], "runtime_sha256": tree_hash,
            "manifest_sha256": sha(manifest_path), "entry_module": manifest["entry_module"],
            "entry_function": manifest["entry_function"], "model_calls_in_runtime_preparation": 0}


def verify_fixed_selection() -> tuple[list[dict], dict]:
    v3plan = read_json(V3_PLAN)
    manifest, index, _prepared = _load_package()
    v2 = load_v2()
    v2.validate_plan(v3plan, INPUT_PACKAGE.resolve(strict=True), index, manifest)
    selected = v3plan.get("selection", [])
    if len(selected) != 10 or tuple(x["sample_id"] for x in selected[5:]) != PENDING:
        raise PilotError("The five pending cases do not exactly match the original fixed selection")
    request = read_json(RESUME_REQUEST)
    if request.get("selected_pending_sample_ids") != list(PENDING) \
            or request.get("other_110_cases_authorized") is not False:
        raise PilotError("Resume request does not bind the exact five-case continuation")
    return selected, {"package_manifest_sha256": sha(INPUT_PACKAGE / "prepared.json"),
                      "index_sha256": sha(INPUT_PACKAGE / "index.host-only.json"),
                      "prepared_sha256": sha(INPUT_PACKAGE / "prepared.json"),
                      "prepared_case_count": len(index["cases"]),
                      "selection_sha256": canonical_sha(selected),
                      "resume_request_sha256": sha(RESUME_REQUEST)}


def verify_offline_recovery() -> dict:
    manifest_path = OFFLINE_RECOVERY / "recovery-manifest.json"
    manifest = read_json(manifest_path)
    state = read_json(EFFECTIVE_STATE)
    expected = state["derived_override"]
    if manifest.get("status") != "offline_replay_complete" \
            or manifest.get("sample_id") != "sample-213c65db8aa8a3546304" \
            or manifest.get("model_calls") != 0 or manifest.get("docker_calls") != 0 \
            or manifest.get("result", {}).get("sha256") != sha(OFFLINE_RECOVERY / "case/result.json") \
            or manifest.get("effective_stage_index", {}).get("sha256") != sha(OFFLINE_RECOVERY / "case/effective-stage-index.json") \
            or manifest.get("attestation", {}).get("sha256") != sha(OFFLINE_RECOVERY / manifest.get("attestation", {}).get("path", "")):
        raise PilotError("Offline recovery manifest does not validate its result, stage index, and attestation")
    if expected.get("result_sha256") != manifest["result"]["sha256"] \
            or expected.get("recovery_manifest", {}).get("sha256") != sha(manifest_path) \
            or expected.get("status") != "completed_by_offline_cache_replay":
        raise PilotError("Effective override disagrees with the validated offline recovery result")
    return {"manifest_sha256": sha(manifest_path), "result_sha256": sha(OFFLINE_RECOVERY / "case/result.json"),
            "stage_index_sha256": sha(OFFLINE_RECOVERY / "case/effective-stage-index.json"),
            "attestation_sha256": sha(OFFLINE_RECOVERY / manifest["attestation"]["path"]),
            "model_calls": 0, "docker_calls": 0,
            "semantic_status": "insufficient_evidence_pending_human_review"}


def _resolve_stage_artifact(parent: Path, sample_id: str, artifact: dict) -> Path:
    # Effective maps identify whether an artifact lives in the case workspace or
    # its sealed v1/v2 snapshot. Resolve both candidates and require the recorded hash.
    candidates = []
    if isinstance(artifact.get("parent_snapshot_path"), str):
        candidates.append(parent / safe_relative(artifact["parent_snapshot_path"]))
    relative = safe_relative(artifact["path"])
    candidates.append(parent / "cases" / sample_id / relative)
    candidates.extend([parent / "parent-run-snapshot/cases" / sample_id / relative,
                       parent / "v3-parent-snapshot/cases" / sample_id / relative,
                       parent / "v3-parent-snapshot/parent-run-snapshot/cases" / sample_id / relative])
    for candidate in candidates:
        if candidate.is_file() and not candidate.is_symlink() and sha(candidate) == artifact.get("sha256") \
                and candidate.stat().st_size == artifact.get("bytes"):
            return candidate.resolve(strict=True)
    raise PilotError(f"Effective stage artifact is absent or hash-mismatched: {sample_id}/{relative}")


def _usage(meta: dict) -> dict | None:
    value = meta.get("usage")
    if not isinstance(value, dict) or not value:
        return None
    nums = [v for k, v in value.items() if "token" in k.lower() and type(v) is int and v >= 0]
    if not nums:
        return None
    total = value.get("total_tokens")
    if type(total) is not int:
        # Codex meta stores input/cached/output separately; known total uses
        # input plus output, while cached tokens are a subset of input.
        inp = value.get("input_tokens")
        out = value.get("output_tokens")
        total = inp + out if type(inp) is int and type(out) is int else None
    return {**value, "total_tokens": total, "known": type(total) is int}


def build_usage_ledger(parent: Path, selection: list[dict]) -> dict:
    entries = []
    identities: dict[tuple[str, str], str | None] = {}
    recovery_key = {(row["sample_id"], row["stage"]): f"{row['stage']}:{row['stage_key']}"
                    for row in read_json(V3_PLAN).get("recovery", {}).get("invalidations", [])}
    waiver = read_json(V3_PLAN).get("parent_run", {}).get("waiver", {})
    if waiver.get("sample_id") and waiver.get("stage") and waiver.get("stage_key"):
        recovery_key[(waiver["sample_id"], waiver["stage"])] = f"{waiver['stage']}:{waiver['stage_key']}"
    for case in selection:
        sample = case["sample_id"]
        case_dir = parent / "cases" / sample
        cache_file = case_dir / "stage-cache.json"
        cache = read_json(cache_file).get("stages", {}) if cache_file.exists() else {}
        call_to_stage: dict[str, str] = {}
        for stage_key, row in cache.items():
            for artifact in row.get("raw_artifacts", []):
                if artifact.get("path", "").endswith(".cli-meta.json"):
                    call_to_stage[artifact["path"]] = stage_key
        for meta_path in sorted(case_dir.glob("attempts/*/calls/*.cli-meta.json")):
            meta = read_json(meta_path)
            if meta.get("cli_process_started") is not True:
                continue
            call_rel = meta_path.relative_to(case_dir).as_posix()
            digest = sha(meta_path)
            logical_id = call_rel.removeprefix("attempts/").replace("/calls/", "/call-").removesuffix(".cli-meta.json")
            identity = (sample, logical_id)
            previous = identities.get(identity)
            if previous is not None and previous != digest:
                raise PilotError(f"Duplicate stable task identity has different raw metadata: {identity}")
            if identity in identities:
                continue
            identities[identity] = digest
            attempt_calls = meta_path.parent
            stage_path = attempt_calls / f"{meta_path.name.split('.')[0]}.stage.json"
            stage_doc = read_json(stage_path) if stage_path.is_file() else {}
            usage = _usage(meta)
            source_path = meta_path
            origin = "20261030-cost10-v3"
            # Earlier identical artifacts are assigned to the first sealed run
            # in which the call existed; the active v3 file remains the ref root.
            for prior_root, prior_id in ((parent / "v3-parent-snapshot/parent-run-snapshot/cases", "20261030-cost10-v1"),
                                         (parent / "v3-parent-snapshot/cases", "20261030-cost10-v2")):
                prior_meta = prior_root / sample / call_rel
                if prior_meta.is_file() and sha(prior_meta) == digest:
                    origin = prior_id
                    break
            entries.append({"sample_id": sample, "logical_call_id": logical_id,
                "stable_task_id": f"{sample}:{logical_id}", "stage": meta.get("stage") or stage_doc.get("stage"),
                "stage_key": call_to_stage.get(call_rel) or recovery_key.get((sample, meta.get("stage") or stage_doc.get("stage"))),
                "origin_run_id": origin,
                "started": True, "status": meta.get("status", "unknown_or_failed"),
                "raw_meta": file_ref("parent_v3", parent, source_path), "usage": usage,
                "usage_known": usage is not None})
    entries.sort(key=lambda x: (x["sample_id"], x["logical_call_id"]))
    if len(entries) != 17 or sum(not entry["usage_known"] for entry in entries) != 1:
        raise PilotError("Observed parent call ledger must be exactly 17 started tasks with one unknown")
    observed_tokens = sum(entry["usage"]["total_tokens"] for entry in entries if entry["usage_known"])
    if observed_tokens != 330727:
        raise PilotError(f"Observed parent token total changed: {observed_tokens}")
    parent_identity_files = [file_ref("parent_v3", parent, parent / name) for name in
                             ("plan.snapshot.json", "progress.json")]
    parent_identity = canonical_sha(parent_identity_files)
    return {"schema_version": 1, "protocol_id": "actaint-pilot-usage-ledger-v1",
            "roots": {"parent_v3": {"path": str(parent.resolve()), "identity_sha256": parent_identity,
                                     "identity_files": parent_identity_files}},
            "entries": entries, "parent_totals": {"started_cli_tasks": 17,
                "known_tokens": observed_tokens, "unknown_usage_tasks": 1},
            "new_v4_tasks": 0, "cost_estimates_available": False}


def build_effective_map(parent: Path, selected: list[dict]) -> dict:
    cases = []
    parent_identity_files = [file_ref("parent_v3", parent, parent / name) for name in
                             ("plan.snapshot.json", "progress.json")]
    recovery_identity_files = [file_ref("offline_recovery", OFFLINE_RECOVERY, OFFLINE_RECOVERY / name) for name in
                               ("recovery-manifest.json", "case/effective-stage-index.json")]
    roots = {"parent_v3": {"path": str(parent.resolve()),
                          "identity_sha256": canonical_sha(parent_identity_files),
                          "identity_files": parent_identity_files},
             "offline_recovery": {"path": str(OFFLINE_RECOVERY.resolve()),
                                  "identity_sha256": canonical_sha(recovery_identity_files),
                                  "identity_files": recovery_identity_files}}
    for case in selected:
        sid = case["sample_id"]
        row = {"sample_id": sid, "prepared_sha256": case["prepared_sha256"],
               "stratum": case.get("stratum"), "case_status": "pending",
               "human_review_status": "not_started", "effective_stages": []}
        if sid in PENDING:
            cases.append(row)
            continue
        progress_row = next((x for x in read_json(PARENT_PROGRESS)["queue"] if x["sample_id"] == sid), None)
        if progress_row is None:
            raise PilotError(f"Parent progress lacks selected case {sid}")
        status = progress_row["status"]
        case_dir = parent / "cases" / sid
        if sid == "sample-213c65db8aa8a3546304":
            state = read_json(EFFECTIVE_STATE)
            if state["derived_override"]["status"] != "completed_by_offline_cache_replay":
                raise PilotError("sample-213 offline cache replay is not the declared effective state")
            index_path = OFFLINE_RECOVERY / "case/effective-stage-index.json"
            index = read_json(index_path)
            index_ref = file_ref("offline_recovery", OFFLINE_RECOVERY, index_path)
            for stage_key, stage in sorted(index["stages"].items()):
                raw_meta = None
                for artifact in stage.get("raw_artifacts", []):
                    if artifact.get("path", "").endswith(".cli-meta.json"):
                        meta_path = parent / "cases" / sid / safe_relative(artifact["path"])
                        if meta_path.is_file() and sha(meta_path) == artifact["sha256"]:
                            raw_meta = file_ref("parent_v3", parent, meta_path)
                            break
                row["effective_stages"].append({"stage": stage_key.split(":", 1)[0],
                    "stage_key": stage_key, "status": stage["status"],
                    "origin_run_id": "20261030-cost10-v3" if raw_meta else "offline-case-recovery-final",
                    "response_sha256": stage.get("response_sha256"), "raw_meta": raw_meta,
                    "usage": _usage(read_json(parent / safe_relative(raw_meta["path"]))) if raw_meta else None,
                    "recovery_artifacts": ([index_ref,
                        file_ref("offline_recovery", OFFLINE_RECOVERY, OFFLINE_RECOVERY / "case/result.json"),
                        file_ref("offline_recovery", OFFLINE_RECOVERY, OFFLINE_RECOVERY / stage["compatibility_attestation"]["path"])]
                        if stage.get("compatibility_attestation") else [])})
            row["case_status"] = "completed"
            row["human_review_status"] = "pending_insufficient_evidence_review"
            row["result_ref"] = file_ref("offline_recovery", OFFLINE_RECOVERY, OFFLINE_RECOVERY / "case/result.json")
            row["result_sha256"] = state["derived_override"]["result_sha256"]
            row["technical_completion_source"] = file_ref("offline_recovery", OFFLINE_RECOVERY,
                                                            OFFLINE_RECOVERY / "recovery-manifest.json")
        else:
            row["case_status"] = status
            row["human_review_status"] = "pending" if status in {"completed", "completed_zero_task_no_report"} else "not_started"
            result_path = case_dir / "result.json"
            expected_result_sha = progress_row.get("result_sha256") or progress_row.get("parent_result_sha256")
            if expected_result_sha and sha(result_path) != expected_result_sha:
                raise PilotError(f"Parent result identity differs from progress for {sid}")
            if status == "completed_zero_task_no_report":
                row["result_ref"] = file_ref("parent_v3", parent, result_path)
            else:
                row["result_ref"] = file_ref("parent_v3", parent, result_path)
            stage_map_path = case_dir / "stage-effective-map.json"
            stage_map = read_json(stage_map_path)
            for stage_key, stage in sorted(stage_map.get("effective", {}).items()):
                artifacts = []
                usage = None
                for artifact in stage.get("raw_artifacts", []):
                    resolved = _resolve_stage_artifact(parent, sid, artifact)
                    ref = file_ref("parent_v3", parent, resolved)
                    artifacts.append(ref)
                    if artifact.get("path", "").endswith(".cli-meta.json"):
                        usage = _usage(read_json(resolved))
                row["effective_stages"].append({"stage": stage["stage"], "stage_key": stage_key,
                    "status": stage["status"], "origin_run_id": stage.get("raw_artifacts", [{}])[0].get("provenance", {}).get("run_id"),
                    "usage": usage, "raw_artifacts": artifacts})
        cases.append(row)
    if len(cases) != 10 or sum(x["case_status"] in {"completed", "completed_zero_task_no_report"} for x in cases) != 5 \
            or sum(x["case_status"] == "pending" for x in cases) != 5:
        raise PilotError("Effective case states do not account for exactly five completed and five pending")
    return {"schema_version": 1, "protocol_id": "actaint-pilot-effective-stages-v1",
            "roots": roots, "effective_cases": cases,
            "cost_estimability": {"available": False, "reason": "Five selected cases remain pending; costs are not estimated"}}


def make_plan(model_name: str = DEFAULT_MODEL) -> dict:
    if model_name not in ALLOWED_MODELS:
        raise PilotError("Model must be one of the explicitly supported pilot models")
    parent_lineage = verify_sealed_parent()
    selected, package_info = verify_fixed_selection()
    runtime_info = verify_runtime()
    recovery_info = verify_offline_recovery()
    state = read_json(EFFECTIVE_STATE)
    if state.get("effective_case_counts") != {"selected": 10, "completed_including_empty": 5,
            "empty_report_cases_included": 2, "pending": 5, "technical_incomplete_after_override": 0}:
        raise PilotError("Offline effective-pilot-state does not report the five/five split")
    return {"schema_version": 1, "protocol_id": PROTOCOL, "mode": "offline_prepare_only",
        "selection": selected, "pending_sample_ids": list(PENDING),
        "input_package": {"path": str(INPUT_PACKAGE.resolve()), **package_info},
        "parent_run": parent_lineage,
        "effective_state": {"path": str(EFFECTIVE_STATE.resolve()), "sha256": sha(EFFECTIVE_STATE),
            "offline_recovery_manifest_sha256": sha(OFFLINE_RECOVERY / "recovery-manifest.json"),
            "offline_result_sha256": sha(OFFLINE_RECOVERY / "case/result.json"),
            "offline_attestation_sha256": recovery_info["attestation_sha256"],
            "offline_stage_index_sha256": recovery_info["stage_index_sha256"]},
        "runtime": {"source_path": str(RUNTIME_SOURCE.resolve()),
            "manifest_path": str(RUNTIME_MANIFEST.resolve()), **runtime_info},
        "model": {"name": model_name, "reasoning_effort": "high", "scope": "five_pending_cases_only"},
        "model_scope": {"parent_model": read_json(V3_PLAN).get("model"),
            "pending_model": {"name": model_name, "reasoning_effort": "high"},
            "mixed_model_pilot": model_name != read_json(V3_PLAN).get("model", {}).get("name"),
            "completed_parent_cases_are_never_relabelled_or_rerun": True,
            "single_model_cost_estimate_allowed": False},
        "limits": {"max_total_cli_tasks": MAX_TOTAL_TASKS, "started_before_v4": 17,
            "max_new_cli_tasks": MAX_NEW_TASKS, "per_case_total_cap": PER_CASE_CAP,
            "request_timeout_seconds": TIMEOUT_SECONDS,
            "cumulative_token_soft_checkpoint": PROPOSED_SOFT_CHECKPOINT,
            "soft_checkpoint_authorized": False, "max_input_chars": 500000},
        "authorization": {"live_execution_authorized": False,
            "required_later": {"authorization_file_ref": True, "exact_plan_sha256": True,
                "selected_sample_ids_sha256": canonical_sha(PENDING), "budget_sha256": canonical_sha({
                    "max_total_cli_tasks": MAX_TOTAL_TASKS, "max_new_cli_tasks": MAX_NEW_TASKS,
                    "per_case_total_cap": PER_CASE_CAP, "request_timeout_seconds": TIMEOUT_SECONDS,
                    "cumulative_token_soft_checkpoint": PROPOSED_SOFT_CHECKPOINT})}},
        "automatic_model_retries": 0, "other_110_cases_authorized": False,
        "semantic_judgments": "not changed by preparation; human review remains separate"}


def prepare(output: Path, model_name: str = DEFAULT_MODEL) -> dict:
    output = output.resolve()
    if output.exists() or output.is_relative_to(PARENT_RUN.resolve()):
        raise PilotError("Output must be new and outside every frozen parent run")
    plan = make_plan(model_name)
    output.mkdir(parents=True)
    try:
        runtime_target = output / "runtime"
        shutil.copytree(RUNTIME_SOURCE, runtime_target)
        copied_runtime_hash = load_v2().tree_sha256(runtime_target)
        if copied_runtime_hash != plan["runtime"]["runtime_sha256"]:
            raise PilotError("Copied runtime does not preserve the frozen v4 runtime tree")
        runtime_manifest = read_json(RUNTIME_MANIFEST)
        write_json(output / "runtime-manifest.json", runtime_manifest)
        plan["output_path"] = str(output)
        plan["runtime"]["prepared_runtime_path"] = "runtime"
        plan["runtime"]["prepared_runtime_sha256"] = copied_runtime_hash
        write_json(output / "plan.snapshot.json", plan)
        ledger = build_usage_ledger(PARENT_RUN.resolve(strict=True), plan["selection"])
        effective = build_effective_map(PARENT_RUN.resolve(strict=True), plan["selection"])
        write_json(output / "usage-ledger.json", ledger)
        write_json(output / "effective-stage-map.json", effective)
        queue = [{"sample_id": x["sample_id"], "prepared_sha256": x["prepared_sha256"],
                  "status": "pending" if x["sample_id"] in PENDING else "reused_effective_parent_state",
                  "dispatch_allowed": False, "completed_stages": [s["stage_key"] for s in next(
                      c for c in effective["effective_cases"] if c["sample_id"] == x["sample_id"])["effective_stages"]]}
                 for x in plan["selection"]]
        progress = {"schema_version": 1, "protocol_id": PROTOCOL, "mode": "offline_prepare_only",
            "status": "prepared_awaiting_budget_authorization", "plan_sha256": sha(output / "plan.snapshot.json"),
            "cli_tasks_started": 17, "known_tokens": 330727, "accepted_old_unknown_usage_tasks": 1,
            "new_cli_tasks_started": 0, "new_tokens_observed": 0, "max_total_cli_tasks": 60,
            "remaining_cli_task_budget": 43, "proposed_cumulative_token_soft_checkpoint": 1200000,
            "token_checkpoint_authorized": False, "queue": queue, "model_calls": 0, "docker_calls": 0}
        write_json(output / "progress.json", progress)
        manifest = {"schema_version": 1, "protocol_id": PROTOCOL, "plan_sha256": sha(output / "plan.snapshot.json"),
            "files": {name: {"sha256": sha(output / name), "bytes": (output / name).stat().st_size}
                      for name in ("plan.snapshot.json", "runtime-manifest.json", "usage-ledger.json",
                                   "effective-stage-map.json", "progress.json")},
            "runtime_tree_sha256": copied_runtime_hash, "new_model_calls": 0,
            "live_execution_authorized": False}
        write_json(output / "preparation-manifest.json", manifest)
    except Exception:
        shutil.rmtree(output, ignore_errors=True)
        raise
    return verify_prepared(output)


def verify_prepared(output: Path) -> dict:
    output = output.resolve(strict=True)
    manifest = read_json(output / "preparation-manifest.json")
    expected_top = {"runtime", "plan.snapshot.json", "runtime-manifest.json", "usage-ledger.json",
                    "effective-stage-map.json", "progress.json", "preparation-manifest.json"}
    actual_top = {entry.name for entry in output.iterdir()}
    if actual_top != expected_top:
        raise PilotError("Prepared bundle top-level inventory contains missing or unbound entries")
    plan_path = output / "plan.snapshot.json"
    if manifest.get("protocol_id") != PROTOCOL or manifest.get("plan_sha256") != sha(plan_path):
        raise PilotError("Preparation manifest does not bind this plan")
    plan = read_json(plan_path)
    if plan.get("mode") != "offline_prepare_only" or plan.get("authorization", {}).get("live_execution_authorized") is not False \
            or plan.get("output_path") != str(output):
        raise PilotError("This v4 bundle must remain offline and execution-unauthorized")
    parent = verify_sealed_parent(Path(plan["parent_run"]["run_path"]), Path(plan["parent_run"]["seal_path"]))
    if parent != plan["parent_run"]:
        raise PilotError("Parent lineage differs from the prepared plan")
    selected, package_info = verify_fixed_selection()
    if selected != plan.get("selection") or tuple(plan.get("pending_sample_ids", [])) != PENDING \
            or any(plan.get("input_package", {}).get(key) != value for key, value in package_info.items()):
        raise PilotError("Fixed selection or sealed input package differs from the prepared plan")
    runtime_info = verify_runtime()
    if any(plan.get("runtime", {}).get(key) != value for key, value in runtime_info.items()):
        raise PilotError("Frozen replacement runtime source differs from the prepared plan")
    recovery = verify_offline_recovery()
    if plan.get("effective_state", {}).get("sha256") != sha(EFFECTIVE_STATE) \
            or plan.get("effective_state", {}).get("offline_recovery_manifest_sha256") != sha(OFFLINE_RECOVERY / "recovery-manifest.json") \
            or plan.get("effective_state", {}).get("offline_result_sha256") != sha(OFFLINE_RECOVERY / "case/result.json") \
            or plan.get("effective_state", {}).get("offline_attestation_sha256") != recovery["attestation_sha256"]:
        raise PilotError("Offline recovery state or result artifact changed")
    runtime = output / "runtime"
    if load_v2().tree_sha256(runtime) != manifest.get("runtime_tree_sha256") \
            or manifest.get("runtime_tree_sha256") != plan["runtime"].get("prepared_runtime_sha256"):
        raise PilotError("Prepared runtime v4 tree changed")
    for name, ref in manifest["files"].items():
        path = output / safe_relative(name)
        if sha(path) != ref["sha256"] or path.stat().st_size != ref["bytes"]:
            raise PilotError(f"Prepared bundle artifact changed: {name}")
    if set(manifest.get("files", {})) != {"plan.snapshot.json", "runtime-manifest.json", "usage-ledger.json",
                                         "effective-stage-map.json", "progress.json"}:
        raise PilotError("Preparation manifest file inventory is incomplete or contains unexpected entries")
    ledger = read_json(output / "usage-ledger.json")
    if len(ledger.get("entries", [])) != 17 or ledger.get("parent_totals") != {
            "started_cli_tasks": 17, "known_tokens": 330727, "unknown_usage_tasks": 1}:
        raise PilotError("Prepared usage ledger differs from the sealed parent accounting")
    effective = read_json(output / "effective-stage-map.json")
    cases = effective.get("effective_cases", [])
    if len(cases) != 10 or {x["sample_id"] for x in cases if x["case_status"] == "pending"} != set(PENDING):
        raise PilotError("Prepared effective case map changed the exact pending set")
    if any(entry.get("dispatch_allowed") for entry in read_json(output / "progress.json")["queue"]):
        raise PilotError("Offline preparation must not enable any dispatch")
    return {"valid": True, "output": str(output), "selected_cases": 10,
        "pending_cases": 5, "effective_completed_cases": 5, "parent_cli_tasks": 17,
        "parent_known_tokens": 330727, "parent_unknown_usage_tasks": 1,
        "new_model_calls": 0, "new_docker_calls": 0, "live_execution_authorized": False,
        "runtime_sha256": manifest["runtime_tree_sha256"]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare_parser = sub.add_parser("prepare")
    prepare_parser.add_argument("--output", type=Path, required=True)
    prepare_parser.add_argument("--model", choices=sorted(ALLOWED_MODELS), default=DEFAULT_MODEL)
    check_parser = sub.add_parser("check")
    check_parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    result = prepare(args.output, args.model) if args.command == "prepare" else verify_prepared(args.output)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PilotError as error:
        print(json.dumps({"error": type(error).__name__, "message": str(error)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2)
