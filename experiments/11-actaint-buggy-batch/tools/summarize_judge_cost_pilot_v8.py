"""Combine immutable parent and sibling-run Judge pilot ledgers for cost analysis.

This utility is offline. It never invokes a model and never mutates run artifacts.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


class SummaryError(ValueError):
    pass


EXPECTED_COMPAT_REVIEW_SHA = "956e39fedf9ab9d69614647b8bc3aad01aa5a8b933cbe08e0e156142e1f953dc"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SummaryError(f"Cannot read JSON: {path}") from exc


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def load_roots(*docs: dict[str, Any]) -> dict[str, Path]:
    roots: dict[str, Path] = {}
    identities: dict[str, str | None] = {}
    for doc in docs:
        for root_id, row in (doc.get("roots") or {}).items():
            if not isinstance(row, dict) or not isinstance(row.get("path"), str):
                raise SummaryError(f"Invalid root declaration: {root_id}")
            base = Path(row["path"]).resolve()
            files = row.get("identity_files", [])
            if not isinstance(files, list):
                raise SummaryError(f"Invalid identity_files for {root_id}")
            if files:
                if canonical_sha(files) != row.get("identity_sha256"):
                    raise SummaryError(f"Root identity manifest hash mismatch: {root_id}")
                for item in files:
                    if item.get("root_id") != root_id:
                        raise SummaryError(f"Root identity file assigned to another root: {root_id}")
                    path = safe_resolve(base, item.get("path"))
                    verify_file(path, item)
            previous = roots.get(root_id)
            if previous is not None and previous != base:
                raise SummaryError(f"Conflicting root path for {root_id}")
            identity = row.get("identity_sha256")
            if root_id in identities and identities[root_id] != identity:
                raise SummaryError(f"Conflicting root identity for {root_id}")
            identities[root_id] = identity
            roots[root_id] = base
    # The Pool recovery map calls the original stopped run ``v5_run`` in its
    # artifact refs, while the frozen v5 pilot ledger registered the same run
    # as ``v4_run`` (the execution-plan generation). Bind that alias only from
    # the recovery manifest's exact run_id; never infer it from a loose path.
    pool_root = roots.get("pool_offline_recovery")
    manifest_path = pool_root / "recovery-manifest.json" if pool_root else None
    if manifest_path and manifest_path.is_file() and "v5_run" not in roots:
        manifest = read_json(manifest_path)
        if manifest.get("protocol_id") == "actaint-pool-partial-cache-recovery-v3":
            matches = [path for root_id, path in roots.items()
                       if root_id != "pool_offline_recovery" and path.name == manifest.get("run_id")]
            if len(matches) == 1:
                roots["v5_run"] = matches[0]
    return roots


def safe_resolve(base: Path, rel: Any) -> Path:
    if not isinstance(rel, str) or not rel:
        raise SummaryError("Artifact path is missing")
    p = Path(rel)
    if p.is_absolute() or ".." in p.parts:
        raise SummaryError(f"Unsafe artifact path: {rel}")
    result = (base / p).resolve()
    try:
        result.relative_to(base.resolve())
    except ValueError as exc:
        raise SummaryError(f"Artifact escaped declared root: {rel}") from exc
    return result


def verify_file(path: Path, ref: dict[str, Any]) -> None:
    if not path.is_file() or sha(path) != ref.get("sha256"):
        raise SummaryError(f"Artifact hash mismatch: {path}")
    if "bytes" in ref and path.stat().st_size != ref["bytes"]:
        raise SummaryError(f"Artifact size mismatch: {path}")


def model_key(model: Any) -> str | None:
    if isinstance(model, str):
        return model
    if isinstance(model, dict):
        name = model.get("name") or model.get("model")
        return name if isinstance(name, str) else None
    return None


def tokens(usage: Any) -> dict[str, int] | None:
    if not isinstance(usage, dict) or usage.get("known") is False:
        return None
    inp = usage.get("input_tokens", usage.get("prompt_tokens"))
    cached = usage.get("cached_input_tokens")
    if cached is None and isinstance(usage.get("input_tokens_details"), dict):
        cached = usage["input_tokens_details"].get("cached_tokens")
    out = usage.get("output_tokens", usage.get("completion_tokens"))
    if any(type(x) is not int or x < 0 for x in (inp, cached, out)) or cached > inp:
        return None
    return {"input_tokens": inp, "cached_input_tokens": cached,
            "uncached_input_tokens": inp-cached, "output_tokens": out,
            "total_tokens": inp+out}


def price(token_usage: dict[str, int], model: str | None,
          pricing: dict[str, Any]) -> float | None:
    rates = (pricing.get("credit_rates") or {}).get(model)
    if not isinstance(rates, dict):
        return None
    return (token_usage["uncached_input_tokens"] * rates["input"]
            + token_usage["cached_input_tokens"] * rates["cached_input"]
            + token_usage["output_tokens"] * rates["output"]) / 1_000_000


def normalize_selection(doc: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, int]]]:
    sample = doc.get("sample")
    weights = (doc.get("selection") or {}).get("weights")
    if not isinstance(sample, list) or not isinstance(weights, dict):
        raise SummaryError("Selection must contain sample[] and selection.weights")
    chosen = {}
    for row in sample:
        sid = row.get("sample_id")
        if not isinstance(sid, str) or sid in chosen:
            raise SummaryError("Missing or duplicate selected sample_id")
        chosen[sid] = row
    strata = {}
    for name, row in weights.items():
        N, n = row.get("population_n"), row.get("sample_n")
        if type(N) is not int or type(n) is not int or N < 0 or n < 1 or N < n:
            raise SummaryError(f"Invalid stratum weights: {name}")
        strata[name] = {"N_h": N, "n_h": n}
    for name, w in strata.items():
        if sum(1 for r in chosen.values() if r.get("stratum") == name) != w["n_h"]:
            raise SummaryError(f"Selection count does not match n_h for {name}")
    if len(chosen) != 10 or sum(x["N_h"] for x in strata.values()) != 120:
        raise SummaryError("v6 requires the fixed 10-of-120 pilot sample")
    return chosen, strata


def _ledger_entries(ledger: dict[str, Any], roots: dict[str, Path], pricing: dict[str, Any],
                    default_models: dict[str, str]) -> list[dict[str, Any]]:
    rows = ledger.get("entries")
    if not isinstance(rows, list):
        raise SummaryError("Usage ledger lacks entries[]")
    out, seen = [], {}
    for row in rows:
        if row.get("started") is not True:
            continue
        sid = row.get("sample_id")
        logical = row.get("logical_call_id")
        stable = row.get("stable_task_id")
        if not isinstance(sid, str) or not isinstance(logical, str) or stable != f"{sid}:{logical}":
            raise SummaryError("Started ledger entry has invalid stable task identity")
        identity = (sid, logical)
        ref = row.get("raw_meta")
        if not isinstance(ref, dict) or ref.get("root_id") not in roots:
            raise SummaryError(f"Ledger task lacks resolvable raw_meta: {stable}")
        path = safe_resolve(roots[ref["root_id"]], ref.get("path"))
        verify_file(path, ref)
        if path.name.endswith(".cli-meta.json"):
            meta = read_json(path)
            if meta.get("cli_process_started") is not True:
                raise SummaryError(f"Ledger says started but raw metadata does not: {stable}")
        model = model_key(row.get("model")) or default_models.get(sid)
        usage = tokens(row.get("usage"))
        canonical = {"raw_meta_sha256": ref["sha256"], "usage": usage,
                     "status": row.get("status"), "stage_key": row.get("stage_key"),
                     "model": model}
        if identity in seen:
            if seen[identity] != canonical:
                raise SummaryError(f"Conflicting duplicate stable task identity: {stable}")
            continue
        seen[identity] = canonical
        out.append({"sample_id": sid, "logical_call_id": logical, "stable_task_id": stable,
                    "stage": row.get("stage"), "stage_key": row.get("stage_key"),
                    "origin_run_id": row.get("origin_run_id"), "status": row.get("status"),
                    "raw_meta": ref, "usage": usage, "model": model,
                    "credits_standard_equivalent": price(usage, model, pricing) if usage else None})
    return out


def _sum_usage(rows: list[dict[str, Any]]) -> dict[str, Any]:
    fields = ("input_tokens", "cached_input_tokens", "uncached_input_tokens", "output_tokens", "total_tokens")
    sums = {k: 0 for k in fields}
    unknown = 0
    for row in rows:
        if row.get("usage") is None:
            unknown += 1
        else:
            for key in fields:
                sums[key] += row["usage"][key]
    return {**sums, "known_calls": len(rows)-unknown, "unknown_calls": unknown,
            "credits_standard_equivalent_known": sum(r["credits_standard_equivalent"] or 0 for r in rows),
            "credits_unknown_model_calls": sum(1 for r in rows if r.get("usage") and r.get("credits_standard_equivalent") is None)}


def _case_cost(stages: list[dict[str, Any]], model: str | None, pricing: dict[str, Any]) -> dict[str, Any]:
    totals = {k: 0 for k in ("input_tokens", "cached_input_tokens", "uncached_input_tokens", "output_tokens", "total_tokens")}
    credits_by_model: dict[str, float] = {}
    calls = 0
    for stage in stages:
        u = tokens(stage.get("usage"))
        if u is None:
            return {"complete": False, "reason": "effective stage usage unknown", **{k: None for k in totals},
                    "credits_standard_equivalent": None, "credits_by_model": credits_by_model,
                    "effective_calls": calls}
        stage_model = model_key(stage.get("model")) or model
        if stage_model is None:
            return {"complete": False, "reason": "effective stage model unknown", **{k: None for k in totals},
                    "credits_standard_equivalent": None, "credits_by_model": credits_by_model,
                    "effective_calls": calls}
        cr = price(u, stage_model, pricing)
        if cr is None:
            return {"complete": False, "reason": f"no pricing for {stage_model}", **{k: None for k in totals},
                    "credits_standard_equivalent": None, "credits_by_model": credits_by_model,
                    "effective_calls": calls}
        calls += 1
        for k in totals:
            totals[k] += u[k]
        credits_by_model[stage_model] = credits_by_model.get(stage_model, 0.0) + cr
    return {"complete": True, **totals, "credits_standard_equivalent": sum(credits_by_model.values()),
            "credits_by_model": credits_by_model, "effective_calls": calls}


def _verify_parent_compat_recovery(root: Path, sid: str, stage: dict[str, Any],
                                   meta_path: Path, meta: dict[str, Any]) -> dict[str, Any] | None:
    """Accept only the pre-reviewed v3 wrapper attestation for a failed transport task."""
    if meta.get("error_category") != "mcp_tool_failed":
        return None
    lineage_path = root / "v3-wrapper-lineage.json"
    wrapper_path = root / "v3-wrapper-plan.json"
    if not lineage_path.is_file() or not wrapper_path.is_file():
        return None
    lineage, wrapper = read_json(lineage_path), read_json(wrapper_path)
    rel = lineage.get("compatibility_attestation")
    expected_sha = lineage.get("compatibility_attestation_sha256")
    if not isinstance(rel, str) or not isinstance(expected_sha, str):
        return None
    attestation_path = safe_resolve(root, rel)
    if sha(attestation_path) != expected_sha:
        raise SummaryError("Compatibility attestation hash differs from wrapper lineage")
    if wrapper.get("compatibility_attestation", {}).get("path") != rel \
            or wrapper.get("compatibility_attestation", {}).get("sha256") != expected_sha \
            or lineage.get("outer_wrapper_plan_sha256") != sha(wrapper_path):
        raise SummaryError("Compatibility attestation is not bound by its wrapper plan")
    attestation = read_json(attestation_path)
    expected = {"protocol_id": "actaint-screen-compat-recovery-v1",
                "status": "validated_compatibility_recovery", "sample_id": sid,
                "stage": stage.get("stage"), "stage_key": stage.get("stage_key")}
    if any(attestation.get(k) != v for k, v in expected.items()):
        return None
    validation = attestation.get("validation") or {}
    if validation.get("passed") is not True or validation.get("nonrecoverable_errors") != [] \
            or attestation.get("raw_transport_status_preserved") != "mcp_tool_failed" \
            or attestation.get("recovery_does_not_claim_tool_calls_succeeded") is not True:
        return None
    art = attestation.get("artifacts") or {}
    meta_ref = art.get("meta")
    case_root = (root / Path(rel).parent.parent).resolve()
    if not isinstance(meta_ref, dict):
        return None
    attested_meta_path = safe_resolve(case_root, meta_ref.get("path"))
    verify_file(attested_meta_path, meta_ref)
    if attested_meta_path.resolve() != meta_path.resolve():
        raise SummaryError("Compatibility attestation points at another raw CLI task")
    review = art.get("review")
    if not isinstance(review, dict) or review.get("sha256") != EXPECTED_COMPAT_REVIEW_SHA:
        return None
    review_path = safe_resolve(case_root, review.get("path"))
    verify_file(review_path, review)
    if tokens(attestation.get("usage")) != tokens(meta.get("usage")) \
            or tokens(stage.get("usage")) != tokens(meta.get("usage")):
        raise SummaryError("Compatibility recovery usage differs from failed raw call")
    return {"path": rel, "sha256": expected_sha, "review_sha256": EXPECTED_COMPAT_REVIEW_SHA}


def _verify_pool_read_recovery(root: Path, roots: dict[str, Path], att_ref: dict[str, Any], sid: str,
                               stage: dict[str, Any], raw_meta_ref: dict[str, Any],
                               meta: dict[str, Any]) -> dict[str, Any]:
    """Validate a v2 offline recovery for a typed read_lines limit error.

    The manifest must bind the copied result, effective stage index/map and the
    exact attestation. The attestation remains diagnostic evidence; only the
    successful audited ranges support citations.
    """
    if att_ref.get("protocol_id") != "actaint-pool-screen-offline-recovery-v2":
        raise SummaryError("Unsupported Pool read-recovery protocol")
    att_path = safe_resolve(root, att_ref.get("path"))
    verify_file(att_path, att_ref)
    att = read_json(att_path)
    att_stage_key = att.get("stage_key")
    stage_suffix = str(att_stage_key).partition(":")[2]
    if att.get("protocol_id") != "actaint-pool-screen-offline-recovery-v2" \
            or att.get("sample_id") != sid or att_stage_key != stage.get("stage_key") \
            or (att.get("stage") is not None and att.get("stage") != stage.get("stage")) \
            or (att.get("stage") is None and
                (not att_stage_key.startswith(f"{stage.get('stage')}:") or att.get("payload_sha256") != stage_suffix)):
        raise SummaryError("Pool read-recovery attestation identity/protocol mismatch")
    if att.get("status") not in {"validated_offline_pool_read_recovery", "validated_offline_screen_recovery"}:
        raise SummaryError("Pool read-recovery attestation is not validated")
    if att.get("model_calls") != 0 or att.get("docker_calls") not in {0, None}:
        raise SummaryError("Pool offline recovery must not make model or Docker calls")
    if (att.get("usage") is not None and tokens(att.get("usage")) != tokens(meta.get("usage"))) \
            or tokens(stage.get("usage")) != tokens(meta.get("usage")):
        raise SummaryError("Pool recovery usage differs from the original started CLI task")
    validation = att.get("validation") or {}
    if validation.get("passed") is not True \
            or validation.get("validator") != "frozen judge_local_read_v4.validate_read_screening" \
            or validation.get("successful_read_lines") != 8 \
            or validation.get("successful_tool_calls") != 18 \
            or validation.get("failed_tool_calls") != 1 \
            or validation.get("all_citations_covered_by_successful_read_lines") is not True \
            or validation.get("all_quotes_exact_source_substrings") is not True:
        raise SummaryError("Pool recovery lacks the required frozen local-read validation")

    raw_artifacts = att.get("raw_failed_call_artifacts")
    if not isinstance(raw_artifacts, list):
        raise SummaryError("Pool recovery omits raw failed-call evidence references")
    raw_roles = set()
    raw_paths = {}
    for raw_ref in raw_artifacts:
        if not isinstance(raw_ref, dict) or raw_ref.get("root_id") != "v5_run" \
                or raw_ref.get("root_id") not in roots:
            raise SummaryError("Pool raw event/audit evidence must resolve to stopped v5 run")
        raw_path = safe_resolve(roots[raw_ref["root_id"]], raw_ref.get("path"))
        verify_file(raw_path, raw_ref)
        raw_roles.add(raw_path.name)
        raw_paths[raw_path.name] = raw_path
    required_suffixes = {"0006.cli-events.jsonl", "0006.source-reads.jsonl", "0006.cli-meta.json",
                         "0006.codex-reply.json", "0006.cli-final.txt", "0006.codex-job.json",
                         "0006.cli-prompt.txt", "0006.cli-system.txt", "0006.stage.json",
                         "catalog.json", "manifest.json"}
    if not all(any(name == suffix or name.endswith(suffix) for name in raw_roles) for suffix in required_suffixes):
        raise SummaryError("Pool attestation does not bind all raw events, audit and task inputs")
    attested_meta = [r for r in raw_artifacts if str(r.get("path", "")).endswith("0006.cli-meta.json")]
    if len(attested_meta) != 1 or attested_meta[0].get("sha256") != raw_meta_ref.get("sha256"):
        raise SummaryError("Pool recovery raw metadata is not the effective failed CLI call")
    audit_name = next(name for name in raw_paths if name.endswith("0006.source-reads.jsonl"))
    event_name = next(name for name in raw_paths if name.endswith("0006.cli-events.jsonl"))
    try:
        audit_rows = [json.loads(line) for line in raw_paths[audit_name].read_text(encoding="utf-8").splitlines() if line.strip()]
        event_rows = [json.loads(line) for line in raw_paths[event_name].read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SummaryError("Pool raw source audit/events are unreadable") from exc
    if len(audit_rows) != 19 or sum(row.get("ok") is True for row in audit_rows) != 18 \
            or sum(row.get("tool") == "read_lines" and row.get("ok") is True for row in audit_rows) != 8:
        raise SummaryError("Pool raw source audit does not show 18 successful tools/8 source reads")
    failed_reads = [row for row in audit_rows if row.get("ok") is False]
    if len(failed_reads) != 1 or failed_reads[0].get("sequence") != 3 \
            or failed_reads[0].get("tool") != "read_lines" \
            or failed_reads[0].get("error_code") != "line_limit_exceeded" \
            or failed_reads[0].get("path") != "RngRelayAuction.sol":
        raise SummaryError("Pool raw audit contains an unexpected failed tool")
    failed_arguments = failed_reads[0].get("arguments") or {}
    if failed_arguments.get("start_line") != 9380 or failed_arguments.get("end_line") != 9685:
        raise SummaryError("Pool raw audit failure range differs from the attested typed error")
    event_tools = []
    for event in event_rows:
        item = event.get("item") or {}
        if event.get("type") == "item.completed" and item.get("type") == "mcp_tool_call" \
                and item.get("server") == "case_sources":
            event_tools.append(item)
    if len(event_tools) != len(audit_rows):
        raise SummaryError("Pool MCP event count differs from the source audit")
    for event_tool, audit in zip(event_tools, audit_rows, strict=True):
        if event_tool.get("tool") != audit.get("tool") or event_tool.get("arguments") != audit.get("arguments"):
            raise SummaryError("Pool MCP event identity differs from audit row")
        if (event_tool.get("status") == "completed") != (audit.get("ok") is True):
            raise SummaryError("Pool MCP event status differs from audit outcome")
        if audit.get("ok") is False:
            content = ((event_tool.get("result") or {}).get("content") or [])
            try:
                error = json.loads(content[0].get("text", ""))
            except (IndexError, TypeError, json.JSONDecodeError) as exc:
                raise SummaryError("Pool failed MCP event has no typed error payload") from exc
            if error.get("error_code") != "line_limit_exceeded" \
                    or error.get("message") != "A read may return at most 300 lines":
                raise SummaryError("Pool failed MCP event is not the attested typed read-limit error")
    review = att.get("independent_review")
    if not isinstance(review, dict) or not isinstance(review.get("path"), str) \
            or not isinstance(review.get("sha256"), str) or review.get("artifact_count") != 8:
        raise SummaryError("Pool recovery lacks independent review binding")

    manifest_path = root / "recovery-manifest.json"
    if not manifest_path.is_file():
        raise SummaryError("Pool recovery manifest is missing")
    manifest = read_json(manifest_path)
    # v3 is explicitly a partial replay: it may contribute the one recovered
    # call's actual usage to effective cost, but it must never make the case
    # terminal or justify a population estimate.
    if manifest.get("protocol_id") != "actaint-pool-partial-cache-recovery-v3" \
            or manifest.get("status") != "partial_replay_ready" \
            or manifest.get("case_is_complete") is not False \
            or not isinstance(manifest.get("missing_stage_keys"), list) \
            or len(manifest.get("missing_stage_keys")) != 2 \
            or manifest.get("sample_id") != sid \
            or manifest.get("model_calls") != 0 or manifest.get("docker_calls") != 0:
        raise SummaryError("Pool partial-recovery manifest identity/status/budget invalid")
    if manifest.get("compatibility_attestation_sha256") != att_ref.get("sha256"):
        raise SummaryError("Pool recovery manifest does not bind the effective-stage attestation")
    if manifest.get("run_id") != roots["v5_run"].name \
            or manifest.get("cumulative_cli_tasks_before_recovery") != 29 \
            or manifest.get("cumulative_known_tokens_before_recovery") != 915748 \
            or manifest.get("accepted_old_unknown_usage_tasks") != 1 \
            or manifest.get("new_unknown_usage_tasks") != 0:
        raise SummaryError("Pool recovery manifest is not bound to the sealed v5 stopped state")
    stopped_seal_path = Path(__file__).resolve().parents[3] / \
        "experiments/11-actaint-buggy-batch/results/judge-cost-pilot-v5-finalization/stopped-run-seal.json"
    if not stopped_seal_path.is_file() or sha(stopped_seal_path) != manifest.get("parent_v5_stopped_seal_sha256"):
        raise SummaryError("Pool recovery manifest does not bind the v5 stopped-run seal")
    if sha(roots["v5_run"] / "run-progress.json") != manifest.get("parent_v5_run_progress_sha256") \
            or sha(roots["v5_run"] / "execution-plan.snapshot.json") != manifest.get("v5_execution_plan_sha256"):
        raise SummaryError("Pool recovery manifest does not bind the v5 progress/plan")
    if att_ref.get("path") != "case/screen-attestation.json":
        raise SummaryError("Pool attestation path differs from frozen recovery layout")
    expected_files = {
        "result_sha256": root / "case/result.incomplete.json",
        "effective_stage_index_sha256": root / "case/effective-stage-index.json",
        "effective_stage_map_sha256": root / "effective-stage-map.json",
        "responses_snapshot_sha256": root / "case/responses.snapshot.json",
    }
    for field, path in expected_files.items():
        if not path.is_file() or sha(path) != manifest.get(field):
            raise SummaryError(f"Pool recovery manifest {field} does not bind the expected file")
    manifest_artifacts = manifest.get("artifacts") or {}
    for role, relpath, digest_key in (("result", "case/result.incomplete.json", "result_sha256"),
                                      ("effective_stage_index", "case/effective-stage-index.json", "effective_stage_index_sha256"),
                                      ("effective_stage_map", "effective-stage-map.json", "effective_stage_map_sha256"),
                                      ("compatibility_attestation", "case/screen-attestation.json", "compatibility_attestation_sha256"),
                                      ("responses_snapshot", "case/responses.snapshot.json", "responses_snapshot_sha256")):
        ref = manifest_artifacts.get(role)
        if not isinstance(ref, dict) or ref.get("root_id") != "pool_offline_recovery" \
                or ref.get("path") != relpath or ref.get("sha256") != manifest.get(digest_key):
            raise SummaryError(f"Pool recovery manifest does not bind artifact role {role}")
    if not isinstance(manifest.get("artifacts", {}).get("responses_snapshot"), dict):
        raise SummaryError("Pool partial recovery omits response snapshot artifact binding")
    snapshot = read_json(root / "case/responses.snapshot.json")
    if snapshot.get("sample_id") != sid:
        raise SummaryError("Pool response snapshot sample identity mismatch")
    if snapshot.get("protocol_id") != "actaint-pool-partial-cache-recovery-v3" \
            or snapshot.get("case_is_complete") is not False \
            or snapshot.get("missing_stage_keys") != manifest.get("missing_stage_keys"):
        raise SummaryError("Pool response snapshot completion metadata differs from manifest")
    response_rows = snapshot.get("stages")
    if not isinstance(response_rows, dict) or len(response_rows) != 6:
        raise SummaryError("Pool response snapshot must contain exactly six cached response records")
    # Bind the snapshot to the partial effective map's stage keys. The map can
    # contain only a subset of all expected case stages; it must be a subset of
    # the exact snapshot keys, and the manifest explicitly says two remain.
    pool_map = read_json(root / "effective-stage-map.json")
    pool_cases = pool_map.get("effective_cases")
    pool_case = next((row for row in pool_cases or [] if row.get("sample_id") == sid), None)
    if not isinstance(pool_case, dict) or pool_case.get("case_status") != "evaluation_incomplete":
        raise SummaryError("Pool partial effective map must preserve evaluation_incomplete status")
    pool_stages = pool_case.get("effective_stages")
    if not isinstance(pool_stages, list) or len(pool_stages) != 6:
        raise SummaryError("Pool partial effective map must contain exactly six validated stages")
    map_keys = {row.get("stage_key") for row in pool_stages}
    missing_keys = set(manifest["missing_stage_keys"])
    if None in map_keys or map_keys != set(response_rows) or missing_keys & map_keys:
        raise SummaryError("Pool response snapshot and effective-stage keys disagree")
    for row in response_rows.values():
        response = row.get("response")
        response_bytes = (response.encode("utf-8") if isinstance(response, str) else
                          json.dumps(response, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8"))
        if not isinstance(row.get("response_sha256"), str) \
                or hashlib.sha256(response_bytes).hexdigest() != row["response_sha256"]:
            raise SummaryError("Pool response snapshot contains an unverified response")
    review_repo_rel = Path(review["path"])
    if review_repo_rel.is_absolute() or ".." in review_repo_rel.parts:
        raise SummaryError("Independent review path is unsafe")
    review_path = (Path(__file__).resolve().parents[3] / review_repo_rel).resolve()
    try:
        review_path.relative_to(Path(__file__).resolve().parents[3])
    except ValueError as exc:
        raise SummaryError("Independent review escaped repository") from exc
    verify_file(review_path, review)
    failure = (att.get("compatibility") or {}).get("failed_call")
    expected_failure = {"tool": "read_lines", "error_code": "line_limit_exceeded",
                        "path": "RngRelayAuction.sol", "start_line": 9380, "end_line": 9685,
                        "requested_lines": 306, "max_lines": 300, "source_audit_sequence": 3,
                        "mcp_server_message": "A read may return at most 300 lines"}
    if failure != expected_failure:
        raise SummaryError("Pool recovery does not bind the exact typed 306-line read limit failure")
    if meta.get("error_category") not in {"mcp_tool_failed", None}:
        raise SummaryError("Pool recovery raw task has an unrelated transport error")
    return {"path": att_ref["path"], "sha256": att_ref["sha256"],
            "protocol_id": att_ref["protocol_id"], "manifest_sha256": sha(manifest_path),
            "case_is_complete": False, "missing_stage_keys": manifest["missing_stage_keys"]}


def _weighted_estimate(case_rows: list[dict[str, Any]], strata: dict[str, dict[str, int]], metric: str) -> dict[str, Any]:
    if len(case_rows) != 10 or any(not c["normal_workflow"].get("complete") or
                                    c.get("case_status") not in {"completed", "completed_zero_task_no_report"}
                                    for c in case_rows):
        return {"available": False, "estimate": None, "remaining_110": None,
                "reason": "10-case pilot is not fully terminal with complete usage"}
    total = remaining = 0.0
    detail = {}
    for name, sw in strata.items():
        group = [c for c in case_rows if c["stratum"] == name]
        vals = [c["normal_workflow"][metric] for c in group]
        mean = sum(vals)/len(vals)
        total += sw["N_h"] * mean
        remaining += (sw["N_h"]-sw["n_h"]) * mean
        detail[name] = {"N_h": sw["N_h"], "n_h": sw["n_h"], "sample_mean": mean,
                        "estimated_total": sw["N_h"]*mean,
                        "estimated_remaining": (sw["N_h"]-sw["n_h"])*mean,
                        "models_observed": sorted({m for c in group for m in c["normal_workflow"].get("models", [])})}
    return {"available": True, "estimate": total, "remaining_110": remaining,
            "strata": detail, "confidence_interval": None,
            "method": "design-weighted point estimate N_h/n_h; small pilot, no precise CI"}


def summarize(prepared_dir: Path, run_dir: Path, selection_path: Path, pricing_path: Path,
              ledger_override: Path | None = None,
              effective_map_override: Path | None = None) -> dict[str, Any]:
    prepared_dir, run_dir = prepared_dir.resolve(), run_dir.resolve()
    selection = read_json(selection_path)
    pricing = read_json(pricing_path)
    chosen, strata = normalize_selection(selection)
    base_ledger_path = ledger_override.resolve() if ledger_override else prepared_dir / "usage-ledger.json"
    base_map_path = prepared_dir / "effective-stage-map.json"
    live_ledger_path = run_dir / "usage-ledger.live.json"
    live_map_path = run_dir / "effective-stage-map.live.json"
    base_ledger = read_json(base_ledger_path)
    prepared_map = read_json(base_map_path)
    if effective_map_override:
        base_map_path = effective_map_override.resolve()
        base_map = read_json(base_map_path)
    else:
        base_map = prepared_map
    live_ledger = read_json(live_ledger_path) if live_ledger_path.is_file() else None
    live_map = read_json(live_map_path) if live_map_path.is_file() else None
    roots = load_roots(base_ledger, prepared_map, base_map, *([live_ledger] if live_ledger else []),
                       *([live_map] if live_map else []))
    prepared_plan_path = prepared_dir / "plan.snapshot.json"
    prepared_plan = read_json(prepared_plan_path) if prepared_plan_path.is_file() else {}
    model_scope = prepared_plan.get("model_scope") or {}
    parent_model = model_key(model_scope.get("parent_model")) or "gpt-6-astra"
    pending_model = model_key(model_scope.get("pending_model")) or "gpt-6.1-sol"
    prepared_cases = {row.get("sample_id"): row for row in prepared_map.get("effective_cases", [])}
    default_models: dict[str, str] = {}
    for row in chosen.values():
        # Assignment is derived from the immutable prepared effective state, not
        # the mutable run status. Explicit per-call model fields still override it.
        prepared_case = prepared_cases.get(row["sample_id"], {})
        prepared_status = prepared_case.get("case_status")
        default_models[row["sample_id"]] = (parent_model if prepared_status in
            {"completed", "completed_zero_task_no_report"} else pending_model)
    ledgers = [base_ledger]
    if live_ledger:
        ledgers = [live_ledger]  # v4 live ledger is cumulative and inherits all parent entries.
    actual = _ledger_entries({"entries": [entry for d in ledgers for entry in d.get("entries", [])]},
                             roots, pricing, default_models)
    actual_summary = _sum_usage(actual)
    actual_by_effective = {}
    for entry in actual:
        actual_by_effective.setdefault((entry["sample_id"], entry.get("stage_key")), []).append(entry)

    map_doc = live_map or base_map
    map_cases = map_doc.get("effective_cases")
    if not isinstance(map_cases, list):
        raise SummaryError("Effective-stage map lacks effective_cases[]")
    by_sid = {r.get("sample_id"): r for r in map_cases}
    case_rows = []
    effective_calls = []
    for sid, sample in chosen.items():
        source = by_sid.get(sid)
        if not isinstance(source, dict):
            raise SummaryError(f"No effective status for selected sample {sid}")
        status = source.get("case_status")
        stages = source.get("effective_stages")
        if not isinstance(stages, list):
            raise SummaryError(f"Invalid effective_stages for {sid}")
        accepted_stages = []
        for stage in stages:
            if not isinstance(stage, dict) or not isinstance(stage.get("stage_key"), str):
                raise SummaryError(f"Malformed effective stage for {sid}")
            if stage.get("status") not in {"completed", "verified_cached_response", "validated_offline_recovery"}:
                raise SummaryError(f"Unexpected effective stage status for {sid}/{stage.get('stage_key')}")
            raw = stage.get("raw_meta")
            if raw is None:
                artifacts = stage.get("raw_artifacts")
                if isinstance(artifacts, list):
                    raw = next((a for a in artifacts if str(a.get("path", "")).endswith(".cli-meta.json")), None)
            if not isinstance(raw, dict) or raw.get("root_id") not in roots:
                raise SummaryError(f"Effective stage lacks a resolvable raw CLI metadata reference: {sid}/{stage['stage_key']}")
            raw_path = safe_resolve(roots[raw["root_id"]], raw.get("path"))
            verify_file(raw_path, raw)
            meta = read_json(raw_path)
            if meta.get("cli_process_started") is not True:
                raise SummaryError(f"Effective stage raw call was not started: {raw_path}")
            recovery_evidence = None
            if meta.get("status") not in {"completed", "success"}:
                pool_ref = stage.get("compatibility_attestation")
                if isinstance(pool_ref, dict):
                    pool_root_id = pool_ref.get("root_id")
                    if pool_root_id not in roots:
                        raise SummaryError("Pool recovery attestation root is unresolved")
                    recovery_evidence = _verify_pool_read_recovery(roots[pool_root_id], roots, pool_ref, sid,
                                                                   stage, raw, meta)
                elif not stage.get("recovery_artifacts"):
                    recovery_evidence = _verify_parent_compat_recovery(roots[raw["root_id"]], sid,
                                                                        stage, raw_path, meta)
                    if recovery_evidence is None:
                        raise SummaryError(f"Failed raw call lacks validated recovery evidence: {raw_path}")
                recovery_docs = []
                for recovery in stage.get("recovery_artifacts", []):
                    if recovery.get("root_id") not in roots:
                        raise SummaryError("Unresolvable recovery artifact root")
                    recovery_path = safe_resolve(roots[recovery["root_id"]], recovery.get("path"))
                    verify_file(recovery_path, recovery)
                    if recovery_path.suffix == ".json":
                        try:
                            recovery_doc = read_json(recovery_path)
                        except SummaryError:
                            continue
                        recovery_docs.append((recovery, recovery_path, recovery_doc))
                if stage.get("status") == "validated_offline_recovery" and not (
                        recovery_evidence and recovery_evidence.get("protocol_id") ==
                        "actaint-pool-screen-offline-recovery-v2"):
                    matched_attestations = [(r, p, d) for r, p, d in recovery_docs
                        if d.get("protocol_id") == "actaint-screen-offline-cache-recovery-v1"
                        and d.get("status") == "validated_offline_screen_recovery"
                        and d.get("sample_id") == sid and d.get("stage") == stage.get("stage")
                        and d.get("stage_key") == stage["stage_key"]]
                    if len(matched_attestations) != 1:
                        raise SummaryError(f"Offline-recovered stage must bind one identity-matched attestation: {sid}/{stage['stage_key']}")
                    att_ref, att_path, attestation = matched_attestations[0]
                    offline_root = roots[att_ref["root_id"]]
                    manifest_path = offline_root / "recovery-manifest.json"
                    if not manifest_path.is_file():
                        raise SummaryError(f"Offline recovery manifest is missing: {manifest_path}")
                    manifest = read_json(manifest_path)
                    if manifest.get("protocol_id") != "actaint-single-case-offline-v9-cache-replay-v1" \
                            or manifest.get("status") != "offline_replay_complete" \
                            or manifest.get("sample_id") != sid or manifest.get("model_calls") != 0:
                        raise SummaryError(f"Offline recovery manifest identity/status invalid: {manifest_path}")
                    for role, ref_value in (("attestation", att_ref),):
                        bound = manifest.get(role)
                        if not isinstance(bound, dict) or bound.get("path") != ref_value.get("path") \
                                or bound.get("sha256") != ref_value.get("sha256"):
                            raise SummaryError(f"Offline recovery manifest does not bind {role}: {manifest_path}")
                    for role in ("result", "effective_stage_index"):
                        bound = manifest.get(role)
                        matches = [r for r, _, _ in recovery_docs if r.get("path") == (bound or {}).get("path")
                                   and r.get("sha256") == (bound or {}).get("sha256")]
                        if not isinstance(bound, dict) or len(matches) != 1:
                            raise SummaryError(f"Offline recovery manifest does not bind {role}: {manifest_path}")
                    if tokens(attestation.get("usage")) != tokens(meta.get("usage")):
                        raise SummaryError(f"Offline recovery usage differs from raw started call: {raw_path}")
            candidates = actual_by_effective.get((sid, stage["stage_key"]), [])
            matched = [entry for entry in candidates if entry["raw_meta"].get("sha256") == raw.get("sha256")]
            if not matched:
                raise SummaryError(f"Effective stage raw call is absent from cumulative usage ledger: {sid}/{stage['stage_key']}")
            stage_usage = tokens(stage.get("usage"))
            if stage_usage is None or stage_usage != matched[0].get("usage"):
                raise SummaryError(f"Effective stage usage disagrees with cumulative ledger: {sid}/{stage['stage_key']}")
            model = model_key(stage.get("model")) or matched[0].get("model")
            if len({entry.get("model") for entry in matched}) > 1:
                raise SummaryError(f"Multiple models claim one effective raw call: {sid}/{stage['stage_key']}")
            stage = {**stage, "model": {"name": model} if model else stage.get("model")}
            if recovery_evidence:
                stage["validated_compatibility_recovery"] = recovery_evidence
            if any(s.get("stage_key") == stage["stage_key"] for s in accepted_stages):
                raise SummaryError(f"Duplicate effective stage key for {sid}: {stage['stage_key']}")
            accepted_stages.append(stage)
        observed_models = sorted({model_key(s.get("model")) for s in accepted_stages if model_key(s.get("model"))})
        assigned_model = default_models.get(sid)
        if observed_models and any(m != assigned_model for m in observed_models):
            raise SummaryError(f"Effective stage model differs from immutable assignment for {sid}")
        model_names = sorted(set(observed_models) | ({assigned_model} if assigned_model else set()))
        fallback_model = assigned_model if len(set(observed_models) | ({assigned_model} if assigned_model else set())) == 1 else None
        normal = _case_cost(accepted_stages, fallback_model, pricing)
        terminal = status in {"completed", "completed_zero_task_no_report"}
        if status == "completed_zero_task_no_report" and accepted_stages:
            raise SummaryError(f"Zero-task terminal case has effective stages: {sid}")
        if terminal and not accepted_stages:
            normal = _case_cost([], "gpt-6-astra", pricing)
        if not terminal:
            normal["complete"] = False
            normal["reason"] = f"case status {status!r} is not terminal"
        normal["models"] = model_names
        normal["assigned_model"] = assigned_model
        case_rows.append({"sample_id": sid, "case_id": sample.get("case_id"), "stratum": sample["stratum"],
                          "case_status": status, "human_review_status": source.get("human_review_status"),
                          "normal_workflow": normal, "effective_stages": accepted_stages})
        for stage in accepted_stages:
            u = tokens(stage.get("usage"))
            effective_calls.append({"sample_id": sid, "stage": stage.get("stage"),
                                    "stage_key": stage["stage_key"], "model": model_key(stage.get("model")),
                                    "usage": u, "status": stage.get("status")})

    estimates = {metric: _weighted_estimate(case_rows, strata, metric) for metric in
                 ("input_tokens", "cached_input_tokens", "uncached_input_tokens", "output_tokens",
                  "total_tokens", "credits_standard_equivalent")}
    # Empty stages are zero only for terminal cases. Without an observed screen, no screen estimate is made.
    stage_names = sorted({c["stage"] for c in effective_calls if c.get("stage")})
    by_stage: dict[str, Any] = {}
    for stage_name in stage_names:
        rows = []
        for case in case_rows:
            stage_list = [s for s in case["effective_stages"] if s.get("stage") == stage_name]
            cost = _case_cost(stage_list, None, pricing)
            cost["models"] = sorted({model_key(s.get("model")) for s in stage_list if model_key(s.get("model"))})
            rows.append({**case, "normal_workflow": cost})
        by_stage[stage_name] = {metric: _weighted_estimate(rows, strata, metric) for metric in
                                ("input_tokens", "cached_input_tokens", "output_tokens", "total_tokens",
                                 "credits_standard_equivalent")}
    if not any(c.get("stage") == "screen" for c in effective_calls):
        by_stage["screen"] = {metric: {"available": False, "estimate": None, "remaining_110": None,
                                      "reason": "No effective screen-stage observation"}
                              for metric in ("input_tokens", "cached_input_tokens", "output_tokens",
                                             "total_tokens", "credits_standard_equivalent")}

    model_mix = {}
    for c in case_rows:
        model_mix.setdefault(c["stratum"], set()).update(c["normal_workflow"].get("models", []))
    model_mix = {k: sorted(v) for k, v in model_mix.items()}
    complete = all(c["case_status"] in {"completed", "completed_zero_task_no_report"}
                   and c["normal_workflow"].get("complete") for c in case_rows)
    return {
        "schema_version": 1,
        "protocol_id": "actaint-judge-cost-pilot-v8-pool-recovery-summary",
        "artifacts": {"prepared_ledger": {"path": str(base_ledger_path), "sha256": sha(base_ledger_path)},
                      "prepared_effective_map": {"path": str(prepared_dir / "effective-stage-map.json"),
                                                  "sha256": sha(prepared_dir / "effective-stage-map.json")},
                      "effective_map_override": ({"path": str(base_map_path), "sha256": sha(base_map_path)}
                                                  if effective_map_override else None),
                      "live_ledger": ({"path": str(live_ledger_path), "sha256": sha(live_ledger_path)}
                                      if live_ledger_path.is_file() else None),
                      "live_effective_map": ({"path": str(live_map_path), "sha256": sha(live_map_path)}
                                             if live_map_path.is_file() else None),
                      "selection": {"path": str(selection_path.resolve()), "sha256": sha(selection_path)},
                      "pricing": {"path": str(pricing_path.resolve()), "sha256": sha(pricing_path)}},
        "design": {"population_n": 120, "sample_n": 10, "remaining_n": 110, "strata": strata,
                   "small_sample_note": "N_h/n_h design-weighted point estimates only; n_h=2 or 3, no precise CI.",
                   "mixed_model_strategy": {name: sorted({default_models[sid] for sid, row in chosen.items()
                                                           if row.get("stratum") == name}) for name in strata},
                   "single_model_population_estimate": False},
        "actual_spend": {**actual_summary, "started_calls": len(actual), "unknown_tasks":
                         [r["stable_task_id"] for r in actual if r["usage"] is None],
                         "unknown_is_not_zero": True, "calls": actual},
        "effective_workflow": {"all_10_terminal_and_usage_complete": complete,
                               "completed_cases": sum(c["case_status"] in {"completed", "completed_zero_task_no_report"} for c in case_rows),
                               "usage_complete_cases": sum(c["normal_workflow"].get("complete") is True for c in case_rows),
                               "cases": case_rows, "effective_calls": effective_calls,
                               "estimates": estimates, "by_stage": by_stage,
                               "estimate_scope": "fixed mixed-model strategy only; not all-Astra or all-Sol population cost"},
        "method_limits": ["Known actual spend excludes no unknown task; unknown tasks remain explicitly unknown.",
                          "Standard-equivalent credits are not actual subscription debit or API billing.",
                          "Normal cost uses only effective stages; failed/replaced calls remain actual spend only unless validated recovery is attached.",
                          "Mixed-model estimate applies only to this pilot's fixed model assignment and cannot be relabelled as a single-model estimate.",
                          "Uncompleted pilot cases block all population estimates; no straight-line upper bound is inferred."]}


def render_text(report: dict[str, Any]) -> str:
    actual, wf = report["actual_spend"], report["effective_workflow"]
    lines = ["ACTaint Judge 成本试点 v7", "",
             f"实际启动：{actual['started_calls']} 个CLI任务；已知 {actual['total_tokens']} tokens，unknown {actual['unknown_calls']}；",
             f"已知Standard等价credits：{actual['credits_standard_equivalent_known']}（实际扣额不可由此推知）。",
             f"正常有效流程：{wf['completed_cases']}/10 completed，{wf['usage_complete_cases']}/10 usage完整。",
             "估算策略：" + json.dumps(report["design"]["mixed_model_strategy"], ensure_ascii=False, sort_keys=True), ""]
    for metric, row in wf["estimates"].items():
        if not row["available"]:
            lines.append(f"- {metric}: 尚未完成，暂不估算")
        else:
            lines.append(f"- {metric}: 固定混合策略全120={row['estimate']}; 剩余110={row['remaining_110']}")
    lines += ["", "分层仅有2或3个样本，不提供精确置信区间；该结果不能代表统一使用单一模型的成本。",
              "未完成案例不会按零计入，未知实际调用也不会按零成本处理。"]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--prepared", type=Path, required=True)
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--selection", type=Path, required=True)
    ap.add_argument("--pricing", type=Path, required=True)
    ap.add_argument("--ledger", type=Path)
    ap.add_argument("--effective-map", type=Path)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    report = summarize(args.prepared, args.run_dir, args.selection, args.pricing,
                       args.ledger, args.effective_map)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    args.output.with_suffix(".txt").write_text(render_text(report), encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
