"""Read-only, exact-plan preflight artifact matcher and case-level summary."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from batch_runner import (
    IMAGE,
    EXPECTED_IMAGE_ID,
    load_plan,
    normalize_compiler_settings,
    sha256,
    solc_args_for_settings,
)


EXPERIMENT = Path(__file__).resolve().parents[1]
TIMEOUT_CLASSES = {"TimeoutExpired", "TimeoutError", "wall_timeout", "timeout"}
COMPILE_MARKERS = (
    "invalid compilation", "solc compilation", "compiler error", "compiler failed",
    "stack too deep", "source file requires different compiler version",
    "unimplemented feature:", "parsererror", "typeerror", "declarationerror",
)


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def host_case_id(path: str) -> str:
    parts = Path(path).parts
    if len(parts) >= 4 and parts[0:2] == ("datasets", "test_cases"):
        return parts[2]
    return "<unmapped>"  # Host-only mapping diagnostic.


def classify_failure(result: dict[str, Any]) -> str:
    status = str(result.get("status", "")).lower()
    error_type = str(result.get("error_type", "")).lower()
    error = str(result.get("error", "")).lower()
    if status in TIMEOUT_CLASSES or "timeout" in status or "timeout" in error_type:
        return "timeout"
    if any(marker in error for marker in COMPILE_MARKERS) or "compile" in error_type or "solc" in error_type:
        return "compile"
    if error_type in {"slithererror", "cryticcompileerror"}:
        return "compile" if "compil" in error else "static_analysis"
    if error_type or error:
        return "static_analysis"
    return "runner_or_container"


def load_index(path: Path) -> tuple[dict[str, dict[str, Any]], dict[str, list[str]], dict[str, str]]:
    document = json.loads(path.read_text(encoding="utf-8"))
    by_root: dict[str, dict[str, Any]] = {}
    case_roots: dict[str, list[str]] = {}
    case_paths: dict[str, str] = {}
    for row in document.get("contexts", []):
        root_id = row.get("neutral_key")
        if not isinstance(root_id, str) or root_id in by_root:
            raise ValueError("context index has missing or duplicate neutral_key")
        case_id = host_case_id(row["registered_path_host_only"])
        by_root[root_id] = row
        case_roots.setdefault(case_id, []).append(root_id)
        case_paths.setdefault(case_id, row["registered_path_host_only"])
    return by_root, case_roots, case_paths


def validate_plan_index(entries: list[dict[str, Any]], index: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    mismatches: dict[str, list[str]] = {}
    plan_by_root = {entry["root_id"]: entry for entry in entries}
    for root_id in sorted(set(plan_by_root) | set(index)):
        reasons = []
        plan_entry, context = plan_by_root.get(root_id), index.get(root_id)
        if plan_entry is None:
            reasons.append("missing_from_plan")
        if context is None:
            reasons.append("missing_from_index")
        if plan_entry and context:
            for actual, expected, label in (
                (plan_entry["sample_id"], context["sample_id"], "sample_id"),
                (plan_entry["entrypoint"], context["entrypoint"], "entrypoint"),
                (plan_entry["entrypoint_sha256"], context["registered_sha256"], "entrypoint_sha256_vs_registered_sha256"),
                (plan_entry["source_tree_sha256"], context["source_tree_sha256"], "source_tree_sha256"),
            ):
                if actual != expected:
                    reasons.append(label)
        if reasons:
            mismatches[root_id] = reasons
    return mismatches


def collect_attempts(run_dirs: list[Path]) -> list[dict[str, Any]]:
    attempts = []
    for run_order, run_dir_arg in enumerate(run_dirs):
        run_dir = run_dir_arg.resolve(strict=True)
        roots_dir = run_dir / "roots"
        if not roots_dir.is_dir():
            raise ValueError(f"run directory has no roots/: {run_dir}")
        for run_json in sorted(roots_dir.glob("*/preflight/run.json")):
            root = run_json.parents[1].name
            batch_dir = run_json.parents[3]
            host_path = run_json.parent / "output/host-result.json"
            result_path = run_json.parent / "output/result.json"
            attempts.append({
                "run_order": run_order,
                "run_dir": str(run_dir),
                "root_id_from_path": root,
                "run_json_path": run_json,
                "run_json": json.loads(run_json.read_text(encoding="utf-8")),
                "batch_dir": batch_dir,
                "batch_manifest_path": batch_dir / "batch-manifest.json",
                "batch_manifest": json.loads((batch_dir / "batch-manifest.json").read_text(encoding="utf-8")) if (batch_dir / "batch-manifest.json").is_file() else None,
                "host_result_path": host_path,
                "host_result": json.loads(host_path.read_text(encoding="utf-8")) if host_path.is_file() else None,
                "result_path": result_path,
                "has_container_result": result_path.is_file(),
            })
    return attempts


def execution_identity(entry: dict[str, Any]) -> dict[str, Any]:
    settings = normalize_compiler_settings(entry.get("compiler_settings"))
    args = entry.get("compiler_args")
    if args is None:
        args = solc_args_for_settings(entry.get("compiler_settings"))
    return {
        key: entry.get(key) for key in (
            "sample_id", "root_id", "entrypoint", "entrypoint_sha256",
            "source_tree_sha256", "compiler_version", "compiler_sha256", "remappings",
        )
    } | {"compiler_settings": settings, "compiler_args": args}


def source_plan_for_attempt(attempt: dict[str, Any], latest_plan_path: Path, expected_digest: str) -> tuple[dict[str, Any] | None, str | None, str | None]:
    """Load the exact plan named by the run manifest and validate it with load_plan."""
    candidates: set[Path] = set()
    run_dir = Path(attempt["run_dir"])
    batch_manifest = attempt.get("batch_manifest") or {}
    declared = batch_manifest.get("plan_path")
    if isinstance(declared, str):
        candidates.add((Path(attempt["batch_dir"]) / declared).resolve())
        candidates.add(Path(declared).resolve())
    for parent in (run_dir, Path(attempt["batch_dir"]), Path(latest_plan_path).resolve().parent):
        candidates.update(parent.glob("plan*.json"))
    candidates.add(Path(latest_plan_path).resolve())
    for candidate in sorted(candidates):
        try:
            if not candidate.is_file() or sha256(candidate) != expected_digest:
                continue
            _, _, entries = load_plan(candidate)
            found = next((entry for entry in entries if entry["root_id"] == attempt["root_id_from_path"]), None)
            if found is not None:
                return found, expected_digest, str(candidate.resolve())
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None, None, None


def expected_preflight_settings(manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        "backend": "codex-cli", "model": "gpt-6-luna", "reasoning_effort": "high",
        "request_timeout_seconds": manifest.get("request_timeout_seconds"),
        "wall_timeout_seconds": manifest.get("wall_timeout_seconds"),
        "max_requests": 0, "sdk_max_retries": 0, "temperature": None, "top_p": None,
        "request_budget_unit": "Codex CLI tasks; internal retries unobservable",
    }


def identity_mismatches(attempt: dict[str, Any], plan_entry: dict[str, Any], source_plan_entry: dict[str, Any] | None, source_plan_digest: str | None) -> list[str]:
    record = attempt["run_json"]
    reasons = []
    if attempt["root_id_from_path"] != plan_entry["root_id"]:
        reasons.append("root_directory_id")
    manifest = attempt["batch_manifest"]
    if manifest is None:
        return reasons + ["missing_batch_manifest"]
    if record.get("mode") != "preflight" or manifest.get("mode") != "preflight":
        reasons.append("mode_not_preflight")
    if manifest.get("image") != IMAGE:
        reasons.append("unexpected_image_name")
    image_id = manifest.get("image_id")
    if image_id != EXPECTED_IMAGE_ID:
        reasons.append("invalid_or_unexpected_image_id")
    if source_plan_entry is None or source_plan_digest is None:
        reasons.append("source_plan_snapshot_unverified")
    elif manifest.get("plan_sha256") != source_plan_digest:
        reasons.append("batch_plan_sha256")
    else:
        try:
            if canonical(execution_identity(source_plan_entry)) != canonical(execution_identity(plan_entry)):
                reasons.append("source_plan_execution_identity_differs_from_latest")
        except (TypeError, ValueError, KeyError) as error:
            reasons.append(f"invalid_source_plan_entry:{type(error).__name__}")
    if record.get("sample_id") != plan_entry["sample_id"]:
        reasons.append("sample_id")
    if record.get("root_id") != plan_entry["root_id"]:
        reasons.append("root_id")
    record_entry = source_plan_entry or plan_entry
    exact_fields = (
        ("entrypoint", "entrypoint"),
        ("entrypoint_sha256", "entrypoint_sha256"),
        ("source_tree_sha256", "source_tree_sha256"),
        ("compiler_version", "compiler_version"),
        ("compiler_sha256", "compiler_sha256"),
        ("remappings", "remappings"),
    )
    for run_key, plan_key in exact_fields:
        if record.get(run_key) != record_entry.get(plan_key):
            reasons.append(run_key)
    try:
        run_settings = normalize_compiler_settings(record.get("compiler_settings"))
        plan_settings = normalize_compiler_settings(record_entry.get("compiler_settings"))
        if run_settings != plan_settings:
            reasons.append("normalized_compiler_settings")
    except (TypeError, ValueError) as error:
        reasons.append(f"invalid_compiler_settings:{type(error).__name__}")
    expected_args = record_entry.get("compiler_args")
    if expected_args is None:
        expected_args = solc_args_for_settings(record_entry.get("compiler_settings"))
    if record.get("compiler_args") != expected_args:
        reasons.append("compiler_args")
    runtime_settings = record.get("settings")
    if not isinstance(runtime_settings, dict) or canonical(runtime_settings) != canonical(expected_preflight_settings(manifest)):
        reasons.append("preflight_runtime_settings")
    result = attempt["host_result"]
    if result is not None:
        if result.get("mode", "preflight") != "preflight":
            reasons.append("host_result_mode")
        verified_id = result.get("verified_image_id")
        if verified_id is not None and verified_id != image_id:
            reasons.append("host_result_image_id")
        if result.get("model_requests_attempted", 0) != 0 or result.get("calls", []):
            reasons.append("preflight_made_model_calls")
    return reasons


def summarize(plan_path: Path, run_dirs: list[Path], index_path: Path) -> dict[str, Any]:
    plan, bundle, entries = load_plan(plan_path)
    plan_digest = sha256(plan_path)
    index_rows, case_roots, case_paths = load_index(index_path)
    index_mismatches = validate_plan_index(entries, index_rows)
    plan_by_root = {row["root_id"]: row for row in entries}
    raw_attempts = collect_attempts(run_dirs)
    attempts_by_root: dict[str, list[dict[str, Any]]] = {root: [] for root in plan_by_root}
    attempt_summaries = []
    for attempt in raw_attempts:
        root = attempt["root_id_from_path"]
        plan_entry = plan_by_root.get(root)
        if plan_entry is None:
            attempt_summaries.append({"run_dir": attempt["run_dir"], "root_id": root, "status": "rejected", "mismatches": ["root_not_in_latest_plan"]})
            continue
        source_entry, source_digest, source_path = source_plan_for_attempt(attempt, plan_path, str((attempt["batch_manifest"] or {}).get("plan_sha256", "")))
        mismatches = identity_mismatches(attempt, plan_entry, source_entry, source_digest)
        host = attempt["host_result"]
        if host is None:
            state = "provisional" if not mismatches else "rejected"
            summary = {"run_dir": attempt["run_dir"], "root_id": root, "sample_id": plan_entry["sample_id"], "state": state,
                       "mismatches": mismatches, "host_result_pending": True}
        elif mismatches:
            summary = {"run_dir": attempt["run_dir"], "root_id": root, "sample_id": plan_entry["sample_id"], "state": "rejected",
                       "mismatches": mismatches, "host_result_status": host.get("status")}
        else:
            summary = {"run_dir": attempt["run_dir"], "root_id": root, "sample_id": plan_entry["sample_id"], "state": "matching",
                       "mismatches": [], "host_result_status": host.get("status"), "candidate_contracts": host.get("candidate_contracts"),
                       "analyzed_contracts": host.get("analyzed_contracts"), "failure_class": classify_failure(host) if host.get("status") not in {"preflight_ready", "preflight_no_model_candidates"} else None,
                       "error_type": host.get("error_type"), "has_container_result": attempt["has_container_result"],
                       "run_json": str(attempt["run_json_path"]), "host_result": str(attempt["host_result_path"]),
                       "source_plan_sha256": source_digest, "source_plan_path": source_path,
                       "latest_plan_sha256": plan_digest, "cross_plan_reuse": source_digest != plan_digest}
        attempt_summaries.append(summary)
        if summary["state"] in {"matching", "provisional"}:
            attempts_by_root[root].append((attempt["run_order"], attempt, summary))

    roots = []
    for root_id, entry in plan_by_root.items():
        candidates = attempts_by_root[root_id]
        completed = [item for item in candidates if item[2]["state"] == "matching"]
        provisional = [item for item in candidates if item[2]["state"] == "provisional"]
        chosen = completed[-1] if completed else provisional[-1] if provisional else None
        if chosen is None:
            roots.append({"root_id": root_id, "sample_id": entry["sample_id"], "state": "no_matching_artifact", "candidate_contracts": None,
                          "failure_class": None, "selected_run": None})
            continue
        _, attempt, artifact = chosen
        if artifact["state"] == "provisional":
            state, failure_class, count = "provisional", None, None
        else:
            status = artifact["host_result_status"]
            if status == "preflight_ready":
                state, failure_class = "ready", None
            elif status == "preflight_no_model_candidates":
                state, failure_class = "no_candidate", None
            else:
                state, failure_class = "failure", artifact["failure_class"]
            count = artifact.get("candidate_contracts") if state in {"ready", "no_candidate"} else None
        roots.append({"root_id": root_id, "sample_id": entry["sample_id"], "state": state,
                      "candidate_contracts": count, "failure_class": failure_class,
                      "selected_run": attempt["run_dir"], "selected_artifact": artifact})

    roots_by_case: dict[str, list[dict[str, Any]]] = {}
    for root in roots:
        index_context = index_rows.get(root["root_id"])
        case_id = host_case_id(index_context["registered_path_host_only"]) if index_context else "<unmapped>"
        roots_by_case.setdefault(case_id, []).append(root)
    case_summaries = []
    for case_id, members in sorted(roots_by_case.items()):
        states = [m["state"] for m in members]
        if all(s in {"ready", "no_candidate"} for s in states):
            case_state = "complete"
        elif states and all(s == "failure" for s in states):
            case_state = "failure"
        else:
            case_state = "partial"
        c = sum(m["candidate_contracts"] or 0 for m in members if m["state"] in {"ready", "no_candidate"})
        case_summaries.append({"case_id": case_id, "registered_path_host_only": case_paths.get(case_id), "root_count": len(members),
                               "root_states": states, "case_state": case_state, "candidate_contracts_C": c,
                               "preflight_task_cap_upper_bound_2C": 2 * c})

    completed_count = sum(root["state"] in {"ready", "no_candidate", "failure"} for root in roots)
    provisional_count = sum(root["state"] == "provisional" for root in roots)
    total_candidates = sum(root["candidate_contracts"] or 0 for root in roots)
    full_index_match = not index_mismatches and len(entries) == len(index_rows)
    formal_complete = full_index_match and len(entries) == 173 and completed_count == 173 and provisional_count == 0
    return {
        "schema_version": 1,
        "purpose": "Host-only read-only preflight summary; case/source mappings must never enter detector inputs.",
        "interpretation": "Compile/static-analysis failures and timeouts are operational outcomes, never false negatives.",
        "plan": {"path": str(plan_path), "sha256": plan_digest, "entry_count": len(entries), "bundle_root": str(bundle)},
        "index": {"path": str(index_path), "sha256": file_hash(index_path), "root_count": len(index_rows), "case_count": len(case_roots), "plan_index_mismatches": index_mismatches},
        "run_priority": [str(path) for path in run_dirs],
        "summary": {
            "roots_total": len(entries), "roots_matching_completed_artifact": completed_count,
            "roots_provisional_running": provisional_count, "roots_no_candidate_artifact": sum(r["state"] == "no_candidate" and r.get("selected_run") is not None for r in roots),
            "roots_without_matching_artifact": sum(r.get("selected_run") is None for r in roots),
            "root_ready": sum(r["state"] == "ready" for r in roots), "root_no_candidate": sum(r["state"] == "no_candidate" for r in roots),
            "root_failure": sum(r["state"] == "failure" for r in roots), "root_failure_classes": _count(root["failure_class"] for root in roots if root["state"] == "failure"),
            "cases_total": len(case_summaries), "cases_complete": sum(c["case_state"] == "complete" for c in case_summaries),
            "cases_partial": sum(c["case_state"] == "partial" for c in case_summaries), "cases_failure": sum(c["case_state"] == "failure" for c in case_summaries),
            "candidate_contracts_C": total_candidates, "preflight_task_cap_upper_bound_2C": 2 * total_candidates,
            "formal_full_173_summary": formal_complete,
            "provisional_summary": not formal_complete,
        },
        "root_results": roots,
        "case_results_host_only": case_summaries,
        "attempts_all_including_mismatches": attempt_summaries,
    }


def _count(values):
    counts: dict[str, int] = {}
    for value in values:
        counts[str(value)] = counts.get(str(value), 0) + 1
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--runs", required=True, type=Path, nargs="+")
    parser.add_argument("--index", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite output: {args.output}")
    report = summarize(args.plan, args.runs, args.index)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
