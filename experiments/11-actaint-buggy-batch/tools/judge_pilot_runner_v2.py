"""Recovery runner for the frozen experiment-11 ten-case Judge pilot.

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
import shutil
import sys
import tempfile
import time
from typing import Any

PROTOCOL_ID = "actaint-judge-pilot-v2"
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
    expected_limits = {"max_total_cli_tasks", "max_new_cli_tasks", "per_case_cli_cap", "request_timeout_seconds",
                       "total_token_soft_stop", "max_input_chars"}
    if not isinstance(limits, dict) or set(limits) != expected_limits:
        raise PilotError("Plan limits must contain exactly the six supported budget fields")
    for key, ceiling in (("max_total_cli_tasks", MAX_TASKS), ("max_new_cli_tasks", 49),
                         ("per_case_cli_cap", MAX_CASE_TASKS),
                         ("request_timeout_seconds", MAX_TIMEOUT), ("total_token_soft_stop", MAX_TOKEN_SOFT_STOP)):
        value = limits[key]
        if type(value) is not int or value <= 0 or value > ceiling:
            raise PilotError(f"{key} must be an integer in [1, {ceiling}]")
    if type(limits["max_input_chars"]) is not int or not 1 <= limits["max_input_chars"] <= 500_000:
        raise PilotError("max_input_chars must be an integer in [1, 500000]")
    if limits["max_total_cli_tasks"] != 60 or limits["max_new_cli_tasks"] != 49:
        raise PilotError("Recovery must retain the original 60-task total and 49-task new-call ceiling")
    authorization = plan.get("authorization")
    if not isinstance(authorization, dict) or set(authorization) != {"live_execution_authorized", "authorization_record"} \
            or type(authorization["live_execution_authorized"]) is not bool:
        raise PilotError("Plan requires an explicit authorization record and live_execution_authorized boolean")
    _validate_hashed_file_ref(authorization["authorization_record"], "authorization record")
    authorization_record = read_json(Path(authorization["authorization_record"]["path"]))
    if authorization_record.get("user_reply") != "保留未知消耗，原上限内继续这 10 案（推荐）" \
            or authorization_record.get("remaining_110_cases_authorized") is not False \
            or authorization_record.get("detector_rerun_authorized") is not False:
        raise PilotError("Authorization record does not permit only the requested ten-case continuation")
    parent = plan.get("parent_run")
    if not isinstance(parent, dict):
        raise PilotError("Plan must bind the stopped parent run")
    for field in ("plan_sha256", "progress_sha256", "execution_code_seal_sha256"):
        if not isinstance(parent.get(field), str) or len(parent[field]) != 64:
            raise PilotError(f"parent_run.{field} must be a SHA-256")
    _validate_hashed_file_ref(parent.get("stopped_run_seal"), "stopped-run seal")
    if parent.get("expected_started") != 11 or parent.get("expected_known_tokens") != 80481 \
            or parent.get("expected_unknown_usage_tasks") != 1:
        raise PilotError("Parent run totals differ from the explicitly accepted recovery baseline")
    waiver = parent.get("waiver")
    required_waiver = {"sample_id", "stage", "stage_key", "call_number", "started", "usage_missing",
                       "meta_relative_path", "meta_sha256"}
    if not isinstance(waiver, dict) or set(waiver) != required_waiver or waiver.get("sample_id") != "sample-213c65db8aa8a3546304" \
            or waiver.get("stage") != "match_lenient" or waiver.get("stage_key") != "ae00af7f294a74a31c686250fc3728fe2d5498ea6ab369d9a4dcd0c32b45dfad" \
            or waiver.get("call_number") != 2 or waiver.get("started") is not True or waiver.get("usage_missing") is not True:
        raise PilotError("Only the specifically authorized parent interrupted match_lenient task may have unknown usage")
    if waiver["meta_relative_path"] != "cases/sample-213c65db8aa8a3546304/attempts/attempt-001/calls/0002.cli-meta.json":
        raise PilotError("Parent unknown-usage waiver is not bound to the exact original CLI metadata path")
    overlay = plan.get("runtime_overlay")
    if not isinstance(overlay, dict) or overlay.get("protocol_id") != "actaint-screen-local-read-v3" \
            or not Path(overlay.get("source_root", "")).is_absolute() or not isinstance(overlay.get("files"), list) \
            or len(overlay["files"]) != 6:
        raise PilotError("Runtime overlay must bind the six frozen v3 repair files")
    for entry in overlay["files"]:
        if not isinstance(entry, dict) or set(entry) != {"relative_path", "sha256"}:
            raise PilotError("Runtime overlay entry must bind a relative path and SHA-256")
        rel = Path(entry["relative_path"])
        if rel.is_absolute() or ".." in rel.parts:
            raise PilotError("Runtime overlay path must be safe and relative")
        if not isinstance(entry["sha256"], str) or len(entry["sha256"]) != 64:
            raise PilotError("Runtime overlay entry has an invalid SHA-256")
        source_root = Path(overlay["source_root"]).resolve(strict=True)
        source = (source_root / entry["relative_path"]).resolve(strict=True)
        try:
            source.relative_to(source_root)
        except ValueError as error:
            raise PilotError("Runtime overlay source escaped its hash-bound root") from error
        if digest_file(source) != entry["sha256"]:
            raise PilotError(f"Runtime overlay source SHA mismatch: {entry['relative_path']}")
    selection_manifest = plan.get("selection_manifest")
    if selection_manifest is not None:
        if not isinstance(selection_manifest, dict) or set(selection_manifest) != {"path", "sha256"}:
            raise PilotError("selection_manifest must bind path and sha256")
        manifest_path = Path(selection_manifest["path"])
        if not manifest_path.is_absolute() or not manifest_path.is_file() \
                or digest_file(manifest_path) != selection_manifest["sha256"]:
            raise PilotError("Selection manifest is missing or its hash differs")
        selection_doc = read_json(manifest_path)
        manifest_sample = {(x.get("sample_id"), x.get("prepared_sha256"), x.get("stratum"))
                           for x in selection_doc.get("sample", []) if isinstance(x, dict)}
        requested_sample = {(x.get("sample_id"), x.get("prepared_sha256"), x.get("stratum"))
                            for x in plan.get("selection", []) if isinstance(x, dict)}
        if manifest_sample != requested_sample or len(manifest_sample) != MAX_CASES:
            raise PilotError("Recovery selection differs from the frozen original ten-case sample")
    rows = index.get("cases") if isinstance(index, dict) else None
    if not isinstance(rows, list):
        raise PilotError("Package host-only case index is malformed")
    actual = {row["sample_id"]: row for row in rows}
    selected = plan.get("selection")
    if not isinstance(selected, list) or len(selected) != MAX_CASES:
        raise PilotError(f"Pilot must select exactly {MAX_CASES} cases")
    aliases = [row.get("sample_id") if isinstance(row, dict) else None for row in selected]
    if any(not isinstance(alias, str) for alias in aliases) or len(set(aliases)) != len(aliases):
        raise PilotError("Selected case sample IDs must be unique strings")
    for row in selected:
        if not {"sample_id", "prepared_sha256"} <= set(row) or set(row) - {
                "sample_id", "prepared_sha256", "stratum", "selection_reason"}:
            raise PilotError("Each selected case must bind its sample and hash; only stratum metadata are optional")
        if any(key in row and (not isinstance(row[key], str) or not row[key].strip())
               for key in ("stratum",)):
            raise PilotError("Optional selection stratum/reason metadata must be nonempty text")
        frozen = actual.get(row["sample_id"])
        if frozen is None or row["prepared_sha256"] != frozen["prepared_sha256"]:
            raise PilotError("Selected case is absent from or differs from the sealed package")
    if package_manifest.get("protocol_id") != PACKAGE_PROTOCOL:
        raise PilotError("Input package protocol mismatch")
    recovery = plan.get("recovery")
    expected_invalidations = [
        {"sample_id": "sample-527232f672b606605ca1", "stage": "screen",
         "stage_key": "70419e5ee5620d1b05e7b7e10ca4d7838e008ef8a7dae04e07bda576308637ce"},
        {"sample_id": "sample-213c65db8aa8a3546304", "stage": "match_lenient",
         "stage_key": "ae00af7f294a74a31c686250fc3728fe2d5498ea6ab369d9a4dcd0c32b45dfad"},
    ]
    if not isinstance(recovery, dict) or recovery.get("first_sample_id") != expected_invalidations[0]["sample_id"] \
            or recovery.get("require_successful_read_lines_before_other_dispatch") is not True \
            or recovery.get("invalidations") != expected_invalidations:
        raise PilotError("Recovery plan must contain only the two authorized stage invalidations")
    return deepcopy(plan)


def _validate_hashed_file_ref(ref: Any, label: str) -> Path:
    if not isinstance(ref, dict) or set(ref) != {"path", "sha256"}:
        raise PilotError(f"{label} must bind path and SHA-256")
    path = Path(ref["path"])
    if not path.is_absolute() or not path.is_file() or digest_file(path) != ref["sha256"]:
        raise PilotError(f"{label} missing or hash mismatch")
    return path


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
    return [by_alias[row["sample_id"]] for row in plan["selection"]]


def _sum_usage(usage: dict) -> int | None:
    for key in ("total_tokens", "input_tokens", "output_tokens", "prompt_tokens", "completion_tokens",
                "cached_input_tokens", "cache_write_input_tokens", "reasoning_output_tokens"):
        if key in usage and (type(usage[key]) is not int or usage[key] < 0):
            return None
    total = usage.get("total_tokens")
    if type(total) is int and total >= 0:
        return total
    input_tokens = usage.get("input_tokens", usage.get("prompt_tokens"))
    output_tokens = usage.get("output_tokens", usage.get("completion_tokens"))
    if type(input_tokens) is int and input_tokens >= 0 and type(output_tokens) is int and output_tokens >= 0:
        return input_tokens + output_tokens
    return None


def recovery_meta_stats(cases_dir: Path, waiver: dict) -> dict:
    """Count active parent+new tasks; exactly one hash-bound parent meta may lack usage."""
    started = attempted = tokens = invalid = 0
    unknown: list[dict] = []
    rows = []
    for path in sorted(cases_dir.rglob("*.cli-meta.json")) if cases_dir.exists() else []:
        attempted += 1
        rel = path.relative_to(cases_dir.parent).as_posix()
        try:
            meta = read_json(path)
        except Exception:
            invalid += 1
            unknown.append({"path": rel, "reason": "unreadable_meta"})
            continue
        if not isinstance(meta, dict) or type(meta.get("cli_process_started")) is not bool:
            invalid += 1
            unknown.append({"path": rel, "reason": "malformed_meta"})
            continue
        if not meta["cli_process_started"]:
            rows.append({"path": rel, "started": False})
            continue
        started += 1
        usage = meta.get("usage")
        value = _sum_usage(usage) if isinstance(usage, dict) else None
        if value is None:
            unknown.append({"path": rel, "reason": "usage_missing_or_invalid", "stage": meta.get("stage"),
                            "number": meta.get("number"), "meta_sha256": digest_file(path)})
        else:
            tokens += value
        rows.append({"path": rel, "started": True, "usage_tokens": value, "stage": meta.get("stage"),
                     "number": meta.get("number"), "status": meta.get("status")})
    waived = [{"path": row["path"], "reason": row["reason"], "meta_sha256": row.get("meta_sha256")}
              for row in unknown if row.get("path") == waiver["meta_relative_path"]
              and row.get("meta_sha256") == waiver["meta_sha256"]
              and row.get("reason") == "usage_missing_or_invalid"
              and row.get("stage") == waiver["stage"] and row.get("number") == waiver["call_number"]]
    allowed_waiver_matches = sum(
        row.get("path") == waiver["meta_relative_path"] and row.get("meta_sha256") == waiver["meta_sha256"]
        and row.get("reason") == "usage_missing_or_invalid" and row.get("stage") == waiver["stage"]
        and row.get("number") == waiver["call_number"] for row in unknown)
    unwaived = [row for row in unknown if not (row.get("path") == waiver["meta_relative_path"]
               and row.get("meta_sha256") == waiver["meta_sha256"] and row.get("reason") == "usage_missing_or_invalid"
               and row.get("stage") == waiver["stage"] and row.get("number") == waiver["call_number"])]
    return {"cli_task_attempts": attempted, "cli_tasks_started": started,
            "cli_tasks_started_upper_bound": started + invalid, "invalid_cli_meta_count": invalid,
            "tokens_observed": tokens, "token_usage_complete": not unknown,
            "dispatch_usage_known_except_accepted_parent_waiver": not unwaived,
            "unknown_usage_count": len(unknown), "waiver_match_count": allowed_waiver_matches,
            "waived_usage_tasks": waived, "unwaived_unknown_usage": unwaived,
            "meta_rows": rows}


def verify_parent(plan: dict, output: Path | None = None) -> dict:
    parent = plan["parent_run"]
    parent_dir = Path(parent["path"]).resolve(strict=True)
    expected_parent = (EXPERIMENT / "evaluation/judge-pilots/20261030-cost10-v1").resolve()
    if parent_dir != expected_parent:
        raise PilotError("Recovery is restricted to the single sealed parent run")
    if digest_file(parent_dir / "progress.json") != parent["progress_sha256"]:
        raise PilotError("Stopped parent progress changed after recovery plan preparation")
    if digest_file(parent_dir / "plan.snapshot.json") != parent["plan_sha256"]:
        # V1 stored the original plan's SHA in progress; its snapshot must still
        # describe the same ten cases, while the external plan is hash-bound too.
        archived_plan = EXPERIMENT / "results/judge-cost-pilot-v1-preparation/plan.live-v1.json"
        if not archived_plan.is_file() or digest_file(archived_plan) != parent["plan_sha256"]:
            raise PilotError("Parent plan identity/hash does not match its sealed v1 plan")
        snap = read_json(parent_dir / "plan.snapshot.json")
        if snap.get("protocol_id") != "actaint-judge-pilot-v1" or len(snap.get("selected_cases", [])) != 10:
            raise PilotError("Parent plan snapshot is not the original fixed ten-case pilot")
        if snap != read_json(archived_plan):
            raise PilotError("Parent plan snapshot differs from its sealed external plan")
        old_selection = {(x.get("sample_id"), x.get("prepared_sha256"), x.get("stratum"))
                         for x in read_json(archived_plan).get("selected_cases", []) if isinstance(x, dict)}
        new_selection = {(x.get("sample_id"), x.get("prepared_sha256"), x.get("stratum"))
                         for x in plan.get("selection", []) if isinstance(x, dict)}
        if old_selection != new_selection or len(old_selection) != 10:
            raise PilotError("Recovery selection differs from the exact parent ten-case selection")
    seal = _validate_hashed_file_ref(parent["stopped_run_seal"], "stopped-run seal")
    seal_doc = read_json(seal)
    if seal_doc.get("state") != "stopped_integration_failure" or seal_doc.get("model_tasks_started") != 11 \
            or seal_doc.get("reported_token_total") != 80481 or seal_doc.get("one_task_usage_unknown") is not True \
            or seal_doc.get("future_inference_not_started") is not True:
        raise PilotError("Stopped-run seal does not describe the authorized parent stop state")
    repository_root = EXPERIMENT.parent.parent.resolve()
    seal_file_rows = seal_doc.get("files_sha256")
    if not isinstance(seal_file_rows, dict) or len(seal_file_rows) != 150:
        raise PilotError("Stopped-run seal does not contain the expected 150-file audit")
    for relative, expected_hash in seal_file_rows.items():
        candidate = (repository_root / relative).resolve(strict=True)
        try:
            candidate.relative_to(repository_root)
        except ValueError as error:
            raise PilotError("Stopped-run seal includes a path outside the repository") from error
        if digest_file(candidate) != expected_hash:
            raise PilotError(f"Stopped-run sealed parent artifact changed: {relative}")
    execution_seal = EXPERIMENT / "results/judge-cost-pilot-v1-preparation/execution-code-seal.json"
    if not execution_seal.is_file() or digest_file(execution_seal) != parent["execution_code_seal_sha256"]:
        raise PilotError("Parent execution code seal changed")
    progress = read_json(parent_dir / "progress.json")
    if progress.get("plan_sha256") != parent["plan_sha256"] or progress.get("mode") != "execute" \
            or progress.get("cli_tasks_started") != parent["expected_started"] \
            or progress.get("tokens_observed") != parent["expected_known_tokens"] \
            or progress.get("token_usage_complete") is not False:
        raise PilotError("Parent stopped-run counters differ from the explicitly authorized recovery baseline")
    waiver = parent["waiver"]
    waiver_file = parent_dir / waiver["meta_relative_path"]
    if not waiver_file.is_file() or digest_file(waiver_file) != waiver["meta_sha256"]:
        raise PilotError("Parent unknown-usage metadata changed")
    meta = read_json(waiver_file)
    if meta.get("cli_process_started") is not True or meta.get("usage") is not None \
            or meta.get("stage") != waiver["stage"] or meta.get("number") != waiver["call_number"]:
        raise PilotError("Parent unknown-usage metadata no longer matches the accepted interruption")
    parent_stats = recovery_meta_stats(parent_dir / "cases", waiver)
    # In the parent tree the path is rooted at cases/; validate its identity
    # directly rather than applying output-relative waiver matching.
    if parent_stats["cli_tasks_started"] != parent["expected_started"] \
            or parent_stats["tokens_observed"] != parent["expected_known_tokens"]:
        raise PilotError("Parent CLI metadata totals differ from its stopped progress record")
    if parent_stats["unknown_usage_count"] != 1:
        raise PilotError("Parent has an unexpected number of started tasks with unknown usage")
    return {"parent_dir": parent_dir, "progress": progress, "stats": parent_stats,
            "stopped_run_seal_sha256": digest_file(seal)}


def _overlay_target(runtime_root: Path, relative_path: str) -> Path:
    rel = Path(relative_path)
    if rel.parts[0] != "11-actaint-buggy-batch" or ".." in rel.parts:
        raise PilotError("Overlay files must be under the frozen experiment-11 runtime")
    return runtime_root.joinpath(*rel.parts)


def build_runtime_overlay(package: Path, plan: dict, output: Path) -> dict:
    runtime_root = output / "runtime"
    if runtime_root.exists():
        raise PilotError("Runtime overlay already exists; resume must reuse its verified manifest")
    source_tools = package / "runtime/11-actaint-buggy-batch"
    baseline_tools = package / "runtime/10-actaint-baseline"
    runtime_root.mkdir(parents=True)
    shutil.copytree(source_tools, runtime_root / "11-actaint-buggy-batch")
    shutil.copytree(baseline_tools, runtime_root / "10-actaint-baseline")
    overlay = plan["runtime_overlay"]
    source_root = Path(overlay["source_root"]).resolve(strict=True)
    copied = []
    for item in overlay["files"]:
        source = (source_root / item["relative_path"]).resolve(strict=True)
        try:
            source.relative_to(source_root)
        except ValueError as error:
            raise PilotError("Overlay source escaped its sealed source root") from error
        if digest_file(source) != item["sha256"]:
            raise PilotError(f"Overlay source hash mismatch: {item['relative_path']}")
        target = _overlay_target(runtime_root, item["relative_path"])
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        if digest_file(target) != item["sha256"]:
            raise PilotError("Copied runtime overlay hash mismatch")
        copied.append({"relative_path": item["relative_path"], "sha256": item["sha256"],
                       "runtime_path": target.relative_to(output).as_posix()})
    local_tools = runtime_root / "11-actaint-buggy-batch/tools"
    required = {"judge_codex_transport_v2.py", "judge_local_read_v3.py"}
    if not required.issubset({p.name for p in local_tools.iterdir() if p.is_file()}):
        raise PilotError("The overlay does not provide the v3 screen adapter and v2 transport")
    return {"protocol_id": overlay["protocol_id"], "source_root": str(source_root),
            "files": copied, "runtime_sha256": tree_sha256(runtime_root)}


def tree_sha256(root: Path) -> str:
    rows = []
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rows.append({"path": path.relative_to(root).as_posix(), "sha256": digest_file(path),
                     "bytes": path.stat().st_size})
    return digest_bytes(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode())


def verify_runtime_overlay(output: Path, expected: dict | None = None) -> dict:
    runtime_root = output / "runtime"
    local_tools = runtime_root / "11-actaint-buggy-batch/tools"
    base_tools = runtime_root / "10-actaint-baseline/tools"
    required = [local_tools / "judge_local_read_v3.py", local_tools / "judge_codex_transport_v2.py",
                local_tools / "judge_source_reader_v1.py", base_tools / "judge_core_v9.py",
                base_tools / "llm_judge_v9.py"]
    if any(not path.is_file() for path in required):
        raise PilotError("Recovery runtime copy is incomplete")
    actual_tree_sha = tree_sha256(runtime_root)
    if expected is not None and actual_tree_sha != expected.get("runtime_sha256"):
        raise PilotError("Recovery runtime copy changed after preparation")
    return {"runtime_sha256": actual_tree_sha, "runtime_root": str(runtime_root.resolve())}


def _stage_artifact_rows(case_dir: Path, row: dict, source: str, run_id: str) -> list[dict]:
    artifacts = row.get("raw_artifacts")
    if not isinstance(artifacts, list):
        raise ManualRecovery("Stage cache artifacts are malformed")
    result = []
    for artifact in artifacts:
        rel = Path(artifact.get("path", ""))
        if rel.is_absolute() or ".." in rel.parts or not artifact.get("path"):
            raise ManualRecovery("Stage artifact path is invalid")
        path = (case_dir / rel).resolve()
        try:
            path.relative_to(case_dir.resolve())
        except ValueError as error:
            raise ManualRecovery("Stage artifact escaped its case directory") from error
        if not path.is_file() or digest_file(path) != artifact.get("sha256") \
                or path.stat().st_size != artifact.get("bytes"):
            raise ManualRecovery("Stage artifact changed since it was cached")
        result.append({**artifact, "provenance": {"run_id": run_id, "source": source}})
    return result


def write_effective_stage_map(case_dir: Path, sample_id: str, parent_run_id: str,
                              new_run_id: str, invalidated: list[dict],
                              parent_case_dir: Path | None = None) -> dict:
    cache_path = case_dir / "stage-cache.json"
    cache = read_json(cache_path) if cache_path.is_file() else {"schema_version": 1, "stages": {}}
    grouped: dict[str, list[dict]] = {}
    effective: dict[str, dict] = {}
    for stage_key, row in cache.get("stages", {}).items():
        if row.get("status") != "completed":
            continue
        stage = row.get("stage")
        if not isinstance(stage, str) or row.get("payload_sha256") != stage_key.split(":", 1)[-1]:
            raise ManualRecovery("Completed stage cache identity is malformed")
        artifacts = _stage_artifact_rows(case_dir, row, "unknown", parent_run_id)
        artifact_sources = []
        for artifact in artifacts:
            parent_copy = (parent_case_dir / artifact["path"]) if parent_case_dir else None
            is_parent = bool(parent_copy and parent_copy.is_file()
                             and digest_file(parent_copy) == artifact["sha256"]
                             and parent_copy.stat().st_size == artifact["bytes"])
            if is_parent:
                artifact["parent_snapshot_path"] = (Path("parent-run-snapshot/cases") / sample_id
                                                     / artifact["path"]).as_posix()
                artifact["provenance"] = {"run_id": parent_run_id, "source": "parent"}
            else:
                artifact["parent_snapshot_path"] = None
                artifact["provenance"] = {"run_id": new_run_id, "source": "new"}
            artifact_sources.append("parent" if is_parent else "new")
        entry = {"stage": stage, "stage_key": stage_key, "payload_sha256": row["payload_sha256"],
                 "status": "completed", "raw_artifacts": artifacts,
                 "provenance": {"run_id": parent_run_id if artifact_sources and set(artifact_sources) == {"parent"}
                                else new_run_id, "source": "parent" if artifact_sources and set(artifact_sources) == {"parent"} else "new"}}
        grouped.setdefault(stage, []).append(entry)
        # Different payloads at the same stage are distinct valid tasks (for
        # example, multiple finding-specific screens). Keep all of them.
        effective[stage_key] = entry
    invalidated_for_case = [x for x in invalidated if x["sample_id"] == sample_id]
    out = {"schema_version": 1, "sample_id": sample_id, "parent_run_id": parent_run_id,
           "new_run_id": new_run_id, "stages": grouped, "effective": effective,
           "invalidated": invalidated_for_case}
    write_json(case_dir / "stage-effective-map.json", out)
    return out


def verify_completed_case_artifacts(output: Path, queue: list[dict]) -> None:
    """Revalidate completed result and effective-cache hashes on every resume."""
    for item in queue:
        if item.get("status") not in {"completed", "completed_zero_task_no_report"}:
            continue
        sample_id = item.get("sample_id")
        case_dir = output / "cases" / sample_id
        expected_result = item.get("result_sha256") or item.get("parent_result_sha256")
        result = case_dir / "result.json"
        if not isinstance(expected_result, str) or not result.is_file() or digest_file(result) != expected_result:
            raise PilotError(f"Completed result integrity check failed: {sample_id}")
        expected_map = item.get("stage_effective_map_sha256")
        mapping = case_dir / "stage-effective-map.json"
        if not isinstance(expected_map, str) or not mapping.is_file() or digest_file(mapping) != expected_map:
            raise PilotError(f"Completed stage-effective map integrity check failed: {sample_id}")
        case_run_path = case_dir / "case-run.json"
        if not case_run_path.is_file():
            raise PilotError(f"Completed case run metadata is missing: {sample_id}")
        case_run = read_json(case_run_path)
        if case_run.get("result_sha256") != expected_result \
                or case_run.get("stage_effective_map_sha256") != expected_map:
            raise PilotError(f"Completed case metadata does not bind its result and stage map: {sample_id}")


def _find_parent_call_artifacts(parent_case: Path, call_number: int) -> list[dict]:
    result = []
    prefix = f"{call_number:04d}."
    for attempt in sorted((parent_case / "attempts").glob("attempt-*")):
        calls = attempt / "calls"
        for path in sorted(calls.glob(prefix + "*")) if calls.exists() else []:
            if path.is_file():
                result.append({"path": path.relative_to(parent_case).as_posix(),
                               "sha256": digest_file(path), "bytes": path.stat().st_size})
    return result


def initialize_recovery_output(plan: dict, plan_sha: str, output: Path,
                               package: Path, package_verification: dict, index: dict) -> dict:
    parent_info = verify_parent(plan)
    parent_dir = parent_info["parent_dir"]
    output.mkdir(parents=True, exist_ok=True)
    existing = [p.name for p in output.iterdir() if p.name != ".runner.lock"]
    if existing:
        raise PilotError("Cannot initialize recovery output over existing files")
    snapshot = output / "parent-run-snapshot"
    shutil.copytree(parent_dir, snapshot, ignore=shutil.ignore_patterns(".runner.lock"))
    active_cases = output / "cases"
    shutil.copytree(parent_dir / "cases", active_cases)
    overlay_summary = build_runtime_overlay(package, plan, output)
    parent_run_id = parent_dir.name
    new_run_id = output.name
    invalidated_records = []
    for invalidation in plan["recovery"]["invalidations"]:
        sample_id = invalidation["sample_id"]
        case_dir = active_cases / sample_id
        parent_case = parent_dir / "cases" / sample_id
        stage_key = f"{invalidation['stage']}:{invalidation['stage_key']}"
        cache_path = case_dir / "stage-cache.json"
        cache = read_json(cache_path) if cache_path.is_file() else {"schema_version": 1, "stages": {}}
        row = cache.get("stages", {}).get(stage_key)
        if invalidation["stage"] == "screen":
            if not isinstance(row, dict) or row.get("status") != "completed" \
                    or row.get("stage") != "screen" or row.get("payload_sha256") != invalidation["stage_key"]:
                raise PilotError("The parent screen stage to repair does not match the authorized cache key")
            invalidated_artifacts = _stage_artifact_rows(case_dir, row, "parent", parent_run_id)
            del cache["stages"][stage_key]
            write_json(cache_path, cache)
        else:
            if row is not None:
                raise PilotError("Interrupted match_lenient unexpectedly has a completed cache entry")
            journal = case_dir / "stage-journal.jsonl"
            events = [json.loads(line) for line in journal.read_text().splitlines() if line.strip()]
            matches = [event for event in events if event.get("stage_key") == stage_key]
            if not any(e.get("event") == "reserved" for e in matches) or not any(e.get("event") == "failed" for e in matches):
                raise PilotError("Parent interrupted match_lenient stage lacks its exact reserve/failure journal")
            invalidated_artifacts = [{**item, "provenance": {"run_id": parent_run_id, "source": "parent"}}
                                     for item in _find_parent_call_artifacts(parent_case, 2)]
            if not invalidated_artifacts:
                raise PilotError("Parent interrupted match_lenient call artifacts are missing")
        invalidated_records.append({**invalidation, "status": "invalidated_parent_result",
                                    "parent_call_number": 5 if invalidation["stage"] == "screen" else 2,
                                    "raw_artifacts": invalidated_artifacts})

    # The first sample's v1 result included a screen result produced without
    # source reads. Keep it in parent-run-snapshot, but force v9 to recompute.
    first_case = active_cases / plan["recovery"]["first_sample_id"]
    for name in ("result.json", "matching-disagreements.json", "review-queue.json", "gt-readiness.json"):
        (first_case / name).unlink(missing_ok=True)
    parent_progress = parent_info["progress"]
    parent_queue = {row["sample_id"]: row for row in parent_progress["queue"]}
    first_sample = plan["recovery"]["first_sample_id"]
    queue = []
    for selected in plan["selection"]:
        sample_id = selected["sample_id"]
        old = parent_queue.get(sample_id)
        status = old.get("status") if old else "pending"
        if sample_id == first_sample or sample_id == plan["parent_run"]["waiver"]["sample_id"]:
            status = "pending_repair"
        case_parent_stats = recovery_meta_stats(active_cases / sample_id, plan["parent_run"]["waiver"])
        queue.append({**selected, "status": status,
                      "parent_cli_tasks_started": case_parent_stats["cli_tasks_started"],
                      "parent_tokens_observed": case_parent_stats["tokens_observed"],
                      "parent_token_usage_complete": case_parent_stats["token_usage_complete"],
                      **({"parent_result_sha256": old["result_sha256"]} if old and old.get("result_sha256") else {})})
    invalidation_rows = invalidated_records
    for selected in plan["selection"]:
        alias = selected["sample_id"]
        case_dir = active_cases / alias
        queue_row = next(row for row in queue if row["sample_id"] == alias)
        result_file = case_dir / "result.json"
        if queue_row["status"] in {"completed", "completed_zero_task_no_report"}:
            expected_sha = queue_row.get("parent_result_sha256")
            if not result_file.is_file() or digest_file(result_file) != expected_sha:
                raise PilotError(f"A completed parent result failed its bound hash: {alias}")
        stage_map = write_effective_stage_map(case_dir, alias, parent_run_id, new_run_id, invalidation_rows,
                                               snapshot / "cases" / alias)
        queue_row["stage_effective_map_sha256"] = digest_file(case_dir / "stage-effective-map.json")
        if queue_row["status"] in {"completed", "completed_zero_task_no_report"}:
            prior_stats = recovery_meta_stats(case_dir, plan["parent_run"]["waiver"])
            write_json(case_dir / "case-run.json", {
                "sample_id": alias, "status": queue_row["status"],
                "parent_cli_tasks_started": queue_row.get("parent_cli_tasks_started", 0),
                "new_cli_tasks_started": 0,
                "parent_tokens_observed": queue_row.get("parent_tokens_observed", 0),
                "new_tokens_observed": 0,
                "token_usage_complete": prior_stats["token_usage_complete"],
                "report_block_count": next(r["report_block_count"] for r in index["cases"] if r["sample_id"] == alias),
                "result_sha256": queue_row.get("parent_result_sha256"),
                "stage_effective_map_sha256": queue_row["stage_effective_map_sha256"],
                "new_run_id": new_run_id})
    write_json(output / "plan.snapshot.json", plan)
    write_json(output / "runtime-overlay.json", overlay_summary)
    write_json(output / "invalidated-parent-stages.json", {
        "parent_run_id": parent_run_id, "new_run_id": new_run_id,
        "invalidations": invalidated_records,
        "scope": "Only the parent screen without successful source reads and interrupted match_lenient were invalidated."})
    write_json(output / "parent-lineage.json", {
        "parent_run_id": parent_run_id, "parent_plan_sha256": plan["parent_run"]["plan_sha256"],
        "parent_progress_sha256": plan["parent_run"]["progress_sha256"],
        "parent_execution_code_seal_sha256": plan["parent_run"]["execution_code_seal_sha256"],
        "stopped_run_seal_sha256": plan["parent_run"]["stopped_run_seal"]["sha256"],
        "parent_started_tasks": plan["parent_run"]["expected_started"],
        "parent_known_tokens": plan["parent_run"]["expected_known_tokens"],
        "parent_unknown_usage_tasks": 1,
        "accepted_unknown_usage_waiver": plan["parent_run"]["waiver"],
        "parent_snapshot": "parent-run-snapshot"})
    write_json(output / "runtime-verification.json", {
        "package_status": package_verification["status"],
        "package_manifest_sha256": digest_file(package / "prepared.json"),
        "verification_counts": {key: package_verification.get(key) for key in
            ("case_count", "root_count", "screen_source_count", "report_block_count", "model_calls", "judge_calls")},
        "frozen_runtime": "copied package runtime plus six hash-bound v3 overlay files",
        "runtime_tree_sha256": overlay_summary["runtime_sha256"],
        "runner_sha256": digest_file(Path(__file__).resolve())})
    write_json(output / "progress.json", {
        "protocol_id": PROTOCOL_ID, "plan_sha256": plan_sha, "mode": "prepared",
        "status": "prepared", "queue": queue,
        "parent": {"cli_tasks_started": 11, "tokens_observed": 80481, "unknown_usage_tasks": 1},
        "new": {"cli_tasks_attempted": 0, "cli_tasks_started": 0, "tokens_observed": 0,
                "unknown_usage_tasks": 0, "meta_count": 0},
        "cli_tasks_started": 11, "cli_tasks_started_upper_bound": 11,
        "tokens_observed": 80481, "accepted_parent_unknown_usage_tasks": 1,
        "token_usage_complete": False, "dispatch_usage_known_except_accepted_parent_waiver": True,
        "max_total_cli_tasks": plan["limits"]["max_total_cli_tasks"],
        "max_new_cli_tasks": plan["limits"]["max_new_cli_tasks"],
        "per_case_cli_cap": plan["limits"]["per_case_cli_cap"],
        "soft_stop_tokens": plan["limits"]["total_token_soft_stop"],
        "soft_stop_may_overshoot_one_task": True,
        "first_screen_verified": False,
        "aggregate_metrics": "not computed until terminal evaluation; errors and pending are excluded from TP/FP/FN"})
    return {"status": "prepared", "output": str(output), "selected_cases": len(queue),
            "parent_tasks": 11, "new_tasks": 0, "model_calls": 0}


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


def _load_recovery_judge(output: Path):
    runtime_root = output / "runtime"
    runtime_tools = runtime_root / "11-actaint-buggy-batch/tools"
    baseline_tools = runtime_root / "10-actaint-baseline/tools"
    sys.path[:0] = [str(runtime_tools), str(baseline_tools)]
    # The package verifier may have imported the sealed originals. Clear the
    # sibling modules so all imports resolve to the verified copied overlay.
    names = ("judge_core_v9", "judge_local_read_v2", "judge_local_read_v3",
             "judge_codex_transport_v2", "judge_source_reader_v1", "llm_judge_v9",
             "judge_core", "codex_transport_v2")
    for name in names:
        sys.modules.pop(name, None)
    import judge_core_v9  # type: ignore
    import judge_local_read_v3  # type: ignore
    import llm_judge_v9  # type: ignore
    expected = {
        judge_core_v9: baseline_tools / "judge_core_v9.py",
        judge_local_read_v3: runtime_tools / "judge_local_read_v3.py",
        llm_judge_v9: baseline_tools / "llm_judge_v9.py",
    }
    for module, expected_path in expected.items():
        if Path(module.__file__).resolve() != expected_path.resolve():
            raise PilotError(f"Refusing runtime module outside verified recovery overlay: {module.__name__}")
    return judge_core_v9, judge_local_read_v3, llm_judge_v9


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
    parent_info = verify_parent(plan)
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
        if execute:
            raise PilotError("Prepare the recovery output first; live execution requires a second explicit invocation")
        initialized = initialize_recovery_output(plan, plan_sha, output, package, paths["verification"], index)
        return {**initialized, "progress": read_json(output / "progress.json")}
    if not (output / "plan.snapshot.json").is_file() or read_json(output / "plan.snapshot.json") != plan:
        raise PilotError("Resume requires byte-equivalent recovery plan identity")
    progress = read_json(output / "progress.json")
    if progress.get("plan_sha256") != plan_sha:
        raise PilotError("Resume plan SHA differs from prepared recovery output")
    runtime_manifest = read_json(output / "runtime-overlay.json")
    verify_runtime_overlay(output, runtime_manifest)
    if not execute:
        return progress
    if progress.get("status") in {"completed", "aborted"}:
        verify_completed_case_artifacts(output, progress.get("queue", []))
        return read_json(output / "aggregate.json") if (output / "aggregate.json").is_file() else progress
    progress["mode"] = "execute"
    progress["status"] = "running"
    write_json(output / "progress.json", progress)
    core, localread, v9 = _load_recovery_judge(output)
    rows = selected_rows(plan, index)
    queue_by_alias = {row["sample_id"]: row for row in progress["queue"]}
    waiver = plan["parent_run"]["waiver"]
    first_sample = plan["recovery"]["first_sample_id"]
    # Process the repair case first regardless of its position in the sample
    # manifest. Other cases remain blocked until its new read_lines audit passes.
    rows_by_alias = {row["sample_id"]: row for row in rows}
    order = [rows_by_alias[first_sample]] + [row for row in rows if row["sample_id"] != first_sample]

    def stats_now() -> dict:
        return recovery_meta_stats(output / "cases", waiver)

    def update_progress(active_sample: str | None = None, active_stage: str | None = None) -> dict:
        stats = stats_now()
        new_started = max(0, stats["cli_tasks_started"] - plan["parent_run"]["expected_started"])
        new_tokens = max(0, stats["tokens_observed"] - plan["parent_run"]["expected_known_tokens"])
        progress.update({"cli_task_attempts": stats["cli_task_attempts"],
                         "cli_tasks_started": stats["cli_tasks_started"],
                         "cli_tasks_started_upper_bound": stats["cli_tasks_started_upper_bound"],
                         "invalid_cli_meta_count": stats["invalid_cli_meta_count"],
                         "tokens_observed": stats["tokens_observed"],
                         "token_usage_complete": stats["token_usage_complete"],
                         "dispatch_usage_known_except_accepted_parent_waiver": stats["dispatch_usage_known_except_accepted_parent_waiver"],
                         "accepted_parent_unknown_usage_tasks": stats["waiver_match_count"],
                         "new": {"cli_task_attempts": stats["cli_task_attempts"] - plan["parent_run"]["expected_started"],
                                 "cli_tasks_started": new_started, "tokens_observed": new_tokens,
                                 "unknown_usage_tasks": max(0, stats["unknown_usage_count"] - stats["waiver_match_count"]),
                                 "meta_count": stats["cli_task_attempts"] - plan["parent_run"]["expected_started"]},
                         "active_sample_id": active_sample, "active_stage": active_stage,
                         "last_progress_unix": time.time()})
        write_json(output / "progress.json", progress)
        return stats

    def successful_screen_read(sample_id: str) -> bool:
        case_dir = output / "cases" / sample_id
        cache_path = case_dir / "stage-cache.json"
        if not cache_path.is_file():
            return False
        cache = read_json(cache_path)
        for key, record in cache.get("stages", {}).items():
            if not key.startswith("screen:") or record.get("status") != "completed":
                continue
            try:
                artifact_rows = _stage_artifact_rows(case_dir, record, "parent", parent_info["parent_dir"].name)
                read_paths = [case_dir / a["path"] for a in artifact_rows if a["path"].endswith(".source-reads.jsonl")]
                if any(json.loads(line).get("tool") == "read_lines" and json.loads(line).get("ok") is True
                       for path in read_paths for line in path.read_text().splitlines() if line.strip()):
                    return True
            except (ManualRecovery, OSError, json.JSONDecodeError):
                return False
        return False

    if progress.get("first_screen_verified") is not True and successful_screen_read(first_sample):
        progress["first_screen_verified"] = True
        progress["first_screen_verified_by"] = "replayed exact screen cache with successful read_lines audit"
        write_json(output / "progress.json", progress)

    for row in order:
        alias = row["sample_id"]
        queue_row = queue_by_alias[alias]
        case_result_path = output / "cases" / alias / "result.json"
        if queue_row["status"] in {"completed", "completed_zero_task_no_report"}:
            expected_result_sha = queue_row.get("result_sha256") or queue_row.get("parent_result_sha256")
            if not case_result_path.is_file() or digest_file(case_result_path) != expected_result_sha:
                raise PilotError(f"Completed parent case result changed: {alias}")
            continue
        if queue_row["status"] not in {"pending", "pending_repair", "pending_budget_stop", "running", "manual_recovery_required"}:
            continue
        if alias != first_sample and not progress.get("first_screen_verified"):
            queue_row["status"] = "pending_first_screen_gate"
            queue_row["reason"] = "Blocked until repaired first screen proves successful read_lines access"
            progress["stop_reason"] = "first_screen_read_validation_pending"
            write_json(output / "progress.json", progress)
            break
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
        before_usage = stats_now()
        new_tasks = max(0, before_usage["cli_tasks_started_upper_bound"] - plan["parent_run"]["expected_started"])
        case_usage = recovery_meta_stats(case_dir, waiver)
        if before_usage["cli_tasks_started_upper_bound"] >= plan["limits"]["max_total_cli_tasks"] \
                or new_tasks >= plan["limits"]["max_new_cli_tasks"] \
                or before_usage["tokens_observed"] >= plan["limits"]["total_token_soft_stop"] \
                or not before_usage["dispatch_usage_known_except_accepted_parent_waiver"]:
            queue_row["status"] = "pending_budget_stop"
            queue_row["reason"] = "Global budget reached before this case"
            progress["stop_reason"] = "global_budget_reached_before_case"
            write_json(output / "progress.json", progress)
            break
        if case_usage["cli_tasks_started_upper_bound"] >= plan["limits"]["per_case_cli_cap"]:
            queue_row["status"] = "evaluation_incomplete"
            queue_row["reason"] = "Inherited plus new per-case CLI task cap exhausted"
            progress["stop_reason"] = "per_case_budget_exhausted"
            write_json(output / "progress.json", progress)
            break
        queue_row["status"] = "running"
        write_json(output / "progress.json", progress)
        attempts = sorted((case_dir / "attempts").glob("attempt-*")) if (case_dir / "attempts").exists() else []
        attempt_number = len(attempts) + 1
        attempt_dir = case_dir / "attempts" / f"attempt-{attempt_number:03d}"
        prior_read_usage = summarize_source_reads(case_dir)
        remaining_case_tasks = max(1, plan["limits"]["per_case_cli_cap"] - case_usage["cli_tasks_started_upper_bound"])
        local_judge = localread.LocalReadJudge(bundle["sources"], attempt_dir, {
            "model": plan["model"]["name"], "reasoning_effort": plan["model"]["reasoning_effort"],
            "max_requests": remaining_case_tasks,
            "request_timeout_seconds": plan["limits"]["request_timeout_seconds"],
            "max_input_chars": plan["limits"]["max_input_chars"], "max_tool_calls": 128,
            "max_returned_chars": 1_000_000, "max_lines_per_read": 300,
            "resource_reserve_processes": 256, "resource_wait_seconds": 120,
            "max_case_tool_calls": 2048, "max_case_returned_chars": 10_000_000,
            "_forbidden_screen_markers": (bundle["case_id"],),
        })
        local_judge.case_tool_calls = prior_read_usage["tool_calls"]
        local_judge.case_returned_chars = prior_read_usage["returned_chars"]
        before = recovery_meta_stats(case_dir, waiver)["cli_tasks_started"]
        case_token_before = recovery_meta_stats(case_dir, waiver)["tokens_observed"]

        def gate() -> None:
            stats = stats_now()
            case_stats = recovery_meta_stats(case_dir, waiver)
            started_delta = max(0, stats["cli_tasks_started_upper_bound"] - plan["parent_run"]["expected_started"])
            if stats["cli_tasks_started_upper_bound"] >= plan["limits"]["max_total_cli_tasks"] \
                    or started_delta >= plan["limits"]["max_new_cli_tasks"]:
                raise PilotAbort("global cumulative or new-task CLI budget reached; remaining cases stay pending")
            if case_stats["cli_tasks_started_upper_bound"] >= plan["limits"]["per_case_cli_cap"]:
                raise PilotAbort("per-case CLI task cap reached; case remains evaluation-incomplete")
            if not stats["dispatch_usage_known_except_accepted_parent_waiver"]:
                raise PilotAbort("a new CLI task has unknown usage or malformed metadata; global dispatch stopped")
            if stats["tokens_observed"] >= plan["limits"]["total_token_soft_stop"]:
                raise PilotAbort("global token soft stop reached; remaining cases stay pending")
            if alias == first_sample and not progress.get("first_screen_verified") and active_stage_for_gate != "screen":
                raise PilotAbort("The only first new task must be the repaired screen; all other dispatch is blocked")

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
            nonlocal active_stage_for_gate
            active_stage_for_gate = stage
            update_progress(alias, stage)
            try:
                response = replay.invoke(stage, payload, local_judge, gate, validate_stage)
                if alias == first_sample and stage == "screen":
                    if not successful_screen_read(alias):
                        raise PilotAbort("Repaired first screen did not produce a verified successful read_lines audit")
                    progress["first_screen_verified"] = True
                    progress["first_screen_verified_by"] = "new v3 screen passed source-read validation"
            finally:
                update_progress(alias, stage)
            return response

        active_stage_for_gate = ""

        try:
            result = core.evaluate(bundle, ask)
            stage_error = bool(result.get("errors")) or result.get("summary", {}).get("status") == "evaluation_incomplete"
            post_case_stats = stats_now()
            unknown_new_usage = not post_case_stats["dispatch_usage_known_except_accepted_parent_waiver"]
            if stage_error:
                queue_row["status"] = "evaluation_incomplete"
                queue_row["reason"] = "Frozen v9 returned evaluation errors/incomplete status; not counted as FP/FN"
            elif unknown_new_usage:
                queue_row["status"] = "evaluation_incomplete"
                queue_row["reason"] = "This case completed with unwaived unknown or malformed CLI usage; result is retained but excluded from metrics and further dispatch is stopped"
            else:
                queue_row["status"] = "completed_zero_task_no_report" if not bundle["report_blocks"] else "completed"
            write_json(case_result_path, result)
            v9.write_queues(case_dir, result)
            cli_delta = recovery_meta_stats(case_dir, waiver)["cli_tasks_started"] - before
            token_stats = recovery_meta_stats(case_dir, waiver)
            queue_row.update({"cli_tasks_started": cli_delta,
                              "tokens_observed": max(0, token_stats["tokens_observed"] - case_token_before),
                              "token_usage_complete": token_stats["token_usage_complete"],
                              "result_sha256": digest_file(case_result_path)})
            stage_map = write_effective_stage_map(case_dir, alias, parent_info["parent_dir"].name,
                                                  output.name, read_json(output / "invalidated-parent-stages.json")["invalidations"],
                                                  output / "parent-run-snapshot/cases" / alias)
            queue_row["stage_effective_map_sha256"] = digest_file(case_dir / "stage-effective-map.json")
            write_json(case_dir / "case-run.json", {
                "sample_id": alias, "status": queue_row["status"],
                "parent_cli_tasks_started": queue_row.get("parent_cli_tasks_started", 0),
                "new_cli_tasks_started": cli_delta,
                "parent_tokens_observed": queue_row.get("parent_tokens_observed", 0),
                "new_tokens_observed": queue_row["tokens_observed"],
                "token_usage_complete": token_stats["token_usage_complete"],
                "report_block_count": len(bundle["report_blocks"]),
                "result_sha256": queue_row["result_sha256"],
                "stage_effective_map_sha256": queue_row["stage_effective_map_sha256"],
                "new_run_id": output.name})
            if unknown_new_usage:
                progress["stop_reason"] = "new_cli_usage_unknown_after_case_completion"
        except ManualRecovery as error:
            queue_row["status"] = "manual_recovery_required"
            queue_row["reason"] = str(error)
            progress["stop_reason"] = "manual_recovery_required"
            write_json(output / "progress.json", progress)
            break
        except PilotAbort as error:
            queue_row["status"] = "evaluation_incomplete"
            queue_row["reason"] = str(error)
            failed_stats = recovery_meta_stats(case_dir, waiver)
            queue_row["cli_tasks_started"] = failed_stats["cli_tasks_started"] - before
            queue_row["tokens_observed"] = max(0, failed_stats["tokens_observed"] - case_token_before)
            progress["stop_reason"] = str(error)
            write_json(case_dir / "incomplete.json", {"status": "evaluation_incomplete",
                         "reason": str(error), "metric_effect": "exclude from FP/FN and completed-case denominators"})
            write_json(output / "progress.json", progress)
            break
        except KeyboardInterrupt:
            queue_row["status"] = "manual_recovery_required"
            queue_row["reason"] = "Interrupted; inspect stage journal and raw CLI metadata before resuming"
            progress["stop_reason"] = "keyboard_interrupt_manual_recovery"
            try:
                write_effective_stage_map(case_dir, alias, parent_info["parent_dir"].name,
                    output.name, read_json(output / "invalidated-parent-stages.json")["invalidations"],
                    output / "parent-run-snapshot/cases" / alias)
            except ManualRecovery:
                pass
            update_progress(alias, progress.get("active_stage"))
            write_json(output / "progress.json", progress)
            break
        except Exception as error:
            queue_row["status"] = "evaluation_incomplete"
            queue_row["reason"] = f"Runner exception: {type(error).__name__}: {error}"
            progress["stop_reason"] = "runner_exception_manual_review"
            write_json(case_dir / "incomplete.json", {"status": "evaluation_incomplete",
                         "reason": queue_row["reason"],
                         "metric_effect": "exclude from FP/FN and completed-case denominators"})
            try:
                write_effective_stage_map(case_dir, alias, parent_info["parent_dir"].name,
                    output.name, read_json(output / "invalidated-parent-stages.json")["invalidations"],
                    output / "parent-run-snapshot/cases" / alias)
            except ManualRecovery:
                pass
            update_progress(alias, progress.get("active_stage"))
            write_json(output / "progress.json", progress)
            break
        global_stats = update_progress(alias, None)
        total_cli = global_stats["cli_tasks_started_upper_bound"]
        total_tokens = global_stats["tokens_observed"]
        if total_tokens >= plan["limits"]["total_token_soft_stop"]:
            progress["stop_reason"] = "token_soft_stop_after_completed_task"
            progress["soft_stop_overshoot_tasks"] = 1
        write_json(output / "progress.json", progress)
        if queue_row["status"] == "evaluation_incomplete":
            progress["stop_reason"] = progress.get("stop_reason") or "case_evaluation_incomplete"
            write_json(output / "progress.json", progress)
            break

    stats = update_progress(None, None)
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
        "dispatch_usage_known_except_accepted_parent_waiver": stats["dispatch_usage_known_except_accepted_parent_waiver"],
        "unknown_usage_count": stats["unknown_usage_count"], "accepted_waiver_match_count": stats["waiver_match_count"],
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
                     "dispatch_usage_known_except_accepted_parent_waiver": stats["dispatch_usage_known_except_accepted_parent_waiver"],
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
        parent_info = verify_parent(plan)
        print(json.dumps({"valid": True, "protocol_id": PROTOCOL_ID,
                          "verified_cases": paths["verification"].get("case_count"),
                          "selected_cases": len(plan["selection"]), "parent_started": parent_info["stats"]["cli_tasks_started"], "model_calls": 0,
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
