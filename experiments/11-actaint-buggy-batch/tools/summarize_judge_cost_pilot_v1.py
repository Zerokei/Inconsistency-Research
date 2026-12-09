"""Summarize observed Judge pilot tokens and design-weighted cost estimates."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

PRICING_SOURCE = "https://learn.chatgpt.com/docs/pricing"
PRICING_QUERIED = "2026-10-30"
DEFAULT_RATES = {
    "schema_version": 1,
    "model": "GPT-6 Astra Standard-equivalent",
    "unit": "credits per 1,000,000 tokens",
    "input": 250,
    "cached_input": 25,
    "output": 1250,
    "formula": "(uncached_input_tokens * input + cached_input_tokens * cached_input + output_tokens * output) / 1,000,000",
    "cached_input_is_subset_of_input": True,
    "source_url": PRICING_SOURCE,
    "queried_at": PRICING_QUERIED,
    "scope_note": "Standard-equivalent credits only; not actual subscription quota deductions or API invoice cost.",
}
STAGES = ("normalize", "match", "match_lenient", "align", "screen", "unknown")
METRIC_NAMES = (
    "input_tokens", "cached_input_tokens", "uncached_input_tokens",
    "output_tokens", "total_tokens", "standard_equivalent_credits",
)


class PilotSummaryError(ValueError):
    """Input artifacts do not support a defensible pilot summary."""


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verify_integration_audit(audit_path: Path | None, pilot_root: Path) -> dict[str, Any] | None:
    if audit_path is None:
        return None
    audit_path = audit_path.resolve(strict=True)
    audit = read_json(audit_path)
    if not isinstance(audit, dict) or audit.get("schema_version") != 1 \
            or audit.get("status") != "stopped_integration_failure":
        raise PilotSummaryError("Unsupported integration audit status/schema")
    audit_run = Path(audit.get("run_path", ""))
    if not audit_run.is_absolute():
        audit_run = Path.cwd() / audit_run
    if audit_run.resolve() != pilot_root.resolve():
        raise PilotSummaryError("Integration audit is bound to a different pilot run")
    evidence = audit.get("evidence")
    if not isinstance(evidence, list) or not evidence:
        raise PilotSummaryError("Integration audit must bind raw evidence artifacts")
    verified = []
    for row in evidence:
        if not isinstance(row, dict) or not isinstance(row.get("path"), str):
            raise PilotSummaryError("Malformed integration audit evidence reference")
        path = Path(row["path"])
        if not path.is_absolute():
            path = Path.cwd() / path
        if not path.is_file() or sha256_file(path) != row.get("sha256") \
                or path.stat().st_size != row.get("bytes"):
            raise PilotSummaryError(f"Integration audit evidence changed: {path}")
        verified.append({"path": row["path"], "sha256": row["sha256"], "bytes": row["bytes"]})
    return {"path": audit_path.as_posix(), "sha256": sha256_file(audit_path),
            "bytes": audit_path.stat().st_size, "status": audit["status"],
            "affected_screen_sample_id": audit.get("affected_screen_sample_id"),
            "evidence": verified}


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PilotSummaryError(f"Cannot read JSON artifact: {path}") from exc


def artifact_ref(path: Path, base: Path) -> dict[str, Any]:
    return {"path": path.resolve().relative_to(base.resolve()).as_posix(),
            "sha256": sha256_file(path), "bytes": path.stat().st_size}


def _first(d: dict[str, Any], names: tuple[str, ...], default=None):
    for name in names:
        if name in d:
            return d[name]
    return default


def _selection(selection: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], int]:
    """Return case metadata, normalized strata, and declared population size."""
    # The selector's frozen v1 artifact nests the design under `selection`,
    # the sampled rows under `sample`, and population counts under `frame`.
    design = selection.get("selection") if isinstance(selection.get("selection"), dict) else selection
    cases_raw = selection.get("cases", selection.get("sample", design.get("cases", [])))
    if isinstance(cases_raw, dict):
        case_rows = [{"case_id": key, **(value if isinstance(value, dict) else {})}
                     for key, value in cases_raw.items()]
    elif isinstance(cases_raw, list):
        case_rows = cases_raw
    else:
        raise PilotSummaryError("selection.cases must be an array or object")
    case_meta: dict[str, dict[str, Any]] = {}
    for row in case_rows:
        if not isinstance(row, dict):
            raise PilotSummaryError("selection.cases entries must be objects")
        actual_case_id = row.get("case_id") or row.get("id")
        case_id = row.get("sample_id") or actual_case_id
        if not isinstance(case_id, str) or not case_id or case_id in case_meta:
            raise PilotSummaryError("Selected case IDs must be non-empty and unique")
        case_meta[case_id] = {**row, "case_id": case_id, "actual_case_id": actual_case_id}

    raw_strata = selection.get("strata", design.get("strata", design.get("weights")))
    if raw_strata is None and isinstance(design.get("weights"), dict):
        raw_strata = design["weights"]
    if isinstance(raw_strata, dict):
        strata_rows = [{"stratum_id": key, **(value if isinstance(value, dict) else {})}
                       for key, value in raw_strata.items()]
    elif isinstance(raw_strata, list):
        strata_rows = raw_strata
    else:
        raise PilotSummaryError("selection.strata must be an array or object")
    strata: dict[str, dict[str, Any]] = {}
    for row in strata_rows:
        if not isinstance(row, dict):
            raise PilotSummaryError("Stratum entries must be objects")
        name = row.get("stratum_id") or row.get("id") or row.get("name")
        N = _first(row, ("N_h", "population_n", "population_size", "population_size_n", "N"))
        if N is None:
            N = row.get("population_n")
        if not isinstance(name, str) or not name or name in strata or type(N) is not int or N < 0:
            raise PilotSummaryError("Each stratum needs a unique name and nonnegative N_h")
        stratum = dict(row)
        stratum["stratum_id"] = name
        stratum["N_h"] = N
        ids = _first(row, ("sampled_case_ids", "case_ids", "selected_case_ids"), [])
        if not ids and isinstance(cases_raw, list):
            ids = [case.get("sample_id") or case.get("case_id") or case.get("id") for case in cases_raw
                   if isinstance(case, dict) and (case.get("stratum_id") or case.get("stratum")) == name]
        if ids is not None:
            if not isinstance(ids, list) or any(not isinstance(item, str) for item in ids):
                raise PilotSummaryError(f"Invalid selected case list for stratum {name}")
            for case_id in ids:
                metadata = case_meta.setdefault(case_id, {"case_id": case_id})
                existing = metadata.get("stratum_id") or metadata.get("stratum") or metadata.get("stratum_name")
                if existing and existing != name:
                    raise PilotSummaryError(f"Case assigned to multiple strata: {case_id}")
                metadata["stratum_id"] = name
        strata[name] = stratum
    for case_id, row in case_meta.items():
        name = row.get("stratum_id") or row.get("stratum") or row.get("stratum_name")
        if not isinstance(name, str) or name not in strata:
            raise PilotSummaryError(f"Selected case lacks a declared stratum: {case_id}")
        row["stratum_id"] = name
    for name, row in strata.items():
        selected = [case_id for case_id, meta in case_meta.items() if meta["stratum_id"] == name]
        declared_n = _first(row, ("n_h", "sample_n", "sample_size"))
        if declared_n is None:
            declared_n = row.get("sample_n")
        if declared_n is not None and (type(declared_n) is not int or declared_n != len(selected)):
            raise PilotSummaryError(f"n_h does not match selected cases in stratum {name}")
        row["n_h"] = len(selected)
        row["sampled_case_ids"] = selected
        if row["n_h"] > row["N_h"]:
            raise PilotSummaryError(f"Sample exceeds population in stratum {name}")
        declared_weight = row.get("weight")
        if declared_weight is not None and row["n_h"] and not math.isclose(
                float(declared_weight), row["N_h"] / row["n_h"], rel_tol=1e-9):
            raise PilotSummaryError(f"Declared expansion weight is not N_h/n_h for {name}")
    frame = selection.get("frame") if isinstance(selection.get("frame"), dict) else {}
    population = _first(selection, ("population_n", "population_size", "N"),
                        _first(frame, ("case_count", "population_n", "population_size"),
                               sum(x["N_h"] for x in strata.values())))
    if type(population) is not int or population != sum(x["N_h"] for x in strata.values()):
        raise PilotSummaryError("Population size must equal the sum of stratum N_h")
    if not case_meta:
        raise PilotSummaryError("Selection contains no selected cases")
    return case_meta, strata, population


def _find_case_dirs(pilot_root: Path, selected_ids: set[str]) -> dict[str, Path]:
    direct: dict[str, Path] = {}
    cases_root = pilot_root / "cases"
    if cases_root.is_dir():
        for child in cases_root.iterdir():
            if not child.is_dir():
                continue
            # Current runner uses sample_id directories and nested attempt/calls.
            if child.name in selected_ids and (child / "attempts").is_dir():
                direct[child.name] = child
    roots = [cases_root] if cases_root.is_dir() else [pilot_root]
    for root in roots:
        for result_path in root.rglob("result.json"):
            case_dir = result_path.parent
            result = read_json(result_path)
            manifest_path = case_dir / "manifest.json"
            manifest = read_json(manifest_path) if manifest_path.is_file() else {}
            case_id = result.get("case_id") or manifest.get("case_id") or case_dir.name
            if case_id in selected_ids and case_id not in direct:
                direct[case_id] = case_dir
    return direct


def _token(value: Any) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _usage(meta: dict[str, Any], rates: dict[str, Any]) -> dict[str, Any]:
    usage = meta.get("usage")
    if not isinstance(usage, dict):
        return {"available": False, "input_tokens": None, "cached_input_tokens": None,
                "output_tokens": None, "reasoning_output_tokens": None,
                "token_counts_complete": False, "cache_count_complete": False,
                "credits_low": 0.0, "credits_high": None, "credits_exact": None}
    inp = _token(_first(usage, ("input_tokens", "prompt_tokens")))
    out = _token(_first(usage, ("output_tokens", "completion_tokens")))
    cache_value = _first(usage, ("cached_input_tokens",), None)
    if cache_value is None and isinstance(usage.get("input_tokens_details"), dict):
        cache_value = usage["input_tokens_details"].get("cached_tokens")
    cache_present = cache_value is not None
    cached = _token(cache_value) if cache_present else None
    reasoning = _token(usage.get("reasoning_output_tokens"))
    valid_cache = not cache_present or cached is not None
    if cached is not None and inp is not None and cached > inp:
        valid_cache = False
    complete = inp is not None and out is not None and valid_cache
    if cached is None:
        low_input_cost = (inp or 0) * rates["cached_input"] / 1_000_000
        high_input_cost = (inp * rates["input"] / 1_000_000) if inp is not None else None
        exact_input_cost = None
        uncached = None
    else:
        low_input_cost = high_input_cost = (
            ((inp - cached) * rates["input"] + cached * rates["cached_input"]) / 1_000_000
        ) if inp is not None and valid_cache else (0.0, None)
        if isinstance(low_input_cost, tuple):
            low_input_cost, high_input_cost = low_input_cost
        exact_input_cost = low_input_cost if inp is not None and valid_cache else None
        uncached = inp - cached if inp is not None and valid_cache else None
    out_cost = (out or 0) * rates["output"] / 1_000_000
    credits_high = (high_input_cost + out_cost) if high_input_cost is not None and out is not None else None
    credits_low = low_input_cost + out_cost
    credits_exact = (exact_input_cost + out_cost) if exact_input_cost is not None and out is not None else None
    return {"available": complete, "token_counts_complete": inp is not None and out is not None,
            "cache_count_complete": cached is not None,
            "input_tokens": inp, "cached_input_tokens": cached,
            "uncached_input_tokens": uncached, "output_tokens": out,
            "total_tokens": inp + out if inp is not None and out is not None else None,
            "reasoning_output_tokens": reasoning,
            "credits_low": credits_low, "credits_high": credits_high,
            "credits_exact": credits_exact,
            "cached_input_is_subset": True}


def _counter() -> dict[str, Any]:
    return {"dispatch_attempts": 0, "cli_started": 0, "cli_started_unknown": 0,
            "usage_known_calls": 0, "usage_unknown_calls": 0,
            "cache_unknown_calls": 0,
            "integration_failure_calls": 0,
            "input_tokens_known": 0, "cached_input_tokens_known": 0,
            "output_tokens_known": 0, "reasoning_output_tokens_known": 0,
            "credits_low": 0.0, "credits_high": 0.0, "credits_high_unknown": False,
            "credits_exact": 0.0, "credits_exact_known": True}


def _add_call(counter: dict[str, Any], call: dict[str, Any]) -> None:
    counter["dispatch_attempts"] += 1
    if call["cli_started"] is True:
        counter["cli_started"] += 1
    elif call["cli_started"] is None:
        counter["cli_started_unknown"] += 1
    usage = call["usage"]
    if not usage["token_counts_complete"]:
        if call["cli_started"] is not False:
            counter["usage_unknown_calls"] += 1
    else:
        counter["usage_known_calls"] += 1
    if call["cli_started"] is not False and usage["credits_high"] is None:
        counter["credits_high_unknown"] = True
    if call["cli_started"] is not False and usage["credits_exact"] is None:
        counter["credits_exact_known"] = False
    if usage.get("cached_input_tokens") is None and call["cli_started"] is not False:
        counter["cache_unknown_calls"] += 1
    for source, target in (("input_tokens", "input_tokens_known"),
                           ("cached_input_tokens", "cached_input_tokens_known"),
                           ("output_tokens", "output_tokens_known"),
                           ("reasoning_output_tokens", "reasoning_output_tokens_known")):
        if usage.get(source) is not None:
            counter[target] += usage[source]
    counter["credits_low"] += usage["credits_low"]
    if usage["credits_high"] is None:
        if call["cli_started"] is not False:
            counter["credits_high_unknown"] = True
    else:
        counter["credits_high"] += usage["credits_high"]
    if usage["credits_exact"] is not None:
        counter["credits_exact"] += usage["credits_exact"]


def _case_metric(case: dict[str, Any], metric: str) -> tuple[float | None, bool]:
    stages = case["stages"]
    metric_map = {
        "input_tokens": "input_tokens_known",
        "cached_input_tokens": "cached_input_tokens_known",
        "output_tokens": "output_tokens_known",
        "reasoning_output_tokens": "reasoning_output_tokens_known",
        "credits_low": "credits_low",
        "credits_high": "credits_high",
    }
    if metric in metric_map:
        value = sum(row["observed"][metric_map[metric]] for row in stages.values())
        if metric in {"input_tokens", "output_tokens", "total_tokens", "reasoning_output_tokens"}:
            complete = all(row["input_output_usage_complete"] for row in stages.values())
        elif metric == "cached_input_tokens":
            complete = all(row["cached_usage_complete"] for row in stages.values())
        else:
            complete = all(row["credits_range_complete"] for row in stages.values())
        complete = complete and case.get("case_status") == "completed"
        if metric == "credits_high" and any(row["observed"]["credits_high_unknown"] for row in stages.values()):
            return None, False
        return value, complete
    if metric == "credits_exact":
        if case.get("case_status") != "completed" or not all(row["credits_exact_complete"] for row in stages.values()):
            return None, False
        return sum(row["observed"]["credits_exact"] for row in stages.values()), True
    if metric == "cli_tasks_started":
        value = sum(row["observed"]["cli_started"] for row in stages.values())
        complete = (case.get("case_status") == "completed" and
                    all(row["observed"]["cli_started_unknown"] == 0 for row in stages.values()))
        return value, complete
    if metric == "screen_cli_started":
        row = stages["screen"]
        valid_calls = row["observed"]["cli_started"] - row["observed"]["integration_failure_calls"]
        return valid_calls, (case.get("case_status") == "completed" and
                                                   row["observed"]["cli_started_unknown"] == 0)
    if metric == "total_tokens":
        input_tokens, input_complete = _case_metric(case, "input_tokens")
        output_tokens, output_complete = _case_metric(case, "output_tokens")
        return input_tokens + output_tokens, input_complete and output_complete
    if metric == "uncached_input_tokens":
        input_tokens, input_complete = _case_metric(case, "input_tokens")
        cached, cached_complete = _case_metric(case, "cached_input_tokens")
        if not input_complete or not cached_complete:
            return None, False
        return input_tokens - cached, True
    raise KeyError(metric)


def _estimate(cases: list[dict[str, Any]], strata: dict[str, dict[str, Any]],
              metric: str, *, screen_unobserved=False) -> dict[str, Any]:
    per_stratum = []
    point_total = 0.0
    remaining_total = 0.0
    lower_total = 0.0
    exact = True
    variance_total = 0.0
    variance_available = True
    any_samples = False
    for name, stratum in strata.items():
        members = [case for case in cases if case["stratum_id"] == name]
        N, n = stratum["N_h"], stratum["n_h"]
        if not n:
            per_stratum.append({"stratum_id": name, "N_h": N, "n_h": 0, "weight": None,
                                "estimate_status": "no_sample", "estimated_total": None,
                                "censored_observed_component_projection": None, "variance": None})
            exact = False
            variance_available = False
            continue
        any_samples = True
        values = [_case_metric(case, metric) for case in members]
        observed = [value for value, _ in values if value is not None]
        complete = all(ok and value is not None for value, ok in values)
        lower_sample_sum = sum(value or 0 for value, _ in values)
        lower = (N / n) * lower_sample_sum
        lower_total += lower
        point = None
        var = None
        se_total = None
        if complete:
            mean = sum(value for value, _ in values if value is not None) / n
            point = N * mean
            point_total += point
            remaining_total += (N - n) * mean
            if n == N:
                var = 0.0
            elif n >= 2:
                s2 = sum((value - mean) ** 2 for value, _ in values if value is not None) / (n - 1)
                var = N * N * (1 - n / N) * s2 / n if N else 0.0
            else:
                variance_available = False
            if var is not None:
                variance_total += var
        else:
            exact = False
            variance_available = False
        per_stratum.append({
            "stratum_id": name, "N_h": N, "n_h": n, "weight": N / n,
            "observed_sample_sum": lower_sample_sum,
            "observed_sample_mean": (lower_sample_sum / n if complete else None),
            "estimated_total": point, "censored_observed_component_projection": lower,
            "variance": var, "status": "complete" if complete else "censored_observed_components_only",
        })
    if screen_unobserved:
        exact = False
        variance_available = False
    if not any_samples:
        exact = False
    return {
        "metric": metric,
        "status": ("not_estimable_no_screen_observed" if screen_unobserved and metric == "screen_cli_started" else
                   ("complete_point_estimate" if exact else "censored_observed_components_only")),
        "estimated_total": point_total if exact else None,
        "censored_observed_component_projection": lower_total,
        "estimated_remaining_total": remaining_total if exact else None,
        "standard_error": math.sqrt(variance_total) if exact and variance_available else None,
        "approx_95_percent_interval": (
            [max(0.0, point_total - 1.96 * math.sqrt(variance_total)),
             point_total + 1.96 * math.sqrt(variance_total)]
            if exact and variance_available else None
        ),
        "variance_note": ("Empirical variance unavailable for at least one n_h=1 non-census stratum."
                          if not variance_available else
                          "Finite-population stratified variance estimate; normal interval is approximate."),
        "strata": per_stratum,
    }


def _stage_from_files(stage_doc: dict[str, Any] | None, meta: dict[str, Any] | None) -> str:
    name = (stage_doc or {}).get("stage") or (meta or {}).get("stage")
    return name if name in STAGES[:-1] else "unknown"


def _integration_outcome(stage: str, meta_path: Path | None, pilot_root: Path) -> dict[str, Any] | None:
    """Identify source-read integration failures without rewriting raw Judge outputs."""
    if stage != "screen" or meta_path is None:
        return None
    stem = meta_path.name.removesuffix(".cli-meta.json")
    parsed_path = meta_path.with_name(stem + ".parsed.json")
    reads_path = meta_path.with_name(stem + ".source-reads.jsonl")
    meta = read_json(meta_path)
    parsed = read_json(parsed_path) if parsed_path.is_file() else {}
    notices = meta.get("startup_notices") if isinstance(meta.get("startup_notices"), list) else []
    read_count = sum(bool(line.strip()) for line in reads_path.read_text(encoding="utf-8").splitlines()) \
        if reads_path.is_file() else 0
    reason = parsed.get("reason", "") if isinstance(parsed, dict) else ""
    failed = (meta.get("cli_process_started") is True and read_count == 0
              and parsed.get("decision") == "insufficient_evidence"
              and parsed.get("source_evidence") == []
              and (any("Code Mode is unavailable" in str(notice) for notice in notices)
                   or "code-mode host is disabled" in str(reason)))
    if not failed:
        return None
    events_path = meta_path.with_name(stem + ".cli-events.jsonl")
    return {
        "classification": "integration_failure",
        "reason": "Screening could not call the frozen source-reading capability; no source-read event or source evidence was recorded.",
        "observed_usage_still_counted": True,
        "artifacts": {
            "parsed": artifact_ref(parsed_path, pilot_root) if parsed_path.is_file() else None,
            "source_reads": artifact_ref(reads_path, pilot_root) if reads_path.is_file() else None,
            "events": artifact_ref(events_path, pilot_root) if events_path.is_file() else None,
        },
    }


def _reserved(stage_doc: dict[str, Any] | None, manifest: dict[str, Any], result: dict[str, Any]) -> int | None:
    if stage_doc:
        value = _first(stage_doc, ("reserved_cli_tasks", "cli_tasks_reserved", "reserved_tasks"))
        if type(value) is int and value >= 0:
            return value
    if manifest:
        value = _first(manifest, ("reserved_cli_tasks", "max_cli_tasks", "max_tasks"))
        if type(value) is int and value >= 0:
            return value
        settings = manifest.get("settings")
        if isinstance(settings, dict):
            value = _first(settings, ("max_requests", "max_tasks", "max_cli_tasks"))
            if type(value) is int and value >= 0:
                return value
    execution = result.get("execution") if isinstance(result.get("execution"), dict) else {}
    value = _first(execution, ("reserved_cli_tasks", "max_cli_tasks_reserved"))
    return value if type(value) is int and value >= 0 else None


def _case_report(case_id: str, case_meta: dict[str, Any], case_dir: Path | None,
                 pilot_root: Path, rates: dict[str, Any], runner_status: str | None = None,
                 execution_limits: dict[str, Any] | None = None) -> dict[str, Any]:
    result_path = case_dir / "result.json" if case_dir else None
    manifest_path = case_dir / "manifest.json" if case_dir else None
    result = read_json(result_path) if result_path and result_path.is_file() else {}
    manifest = read_json(manifest_path) if manifest_path and manifest_path.is_file() else {}
    stage_paths = sorted(case_dir.rglob("*.stage.json")) if case_dir else []
    meta_paths = sorted(case_dir.rglob("*.cli-meta.json")) if case_dir else []
    stages = {name: {"reserved_cli_tasks": 0, "reserved_known": True,
                     "observed": _counter(), "usage_complete": True, "calls": []}
              for name in STAGES}
    journal_paths = sorted(case_dir.rglob("stage-journal.jsonl")) if case_dir else []
    reserved_by_stage = {name: 0 for name in STAGES}
    journal_readable = bool(journal_paths)
    for journal_path in journal_paths:
        for line in journal_path.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                journal_readable = False
                continue
            stage = event.get("stage")
            if event.get("event") == "reserved" and stage in STAGES[:-1]:
                reserved_by_stage[stage] += 1
    stage_by_key = {path.parent / path.name.removesuffix(".stage.json"): path for path in stage_paths}
    call_records = []
    seen = set()
    for meta_path in meta_paths:
        key = meta_path.parent / meta_path.name.removesuffix(".cli-meta.json")
        seen.add(key)
        call_records.append((key, meta_path, stage_by_key.get(key)))
    for key, stage_path in stage_by_key.items():
        if key not in seen:
            call_records.append((key, None, stage_path))
    call_records.sort(key=lambda row: row[0].as_posix())
    for call_key, meta_path, stage_path in call_records:
        stage_doc = read_json(stage_path) if stage_path else None
        meta = read_json(meta_path) if meta_path else None
        stage = _stage_from_files(stage_doc, meta)
        call_started = meta.get("cli_process_started") if isinstance(meta, dict) else None
        if call_started not in (True, False):
            call_started = None
        usage = _usage(meta or {}, rates)
        integration = _integration_outcome(stage, meta_path, pilot_root)
        record = {"number": call_key.relative_to(case_dir).as_posix() if case_dir else call_key.as_posix(),
                  "stage": stage, "cli_process_started": call_started,
                  "status": (meta or {}).get("status", "meta_missing" if meta is None else "unknown"),
                  "usage": usage, "meta_artifact": artifact_ref(meta_path, pilot_root) if meta_path else None,
                  "stage_artifact": artifact_ref(stage_path, pilot_root) if stage_path else None,
                  "event_artifact": artifact_ref(meta_path.with_name(meta_path.name.removesuffix(".cli-meta.json") + ".cli-events.jsonl"), pilot_root)
                      if meta_path and meta_path.with_name(meta_path.name.removesuffix(".cli-meta.json") + ".cli-events.jsonl").is_file() else None,
                  "stderr_artifact": artifact_ref(meta_path.with_name(meta_path.name.removesuffix(".cli-meta.json") + ".cli-stderr.txt"), pilot_root)
                      if meta_path and meta_path.with_name(meta_path.name.removesuffix(".cli-meta.json") + ".cli-stderr.txt").is_file() else None,
                  "reply_artifact": artifact_ref(meta_path.with_name(meta_path.name.removesuffix(".cli-meta.json") + ".codex-reply.json"), pilot_root)
                      if meta_path and meta_path.with_name(meta_path.name.removesuffix(".cli-meta.json") + ".codex-reply.json").is_file() else None,
                  "integration_outcome": integration}
        if integration:
            stages[stage]["observed"]["integration_failure_calls"] += 1
        _add_call(stages[stage]["observed"], {**record, "cli_started": call_started, "usage": usage})
        if not usage["available"] and call_started is not False:
            stages[stage]["usage_complete"] = False
        if stage_doc is not None:
            reserve = _reserved(stage_doc, {}, {})
            if reserve is None:
                stages[stage]["reserved_known"] = False
            else:
                stages[stage]["reserved_cli_tasks"] += reserve
        record["failure_or_timeout"] = record["status"] not in {"completed", "success"}
        stages[stage]["calls"].append(record)
    if journal_readable:
        for stage in STAGES[:-1]:
            missing = max(0, reserved_by_stage[stage] - stages[stage]["observed"]["dispatch_attempts"])
            for index in range(missing):
                usage = _usage({}, rates)
                record = {"number": f"unobserved-reservation-{index + 1}", "stage": stage,
                          "cli_process_started": None, "status": "reserved_without_cli_meta",
                          "usage": usage, "meta_artifact": None, "stage_artifact": None,
                          "failure_or_timeout": True}
                _add_call(stages[stage]["observed"], {**record, "cli_started": None, "usage": usage})
                stages[stage]["usage_complete"] = False
                stages[stage]["calls"].append(record)
    for stage in STAGES:
        if journal_readable:
            stages[stage]["reserved_cli_tasks"] = reserved_by_stage[stage]
            stages[stage]["reserved_known"] = True
        elif stages[stage]["reserved_known"] is False:
            stages[stage]["reserved_cli_tasks"] = None
        if not stages[stage]["calls"]:
            # A zero-task case is observable only once the runner writes a
            # completed result. Missing/incomplete case output is not zero.
            completed_no_call = runner_status in {"completed", "completed_zero_task_no_report"} or (bool(result) and result.get("status") in {
                "completed", "completed_zero_task_no_report", "completed_without_model_calls",
                "evaluation_completed", "complete"
            })
            stages[stage]["usage_complete"] = completed_no_call
            stages[stage]["reserved_cli_tasks"] = 0 if completed_no_call else None
            stages[stage]["reserved_known"] = completed_no_call
            stages[stage]["input_output_usage_complete"] = completed_no_call
            stages[stage]["cached_usage_complete"] = completed_no_call
            stages[stage]["credits_range_complete"] = completed_no_call
            stages[stage]["credits_exact_complete"] = completed_no_call
        else:
            observed = stages[stage]["observed"]
            started_unknown = observed["cli_started_unknown"] > 0
            started_missing_usage = observed["usage_unknown_calls"] > 0
            stages[stage]["input_output_usage_complete"] = not (started_unknown or started_missing_usage)
            stages[stage]["cached_usage_complete"] = (
                stages[stage]["input_output_usage_complete"] and observed["cache_unknown_calls"] == 0
            )
            stages[stage]["credits_range_complete"] = (
                stages[stage]["input_output_usage_complete"] and not observed["credits_high_unknown"]
            )
            stages[stage]["credits_exact_complete"] = (
                stages[stage]["credits_range_complete"] and observed["credits_exact_known"]
            )
            stages[stage]["usage_complete"] = stages[stage]["cached_usage_complete"]

    stage_status = {}
    result_execution = result.get("execution") if isinstance(result.get("execution"), dict) else {}
    declared_started = _first(result_execution, ("cli_tasks_started", "cli_processes_started"))
    observed_started = sum(stage["observed"]["cli_started"] for stage in stages.values())
    observed_unknown_started = sum(stage["observed"]["cli_started_unknown"] for stage in stages.values())
    completed = runner_status in {"completed", "completed_zero_task_no_report"} or result.get("status") in {
        "completed", "completed_zero_task_no_report", "completed_without_model_calls", "evaluation_completed", "complete"
    }
    report_blocks = result.get("report_blocks")
    if report_blocks is None and isinstance(result.get("input"), dict):
        report_blocks = result["input"].get("report_blocks")
    empty_report = report_blocks == [] or case_meta.get("report_block_count") == 0 or case_meta.get("empty_reports") is True
    if not report_blocks and not empty_report:
        empty_report = case_meta.get("stratum_id", "").casefold().startswith("empty")
    for stage, data in stages.items():
        stage_status[stage] = {
            "reserved_cli_tasks": data["reserved_cli_tasks"],
            "reserved_known": data["reserved_known"],
            "dispatch_attempts": data["observed"]["dispatch_attempts"],
            "cli_started": data["observed"]["cli_started"],
            "cli_started_unknown": data["observed"]["cli_started_unknown"],
            "usage_complete": data["usage_complete"],
            "input_output_usage_complete": data["input_output_usage_complete"],
            "cached_usage_complete": data["cached_usage_complete"],
            "credits_range_complete": data["credits_range_complete"],
            "credits_exact_complete": data["credits_exact_complete"],
            "observed": data["observed"],
            "calls": data["calls"],
        }
    global_reserve = (execution_limits or {}).get("per_case_cli_cap") or _reserved(None, manifest, result)
    case_usage_complete = completed and all(x["usage_complete"] for x in stages.values()) and observed_unknown_started == 0
    if not completed:
        case_status = "missing_or_incomplete_case_result"
        case_usage_complete = False
    else:
        case_status = "completed"
    per_call_upper = [call["usage"]["credits_high"] for stage in stages.values()
                      for call in stage["calls"] if call["usage"]["credits_high"] is not None]
    return {
        "case_id": case_id, "stratum_id": case_meta["stratum_id"],
        "N_h": case_meta.get("N_h"), "n_h": case_meta.get("n_h"),
        "expansion_weight": case_meta.get("expansion_weight"),
        "case_status": case_status, "runner_status": runner_status,
        "report_blocks_empty": empty_report,
        "reserved_cli_tasks_case_cap": global_reserve,
        "dispatched_calls": len(call_records),
        "cli_tasks_started_observed": observed_started,
        "cli_tasks_started_unknown": observed_unknown_started,
        "declared_cli_tasks_started": declared_started,
        "cli_start_count_matches_declared": (declared_started == observed_started
                                               if isinstance(declared_started, int)
                                               and observed_unknown_started == 0 else None),
        "usage_complete": case_usage_complete,
        "stages": stage_status,
        "artifacts": {
            "result": artifact_ref(result_path, pilot_root) if result_path and result_path.is_file() else None,
            "manifest": artifact_ref(manifest_path, pilot_root) if manifest_path and manifest_path.is_file() else None,
            "stage_journals": [artifact_ref(path, pilot_root) for path in journal_paths],
        },
        "_call_upper_costs": per_call_upper,
    }


def _summary_text(report: dict[str, Any]) -> str:
    lines = [
        "ACTaint Judge cost pilot — observed usage and optional projection",
        f"Pilot cases: {report['selection']['sampled_case_count']} / population {report['selection']['population_size']}",
        f"Runner-completed result rows: {report['observed']['completed_cases']}; incomplete: {report['observed']['incomplete_cases']}",
        f"Evaluation-valid completed cases: {report['observed'].get('evaluation_valid_completed_cases', report['observed']['completed_cases'])}; "
        f"integration-invalid completed cases: {report['observed'].get('completed_cases_with_integration_failure', 0)}",
        f"CLI tasks started: {report['observed']['cli_tasks_started']}; start state unknown: {report['observed']['cli_tasks_started_unknown']}",
        f"Started calls with missing usage: {report['observed'].get('started_calls_with_unknown_usage', 0)}",
        f"Known token usage complete: {report['observed']['usage_complete_cases']} cases; incomplete/censored: {report['observed']['usage_incomplete_cases']}",
        "",
        "Observed pilot usage (cached input is a subset of input and is not added twice):",
    ]
    for key, label in (("input_tokens_known", "Input tokens"), ("cached_input_tokens_known", "Cached input subset"),
                       ("output_tokens_known", "Output tokens"), ("total_tokens_known", "Input + output tokens"),
                       ("credits_low_known", "Standard-equivalent credits represented by reported usage"),
                       ("credits_high_known", "Standard-equivalent credits upper endpoint")):
        value = report["observed"].get(key)
        lines.append(f"- {label}: {value if value is not None else 'unknown/incomplete'}")
    if report.get("population_extrapolation", {}).get("status") == "suppressed_by_request":
        lines.extend(["", "Population projections suppressed: this interrupted pilot reports observed spend only."])
    else:
        lines.extend(["", "Stratified 120-case projections (N_h/n_h weights):"])
    for name, estimate in report["estimates"].items():
        val = estimate.get("estimated_total")
        lower = estimate.get("censored_lower_bound_total")
        status = estimate.get("status")
        lines.append(f"- {name}: estimate={val if val is not None else 'not complete'}; "
                     f"weighted observed-component projection={lower}; status={status}")
        if estimate.get("standard_error") is None:
            lines.append(f"  variance: unavailable. {estimate.get('variance_note')}")
        elif estimate.get("approx_95_percent_interval") is not None:
            lo, hi = estimate["approx_95_percent_interval"]
            lines.append(f"  approximate 95% interval: [{lo:.2f}, {hi:.2f}]")
    screen = report["estimates"].get("screen_cli_started")
    if report["screen_stage"].get("integration_failure_tasks", 0):
        lines.extend(["", "Screen stage: source-reading integration failure. Its observed usage is included in actual spend and excluded from normal screen-cost estimates."])
    elif screen and screen["status"] == "not_estimable_no_screen_observed":
        lines.extend(["", "Screen stage: no screen task was observed; its mean and population cost are not estimated."])
    elif not report["screen_stage"]["mean_and_population_cost_estimable"]:
        lines.extend(["", "Screen stage: some calls may be visible, but the selected sample is not terminal; no population screen-cost estimate is reported."])
    stress = report["conservative_scenario"]
    lines.extend(["", "Conservative stress scenario (not a formal upper bound):"])
    lines.append(stress.get("description", "No numeric scenario can be computed."))
    lines.extend(["", f"Pricing: {report['pricing']['source_url']} (queried {report['pricing']['queried_at']}); "
                 "credits are Standard-equivalent, not actual weekly quota deductions or API charges.",
                 "Internal HTTP retries are not separately observable; cost counts CLI tasks and reported usage only."])
    return "\n".join(lines) + "\n"


def summarize(pilot_root: Path, selection_path: Path, rates: dict[str, Any] | None = None,
              *, suppress_population_estimates: bool = False,
              integration_audit_path: Path | None = None) -> dict[str, Any]:
    pilot_root = pilot_root.resolve(strict=True)
    selection_path = selection_path.resolve(strict=True)
    selection = read_json(selection_path)
    integration_audit = _verify_integration_audit(integration_audit_path, pilot_root)
    case_meta, strata, population = _selection(selection)
    rates = dict(DEFAULT_RATES if rates is None else rates)
    required_rates = ("input", "cached_input", "output")
    if any(type(rates.get(key)) not in (int, float) or rates[key] < 0 for key in required_rates):
        raise PilotSummaryError("Rates must define nonnegative numeric input/cached_input/output values")
    rates.setdefault("source_url", PRICING_SOURCE)
    rates.setdefault("queried_at", PRICING_QUERIED)
    rates.setdefault("model", DEFAULT_RATES["model"])
    rates.setdefault("unit", DEFAULT_RATES["unit"])
    rates.setdefault("formula", DEFAULT_RATES["formula"])
    case_dirs = _find_case_dirs(pilot_root, set(case_meta))
    progress_path = pilot_root / "progress.json"
    progress = read_json(progress_path) if progress_path.is_file() else {}
    plan_path = pilot_root / "plan.snapshot.json"
    plan_snapshot = read_json(plan_path) if plan_path.is_file() else {}
    plan_limits = plan_snapshot.get("limits") if isinstance(plan_snapshot.get("limits"), dict) else {}
    execution_limits = {
        "global_cli_task_cap": plan_limits.get("max_cli_tasks"),
        "per_case_cli_cap": plan_limits.get("per_case_cli_cap"),
        "request_timeout_seconds": plan_limits.get("request_timeout_seconds"),
        "total_token_soft_stop": plan_limits.get("total_token_soft_stop"),
        "plan_snapshot": artifact_ref(plan_path, pilot_root) if plan_path.is_file() else None,
    }
    runner_statuses = {row.get("sample_id"): row.get("status") for row in progress.get("queue", [])
                       if isinstance(row, dict) and isinstance(row.get("sample_id"), str)}
    cases = []
    for case_id, metadata in case_meta.items():
        row = dict(metadata)
        row["expansion_weight"] = strata[row["stratum_id"]]["N_h"] / strata[row["stratum_id"]]["n_h"] if strata[row["stratum_id"]]["n_h"] else None
        row["N_h"], row["n_h"] = strata[row["stratum_id"]]["N_h"], strata[row["stratum_id"]]["n_h"]
        cases.append(_case_report(case_id, row, case_dirs.get(case_id), pilot_root, rates,
                                  runner_statuses.get(case_id), execution_limits))
    cases.sort(key=lambda x: (x["stratum_id"], x["case_id"]))
    observed = {
        "completed_cases": sum(case["case_status"] == "completed" for case in cases),
        "incomplete_cases": sum(case["case_status"] != "completed" for case in cases),
        "cli_tasks_started": sum(case["cli_tasks_started_observed"] for case in cases),
        "cli_tasks_started_unknown": sum(case["cli_tasks_started_unknown"] for case in cases),
        "dispatched_calls": sum(case["dispatched_calls"] for case in cases),
        "usage_complete_cases": sum(case["usage_complete"] for case in cases),
        "usage_incomplete_cases": sum(not case["usage_complete"] for case in cases),
        "runner_status_counts": {},
        "input_tokens_known": 0, "cached_input_tokens_known": 0,
        "output_tokens_known": 0, "reasoning_output_tokens_known": 0,
        "credits_low_known": 0.0, "credits_high_known": 0.0,
        "credits_high_unknown": False, "credits_exact_known": 0.0,
        "credits_exact_complete": True,
    }
    any_valid_screen = False
    screen_integration_failure_calls = 0
    for case in cases:
        for call in case["stages"]["screen"]["calls"]:
            if call.get("integration_outcome", {}).get("classification") == "integration_failure":
                screen_integration_failure_calls += 1
            elif call.get("cli_process_started") is True:
                any_valid_screen = True
    observed["integration_failure_calls"] = sum(
        stage["observed"]["integration_failure_calls"]
        for case in cases for stage in case["stages"].values())
    integration_failure_case_ids = {case["case_id"] for case in cases
        if any(call.get("integration_outcome", {}).get("classification") == "integration_failure"
               for call in case["stages"]["screen"]["calls"])}
    observed["completed_cases_with_integration_failure"] = sum(
        case["case_status"] == "completed" and case["case_id"] in integration_failure_case_ids for case in cases)
    observed["evaluation_valid_completed_cases"] = observed["completed_cases"] - observed["completed_cases_with_integration_failure"]
    observed["completed_report_cases"] = sum(case["case_status"] == "completed" and not case["report_blocks_empty"] for case in cases)
    observed["valid_completed_report_cases"] = observed["completed_report_cases"] - sum(
        case["case_status"] == "completed" and not case["report_blocks_empty"]
        and case["case_id"] in integration_failure_case_ids for case in cases)
    observed["started_calls_with_unknown_usage"] = sum(
        stage["observed"]["usage_unknown_calls"]
        for case in cases for stage in case["stages"].values())
    for case in cases:
        status = case.get("runner_status") or case.get("case_status")
        observed["runner_status_counts"][status] = observed["runner_status_counts"].get(status, 0) + 1
    for case in cases:
        for stage_name, stage in case["stages"].items():
            for key in ("input_tokens_known", "cached_input_tokens_known",
                        "output_tokens_known", "reasoning_output_tokens_known"):
                observed[key] += stage["observed"][key]
            observed["credits_low_known"] += stage["observed"]["credits_low"]
            if stage["observed"]["credits_high_unknown"]:
                observed["credits_high_unknown"] = True
            else:
                observed["credits_high_known"] += stage["observed"]["credits_high"]
            if stage["observed"]["credits_exact_known"]:
                observed["credits_exact_known"] += stage["observed"]["credits_exact"]
            else:
                observed["credits_exact_complete"] = False
    observed["total_tokens_known"] = observed["input_tokens_known"] + observed["output_tokens_known"]
    if observed["credits_high_unknown"]:
        observed["credits_high_known"] = None
    if not observed["credits_exact_complete"]:
        observed["credits_exact_known"] = None

    estimates = {}
    metric_map = {
        "input_tokens": "input_tokens", "cached_input_tokens": "cached_input_tokens",
        "uncached_input_tokens": "uncached_input_tokens", "output_tokens": "output_tokens",
        "reasoning_output_tokens": "reasoning_output_tokens", "total_tokens": "total_tokens", "credits_low": "credits_low",
        "credits_high": "credits_high", "credits_exact": "credits_exact",
    }
    for name, metric in metric_map.items():
        # Per-case completion and usage completeness determine whether a
        # stratified estimate can be reported; screen-specific costs are kept
        # separate below and may remain unestimable.
        estimates[name] = _estimate(cases, strata, metric)
    estimates["cli_tasks_started"] = _estimate(cases, strata, "cli_tasks_started")
    estimates["screen_cli_started"] = _estimate(cases, strata, "screen_cli_started",
                                                  screen_unobserved=not any_valid_screen)
    stage_estimates = {}
    for stage_name in STAGES[:-1]:
        # Stage-only estimates are computed separately to avoid counting other stages.
        estimates_for_stage = {}
        for metric in ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens", "total_tokens",
                       "credits_low", "credits_high", "credits_exact"):
            stage_cases = []
            for case in cases:
                stage = case["stages"][stage_name]
                c = dict(case)
                # A temporary single-stage view preserves shared estimation logic.
                c["stages"] = {stage_name: stage}
                stage_cases.append(c)
            est = _estimate(stage_cases, strata, metric,
                            screen_unobserved=(stage_name == "screen" and not any_valid_screen))
            if stage_name == "screen" and not any_valid_screen:
                est["status"] = "not_estimable_no_screen_observed"
                est["estimated_total"] = None
            estimates_for_stage[metric] = est
        stage_estimates[stage_name] = estimates_for_stage
    if suppress_population_estimates:
        estimates = {}
        stage_estimates = {}

    started = [cost for case in cases for cost in case["_call_upper_costs"]]
    per_call_upper = max(started) if started else None
    per_case_cap = execution_limits["per_case_cli_cap"] or _first(selection, ("per_case_max_cli_tasks", "max_cli_tasks_per_case"))
    total_cap = execution_limits["global_cli_task_cap"] or _first(selection, ("global_cli_task_cap", "max_cli_tasks", "total_cli_task_cap"))
    if type(per_case_cap) is int and type(total_cap) is int and per_call_upper is not None:
        stress = {"status": "proxy_scenario_only",
                  "description": (f"{total_cap} CLI tasks × highest observed per-call Standard-equivalent upper cost "
                                 f"({per_call_upper:.6f} credits) = {total_cap * per_call_upper:.6f} credits. "
                                 "This is a stress proxy, not a formal upper bound; unobserved screen usage may differ."),
                  "global_cli_task_cap": total_cap, "per_case_cli_task_cap": per_case_cap,
                  "highest_observed_per_call_credits_upper": per_call_upper,
                  "credits": total_cap * per_call_upper}
    else:
        stress = {"status": "unavailable",
                  "description": "No numeric stress scenario: pilot metadata lacks both a global CLI-task cap and an observed per-call cost."}
    if suppress_population_estimates:
        stress = {"status": "suppressed_by_request",
                  "description": "No cost extrapolation or stress scenario is produced for this interrupted pilot."}
    screen_observed_tasks = sum(case["stages"]["screen"]["observed"]["cli_started"] for case in cases)
    all_cases_terminal = all(case["case_status"] == "completed" for case in cases)
    report = {
        "schema_version": 1,
        "report_type": "actaint-judge-cost-pilot-v1",
        "selection": {"path": selection_path.as_posix(), "sha256": sha256_file(selection_path),
                      "sampled_case_count": len(case_meta), "population_size": population,
                      "strata": [{"stratum_id": key, "N_h": row["N_h"], "n_h": row["n_h"],
                                  "weight_Nh_over_nh": row["N_h"] / row["n_h"] if row["n_h"] else None,
                                  "sampled_case_ids": row["sampled_case_ids"]}
                                 for key, row in strata.items()]},
        "pilot_root": pilot_root.as_posix(),
        "pricing": rates,
        "execution_limits": execution_limits,
        "run_state": {
            "progress_artifact": artifact_ref(progress_path, pilot_root) if progress_path.is_file() else None,
            "stop_reason": progress.get("stop_reason"),
            "runner_mode": progress.get("mode"),
            "queue_status_counts": observed["runner_status_counts"],
            "aggregate_artifact": artifact_ref(pilot_root / "aggregate.json", pilot_root)
                if (pilot_root / "aggregate.json").is_file() else None,
        },
        "integration_audit": integration_audit,
        "observed": observed,
        "screen_stage": {"tasks_observed": screen_observed_tasks,
                         "pilot_cases_terminal": all_cases_terminal,
                         "integration_failure_tasks": screen_integration_failure_calls,
                         "valid_screen_tasks": screen_observed_tasks - screen_integration_failure_calls,
                         "mean_and_population_cost_estimable": bool(any_valid_screen and all_cases_terminal),
                         "note": ("Observed screen calls are summarized; stratified estimates remain subject to per-stratum sample size."
                                  if any_valid_screen and all_cases_terminal else
                                  "No screen call was observed; no screen average or 120-case screen estimate is claimed."
                                  if not any_valid_screen and screen_integration_failure_calls == 0 else
                                  "Screen work was observed but failed the source-read integration check; its tokens count as actual spend, but it is excluded from normal screen-cost estimation."
                                  if not any_valid_screen else
                                  "Some screen calls are visible, but pilot cases are not all terminal; no population screen estimate is claimed.")},
        "population_extrapolation": {
            "status": "suppressed_by_request" if suppress_population_estimates else "reported_only_if_complete",
            "reason": "Pilot was interrupted and includes pending/manual-recovery cases; no 120-case extrapolation is produced."
                if suppress_population_estimates else None,
        },
        "estimates": estimates,
        "stage_estimates": stage_estimates,
        "conservative_scenario": stress,
        "telemetry_limits": [
            "Internal HTTP retries are not separately observable; counts are CLI tasks/process starts.",
            "Failed and timed-out CLI tasks contribute usage whenever cli-meta.json reports it.",
            "A missing usage record for a started or indeterminate CLI task is unknown, never zero; incomplete samples report a design-weighted projection of observed components only, which is not a mathematical lower bound on population total.",
            "Cached input tokens are a subset of input tokens and are not added again to total token counts.",
            "A stratum with n_h=1 and N_h>1 has no empirical within-stratum variance; the point estimate is provisional and has no confidence interval.",
            "A model task cap multiplied by the maximum observed per-call cost is only a stress scenario, not a formal cost upper bound.",
        ],
        "cases": [{key: value for key, value in case.items() if not key.startswith("_")} for case in cases],
    }
    report["summary_text"] = _summary_text(report)
    return report


def write_outputs(report: dict[str, Any], output_json: Path) -> tuple[Path, Path]:
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_txt = output_json.with_suffix(".txt")
    if output_json.exists() or output_txt.exists():
        raise PilotSummaryError("Summary output already exists; choose a new output path")
    output_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    output_txt.write_text(report["summary_text"], encoding="utf-8")
    return output_json, output_txt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot-root", required=True, type=Path)
    parser.add_argument("--selection", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path, help="New JSON output; a sibling .txt is also written")
    parser.add_argument("--rates", type=Path, help="Optional pricing-reference JSON; defaults to dated Standard-equivalent rates")
    parser.add_argument("--suppress-population-estimates", action="store_true",
                        help="Report measured pilot usage only; do not extrapolate to the 120-case frame")
    parser.add_argument("--integration-audit", type=Path,
                        help="Optional append-only integration audit; all cited raw hashes are verified")
    args = parser.parse_args()
    rates = None
    if args.rates:
        pricing = read_json(args.rates)
        credits = pricing.get("credits_per_million", {})
        rates = {
            "schema_version": pricing.get("schema_version", 1),
            "model": pricing.get("model", DEFAULT_RATES["model"]),
            "unit": DEFAULT_RATES["unit"],
            "input": credits.get("uncached_input_tokens"),
            "cached_input": credits.get("cached_input_tokens"),
            "output": credits.get("output_tokens"),
            "formula": pricing.get("formula", DEFAULT_RATES["formula"]),
            "cached_input_is_subset_of_input": True,
            "source_url": pricing.get("source_url", PRICING_SOURCE),
            "queried_at": pricing.get("fetched_at", PRICING_QUERIED),
            "scope_note": "Standard-equivalent credits only; not actual subscription quota deductions or API invoice cost.",
        }
    report = summarize(args.pilot_root, args.selection, rates,
                       suppress_population_estimates=args.suppress_population_estimates,
                       integration_audit_path=args.integration_audit)
    write_outputs(report, args.output)
    print(json.dumps({"sampled_cases": report["selection"]["sampled_case_count"],
                      "population_size": report["selection"]["population_size"],
                      "started_cli_tasks": report["observed"]["cli_tasks_started"],
                      "usage_complete_cases": report["observed"]["usage_complete_cases"],
                      "output_json": args.output.as_posix(),
                      "output_txt": args.output.with_suffix(".txt").as_posix()}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
