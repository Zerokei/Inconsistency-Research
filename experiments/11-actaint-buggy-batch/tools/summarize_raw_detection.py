"""Build a host-only, label-blind inventory of ACTaint detection artifacts."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

EXPERIMENT = Path(__file__).resolve().parents[1]
REPOSITORY = EXPERIMENT.parents[1]
SUCCESS = {"completed", "skipped_completed"}
NO_CANDIDATES = {"completed_without_model_calls", "preflight_no_model_candidates"}
PENDING = {"running", "preflight_ready", "pending", "not_started"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> dict[str, Any] | list[Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def safe_ref(path: Path) -> dict[str, Any]:
    resolved = path.resolve()
    try:
        normalized = resolved.relative_to(REPOSITORY).as_posix()
    except ValueError:
        normalized = str(resolved)
    result = {"path": normalized, "exists": path.is_file()}
    if path.is_file():
        result["sha256"] = sha256(path)
        result["bytes"] = path.stat().st_size
    return result


def status_class(status: str | None) -> str:
    if status in SUCCESS:
        return "success"
    if status in NO_CANDIDATES:
        return "no_candidates"
    if status in PENDING or status is None:
        return "pending"
    return "failure"


def summarize(plan_path: Path, index_path: Path, source_map_path: Path, run_path: Path) -> dict[str, Any]:
    plan = load_json(plan_path)
    index = load_json(index_path)
    source_map = load_json(source_map_path)
    batch_manifest = load_json(run_path / "batch-manifest.json")
    batch_result = load_json(run_path / "batch-result.json")
    if not all(isinstance(item, dict) for item in (plan, index, source_map, batch_manifest, batch_result)):
        raise ValueError("Plan, index, source-map, batch-manifest, and batch-result must be readable JSON objects")
    plan_digest = sha256(plan_path)
    if batch_manifest.get("mode") != "detect" or batch_manifest.get("plan_sha256") != plan_digest:
        raise ValueError("Run manifest does not identify the exact supplied detection plan")
    if batch_result.get("plan_sha256") != plan_digest:
        raise ValueError("Run result does not identify the exact supplied detection plan")
    if batch_result.get("run_id") != batch_manifest.get("run_id"):
        raise ValueError("Run identifier differs between manifest and result")

    index_doc = index
    index_rows = {row["neutral_key"]: row for row in index_doc.get("contexts", [])}
    source_cases = {
        case["opaque_alias"]: case
        for case in source_map.get("cases", [])
        if case.get("input_status") == "included" and isinstance(case.get("opaque_alias"), str)
    }
    plan_entries = plan.get("entries", [])
    entries_by_root = {entry["root_id"]: entry for entry in plan_entries}
    if len(entries_by_root) != len(plan_entries):
        raise ValueError("Plan has duplicate root_id entries")
    by_sample: dict[str, dict[str, Any]] = {}
    for sample, case in source_cases.items():
        by_sample[sample] = case
    for entry in plan_entries:
        idx = index_rows.get(entry["root_id"])
        if idx is None or idx.get("sample_id") != entry["sample_id"]:
            raise ValueError(f"Plan/index identity mismatch for {entry['root_id']}")
        if entry["sample_id"] not in by_sample:
            raise ValueError(f"Plan sample missing from included host source map: {entry['sample_id']}")

    batch_entries = {item["root_id"]: item for item in batch_result.get("entries", []) if isinstance(item, dict) and item.get("root_id")}
    root_results = []
    by_case: dict[str, list[dict[str, Any]]] = {}
    for root_id, plan_entry in entries_by_root.items():
        record = batch_entries.get(root_id, {})
        sample_id = plan_entry["sample_id"]
        case = by_sample[sample_id]
        case_id = case["case_id"]
        root_dir = run_path / "roots" / root_id
        detect_dir = root_dir / "detect"
        preflight_out = root_dir / "preflight" / "output"
        detect_out = detect_dir / "output"
        detect_result_path = detect_out / "result.json"
        preflight_result_path = preflight_out / "result.json"
        detect_result = load_json(detect_result_path)
        preflight_result = load_json(preflight_result_path)
        host_result = load_json(detect_out / "host-result.json")
        effective_status = record.get("status")
        if effective_status in {None, "running"} and isinstance(host_result, dict):
            effective_status = host_result.get("status", effective_status)
        category = status_class(effective_status)

        calls_dir = detect_out / "calls"
        cli_meta_paths = sorted(calls_dir.glob("*.cli-meta.json")) if calls_dir.is_dir() else []
        meta_paths = sorted(calls_dir.glob("*.meta.json")) if calls_dir.is_dir() else []
        usage = Counter()
        call_records = []
        meta_numbers = set()
        for meta_path in meta_paths:
            meta = load_json(meta_path)
            if not isinstance(meta, dict):
                continue
            number = meta.get("number")
            if number is not None:
                meta_numbers.add(str(number).zfill(4))
            call_usage = meta.get("usage") if isinstance(meta.get("usage"), dict) else {}
            prompt_tokens = call_usage.get("prompt_tokens")
            completion_tokens = call_usage.get("completion_tokens")
            total_tokens = call_usage.get("total_tokens")
            if isinstance(prompt_tokens, int):
                usage["prompt_tokens"] += prompt_tokens
            if isinstance(completion_tokens, int):
                usage["completion_tokens"] += completion_tokens
            if isinstance(total_tokens, int):
                usage["total_tokens"] += total_tokens
            stem = meta_path.name.removesuffix(".meta.json")
            call_records.append({
                "number": number, "contract": meta.get("contract"), "stage": meta.get("stage"),
                "status": meta.get("status"), "backend": meta.get("backend"),
                "usage": call_usage, "seconds": meta.get("seconds"),
                "artifacts": {suffix: safe_ref(calls_dir / f"{stem}.{suffix}") for suffix in (
                    "meta.json", "cli-meta.json", "request.json", "response.json", "codex-reply.json", "cli-final.txt"
                ) if (calls_dir / f"{stem}.{suffix}").is_file()},
            })
        task_numbers = {path.name.split(".", 1)[0] for path in cli_meta_paths}
        reports = []
        if preflight_out.is_dir():
            reports.extend(safe_ref(path) for path in sorted(preflight_out.glob("candidate-*.sink.messages.json")))
        for result_doc, source, phase in ((preflight_result, preflight_result_path, "preflight"), (detect_result, detect_result_path, "detect")):
            if isinstance(result_doc, dict):
                for contract in result_doc.get("contracts", []):
                    if not isinstance(contract, dict):
                        continue
                    # Keep contract rows separated by root and original report location;
                    # same-named declarations from different source units are not merged.
                    refs = []
                    for key in ("sink_prompt", "static_rules"):
                        value = contract.get(key)
                        if isinstance(value, str) and key == "sink_prompt":
                            candidate = (preflight_out if phase == "preflight" else detect_out) / value
                            refs.append(safe_ref(candidate))
                    tx_reports = contract.get("tx_origin_reports")
                    if isinstance(tx_reports, list):
                        for tx_report in tx_reports:
                            if isinstance(tx_report, dict):
                                ref = tx_report.get("path") or tx_report.get("report")
                                if isinstance(ref, str):
                                    refs.append(safe_ref((preflight_out if phase == "preflight" else detect_out) / ref))
                    reports.extend(refs)

        contract_rows = []
        for phase, result_doc in (("preflight", preflight_result), ("detect", detect_result)):
            if isinstance(result_doc, dict):
                phase_ref = safe_ref(preflight_result_path if phase == "preflight" else detect_result_path)
                for ordinal, contract in enumerate(result_doc.get("contracts", [])):
                    if isinstance(contract, dict):
                        contract_rows.append({
                            "phase": phase, "ordinal_in_phase_result": ordinal,
                            "contract": contract.get("contract"), "source_mapping": contract.get("source_mapping"),
                            "critical_variables": contract.get("critical_variables", []),
                            "tx_origin_reports": contract.get("tx_origin_reports", []),
                            "sink_prompt": contract.get("sink_prompt"), "static_rules_present": bool(contract.get("static_rules")),
                            "result_artifact": phase_ref,
                        })
        root_row = {
            "case_id": case_id, "sample_id": sample_id, "root_id": root_id,
            "entrypoint": plan_entry["entrypoint"], "entrypoint_sha256": plan_entry["entrypoint_sha256"],
            "status": effective_status or "not_started", "status_class": category,
            "preflight_status": record.get("preflight_status"),
            "candidate_contracts": record.get("candidate_contracts"),
            "analyzed_contracts": record.get("analyzed_contracts"),
            "model_tasks_used_batch_record": record.get("model_tasks_used"),
            "actual_cli_task_artifact_count": len(cli_meta_paths),
            "cli_task_count_matches_batch_record": (record.get("model_tasks_used") == len(cli_meta_paths)) if isinstance(record.get("model_tasks_used"), int) else None,
            "token_usage": dict(usage),
            "token_usage_complete_for_observed_cli_tasks": task_numbers <= meta_numbers,
            "calls": call_records,
            "contracts_by_root_and_result_source": contract_rows,
            "raw_report_references": reports,
            "artifacts": {
                "preflight_run": safe_ref(root_dir / "preflight" / "run.json"),
                "preflight_result": safe_ref(preflight_result_path),
                "preflight_host_result": safe_ref(preflight_out / "host-result.json"),
                "detect_run": safe_ref(detect_dir / "run.json"),
                "detect_result": safe_ref(detect_result_path),
                "detect_host_result": safe_ref(detect_out / "host-result.json"),
            },
        }
        root_results.append(root_row)
        by_case.setdefault(case_id, []).append(root_row)

    case_results = []
    for case_id, roots in sorted(by_case.items()):
        classes = [root["status_class"] for root in roots]
        case_status = "complete" if all(item in {"success", "no_candidates"} for item in classes) else "failed" if all(item == "failure" for item in classes) else "partial"
        case_results.append({
            "case_id": case_id, "sample_id": roots[0]["sample_id"], "root_count": len(roots),
            "root_status_counts": dict(Counter(classes)), "case_status": case_status,
            "cli_tasks": sum(root["actual_cli_task_artifact_count"] for root in roots),
            "token_usage": dict(sum((Counter(root["token_usage"]) for root in roots), Counter())),
            "roots": roots,
        })
    counts = Counter(root["status_class"] for root in root_results)
    terminal = batch_result.get("status") != "running"
    output = {
        "schema_version": 1,
        "purpose": "Host-only raw detection artifact inventory. No ground truth, labels, descriptions, or fixed sources are read; no TP/FP/FN judgments are made.",
        "run": {"run_id": batch_manifest.get("run_id"), "status": batch_result.get("status"), "terminal": terminal, "path": safe_ref(run_path)["path"],
                "batch_manifest_sha256": sha256(run_path / "batch-manifest.json"), "batch_result_sha256": sha256(run_path / "batch-result.json")},
        "inputs": {"plan": safe_ref(plan_path), "index": safe_ref(index_path), "source_map": safe_ref(source_map_path),
                   "plan_sha256": plan_digest, "root_count": len(plan_entries), "mapped_case_count": len(by_case)},
        "summary": {"roots_total": len(root_results), "root_status_counts": dict(counts),
                    "cases_total": len(case_results), "cases_complete": sum(c["case_status"] == "complete" for c in case_results),
                    "cases_partial": sum(c["case_status"] == "partial" for c in case_results),
                    "cases_failed": sum(c["case_status"] == "failed" for c in case_results),
                    "actual_cli_tasks": sum(r["actual_cli_task_artifact_count"] for r in root_results),
                    "model_token_usage": dict(sum((Counter(r["token_usage"]) for r in root_results), Counter())),
                    "terminal": terminal,
                    "provisional": not terminal,
                    "all_planned_roots_have_terminal_status": counts.get("pending", 0) == 0},
        "case_results_host_only": case_results,
    }
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--source-map", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite existing summary: {args.output}")
    result = summarize(args.plan.resolve(), args.index.resolve(), args.source_map.resolve(), args.run.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
