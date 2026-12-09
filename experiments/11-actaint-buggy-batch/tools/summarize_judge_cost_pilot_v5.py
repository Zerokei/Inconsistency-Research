"""Summarize the ten-case Judge pilot with v3 compatibility and completeness checks.

This v4 is a narrow schema adapter over the frozen v3 cost logic. It never runs
a model and does not modify pilot inputs. Normal-workflow estimates use only
the runner's effective-stage map; actual spend scans both parent and recovery
trees and deduplicates copied metadata by byte hash.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


class SummaryError(ValueError):
    pass


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SummaryError(f"Cannot read JSON: {path}") from exc


def ref(path: Path, root: Path) -> dict[str, Any]:
    return {"path": path.resolve().relative_to(root.resolve()).as_posix(),
            "sha256": sha256(path), "bytes": path.stat().st_size}


def check_ref(path: Path, row: dict[str, Any]) -> None:
    if not path.is_file() or sha256(path) != row.get("sha256") or path.stat().st_size != row.get("bytes"):
        raise SummaryError(f"Referenced effective-stage artifact changed: {path}")


def _int(value: Any) -> int | None:
    return value if type(value) is int and value >= 0 else None


def usage_of(meta: dict[str, Any], pricing: dict[str, Any]) -> dict[str, Any]:
    usage = meta.get("usage")
    if not isinstance(usage, dict):
        return {"complete": False, "input_tokens": None, "cached_input_tokens": None,
                "output_tokens": None, "total_tokens": None, "credits_standard_equivalent": None}
    inp = _int(usage.get("input_tokens", usage.get("prompt_tokens")))
    out = _int(usage.get("output_tokens", usage.get("completion_tokens")))
    detail = usage.get("input_tokens_details")
    cached_raw = usage.get("cached_input_tokens")
    if cached_raw is None and isinstance(detail, dict):
        cached_raw = detail.get("cached_tokens")
    cached = _int(cached_raw)
    complete = inp is not None and out is not None and cached is not None and cached <= inp
    rates = pricing["credits_per_million"]
    credits = (((inp - cached) * rates["uncached_input_tokens"]
                + cached * rates["cached_input_tokens"]
                + out * rates["output_tokens"]) / 1_000_000) if complete else None
    return {"complete": complete, "input_tokens": inp, "cached_input_tokens": cached,
            "uncached_input_tokens": inp - cached if inp is not None and cached is not None and cached <= inp else None,
            "output_tokens": out, "total_tokens": inp + out if inp is not None and out is not None else None,
            "credits_standard_equivalent": credits}


def normalize_selection(selection: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, int]]]:
    sample = selection.get("sample")
    weights = (selection.get("selection") or {}).get("weights")
    if not isinstance(sample, list) or not isinstance(weights, dict):
        raise SummaryError("Expected frozen selection.sample and selection.weights")
    selected = {}
    for row in sample:
        sid = row.get("sample_id")
        if not isinstance(sid, str) or sid in selected:
            raise SummaryError("Invalid or duplicate sample_id in selection")
        selected[sid] = row
    strata = {}
    for name, row in weights.items():
        N, n = row.get("population_n"), row.get("sample_n")
        if type(N) is not int or type(n) is not int or N < n or n < 0:
            raise SummaryError(f"Invalid N_h/n_h for stratum {name}")
        strata[name] = {"N_h": N, "n_h": n}
    for name, s in strata.items():
        actual = sum(1 for row in selected.values() if row.get("stratum") == name)
        if actual != s["n_h"]:
            raise SummaryError(f"Selection n_h mismatch for {name}: {actual} != {s['n_h']}")
    if len(selected) != 10 or sum(s["N_h"] for s in strata.values()) != 120:
        raise SummaryError("This v2 pilot report requires the frozen 10-of-120 selection")
    return selected, strata


def _stage_rows(map_doc: dict[str, Any]) -> list[dict[str, Any]]:
    """Accept effective map v2 as a list or stage_key map; support legacy stage dict safely."""
    effective = map_doc.get("effective")
    if isinstance(effective, list):
        rows = effective
    elif isinstance(effective, dict):
        rows = list(effective.values())
    else:
        raise SummaryError("stage-effective-map.json lacks effective stage list/map")
    normalized = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or row.get("status") != "completed":
            raise SummaryError("Effective stage entries must be completed objects")
        key = row.get("stage_key")
        stage = row.get("stage")
        if not isinstance(key, str) or not isinstance(stage, str):
            raise SummaryError("Effective entry lacks stage_key/stage")
        if key in seen:
            raise SummaryError(f"Duplicate effective stage key: {key}")
        seen.add(key)
        normalized.append(row)
    return normalized


def _meta_refs(stage_row: dict[str, Any]) -> list[dict[str, Any]]:
    artifacts = stage_row.get("raw_artifacts")
    if not isinstance(artifacts, list):
        raise SummaryError("Effective stage has no raw_artifacts list")
    return [row for row in artifacts if isinstance(row, dict) and str(row.get("path", "")).endswith(".cli-meta.json")]


EXPECTED_REVIEW_SHA256 = "956e39fedf9ab9d69614647b8bc3aad01aa5a8b933cbe08e0e156142e1f953dc"
COMPAT_PROTOCOL = "actaint-screen-compat-recovery-v1"
COMPAT_ROLES = {"meta", "reply", "final", "audit", "events", "catalog", "workspace_manifest",
                "job", "prompt", "system", "review"}
COMPAT_RUNTIME_HASHES = {"runtime_tree_sha256", "protocol_sha256", "prompt_sha256",
                         "reader_sha256", "schema_sha256", "transport_v3_source_sha256"}

COMPAT_ARTIFACT_PATHS = {
    "meta": "attempts/attempt-002/calls/0001.cli-meta.json",
    "reply": "attempts/attempt-002/calls/0001.codex-reply.json",
    "final": "attempts/attempt-002/calls/0001.cli-final.txt",
    "audit": "attempts/attempt-002/calls/0001.source-reads.jsonl",
    "events": "attempts/attempt-002/calls/0001.cli-events.jsonl",
    "catalog": "attempts/attempt-002/source-workspace/catalog.json",
    "workspace_manifest": "attempts/attempt-002/source-workspace/manifest.json",
    "job": "attempts/attempt-002/calls/0001.codex-job.json",
    "prompt": "attempts/attempt-002/calls/0001.cli-prompt.txt",
    "system": "attempts/attempt-002/calls/0001.cli-system.txt",
    "stage": "attempts/attempt-002/calls/0001.stage.json",
    "review": "compatibility-recoveries/screen-recovery-review.json",
}


def _resolve_case_artifact(case_dir: Path, row: dict[str, Any]) -> Path:
    rel = Path(row.get("path", ""))
    if rel.is_absolute() or ".." in rel.parts or not row.get("path"):
        raise SummaryError("Compatibility evidence path is unsafe")
    path = (case_dir / rel).resolve()
    try:
        path.relative_to(case_dir.resolve())
    except ValueError as exc:
        raise SummaryError("Compatibility evidence escaped case directory") from exc
    if not path.is_file() or sha256(path) != row.get("sha256") \
            or ("bytes" in row and path.stat().st_size != row.get("bytes")):
        raise SummaryError(f"Compatibility evidence changed: {path}")
    return path


def _verify_compatibility_runtime(run_dir: Path, hashes: dict[str, Any]) -> dict[str, Any]:
    """Bind attested hashes to the exact runtime files checked by runner v3."""
    if not isinstance(hashes, dict) or not COMPAT_RUNTIME_HASHES.issubset(hashes):
        raise SummaryError("Compatibility runtime/schema hash binding is incomplete")
    if any(not isinstance(hashes[key], str) or len(hashes[key]) != 64 for key in COMPAT_RUNTIME_HASHES):
        raise SummaryError("Compatibility runtime/schema hashes must be SHA-256 strings")
    overlay = load_json(run_dir / "runtime-overlay.json")
    alias = overlay.get("compatibility_transport_alias")
    if not isinstance(alias, dict):
        raise SummaryError("Runtime overlay lacks the v3 compatibility transport alias")
    runtime_paths = {
        "protocol_sha256": run_dir / "runtime/11-actaint-buggy-batch/evaluation/protocol-screen-local-read-v3.json",
        "prompt_sha256": run_dir / "runtime/11-actaint-buggy-batch/evaluation/prompts/screen-local-read-v3.txt",
        "reader_sha256": run_dir / "runtime/11-actaint-buggy-batch/tools/judge_local_read_v3.py",
        "schema_sha256": run_dir / "runtime/10-actaint-baseline/evaluation/schemas-v9/screen.json",
        "transport_v3_source_sha256": run_dir / "runtime/11-actaint-buggy-batch/tools/judge_codex_transport_v2.py",
    }
    if hashes.get("runtime_tree_sha256") != overlay.get("runtime_sha256") \
            or hashes.get("runtime_tree_sha256") != alias.get("adapted_runtime_sha256"):
        raise SummaryError("Compatibility runtime tree differs from the runner-verified overlay")
    if alias.get("source_sha256") != hashes.get("transport_v3_source_sha256"):
        raise SummaryError("Compatibility transport source hash differs from the wrapper attestation")
    for key, path in runtime_paths.items():
        if not path.is_file() or sha256(path) != hashes[key]:
            raise SummaryError(f"Compatibility runtime file hash mismatch: {path}")
    return {key: hashes[key] for key in sorted(COMPAT_RUNTIME_HASHES)}


def _compatibility_lineage(run_dir: Path, attestation_path: Path) -> dict[str, Any] | None:
    """Resolve nested v3 origin lineage without changing the normal cost parent."""
    lineage_path = run_dir / "v3-wrapper-lineage.json"
    wrapper_plan_path = run_dir / "v3-wrapper-plan.json"
    if not lineage_path.exists() and not wrapper_plan_path.exists():
        return None
    if not lineage_path.is_file() or not wrapper_plan_path.is_file():
        raise SummaryError("v3 compatibility lineage is incomplete")
    lineage = load_json(lineage_path)
    wrapper_plan = load_json(wrapper_plan_path)
    protocol = "actaint-judge-pilot-v3-compat-resume"
    wrapper_sha = sha256(wrapper_plan_path)
    inherited_sha = sha256(run_dir / "plan.snapshot.json")
    rel_attestation = attestation_path.resolve().relative_to(run_dir.resolve()).as_posix()
    wrapper_att = wrapper_plan.get("compatibility_attestation")
    if wrapper_plan.get("protocol_id") != protocol or lineage.get("protocol_id") != protocol \
            or lineage.get("outer_wrapper_plan_sha256") != wrapper_sha \
            or lineage.get("effective_inherited_plan_sha256") != inherited_sha \
            or wrapper_plan.get("effective_inherited_plan_sha256") != inherited_sha \
            or wrapper_plan.get("inherited_plan", {}).get("sha256") != inherited_sha:
        raise SummaryError("v3 compatibility outer-plan lineage hash validation failed")
    if not isinstance(wrapper_att, dict) or wrapper_att.get("path") != rel_attestation \
            or wrapper_att.get("sha256") != sha256(attestation_path) \
            or lineage.get("compatibility_attestation") != rel_attestation \
            or lineage.get("compatibility_attestation_sha256") != sha256(attestation_path):
        raise SummaryError("v3 wrapper lineage does not bind the exact compatibility attestation")
    parent_run = wrapper_plan.get("parent_run", {}).get("parent_run")
    if not isinstance(parent_run, str) or lineage.get("parent_run") != parent_run:
        raise SummaryError("v3 compatibility origin run differs from immutable wrapper plan")
    if wrapper_plan.get("parent_run", {}).get("inherited_plan_sha256") != inherited_sha:
        raise SummaryError("v3 wrapper parent does not bind its inherited inner plan")
    return {"origin_run_id": Path(parent_run).name, "inherited_plan_sha256": inherited_sha,
            "outer_wrapper_plan_sha256": wrapper_sha,
            "effective_inherited_plan_sha256": inherited_sha,
            "compatibility_attestation_path": rel_attestation,
            "compatibility_attestation_sha256": sha256(attestation_path)}


def _verify_compatibility_recovery(case_dir: Path, sid: str, stage: str, stage_key: str,
                                   stage_row: dict[str, Any], meta_path: Path, meta: dict[str, Any],
                                   parent_run_id: str, inherited_plan_sha256: str) -> dict[str, Any] | None:
    recovery = stage_row.get("compatibility_recovery")
    if recovery is None:
        if meta.get("status") not in {"completed", "success"}:
            raise SummaryError(f"Failed raw CLI task lacks validated compatibility recovery: {meta_path}")
        return None
    if not isinstance(recovery, dict) or recovery.get("protocol_id") != COMPAT_PROTOCOL:
        raise SummaryError("Unsupported compatibility recovery reference")
    attestation_path = _resolve_case_artifact(case_dir, recovery)
    attestation = load_json(attestation_path)
    if recovery.get("sha256") != sha256(attestation_path) or attestation.get("schema_version") != 1 \
            or attestation.get("protocol_id") != COMPAT_PROTOCOL \
            or attestation.get("status") != "validated_compatibility_recovery":
        raise SummaryError("Compatibility recovery attestation schema/status/hash mismatch")
    for key, expected in (("sample_id", sid), ("stage", stage), ("stage_key", stage_key)):
        if attestation.get(key) != expected:
            raise SummaryError(f"Compatibility recovery identity mismatch: {key}")
    if attestation.get("payload_sha256") != stage_row.get("payload_sha256"):
        raise SummaryError("Compatibility recovery payload hash differs from effective stage")
    lineage = _compatibility_lineage(case_dir.parent.parent, attestation_path)
    expected_origin = lineage["origin_run_id"] if lineage else parent_run_id
    expected_plan_sha = lineage["inherited_plan_sha256"] if lineage else inherited_plan_sha256
    if attestation.get("origin_run_id") != expected_origin \
            or attestation.get("inherited_plan_sha256") != expected_plan_sha:
        raise SummaryError("Compatibility recovery origin-run/plan binding mismatch")
    if attestation.get("raw_transport_status_preserved") != "mcp_tool_failed" \
            or attestation.get("recovery_does_not_claim_tool_calls_succeeded") is not True:
        raise SummaryError("Compatibility recovery must preserve failed transport semantics")
    if meta.get("status") != "failed" or meta.get("error_category") != "mcp_tool_failed":
        raise SummaryError("Compatibility recovery must retain the raw failed MCP transport status")
    artifacts = attestation.get("artifacts")
    if not isinstance(artifacts, dict) or not COMPAT_ROLES.issubset(artifacts):
        raise SummaryError("Compatibility recovery is missing required artifact roles")
    verified = {}
    for role in COMPAT_ROLES:
        row = artifacts.get(role)
        if not isinstance(row, dict):
            raise SummaryError(f"Missing compatibility artifact role: {role}")
        if row.get("path") != COMPAT_ARTIFACT_PATHS[role]:
            raise SummaryError(f"Compatibility artifact is not from the fixed attempt-002 call: {role}")
        path = _resolve_case_artifact(case_dir, row)
        verified[role] = {"path": row["path"], "sha256": row["sha256"], "bytes": row["bytes"]}
    if artifacts["meta"]["sha256"] != sha256(meta_path) \
            or Path(artifacts["meta"]["path"]).as_posix() != meta_path.relative_to(case_dir).as_posix() \
            or artifacts["review"]["sha256"] != EXPECTED_REVIEW_SHA256:
        raise SummaryError("Compatibility attestation does not bind the raw CLI meta and approved review")
    validation = attestation.get("validation")
    if not isinstance(validation, dict) or validation.get("validator") != "actaint-screen-local-read-v3.validate_read_screening" \
            or validation.get("passed") is not True or validation.get("successful_read_lines", 0) <= 0 \
            or validation.get("decision") not in {"apparently_valid", "apparently_invalid", "unresolved"} \
            or validation.get("nonrecoverable_errors") != [] or validation.get("final_citation_count", 0) <= 0:
        raise SummaryError("Compatibility validator evidence is incomplete or failed")
    failed_tools = validation.get("failed_tools")
    if not isinstance(failed_tools, list) or len(failed_tools) != 2 \
            or any(not isinstance(row, dict) or row.get("error_code") != "invalid_params" for row in failed_tools):
        raise SummaryError("Compatibility recovery includes errors beyond the two schema-level invalid_params calls")
    if attestation.get("usage") != meta.get("usage"):
        raise SummaryError("Compatibility recovery usage differs from immutable raw CLI metadata")
    runtime = _verify_compatibility_runtime(case_dir.parent.parent, attestation.get("runtime_hashes"))
    return {"path": attestation_path.relative_to(case_dir).as_posix(), "sha256": sha256(attestation_path),
            "bytes": attestation_path.stat().st_size, "protocol_id": COMPAT_PROTOCOL,
            "review_sha256": artifacts["review"]["sha256"], "artifacts": verified,
            "runtime_hashes": runtime, "validation": validation,
            "nested_v3_lineage": lineage}


def _source_path(run: Path, sample_id: str, artifact: dict[str, Any]) -> Path:
    # Runner stage maps are per-case relative and must stay inside cases/<sample>.
    rel = Path(artifact["path"])
    if rel.is_absolute() or ".." in rel.parts:
        raise SummaryError("Unsafe raw artifact path in effective map")
    case_dir = (run / "cases" / sample_id).resolve()
    path = (case_dir / rel).resolve()
    try:
        path.relative_to(case_dir)
    except ValueError as exc:
        raise SummaryError("Effective raw artifact escaped case directory") from exc
    check_ref(path, artifact)
    return path


def _summarize_calls(calls: list[dict[str, Any]]) -> dict[str, Any]:
    sums = {k: 0 for k in ("input_tokens", "cached_input_tokens", "output_tokens", "total_tokens")}
    credits = 0.0
    missing = 0
    for call in calls:
        u = call["usage"]
        if not u["complete"]:
            missing += 1
            continue
        for k in sums:
            sums[k] += u[k]
        credits += u["credits_standard_equivalent"]
    return {**sums, "credits_standard_equivalent": credits if missing == 0 else None,
            "usage_unknown_calls": missing, "usage_complete": missing == 0,
            "cli_started_calls": sum(call["cli_process_started"] is True for call in calls)}


def _estimate(cases: list[dict[str, Any]], strata: dict[str, dict[str, int]], metric: str) -> dict[str, Any]:
    by_case = {row["sample_id"]: row for row in cases}
    full = remaining = 0.0
    details = []
    complete = True
    for name, design in strata.items():
        members = [row for row in cases if row["stratum"] == name]
        N, n = design["N_h"], design["n_h"]
        if len(members) != n or any(
                row.get("case_status") not in {"completed", "completed_zero_task_no_report"}
                or row["normal_workflow"].get("usage_complete") is not True for row in members):
            complete = False
            details.append({"stratum": name, "N_h": N, "n_h": n, "status": "incomplete_observation",
                            "estimated_total": None, "estimated_remaining": None})
            continue
        observations = [row["normal_workflow"][metric] for row in members]
        mean = sum(observations) / n if n else 0.0
        est, rem = N * mean, (N - n) * mean
        full += est
        remaining += rem
        details.append({"stratum": name, "N_h": N, "n_h": n, "weight_N_over_n": (N / n if n else None),
                        "sample_values": observations, "sample_mean": mean,
                        "estimated_total": est, "estimated_remaining": rem,
                        "status": "complete"})
    return {"metric": metric,
            "status": "design_weighted_point_estimate_no_CI" if complete else "incomplete_no_total_estimate",
            "estimated_total": full if complete else None,
            "estimated_remaining_110": remaining if complete else None,
            "confidence_interval": None,
            "interval_note": "不报告精确置信区间：每层仅2–3个样本，无法支持可信的窄区间。",
            "strata": details}


def _screen_estimate(screen_calls: list[dict[str, Any]], stage_estimate: dict[str, Any] | None) -> dict[str, Any]:
    if not screen_calls or stage_estimate is None:
        return {"status": "not_estimable_no_valid_screen_observed", "valid_sample_calls": len(screen_calls),
                "estimated_total": None, "estimated_remaining_110": None,
                "note": "只有有效screen样本且样本评估完成时才估计；失效screen仅计入实际支出。"}
    return {"status": stage_estimate["status"], "valid_sample_calls": len(screen_calls),
            "estimated_total": stage_estimate["estimated_total"],
            "estimated_remaining_110": stage_estimate["estimated_remaining_110"],
            "note": "screen估计沿用该阶段完整样本校验；未完成案例不按零成本处理。"}


def summarize(run: Path, selection_path: Path, plan_path: Path, pricing_path: Path) -> dict[str, Any]:
    run = run.resolve(strict=True)
    selection_path = selection_path.resolve(strict=True)
    plan_path = plan_path.resolve(strict=True)
    pricing_path = pricing_path.resolve(strict=True)
    plan, selection, pricing = load_json(plan_path), load_json(selection_path), load_json(pricing_path)
    parent = Path(plan["parent_run"]["path"]).resolve(strict=True)
    selection_manifest = plan.get("selection_manifest")
    if isinstance(selection_manifest, dict):
        bound_selection = Path(selection_manifest.get("path", ""))
        if not bound_selection.is_absolute() or bound_selection.resolve() != selection_path \
                or sha256(selection_path) != selection_manifest.get("sha256"):
            raise SummaryError("Selection artifact differs from the hash-bound recovery plan")
    if plan.get("protocol_id") != "actaint-judge-pilot-v2":
        raise SummaryError("Plan protocol is not v2")
    selected, strata = normalize_selection(selection)
    parent_progress_path = parent / "progress.json"
    if not parent_progress_path.is_file() or sha256(parent_progress_path) != plan["parent_run"].get("progress_sha256"):
        raise SummaryError("Parent stopped-run progress differs from recovery plan binding")
    progress = load_json(run / "progress.json")
    if progress.get("plan_sha256") != sha256(plan_path):
        # runner may bind plan snapshot semantics; permit only a hash matching its snapshot
        if not (run / "plan.snapshot.json").is_file() or load_json(run / "plan.snapshot.json") != plan:
            raise SummaryError("Run progress is not bound to supplied plan")
    queue_rows = {row["sample_id"]: row for row in progress.get("queue", [])}
    if set(queue_rows) != set(selected):
        raise SummaryError("Run queue does not match frozen ten-case sample")
    invalidations = {(row["sample_id"], row["stage_key"]) for row in plan["recovery"]["invalidations"]}
    case_rows = []
    all_effective_calls = []
    for sid, sample in selected.items():
        case_dir = run / "cases" / sid
        queue = queue_rows[sid]
        status = queue.get("status")
        if status not in {"completed", "completed_zero_task_no_report"}:
            case_rows.append({"sample_id": sid, "case_id": sample["case_id"], "stratum": sample["stratum"],
                              "case_status": status, "normal_workflow": {"usage_complete": False,
                              "reason": "case did not complete"}, "effective_stages": []})
            continue
        map_path = case_dir / "stage-effective-map.json"
        if status == "completed_zero_task_no_report" and not map_path.is_file():
            zero = {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0,
                    "total_tokens": 0, "credits_standard_equivalent": 0.0,
                    "usage_unknown_calls": 0, "usage_complete": True, "cli_started_calls": 0,
                    "effective_stage_keys": []}
            case_rows.append({"sample_id": sid, "case_id": sample["case_id"], "stratum": sample["stratum"],
                              "case_status": status, "normal_workflow": zero, "stage_usage": {}, "effective_stages": [],
                              "stage_effective_map_artifact": None,
                              "zero_cost_basis": "runner terminal status completed_zero_task_no_report"})
            continue
        if not map_path.is_file():
            raise SummaryError(f"Missing effective-stage map for completed case {sid}")
        expected_map_sha = queue.get("stage_effective_map_sha256")
        if not isinstance(expected_map_sha, str) or sha256(map_path) != expected_map_sha:
            raise SummaryError(f"Effective-stage map differs from queue hash binding: {sid}")
        map_doc = load_json(map_path)
        if map_doc.get("sample_id") != sid or map_doc.get("new_run_id") is None:
            raise SummaryError(f"Effective-stage map identity mismatch for {sid}")
        entries = _stage_rows(map_doc)
        effective_calls = []
        effective_keys = set()
        for row in entries:
            key = row["stage_key"]
            if (sid, key) in invalidations and row.get("provenance", {}).get("source") != "new":
                raise SummaryError(f"Invalidated parent stage is still effective: {sid}/{key}")
            raw_refs = row.get("raw_artifacts")
            refs = _meta_refs(row)
            if not isinstance(raw_refs, list) or len(refs) != 1:
                raise SummaryError(f"Each effective stage must reference artifacts and exactly one CLI meta: {sid}/{key}")
            verified_artifacts = []
            artifact_sources = set()
            meta_path = None
            for raw_ref in raw_refs:
                if not isinstance(raw_ref, dict) or not isinstance(raw_ref.get("path"), str):
                    raise SummaryError(f"Malformed effective artifact reference: {sid}/{key}")
                artifact_path = _source_path(run, sid, raw_ref)
                parent_rel = Path("parent-run-snapshot") / "cases" / sid / raw_ref["path"]
                parent_copy = (run / parent_rel).resolve()
                is_parent = parent_copy.is_file() and sha256(parent_copy) == raw_ref["sha256"] \
                    and parent_copy.stat().st_size == raw_ref["bytes"]
                expected_source = "parent" if is_parent else "new"
                provenance = raw_ref.get("provenance")
                if not isinstance(provenance, dict) or provenance.get("source") != expected_source:
                    raise SummaryError(f"Artifact provenance disagrees with parent snapshot: {artifact_path}")
                expected_parent_path = parent_rel.as_posix() if is_parent else None
                artifact_sources.add(expected_source)
                verified_artifacts.append({**ref(artifact_path, run), "provenance": provenance,
                                           "parent_snapshot_path": expected_parent_path})
                if artifact_path.name.endswith(".cli-meta.json"):
                    meta_path = artifact_path
            if meta_path is None:
                raise SummaryError(f"No CLI metadata in effective stage: {sid}/{key}")
            meta = load_json(meta_path)
            if meta.get("stage") != row["stage"] or meta.get("cli_process_started") is not True:
                raise SummaryError(f"Effective stage metadata identity/start mismatch: {meta_path}")
            compatibility = _verify_compatibility_recovery(case_dir, sid, row["stage"], key, row, meta_path, meta,
                map_doc.get("parent_run_id"), plan["parent_run"].get("plan_sha256"))
            entry_provenance = row.get("provenance")
            expected_entry_source = "parent" if artifact_sources == {"parent"} else "new"
            if not isinstance(entry_provenance, dict) or entry_provenance.get("source") != expected_entry_source:
                raise SummaryError(f"Effective entry provenance disagrees with its artifacts: {meta_path}")
            artifact = {**ref(meta_path, run), "run_provenance": entry_provenance,
                        "artifacts": verified_artifacts, "stage_key": key, "stage": row["stage"]}
            call = {"sample_id": sid, "stage": row["stage"], "stage_key": key,
                    "cli_process_started": True, "usage": usage_of(meta, pricing),
                    "meta_artifact": artifact, "status": meta.get("status"),
                    "compatibility_recovery": compatibility}
            effective_calls.append(call)
            all_effective_calls.append(call)
            effective_keys.add(key)
        normal = _summarize_calls(effective_calls)
        normal["usage_complete"] = normal["usage_complete"] and status == "completed" or (
            status == "completed_zero_task_no_report" and not effective_calls)
        normal["effective_stage_keys"] = sorted(effective_keys)
        stage_usage = {stage: _summarize_calls([call for call in effective_calls if call["stage"] == stage])
                       for stage in sorted({call["stage"] for call in effective_calls})}
        case_rows.append({"sample_id": sid, "case_id": sample["case_id"], "stratum": sample["stratum"],
                          "case_status": status, "normal_workflow": normal, "stage_usage": stage_usage,
                          "effective_stages": effective_calls,
                          "stage_effective_map_artifact": ref(map_path, run)})

    # Count actual started work in both runs. Parent metadata and copied child
    # metadata may be byte-identical; hash dedup prevents double counting.
    actual_by_identity: dict[tuple[str, str, str], dict[str, Any]] = {}
    for run_id, root in (("parent", parent), ("recovery", run)):
        cases_root = root / "cases"
        for meta_path in sorted(cases_root.rglob("*.cli-meta.json")):
            digest = sha256(meta_path)
            meta = load_json(meta_path)
            if meta.get("cli_process_started") is not True:
                continue
            sample_id = meta_path.relative_to(cases_root).parts[0]
            relative_call = meta_path.relative_to(cases_root).as_posix()
            identity = (sample_id, relative_call, digest)
            if identity in actual_by_identity:
                actual_by_identity[identity]["duplicate_copies"].append({"run_id": run_id, **ref(meta_path, root)})
                continue
            actual_by_identity[identity] = {"run_id": run_id, "sample_id": sample_id,
                "relative_call": relative_call, "stage": meta.get("stage"), "status": meta.get("status"),
                "cli_process_started": True, "usage": usage_of(meta, pricing),
                "meta_artifact": ref(meta_path, root), "duplicate_copies": []}
    actual_calls = list(actual_by_identity.values())
    actual = _summarize_calls(actual_calls)
    # Unknown parent task is specifically part of the sealed v1 allowance. It
    # remains an unknown started task; never convert it to zero spend.
    actual["known_tokens"] = actual["total_tokens"]
    actual["unknown_started_tasks"] = [c["meta_artifact"] for c in actual_calls if not c["usage"]["complete"]]
    actual["known_credits_standard_equivalent"] = sum(
        c["usage"]["credits_standard_equivalent"] or 0.0 for c in actual_calls if c["usage"]["complete"])
    actual["exact_total_cost_available"] = not actual["unknown_started_tasks"]

    estimates = {}
    for metric in ("input_tokens", "cached_input_tokens", "output_tokens", "total_tokens", "credits_standard_equivalent"):
        estimates[metric] = _estimate(case_rows, strata, metric)
    observed_stages = sorted({call["stage"] for call in all_effective_calls})
    stage_estimates = {}
    for stage in observed_stages:
        stage_cases = []
        for case in case_rows:
            row = dict(case)
            zero = {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0,
                    "total_tokens": 0, "credits_standard_equivalent": 0.0, "usage_complete": True}
            row["normal_workflow"] = case.get("stage_usage", {}).get(stage, zero)
            stage_cases.append(row)
        stage_estimates[stage] = {metric: _estimate(stage_cases, strata, metric)
                                  for metric in ("input_tokens", "cached_input_tokens", "output_tokens",
                                                 "total_tokens", "credits_standard_equivalent")}
    estimates["by_stage"] = stage_estimates
    screen_calls = [c for c in all_effective_calls if c["stage"] == "screen"]
    estimates["screen_stage"] = _screen_estimate(
        screen_calls, stage_estimates.get("screen", {}).get("total_tokens"))
    return {
        "schema_version": 1, "protocol_id": "actaint-judge-cost-pilot-v5-summary",
        "generated_from": {"run": str(run), "plan": ref(plan_path, plan_path.parent),
            "selection": ref(selection_path, selection_path.parent), "pricing": ref(pricing_path, pricing_path.parent),
            "parent_progress": ref(parent / "progress.json", parent),
            "new_progress": ref(run / "progress.json", run),
            "parent_binding": {key: plan["parent_run"].get(key) for key in
                ("plan_sha256", "progress_sha256", "execution_code_seal_sha256", "stopped_run_seal")},
            "parent_unknown_usage_waiver": plan["parent_run"].get("waiver")},
        "design": {"population_n": 120, "sample_n": 10, "remaining_n": 110,
                   "strata": strata, "selection_protocol": selection.get("protocol_id"),
                   "estimate_note": "各层按N_h/n_h加权；该10案仅作成本试估，层内n=2或3，不报告精确置信区间。"},
        "effective_workflow": {"completed_cases": sum(c["case_status"] in {"completed", "completed_zero_task_no_report"} for c in case_rows),
            "usage_complete_cases": sum(c["normal_workflow"].get("usage_complete") is True for c in case_rows),
            "cases": case_rows,
            "observed": _summarize_calls(all_effective_calls),
            "estimates": estimates},
        "actual_spend_parent_plus_recovery": {**actual,
            "started_calls": len(actual_calls), "deduplication": "by SHA-256 of cli-meta; copied parent artifacts counted once",
            "calls": actual_calls,
            "unknown_usage_note": "已启动但没有完整usage的任务保留为unknown，不按0成本处理；known credits为可观测已知部分。"},
        "method_limits": ["标准等价credits不是Codex订阅实际扣减或API账单。",
            "实际总支出因unknown started task不可精确给出。",
            "仅effective-stage map中的有效流程用于正常成本估计；失败尝试和被替换阶段只计入actual spend。",
            "没有有效screen观察时不推算screen均值或全量screen成本。"]}


def render_text(report: dict[str, Any]) -> str:
    wf = report["effective_workflow"]
    actual = report["actual_spend_parent_plus_recovery"]
    lines = ["ACTaint Judge 成本试点 v5", "", f"有效完成案例：{wf['completed_cases']}/10；usage完整：{wf['usage_complete_cases']}/10",
             f"有效流程观察：{wf['observed']['input_tokens']} input、{wf['observed']['cached_input_tokens']} cached-input、{wf['observed']['output_tokens']} output、{wf['observed']['total_tokens']} total tokens",
             f"有效流程Standard等价credits：{wf['observed']['credits_standard_equivalent']}", "", "分层估计（N_h/n_h加权；不提供小样本精确置信区间）："]
    for metric in ("input_tokens", "cached_input_tokens", "output_tokens", "total_tokens", "credits_standard_equivalent"):
        row = wf["estimates"][metric]
        if row["estimated_total"] is None:
            lines.append(f"- {metric}: 尚未完成，暂不估算")
        else:
            lines.append(f"- {metric}: 全120={row['estimated_total']}; 剩余110={row['estimated_remaining_110']}")
    screen = wf["estimates"]["screen_stage"]
    if screen["estimated_total"] is None:
        lines.append("- screen阶段: 尚未完成，暂不估算")
    else:
        lines.append(f"- screen阶段: 全120={screen['estimated_total']}; 剩余110={screen['estimated_remaining_110']}")
    lines += ["", f"父批次+补跑实际已启动CLI任务：{actual['started_calls']}",
              f"可观测tokens：{actual['known_tokens']}；unknown任务：{len(actual['unknown_started_tasks'])}",
              f"已知Standard等价credits：{actual['known_credits_standard_equivalent']}; 精确总费用可得={actual['exact_total_cost_available']}",
              "注意：unknown不是0；credits仅为Standard等价值，非实际订阅扣额；无有效screen观测时不推算screen全量成本。"]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--selection", type=Path, required=True)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--pricing", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    report = summarize(args.run, args.selection, args.plan, args.pricing)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.output.with_suffix(".txt").write_text(render_text(report), encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
