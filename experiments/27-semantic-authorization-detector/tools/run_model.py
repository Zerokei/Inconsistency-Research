#!/usr/bin/env python3
"""Prepare and execute isolated model tasks for experiment 27."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
from typing import Any

from exp27_support import (
    EXP_DIR,
    REPO_ROOT,
    canonical_bytes,
    load_json,
    rel,
    sha256_bytes,
    sha256_file,
    write_json,
)


CONFIG_PATH = EXP_DIR / "config/run-v1.json"
CONFIG_V2_PATH = EXP_DIR / "config/run-v2.json"
CONFIG_V3_PATH = EXP_DIR / "config/run-v3.json"
CONFIG_V4_PATH = EXP_DIR / "config/run-v4.json"
CONFIG_V5_PATH = EXP_DIR / "config/run-v5.json"
CONFIG_V6_PATH = EXP_DIR / "config/run-v6.json"
CONFIG_V7_PATH = EXP_DIR / "config/run-v7.json"
REQUESTS = EXP_DIR / "requests"
RAW_RESULTS = EXP_DIR / "results/raw"
LOCK_PATH = EXP_DIR / "results/.runner.lock"
CODEX = Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex")
DISABLED = [
    "shell_tool", "unified_exec", "apps", "plugins", "hooks", "multi_agent",
    "multi_agent_v2", "browser_use", "browser_use_external", "browser_use_full_cdp_access",
    "computer_use", "in_app_browser", "in_app_chat", "in_app_local_automation",
    "image_generation", "memories", "external_agent_memory_import", "shell_snapshot",
    "code_mode", "code_mode_host", "tool_suggest", "workspace_dependencies", "goals",
    "skill_search", "view_image", "sleep_tool", "remote_plugin",
]
SAFE_ENV = {
    "PATH", "HOME", "CODEX_HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "LANG", "LC_ALL",
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "http_proxy", "https_proxy",
    "all_proxy", "no_proxy", "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE",
}


class RunnerError(RuntimeError):
    pass


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def process_alive(pid: Any) -> bool:
    if not isinstance(pid, int):
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def stage_config(stage: str, config_path: Path = CONFIG_PATH) -> tuple[dict[str, Any], dict[str, Any]]:
    config = load_json(config_path)
    if not str(config["status"]).startswith("frozen_"):
        raise RunnerError("run config is not frozen")
    if config["model"] != "gpt-6-luna" or config["reasoning_effort"] != "high":
        raise RunnerError("run v1 requires gpt-6-luna / high")
    if config["tools"] is not False or config["automatic_semantic_retries"] != 0:
        raise RunnerError("tools must be disabled and automatic semantic retries must be zero")
    if config["concurrency"] != 1:
        raise RunnerError("run v1 requires single concurrency")
    if stage not in config["stages"]:
        raise RunnerError(f"unknown stage: {stage}")
    stage_value = config["stages"][stage]
    for path_key, hash_key in (
        ("instructions", "instructions_sha256"),
        ("response_schema", "response_schema_sha256"),
        ("input_index", "input_index_sha256"),
    ):
        if hash_key in stage_value:
            path = REPO_ROOT / stage_value[path_key]
            if sha256_file(path) != stage_value[hash_key]:
                raise RunnerError(f"frozen stage binding changed: {path_key}")
    return config, stage_value


def _prepare_triage_request(
    opaque_project_id: str,
    *,
    stage_name: str,
    config_path: Path,
    attempt_suffix: str | None = None,
) -> Path:
    config, stage = stage_config(stage_name, config_path)
    index_path = REPO_ROOT / stage["input_index"]
    index = load_json(index_path)
    rows = {item["opaque_project_id"]: item for item in index["inputs"]}
    if opaque_project_id not in rows:
        raise RunnerError(f"project is not in frozen triage input index: {opaque_project_id}")
    row = rows[opaque_project_id]
    input_path = REPO_ROOT / row["input_path"]
    if sha256_file(input_path) != row["sha256"]:
        raise RunnerError("triage input changed")
    input_payload = load_json(input_path)
    model_prompt = (
        "BEGIN NEUTRAL STATIC FACT INPUT\n"
        + canonical_bytes(input_payload).decode("utf-8")
        + "END NEUTRAL STATIC FACT INPUT\n"
    )
    if len(model_prompt) > stage["max_input_chars"]:
        raise RunnerError("triage input exceeds frozen character budget")
    instructions_path = REPO_ROOT / stage["instructions"]
    schema_path = REPO_ROOT / stage["response_schema"]
    request_id = f"{stage_name}-{opaque_project_id}"
    if attempt_suffix:
        if not attempt_suffix.replace("-", "").isalnum():
            raise RunnerError("attempt suffix must be alphanumeric or hyphenated")
        request_id = f"{request_id}-{attempt_suffix}"
    request = {
        "schema_version": "semantic-model-request-v1",
        "request_id": request_id,
        "stage": stage_name,
        "opaque_project_id": opaque_project_id,
        "model": config["model"],
        "reasoning_effort": config["reasoning_effort"],
        "model_context_window": config["model_context_window"],
        "tools": False,
        "automatic_semantic_retries": 0,
        "instructions_path": rel(instructions_path),
        "instructions_sha256": sha256_file(instructions_path),
        "response_schema_path": rel(schema_path),
        "response_schema_sha256": sha256_file(schema_path),
        "input_path": row["input_path"],
        "input_sha256": row["sha256"],
        "input_bytes": row["bytes"],
        "model_prompt_sha256": sha256_bytes(model_prompt.encode("utf-8")),
        "model_prompt": model_prompt,
    }
    if stage_name != "triage-v1":
        request["run_config_path"] = rel(config_path)
        request["run_config_sha256"] = sha256_file(config_path)
    path = REQUESTS / stage_name / f"{request_id}.json"
    write_json(path, request)
    return path


def prepare_triage_request(opaque_project_id: str, *, attempt_suffix: str | None = None) -> Path:
    return _prepare_triage_request(
        opaque_project_id,
        stage_name="triage-v1",
        config_path=CONFIG_PATH,
        attempt_suffix=attempt_suffix,
    )


def prepare_triage_v2_request(opaque_project_id: str, *, attempt_suffix: str | None = None) -> Path:
    return _prepare_triage_request(
        opaque_project_id,
        stage_name="triage-v2",
        config_path=CONFIG_V2_PATH,
        attempt_suffix=attempt_suffix,
    )


def prepare_all_triage() -> list[Path]:
    _, stage = stage_config("triage-v1")
    index = load_json(REPO_ROOT / stage["input_index"])
    return [prepare_triage_request(item["opaque_project_id"]) for item in index["inputs"]]


def _prepare_decision_request(
    opaque_project_id: str,
    *,
    stage_name: str,
    config_path: Path,
    attempt_suffix: str | None = None,
) -> Path:
    config, stage = stage_config(stage_name, config_path)
    index_path = REPO_ROOT / stage["input_index"]
    index = load_json(index_path)
    rows = {item["opaque_project_id"]: item for item in index["inputs"]}
    if opaque_project_id not in rows:
        raise RunnerError(f"project is not in frozen decision input index: {opaque_project_id}")
    row = rows[opaque_project_id]
    input_path = REPO_ROOT / row["path"]
    if sha256_file(input_path) != row["sha256"]:
        raise RunnerError("decision input changed")
    input_payload = load_json(input_path)
    model_prompt = (
        "BEGIN NEUTRAL STATIC DECISION INPUT\n"
        + canonical_bytes(input_payload).decode("utf-8")
        + "END NEUTRAL STATIC DECISION INPUT\n"
    )
    if len(model_prompt) > stage["max_input_chars"]:
        raise RunnerError("decision input exceeds frozen character budget")
    request_id = f"{stage_name}-{opaque_project_id}"
    if attempt_suffix:
        if not attempt_suffix.replace("-", "").isalnum():
            raise RunnerError("attempt suffix must be alphanumeric or hyphenated")
        request_id = f"{request_id}-{attempt_suffix}"
    instructions_path = REPO_ROOT / stage["instructions"]
    schema_path = REPO_ROOT / stage["response_schema"]
    request = {
        "schema_version": "semantic-model-request-v1",
        "request_id": request_id,
        "stage": stage_name,
        "opaque_project_id": opaque_project_id,
        "model": config["model"],
        "reasoning_effort": config["reasoning_effort"],
        "model_context_window": config["model_context_window"],
        "tools": False,
        "automatic_semantic_retries": 0,
        "instructions_path": rel(instructions_path),
        "instructions_sha256": sha256_file(instructions_path),
        "response_schema_path": rel(schema_path),
        "response_schema_sha256": sha256_file(schema_path),
        "input_path": row["path"],
        "input_sha256": row["sha256"],
        "input_bytes": row["bytes"],
        "model_prompt_sha256": sha256_bytes(model_prompt.encode("utf-8")),
        "model_prompt": model_prompt,
        "run_config_path": rel(config_path),
        "run_config_sha256": sha256_file(config_path),
    }
    path = REQUESTS / stage_name / f"{request_id}.json"
    write_json(path, request)
    return path


def prepare_decision_request(opaque_project_id: str, *, attempt_suffix: str | None = None) -> Path:
    return _prepare_decision_request(
        opaque_project_id,
        stage_name="decision-v1",
        config_path=CONFIG_V3_PATH,
        attempt_suffix=attempt_suffix,
    )


def prepare_decision_v11_request(opaque_project_id: str, *, attempt_suffix: str | None = None) -> Path:
    return _prepare_decision_request(
        opaque_project_id,
        stage_name="decision-v1.1",
        config_path=CONFIG_V4_PATH,
        attempt_suffix=attempt_suffix,
    )


def prepare_decision_v12_request(opaque_project_id: str, *, attempt_suffix: str | None = None) -> Path:
    return _prepare_decision_request(
        opaque_project_id,
        stage_name="decision-v1.2",
        config_path=CONFIG_V5_PATH,
        attempt_suffix=attempt_suffix,
    )


def prepare_decision_v13_request(opaque_project_id: str, *, attempt_suffix: str | None = None) -> Path:
    return _prepare_decision_request(
        opaque_project_id,
        stage_name="decision-v1.3",
        config_path=CONFIG_V6_PATH,
        attempt_suffix=attempt_suffix,
    )


def prepare_decision_v2_request(opaque_project_id: str, *, attempt_suffix: str | None = None) -> Path:
    return _prepare_decision_request(
        opaque_project_id,
        stage_name="decision-v2",
        config_path=CONFIG_V7_PATH,
        attempt_suffix=attempt_suffix,
    )


def prepare_all_decisions() -> list[Path]:
    config, _ = stage_config("decision-v1", CONFIG_V3_PATH)
    return [prepare_decision_request(project) for project in config["execution_order"]]


def prepare_all_decisions_v11() -> list[Path]:
    config, _ = stage_config("decision-v1.1", CONFIG_V4_PATH)
    return [prepare_decision_v11_request(project) for project in config["execution_order"]]


def prepare_all_decisions_v12() -> list[Path]:
    config, _ = stage_config("decision-v1.2", CONFIG_V5_PATH)
    return [prepare_decision_v12_request(project) for project in config["execution_order"]]


def prepare_all_decisions_v13() -> list[Path]:
    config, _ = stage_config("decision-v1.3", CONFIG_V6_PATH)
    return [prepare_decision_v13_request(project) for project in config["execution_order"]]


def prepare_all_decisions_v2() -> list[Path]:
    config, _ = stage_config("decision-v2", CONFIG_V7_PATH)
    return [prepare_decision_v2_request(project) for project in config["execution_order"]]


def validate_triage(request: dict[str, Any], parsed: dict[str, Any]) -> None:
    if parsed.get("schema_version") != "semantic-triage-wire-v1":
        raise RunnerError("unexpected triage output schema")
    if parsed.get("opaque_project_id") != request["opaque_project_id"]:
        raise RunnerError("triage output belongs to another project")
    input_payload = load_json(REPO_ROOT / request["input_path"])
    required = input_payload["output_contract"]["required_entry_refs"]
    entries = {item["entry_ref"]: item for item in input_payload["candidate_queue"]}
    decisions = parsed.get("entry_decisions")
    if not isinstance(decisions, list):
        raise RunnerError("triage decisions must be an array")
    refs = [item.get("entry_ref") for item in decisions]
    if len(refs) != len(set(refs)) or set(refs) != set(required):
        missing = sorted(set(required) - set(refs))
        extra = sorted(set(refs) - set(required))
        raise RunnerError(f"triage entry coverage mismatch missing={missing} extra={extra}")
    expand_count = 0
    for decision in decisions:
        entry = entries[decision["entry_ref"]]
        selected = decision.get("selected_effect_refs")
        if not isinstance(selected, list) or len(selected) != len(set(selected)):
            raise RunnerError("selected effect references must be a unique array")
        allowed = {item["effect_ref"] for item in entry["reachable_effects"]}
        if not set(selected) <= allowed:
            raise RunnerError(f"triage selected an unreachable effect: {decision['entry_ref']}")
        if len(selected) > input_payload["output_contract"]["max_effect_refs_per_entry"]:
            raise RunnerError("triage selected too many effects for one entry")
        if decision["decision"] == "expand":
            expand_count += 1
        elif selected:
            raise RunnerError("non-expand decision selected effects")
    if expand_count > input_payload["output_contract"]["max_expanded_entries"]:
        raise RunnerError("triage exceeded expanded-entry budget")


def validate_triage_v2(request: dict[str, Any], parsed: dict[str, Any]) -> None:
    if parsed.get("schema_version") != "semantic-triage-wire-v2":
        raise RunnerError("unexpected triage v2 output schema")
    if parsed.get("opaque_project_id") != request["opaque_project_id"]:
        raise RunnerError("triage v2 output belongs to another project")
    input_payload = load_json(REPO_ROOT / request["input_path"])
    entries = {item["entry_ref"]: item for item in input_payload["candidate_queue"]}
    attestation = parsed.get("coverage_attestation") or {}
    if attestation.get("catalog_entry_count") != len(entries):
        raise RunnerError("triage v2 catalog count mismatch")
    for key in ("complete_queue_considered", "queue_tail_considered", "omitted_entries_are_not_safe"):
        if attestation.get(key) is not True:
            raise RunnerError(f"triage v2 coverage attestation failed: {key}")
    selected_entries = parsed.get("selected_entries")
    if not isinstance(selected_entries, list):
        raise RunnerError("triage v2 selected entries must be an array")
    refs = [item.get("entry_ref") for item in selected_entries]
    if len(refs) != len(set(refs)) or not set(refs) <= set(entries):
        raise RunnerError("triage v2 selected duplicate or unknown entries")
    if len(refs) > input_payload["output_contract"]["max_expanded_entries"]:
        raise RunnerError("triage v2 exceeded expanded-entry budget")
    for selected in selected_entries:
        effects = selected.get("selected_effect_refs")
        if not isinstance(effects, list) or len(effects) != len(set(effects)):
            raise RunnerError("triage v2 effect references must be a unique array")
        allowed = {item["effect_ref"] for item in entries[selected["entry_ref"]]["reachable_effects"]}
        if not set(effects) <= allowed:
            raise RunnerError("triage v2 selected an unreachable effect")
        if len(effects) > input_payload["output_contract"]["max_effect_refs_per_entry"]:
            raise RunnerError("triage v2 selected too many effects for one entry")


def normalize_triage_v2(request: dict[str, Any], parsed: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Enforce controller-owned selection limits without semantic resampling."""
    input_payload = load_json(REPO_ROOT / request["input_path"])
    known_entries = {item["entry_ref"]: item for item in input_payload["candidate_queue"]}
    limit = input_payload["output_contract"]["max_expanded_entries"]
    selected = parsed.get("selected_entries")
    if not isinstance(selected, list):
        raise RunnerError("triage v2 selected entries must be an array")
    retained = []
    dropped_duplicates = []
    dropped_over_budget = []
    dropped_duplicate_effects: dict[str, list[str]] = {}
    dropped_unreachable_effects: dict[str, list[str]] = {}
    dropped_over_budget_effects: dict[str, list[str]] = {}
    seen = set()
    for item in selected:
        ref = item.get("entry_ref")
        if ref not in known_entries:
            raise RunnerError("triage v2 selected an unknown entry")
        if ref in seen:
            dropped_duplicates.append(ref)
            continue
        seen.add(ref)
        if len(retained) >= limit:
            dropped_over_budget.append(ref)
            continue
        normalized_item = dict(item)
        raw_effects = item.get("selected_effect_refs")
        if not isinstance(raw_effects, list):
            raise RunnerError("triage v2 effect references must be an array")
        allowed = {
            effect["effect_ref"]
            for effect in known_entries[ref]["reachable_effects"]
        }
        effect_limit = input_payload["output_contract"]["max_effect_refs_per_entry"]
        normalized_effects = []
        seen_effects = set()
        for effect_ref in raw_effects:
            if effect_ref in seen_effects:
                dropped_duplicate_effects.setdefault(ref, []).append(effect_ref)
                continue
            seen_effects.add(effect_ref)
            if effect_ref not in allowed:
                dropped_unreachable_effects.setdefault(ref, []).append(effect_ref)
                continue
            if len(normalized_effects) >= effect_limit:
                dropped_over_budget_effects.setdefault(ref, []).append(effect_ref)
                continue
            normalized_effects.append(effect_ref)
        normalized_item["selected_effect_refs"] = normalized_effects
        retained.append(normalized_item)
    normalized = dict(parsed)
    normalized["selected_entries"] = retained
    diagnostic = {
        "input_selected_entries": len(selected),
        "retained_selected_entries": len(retained),
        "dropped_duplicate_entry_refs": dropped_duplicates,
        "dropped_over_budget_entry_refs": dropped_over_budget,
        "dropped_duplicate_effect_refs": dropped_duplicate_effects,
        "dropped_unreachable_effect_refs": dropped_unreachable_effects,
        "dropped_over_budget_effect_refs": dropped_over_budget_effects,
        "semantic_resampling": False,
    }
    return normalized, diagnostic


def _walk_dicts(value: Any):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk_dicts(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_dicts(child)


def _collect_handles(value: Any) -> set[str]:
    prefixes = (
        "entry-", "trace27-", "fn-", "guard-", "effect-", "call-",
        "flow-", "var-", "src27-", "object-", "state-", "unresolved-",
        "lifecycle-", "closure27-", "relation27-", "authority27-",
    )
    handles: set[str] = set()
    if isinstance(value, str):
        if value.startswith(prefixes):
            handles.add(value)
    elif isinstance(value, dict):
        for child in value.values():
            handles.update(_collect_handles(child))
    elif isinstance(value, list):
        for child in value:
            handles.update(_collect_handles(child))
    return handles


def _collect_claim_reference_handles(value: Any) -> set[str]:
    """Collect exact input-handle fields from a decision claim.

    Free-text fields may legitimately begin with a copied handle while adding
    an explanation, so they are not parsed as references.  The frozen claim
    contract instead exposes explicit scalar/list reference fields; every
    handle placed in one of those fields must exist in the supplied input.
    """
    scalar_keys = {
        "entry_ref", "frame_ref", "effect_ref", "object_ref", "subject_ref",
        "principal_id",
    }
    list_keys = {
        "fact_queries", "effect_refs", "guard_refs", "evidence_refs",
        "binding_evidence", "beneficiary_principal_refs",
    }
    prefixes = (
        "entry-", "trace27-", "fn-", "guard-", "effect-", "call-",
        "flow-", "var-", "src27-", "object-", "state-", "unresolved-",
        "lifecycle-", "closure27-", "relation27-", "authority27-",
    )
    handles: set[str] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            if key in scalar_keys and isinstance(child, str) and child.startswith(prefixes):
                handles.add(child)
            elif key in list_keys and isinstance(child, list):
                handles.update(
                    item for item in child
                    if isinstance(item, str) and item.startswith(prefixes)
                )
            if isinstance(child, (dict, list)):
                handles.update(_collect_claim_reference_handles(child))
    elif isinstance(value, list):
        for child in value:
            if isinstance(child, (dict, list)):
                handles.update(_collect_claim_reference_handles(child))
    return handles


def validate_decision(request: dict[str, Any], parsed: dict[str, Any]) -> None:
    if parsed.get("schema_version") != "semantic-decision-wire-v1":
        raise RunnerError("unexpected decision output schema")
    if parsed.get("opaque_project_id") != request["opaque_project_id"]:
        raise RunnerError("decision output belongs to another project")
    input_payload = load_json(REPO_ROOT / request["input_path"])
    expected_entries = {
        item["entry_ref"]: item for item in input_payload["entries"]
    }
    attestation = parsed.get("coverage_attestation") or {}
    if attestation.get("selected_entry_count") != len(expected_entries):
        raise RunnerError("decision selected-entry count mismatch")
    if attestation.get("all_selected_entries_reviewed") is not True:
        raise RunnerError("decision did not attest complete selected-entry review")
    if attestation.get("omitted_entries_are_not_safe") is not True:
        raise RunnerError("decision treated omissions as safe")
    reviews = parsed.get("entry_reviews")
    if not isinstance(reviews, list):
        raise RunnerError("decision entry reviews must be an array")
    review_refs = [item.get("entry_ref") for item in reviews]
    if len(review_refs) != len(set(review_refs)) or set(review_refs) != set(expected_entries):
        raise RunnerError("decision entry-review coverage mismatch")
    claims = parsed.get("claims")
    if not isinstance(claims, list) or len(claims) > input_payload["output_contract"]["max_claims"]:
        raise RunnerError("decision claims violate the frozen budget")
    claim_ids = [item.get("claim_id") for item in claims]
    if len(claim_ids) != len(set(claim_ids)) or any(not item for item in claim_ids):
        raise RunnerError("decision claim identifiers must be unique and non-empty")
    claim_by_id = {item["claim_id"]: item for item in claims}
    referenced_claims = set()
    for review in reviews:
        ids = review.get("claim_ids")
        if not isinstance(ids, list) or not set(ids) <= set(claim_by_id):
            raise RunnerError("entry review references an unknown claim")
        referenced_claims.update(ids)
        if review["disposition"] == "candidate_violation":
            if not ids or not any(
                claim_by_id[item]["disposition"] == "candidate_violation"
                for item in ids
            ):
                raise RunnerError("candidate review lacks a candidate-violation claim")
    if referenced_claims != set(claim_by_id):
        raise RunnerError("decision emitted an unreferenced claim")
    known_handles = _collect_handles(input_payload)
    # An entry may retain more model-selected effect handles than the compact
    # packet materializes as target traces.  Those handles are still supplied
    # input facts and the prompt permits citing them; semantic evidence quality
    # is adjudicated later.  Reject only effects absent from the whole input.
    known_effects = {
        handle for handle in known_handles if handle.startswith("effect-")
    }
    known_frame_handles = {
        handle for handle in known_handles
        if handle.startswith(("fn-", "call-", "trace27-"))
    }
    allowed_source_refs = {
        canonical_bytes(item["claim_source_ref"])
        for item in input_payload["source_ref_catalog"]
    }
    for claim in claims:
        unknown_claim_handles = _collect_claim_reference_handles(claim) - known_handles
        if unknown_claim_handles:
            raise RunnerError(
                "claim cites input handles absent from the supplied facts: "
                + ", ".join(sorted(unknown_claim_handles))
            )
        if claim.get("disposition") == "candidate_violation" and claim.get("direction") not in {"escape", "blocked"}:
            raise RunnerError("candidate-violation claim has a non-violation direction")
        origin = claim.get("origin") or {}
        expected_detector_version = input_payload["output_contract"].get(
            "detector_version", "semantic-direct-v1"
        )
        if (
            origin.get("detector") != "semantic_direct"
            or origin.get("detector_version") != expected_detector_version
        ):
            raise RunnerError(
                f"claim origin does not identify {expected_detector_version}"
            )
        if origin.get("run_id") != request["opaque_project_id"]:
            raise RunnerError("claim run id does not match the opaque project")
        if not set(origin.get("fact_queries", [])) <= known_handles:
            raise RunnerError("claim cites an unknown fact query handle")
        for entrypoint in claim.get("entrypoints", []):
            ref = entrypoint.get("entry_ref")
            if ref not in expected_entries:
                raise RunnerError("claim cites an entry outside the reviewed selection")
            if entrypoint.get("canonical_name") != expected_entries[ref]["canonical_name"]:
                raise RunnerError("claim entry canonical name mismatch")
        if not set(claim.get("effect", {}).get("effect_refs", [])) <= known_effects:
            raise RunnerError("claim cites an unknown effect")
        for frame in claim.get("execution", {}).get("frames", []):
            # authorization-claim-v1 leaves frame_ref as an opaque input handle.
            # A model can identify execution evidence by its function, by the
            # concrete call edge that enters it, or by the supplied trace that
            # materializes the ordered frame sequence.  All three are
            # source-bound opaque handles under the frozen schema.
            if frame.get("frame_ref") not in known_frame_handles:
                raise RunnerError("claim cites an unknown execution frame")
            if not set(frame.get("effect_refs", [])) <= known_effects:
                raise RunnerError("claim frame cites an unknown effect")
        for value in _walk_dicts(claim):
            if {
                "source_id", "virtual_path", "sha256", "start_line", "end_line"
            } <= set(value):
                if canonical_bytes(value) not in allowed_source_refs:
                    raise RunnerError("claim source reference is not copied from the supplied catalog")


def _task_count() -> int:
    return sum(1 for _ in RAW_RESULTS.glob("*/metadata.json"))


@contextmanager
def exclusive_runner_slot():
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOCK_PATH.open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RunnerError("another experiment 27 model task is running") from exc
        yield


def run_request(request_path: Path) -> dict[str, Any]:
    request = load_json(request_path)
    run_config_path = REPO_ROOT / request.get("run_config_path", rel(CONFIG_PATH))
    if request.get("run_config_sha256") and sha256_file(run_config_path) != request["run_config_sha256"]:
        raise RunnerError("run config changed after request preparation")
    config, _ = stage_config(request["stage"], run_config_path)
    destination = RAW_RESULTS / request["request_id"]
    destination.mkdir(parents=True, exist_ok=True)
    metadata_path = destination / "metadata.json"
    request_sha256 = sha256_file(request_path)
    if metadata_path.exists():
        prior = load_json(metadata_path)
        if prior.get("request_sha256") != request_sha256:
            raise RunnerError("existing attempt belongs to another request")
        prior["observed_process_alive"] = process_alive(prior.get("child_pid"))
        return prior
    if _task_count() >= config["max_cli_tasks"]:
        raise RunnerError("experiment 27 CLI task budget exhausted")
    if not CODEX.is_file():
        raise RunnerError(f"Codex CLI not found: {CODEX}")
    instructions_path = REPO_ROOT / request["instructions_path"]
    schema_path = REPO_ROOT / request["response_schema_path"]
    input_path = REPO_ROOT / request["input_path"]
    if sha256_file(instructions_path) != request["instructions_sha256"]:
        raise RunnerError("instructions changed after request preparation")
    if sha256_file(schema_path) != request["response_schema_sha256"]:
        raise RunnerError("response schema changed after request preparation")
    if sha256_file(input_path) != request["input_sha256"]:
        raise RunnerError("model input changed after request preparation")
    if sha256_bytes(request["model_prompt"].encode("utf-8")) != request["model_prompt_sha256"]:
        raise RunnerError("model prompt hash mismatch")
    env = {key: value for key, value in os.environ.items() if key in SAFE_ENV}
    version = subprocess.run([str(CODEX), "--version"], env=env, capture_output=True, text=True)
    login = subprocess.run([str(CODEX), "login", "status"], env=env, capture_output=True, text=True)
    if version.returncode or login.returncode or "Logged in using ChatGPT" not in login.stdout + login.stderr:
        raise RunnerError("working ChatGPT subscription login required; inference not started")
    metadata: dict[str, Any] = {
        "schema_version": "semantic-model-attempt-v1",
        "status": "starting",
        "request_id": request["request_id"],
        "stage": request["stage"],
        "opaque_project_id": request["opaque_project_id"],
        "request_path": rel(request_path),
        "request_sha256": request_sha256,
        "model": request["model"],
        "reasoning_effort": request["reasoning_effort"],
        "started_at": utc(),
        "timeout_seconds": config["timeout_seconds"],
        "automatic_retries": 0,
        "tools_disabled": DISABLED,
        "tool_events": [],
        "errors": [],
        "cli_version": version.stdout.strip(),
    }
    write_json(metadata_path, metadata, replace=True)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="ac27-isolated-") as temp_name:
        work = Path(temp_name)
        isolated_instructions = work / "instructions.md"
        isolated_instructions.write_bytes(instructions_path.read_bytes())
        isolated_schema = work / "response.schema.json"
        isolated_schema.write_bytes(schema_path.read_bytes())
        final_file = work / "response.txt"
        command = [
            str(CODEX), "exec", "--strict-config", "--ignore-user-config", "--ignore-rules",
            "--skip-git-repo-check", "--ephemeral", "--sandbox", "read-only", "--json",
            "--color", "never", "--model", request["model"], "--cd", str(work),
            "--output-schema", str(isolated_schema), "--output-last-message", str(final_file),
        ]
        settings = {
            "model_reasoning_effort": request["reasoning_effort"],
            "forced_login_method": "chatgpt",
            "model_provider": "openai",
            "model_context_window": request["model_context_window"],
            "approval_policy": "never",
            "web_search": "disabled",
            "project_doc_max_bytes": 0,
            "skills.max_context_tokens": 1,
            "model_instructions_file": str(isolated_instructions),
            "developer_instructions": "",
            "mcp_servers": {},
            "check_for_update_on_startup": False,
        }
        for key, value in settings.items():
            encoded = "{}" if value == {} else json.dumps(value)
            command += ["-c", f"{key}={encoded}"]
        for feature in DISABLED:
            command += ["--disable", feature]
        command += ["--enable", "skip_host_skill_discovery", "-"]
        metadata["cli_arguments"] = [part.replace(temp_name, "<isolated-temp-dir>") for part in command[1:]]
        try:
            with (destination / "events.jsonl").open("x", encoding="utf-8") as events, (destination / "stderr.log").open("x", encoding="utf-8") as stderr:
                child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=events, stderr=stderr, env=env, cwd=work, text=True, start_new_session=True)
                metadata.update(status="running", child_pid=child.pid)
                write_json(metadata_path, metadata, replace=True)
                try:
                    child.communicate(request["model_prompt"], timeout=config["timeout_seconds"])
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGTERM)
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait()
                    metadata["errors"].append("request_timeout")
                metadata["exit_code"] = child.returncode
            for line in (destination / "events.jsonl").read_text(encoding="utf-8").splitlines():
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    metadata["errors"].append("malformed_event")
                    continue
                if event.get("type") == "turn.completed":
                    metadata["usage"] = event.get("usage", {})
                if event.get("type") in {"error", "turn.failed"}:
                    metadata["errors"].append(event)
                item = event.get("item", {})
                if item.get("type") not in {None, "agent_message", "reasoning", "error"}:
                    metadata["tool_events"].append(item)
            output = final_file.read_text(encoding="utf-8") if final_file.exists() else ""
            if output:
                (destination / "output.txt").write_text(output, encoding="utf-8")
                metadata["output_sha256"] = sha256_bytes(output.encode("utf-8"))
            if metadata.get("exit_code") or metadata["errors"] or metadata["tool_events"] or not output:
                raise RunnerError("execution, isolation, or output completeness check failed")
            if not metadata.get("usage") and config["stop_on_missing_usage"]:
                raise RunnerError("usage missing; budget safety stop")
            parsed = json.loads(output)
            if request["stage"] == "triage-v1":
                validate_triage(request, parsed)
                metadata["expanded_entries"] = sum(item["decision"] == "expand" for item in parsed["entry_decisions"])
            elif request["stage"] == "triage-v2":
                parsed, normalization = normalize_triage_v2(request, parsed)
                validate_triage_v2(request, parsed)
                metadata["expanded_entries"] = len(parsed["selected_entries"])
                metadata["normalization"] = normalization
            elif request["stage"] in {
                "decision-v1", "decision-v1.1", "decision-v1.2", "decision-v1.3",
                "decision-v2",
            }:
                validate_decision(request, parsed)
                metadata["reviewed_entries"] = len(parsed["entry_reviews"])
                metadata["claims"] = len(parsed["claims"])
                metadata["candidate_violation_claims"] = sum(
                    item["disposition"] == "candidate_violation"
                    for item in parsed["claims"]
                )
            else:
                raise RunnerError("unsupported model stage")
            write_json(destination / "parsed.json", parsed)
            metadata["model_status"] = parsed["status"]
            metadata["status"] = "ok" if parsed["status"] == "completed" else parsed["status"]
        except Exception as exc:
            metadata["status"] = "failed"
            metadata["errors"].append(str(exc))
        finally:
            metadata["completed_at"] = utc()
            metadata["latency_seconds"] = round(time.monotonic() - started, 3)
            write_json(metadata_path, metadata, replace=True)
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    prepare_parser = sub.add_parser("prepare-triage")
    prepare_parser.add_argument("--project")
    prepare_parser.add_argument("--attempt-suffix")
    run_parser = sub.add_parser("run")
    run_parser.add_argument("request")
    run_smoke = sub.add_parser("run-smoke-triage")
    run_smoke.add_argument("--attempt-suffix")
    prepare_v2 = sub.add_parser("prepare-triage-v2")
    prepare_v2.add_argument("--project", required=True)
    run_v2 = sub.add_parser("run-triage-v2")
    run_v2.add_argument("--project", required=True)
    run_v2.add_argument("--attempt-suffix")
    prepare_decision = sub.add_parser("prepare-decision")
    prepare_decision.add_argument("--project")
    run_decision = sub.add_parser("run-decision")
    run_decision.add_argument("--project", required=True)
    run_decision.add_argument("--attempt-suffix")
    prepare_decision_v11 = sub.add_parser("prepare-decision-v1.1")
    prepare_decision_v11.add_argument("--project")
    run_decision_v11 = sub.add_parser("run-decision-v1.1")
    run_decision_v11.add_argument("--project", required=True)
    run_decision_v11.add_argument("--attempt-suffix")
    prepare_decision_v12 = sub.add_parser("prepare-decision-v1.2")
    prepare_decision_v12.add_argument("--project")
    run_decision_v12 = sub.add_parser("run-decision-v1.2")
    run_decision_v12.add_argument("--project", required=True)
    run_decision_v12.add_argument("--attempt-suffix")
    prepare_decision_v13 = sub.add_parser("prepare-decision-v1.3")
    prepare_decision_v13.add_argument("--project")
    run_decision_v13 = sub.add_parser("run-decision-v1.3")
    run_decision_v13.add_argument("--project", required=True)
    run_decision_v13.add_argument("--attempt-suffix")
    prepare_decision_v2 = sub.add_parser("prepare-decision-v2")
    prepare_decision_v2.add_argument("--project")
    run_decision_v2 = sub.add_parser("run-decision-v2")
    run_decision_v2.add_argument("--project", required=True)
    run_decision_v2.add_argument("--attempt-suffix")
    args = parser.parse_args()
    if args.command == "prepare-triage":
        if args.attempt_suffix and not args.project:
            raise RunnerError("attempt suffix requires one explicit project")
        paths = [prepare_triage_request(args.project, attempt_suffix=args.attempt_suffix)] if args.project else prepare_all_triage()
        for path in paths:
            print(rel(path))
        return
    if args.command == "run":
        with exclusive_runner_slot():
            metadata = run_request(REPO_ROOT / args.request)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return
    if args.command == "run-smoke-triage":
        config = load_json(CONFIG_PATH)
        for project in config["smoke_projects"]:
            path = prepare_triage_request(project, attempt_suffix=args.attempt_suffix)
            with exclusive_runner_slot():
                metadata = run_request(path)
            print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return
    if args.command == "prepare-triage-v2":
        path = prepare_triage_v2_request(args.project)
        print(rel(path))
        return
    if args.command == "run-triage-v2":
        path = prepare_triage_v2_request(args.project, attempt_suffix=args.attempt_suffix)
        with exclusive_runner_slot():
            metadata = run_request(path)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return
    if args.command == "prepare-decision":
        paths = [prepare_decision_request(args.project)] if args.project else prepare_all_decisions()
        for path in paths:
            print(rel(path))
        return
    if args.command == "run-decision":
        path = prepare_decision_request(args.project, attempt_suffix=args.attempt_suffix)
        with exclusive_runner_slot():
            metadata = run_request(path)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return
    if args.command == "prepare-decision-v1.1":
        paths = [prepare_decision_v11_request(args.project)] if args.project else prepare_all_decisions_v11()
        for path in paths:
            print(rel(path))
        return
    if args.command == "run-decision-v1.1":
        path = prepare_decision_v11_request(args.project, attempt_suffix=args.attempt_suffix)
        with exclusive_runner_slot():
            metadata = run_request(path)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return
    if args.command == "prepare-decision-v1.2":
        paths = [prepare_decision_v12_request(args.project)] if args.project else prepare_all_decisions_v12()
        for path in paths:
            print(rel(path))
        return
    if args.command == "run-decision-v1.2":
        path = prepare_decision_v12_request(args.project, attempt_suffix=args.attempt_suffix)
        with exclusive_runner_slot():
            metadata = run_request(path)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return
    if args.command == "prepare-decision-v1.3":
        paths = [prepare_decision_v13_request(args.project)] if args.project else prepare_all_decisions_v13()
        for path in paths:
            print(rel(path))
        return
    if args.command == "run-decision-v1.3":
        path = prepare_decision_v13_request(args.project, attempt_suffix=args.attempt_suffix)
        with exclusive_runner_slot():
            metadata = run_request(path)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return
    if args.command == "prepare-decision-v2":
        paths = [prepare_decision_v2_request(args.project)] if args.project else prepare_all_decisions_v2()
        for path in paths:
            print(rel(path))
        return
    if args.command == "run-decision-v2":
        path = prepare_decision_v2_request(args.project, attempt_suffix=args.attempt_suffix)
        with exclusive_runner_slot():
            metadata = run_request(path)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

