#!/usr/bin/env python3
"""Run the isolated policy, hypothesis and validation stages of experiment 13.

Preparing requests never starts inference. Each request has one immutable
attempt, with no automatic retry. A new run label consumes the same global
22-task budget; it does not reset it.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time
from typing import Any


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
MANIFEST = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
REQUESTS = HERE / "requests"
RAW_RESULTS = HERE / "results" / "raw"
FACT_RESULTS = HERE / "results" / "facts"
STAGES = ("policy", "hypothesis", "validation")
FACTS_PROJECTION_VERSION_V3 = "compact-fact-inventory-v3"
FACTS_PROJECTION_VERSION = "compact-fact-inventory-v4"
SOURCE_REF_FIELDS = ("source_id", "start_line", "end_line")
SOURCE_REF_FIELDS_V2 = ("source_id", "start_line", "end_line", "quote")
MODEL_CONTEXT_WINDOW = 872_000
CLI_TASK_BUDGET = 22
CONTEXT_INPUT_SOFT_LIMIT_BYTES = 2_800_000
CONTEXT_INPUT_SOFT_LIMIT_CHARS = 950_000
CONTEXT_INPUT_HARD_LIMIT_CHARS = 1_048_576
SCHEMA_BINDING_VERSION = "fact-and-parent-id-bounds-v1"
WIRE_SCHEMA_VERSION_V1 = "keyed-required-id-collections-v1"
WIRE_SCHEMA_VERSION_V2 = "sparse-policy-operations-v2"
WIRE_SCHEMA_VERSION = "relational-policy-coverage-v3"
WIRE_SCHEMA_VERSIONS = {WIRE_SCHEMA_VERSION_V1, WIRE_SCHEMA_VERSION_V2, WIRE_SCHEMA_VERSION}
CODEX = Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex")

# Import by path: experiment 12 also has a module named "schema" and may be
# loaded in the same offline test process.
_spec = importlib.util.spec_from_file_location("ac13_runner_schema", HERE / "tools" / "schema.py")
if _spec is None or _spec.loader is None:
    raise RuntimeError("experiment-13 stage schema module is unavailable")
stage_schemas = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(stage_schemas)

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


def sha256(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def save_json(path: Path, value: Any, *, immutable: bool = False) -> None:
    data = json_bytes(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    if immutable:
        try:
            with path.open("xb") as handle:
                handle.write(data)
        except FileExistsError:
            if path.read_bytes() != data:
                raise RunnerError(f"frozen artifact differs: {path}")
        return
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RunnerError(f"{label} unavailable or invalid: {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise RunnerError(f"{label} must be an object: {path}")
    return value


def _relative(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT.resolve()))
    except ValueError as exc:
        raise RunnerError(f"artifact escaped the research workspace: {path}") from exc


def _check_protocol() -> None:
    detector, budget = MANIFEST["detector"], MANIFEST["budget"]
    if detector.get("model") != "gpt-6-luna" or detector.get("reasoning_effort") != "high":
        raise RunnerError("experiment 13 requires gpt-6-luna / high")
    if detector.get("tools") is not False or detector.get("automatic_retries") != 0:
        raise RunnerError("experiment 13 requires tools off and zero automatic retries")
    if detector.get("model_context_window") != MODEL_CONTEXT_WINDOW:
        raise RunnerError("experiment 13 requires an explicit model_context_window of 872000")
    if detector.get("input_context_soft_limit_bytes") != CONTEXT_INPUT_SOFT_LIMIT_BYTES:
        raise RunnerError("experiment 13 requires an explicit 2800000-byte input context soft limit")
    if (detector.get("input_context_soft_limit_chars") != CONTEXT_INPUT_SOFT_LIMIT_CHARS
            or detector.get("input_context_hard_limit_chars") != CONTEXT_INPUT_HARD_LIMIT_CHARS):
        raise RunnerError("experiment 13 requires explicit 950000/1048576 character input limits")
    if budget.get("concurrency") != 1 or budget.get("max_cli_tasks") != CLI_TASK_BUDGET:
        raise RunnerError(f"experiment 13 requires concurrency one and a total budget of {CLI_TASK_BUDGET} tasks")
    if budget.get("stop_on_missing_usage") is not True:
        raise RunnerError("experiment 13 must stop on missing usage")
    _missing_usage_waiver_configs()
    timeout = detector.get("timeout_seconds")
    if not isinstance(timeout, int) or isinstance(timeout, bool) or timeout <= 0:
        raise RunnerError("detector timeout_seconds must be a positive integer")


def _missing_usage_waiver_configs() -> dict[str, dict[str, Any]]:
    """Validate the one explicitly authorized, artifact-bound usage waiver.

    The experiment still stops on every other missing-usage attempt. This
    declaration is protocol metadata, not a token estimate and not a rewrite
    of the frozen failed attempt.
    """
    entries = MANIFEST.get("budget", {}).get("missing_usage_waivers")
    if not isinstance(entries, list) or len(entries) > 1:
        raise RunnerError("experiment 13 permits at most one artifact-bound missing-usage waiver")
    required = {
        "request_id", "request_sha256", "hashes_sha256", "artifact_sha256",
        "classification", "authorized_scope",
    }
    artifact_names = {"events.jsonl", "metadata.json", "output.txt", "stderr.log", "usage.json"}
    result: dict[str, dict[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != required:
            raise RunnerError("missing-usage waiver fields differ from the exact protocol")
        request_id = entry.get("request_id")
        artifacts = entry.get("artifact_sha256")
        digests = [entry.get("request_sha256"), entry.get("hashes_sha256")]
        if (not isinstance(request_id, str) or not request_id
                or request_id in result
                or not isinstance(artifacts, dict) or set(artifacts) != artifact_names
                or any(not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None
                       for value in [*digests, *artifacts.values()])
                or entry.get("classification") != "post_turn_started_timeout_usage_unknown"
                or entry.get("authorized_scope") != "one_exact_attempt"):
            raise RunnerError("missing-usage waiver is not an exact artifact-bound timeout authorization")
        result[request_id] = entry
    return result


def _sample_ids() -> set[str]:
    return {group["sample_id"] for group in MANIFEST["groups"]}


def _check_identity(sample_id: str, stage: str, run_label: str) -> None:
    if not isinstance(sample_id, str) or sample_id not in _sample_ids():
        raise RunnerError(f"unknown neutral sample: {sample_id}")
    if not isinstance(stage, str) or stage not in STAGES:
        raise RunnerError(f"unknown detector stage: {stage}")
    if not isinstance(run_label, str) or (run_label and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", run_label)):
        raise RunnerError("run label must be lowercase alphanumeric/hyphen")


def _prompt_version(stage: str) -> str:
    if stage not in STAGES:
        raise RunnerError(f"unknown detector stage: {stage}")
    versions = MANIFEST["detector"].get("prompt_versions", {name: "v1" for name in STAGES})
    version = versions.get(stage) if isinstance(versions, dict) else None
    if not isinstance(version, str) or not re.fullmatch(r"v[1-9][0-9]*", version):
        raise RunnerError(f"invalid or missing manifest prompt version for {stage}")
    return version


def _request_id(sample_id: str, stage: str, run_label: str, *, prompt_version: str | None = None) -> str:
    _check_identity(sample_id, stage, run_label)
    version = _prompt_version(stage) if prompt_version is None else prompt_version
    if not isinstance(version, str) or not re.fullmatch(r"v[1-9][0-9]*", version):
        raise RunnerError("invalid request prompt version")
    return f"{sample_id}-{stage}-{version}" + (f"-{run_label}" if run_label else "")


def _request_prompt_version(request: dict[str, Any]) -> str:
    version = request.get("prompt_version")
    if version is None:
        prefix = f"{request['sample_id']}-{request['stage']}-"
        suffix = f"-{request['run_label']}" if request.get("run_label") else ""
        identity = request["request_id"]
        version = identity[len(prefix):len(identity)-len(suffix) if suffix else None] if identity.startswith(prefix) else ""
    if not isinstance(version, str) or not re.fullmatch(r"v[1-9][0-9]*", version):
        raise RunnerError("invalid historical request prompt version")
    return version


def _parent_label(sample_id: str, stage: str, run_label: str, parent_run_label: str | None) -> str | None:
    _check_identity(sample_id, stage, run_label)
    if stage == "policy":
        if parent_run_label is not None:
            raise RunnerError("policy stage cannot use parent_run_label")
        return None
    parent = run_label if parent_run_label is None else parent_run_label
    _check_identity(sample_id, stage, parent)
    return parent


def _schema(stage: str, wire_version: str = WIRE_SCHEMA_VERSION) -> dict[str, Any]:
    try:
        return stage_schemas.schema_for(stage, wire_version=wire_version)
    except KeyError as exc:
        raise RunnerError(f"unknown detector stage: {stage}") from exc


def bound_schema(stage: str, facts: dict[str, Any], *, policy: dict[str, Any] | None = None,
                 hypotheses: dict[str, Any] | None = None,
                 projection_version: str = FACTS_PROJECTION_VERSION,
                 wire_version: str = WIRE_SCHEMA_VERSION) -> dict[str, Any]:
    """Bind input identities, keeping generated IDs and additional local IDs open.

    ID enums are shared through $defs/$ref rather than copied at every use.
    Empty domains forbid their containing arrays, avoiding invalid empty enums.
    """
    domains = {
        "operation_id": {item["operation_id"] for item in facts["operations"]},
        "effect_id": {item["effect_id"] for item in facts["effects"]},
        # Citations are bounded to the complete deterministic parser inventory,
        # not only the compact model-visible projection. The projection may
        # compress duplicate or contextual records while retaining their stable
        # IDs in the full inventory; those IDs must remain valid in outputs.
        "parser_fact_id": {item["fact_id"] for item in facts["parser_facts"]},
        "source_id": {item["source_id"] for item in facts["sources"]},
    }
    if stage in {"hypothesis", "validation"}:
        if policy is None or policy.get("status") != "completed":
            raise RunnerError(f"{stage} bound schema requires a completed policy")
        for item in policy["additional_items"]:
            domains["operation_id" if item["item_kind"] == "operation" else "effect_id"].add(item["local_id"])
        domains["policy_id"] = {item["policy_id"] for item in policy["policy_evidence"]}
        domains["relation_id"] = {item["relation_id"] for item in policy["relations"]}
    if stage == "validation":
        if hypotheses is None or hypotheses.get("status") != "completed":
            raise RunnerError("validation bound schema requires completed hypotheses")
        domains["hypothesis_id"] = {item["hypothesis_id"] for item in hypotheses["hypotheses"]}
    aliases = {name: name for name in domains}
    aliases.update({name + "s": name for name in domains})
    aliases["policy_evidence_ids"] = "policy_id"
    # A JSON clone breaks shared TEXT/SOURCE_REF objects in the base schemas;
    # binding one identifier must never constrain unrelated text fields.
    schema = json.loads(json.dumps(_schema(stage, wire_version)))
    definitions = {}

    def reference(domain: str) -> dict[str, str]:
        definitions[domain] = {"type": "string", "minLength": 1, "enum": sorted(domains[domain])}
        return {"$ref": f"#/$defs/{domain}"}

    def bind(node: dict[str, Any], field: str | None = None) -> bool:
        kind = node.get("type")
        domain = aliases.get(field)
        if domain in domains:
            if kind == "string":
                if not domains[domain]:
                    return True
                node.clear()
                node.update(reference(domain))
                return False
            if kind == "array" and node.get("items", {}).get("type") == "string":
                if domains[domain]:
                    node["items"] = reference(domain)
                else:
                    node["maxItems"] = 0
        if kind == "object":
            required = set(node.get("required", []))
            impossible = False
            for key, child in node.get("properties", {}).items():
                if bind(child, key) and key in required:
                    impossible = True
            return impossible
        if kind == "array":
            original_items = json.loads(json.dumps(node["items"]))
            if bind(node["items"]):
                node["maxItems"] = 0
                node["items"] = original_items
            return node.get("minItems", 0) > node.get("maxItems", float("inf"))
        return False

    if bind(schema):
        raise RunnerError(f"{stage} has no possible output for its bound inventories")
    schema["$defs"] = definitions
    return schema


def _wire_collections(stage: str, facts: dict[str, Any], *, policy: dict[str, Any] | None = None,
                      hypotheses: dict[str, Any] | None = None,
                      wire_version: str = WIRE_SCHEMA_VERSION) -> dict[str, tuple[str, list[str]]]:
    operations = {item["operation_id"] for item in facts["operations"]}
    effects = {item["effect_id"] for item in facts["effects"]}
    if stage != "policy" and policy is not None:
        for item in policy["additional_items"]:
            (operations if item["item_kind"] == "operation" else effects).add(item["local_id"])
    if stage == "policy":
        fixed = {"operation_coverage": ("operation_id", sorted(operations)),
                 "effect_coverage": ("effect_id", sorted(effects))}
        if wire_version == WIRE_SCHEMA_VERSION_V1:
            fixed["operations"] = ("operation_id", sorted(operations))
        return fixed
    if stage == "hypothesis":
        return {"operation_reviews": ("operation_id", sorted(operations)),
                "effect_reviews": ("effect_id", sorted(effects))}
    if stage == "validation" and hypotheses is not None:
        return {"hypothesis_reviews": ("hypothesis_id", sorted(item["hypothesis_id"] for item in hypotheses["hypotheses"]))}
    raise RunnerError(f"missing wire inventory for {stage}")


def wire_schema(stage: str, facts: dict[str, Any], *, policy: dict[str, Any] | None = None,
                hypotheses: dict[str, Any] | None = None,
                projection_version: str = FACTS_PROJECTION_VERSION,
                wire_version: str = WIRE_SCHEMA_VERSION) -> dict[str, Any]:
    """Require keyed coverage with protocol-specific policy model sparsity."""
    if wire_version not in WIRE_SCHEMA_VERSIONS:
        raise RunnerError(f"unknown wire schema version: {wire_version}")
    schema = bound_schema(stage, facts, policy=policy, hypotheses=hypotheses,
                          projection_version=projection_version, wire_version=wire_version)
    definitions = schema["$defs"]

    def keyed(values: dict[str, Any], identity: str, ids: list[str], name: str) -> dict[str, Any]:
        value = json.loads(json.dumps(values))
        if identity not in value.get("properties", {}):
            raise RunnerError(f"wire value schema is missing its identity: {identity}")
        value["properties"].pop(identity)
        value["required"] = [field for field in value["required"] if field != identity]
        definitions[name] = value
        return {"type": "object", "additionalProperties": False,
                "properties": {key: {"$ref": f"#/$defs/{name}"} for key in ids}, "required": ids}

    for field, (identity, ids) in _wire_collections(stage, facts, policy=policy, hypotheses=hypotheses,
                                                     wire_version=wire_version).items():
        value_schema = schema["properties"][field]["items"]
        if stage == "validation":
            value_schema["properties"]["obligations"] = keyed(
                value_schema["properties"]["obligations"]["items"], "obligation",
                list(stage_schemas.PROOF_OBLIGATIONS), "wire_obligation_value")
        schema["properties"][field] = keyed(value_schema, identity, ids, f"wire_{field}_value")
    return schema


def normalize_wire_output(stage: str, document: Any, facts: dict[str, Any], *,
                          policy: dict[str, Any] | None = None,
                          hypotheses: dict[str, Any] | None = None,
                          wire_version: str = WIRE_SCHEMA_VERSION) -> tuple[dict[str, Any], dict[str, Any]]:
    if not isinstance(document, dict):
        raise RunnerError("wire output must be an object")
    result = dict(document)
    if wire_version not in WIRE_SCHEMA_VERSIONS:
        raise RunnerError(f"unknown wire schema version: {wire_version}")
    metadata = {"version": wire_version, "identity_fields_inserted": 0, "collections": []}

    def rows(value: Any, identity: str, expected: list[str], path: str) -> list[dict[str, Any]]:
        if not isinstance(value, dict) or set(value) != set(expected):
            actual = set(value) if isinstance(value, dict) else set()
            raise RunnerError(f"wire fixed-ID coverage mismatch at {path}; missing={sorted(set(expected)-actual)}, extra={sorted(actual-set(expected))}")
        converted = []
        for key in expected:
            item = value[key]
            if not isinstance(item, dict) or identity in item:
                raise RunnerError(f"wire value must omit {identity} at {path}.{key}")
            converted.append({identity: key, **item})
        metadata["identity_fields_inserted"] += len(converted)
        metadata["collections"].append({"path": path, "identity_field": identity, "count": len(converted)})
        return converted

    for field, (identity, ids) in _wire_collections(stage, facts, policy=policy, hypotheses=hypotheses,
                                                     wire_version=wire_version).items():
        result[field] = rows(document.get(field), identity, ids, f"$.{field}")
    if stage == "validation":
        for review in result["hypothesis_reviews"]:
            review["obligations"] = rows(review.get("obligations"), "obligation", list(stage_schemas.PROOF_OBLIGATIONS),
                                         f"$.hypothesis_reviews.{review['hypothesis_id']}.obligations")
    return result, metadata


def _resolve_schema(schema: dict[str, Any]) -> dict[str, Any]:
    definitions = schema.get("$defs", {})
    cached, active = {}, set()

    def resolve(value: Any) -> Any:
        if isinstance(value, list):
            return [resolve(child) for child in value]
        if not isinstance(value, dict):
            return value
        if "$ref" in value:
            ref = value["$ref"]
            if not isinstance(ref, str) or not ref.startswith("#/$defs/") or ref[8:] not in definitions:
                raise RunnerError(f"unsupported local schema reference: {ref}")
            if len(value) == 1:
                if ref in active:
                    raise RunnerError(f"cyclic local schema reference: {ref}")
                if ref not in cached:
                    active.add(ref)
                    cached[ref] = resolve(definitions[ref[8:]])
                    active.remove(ref)
                return cached[ref]
            return resolve({**definitions[ref[8:]], **{key: child for key, child in value.items() if key != "$ref"}})
        return {key: resolve(child) for key, child in value.items() if key != "$defs"}

    return resolve(schema)


def validate(value: Any, schema: dict[str, Any]) -> None:
    resolved = _resolve_schema(schema)
    try:
        stage_schemas.validate(value, resolved)
    except ValueError as exc:
        raise RunnerError(str(exc)) from exc

    def check_maximum(item: Any, node: dict[str, Any]) -> None:
        if node.get("type") == "array":
            if "maxItems" in node and len(item) > node["maxItems"]:
                raise RunnerError("output array exceeds bound maxItems")
            for child in item:
                check_maximum(child, node["items"])
        elif node.get("type") == "object":
            for key, child in item.items():
                if key in node.get("properties", {}):
                    check_maximum(child, node["properties"][key])

    check_maximum(value, resolved)


def _decode_output(text: str) -> Any:
    value = text.strip()
    if value.startswith("```json") and value.endswith("```"):
        value = value[7:-3].strip()
    try:
        def unique_pairs(pairs):
            result = {}
            for key, child in pairs:
                if key in result:
                    raise RunnerError(f"duplicate JSON object key in model output: {key}")
                result[key] = child
            return result
        document = json.loads(value, object_pairs_hook=unique_pairs)
    except json.JSONDecodeError as exc:
        raise RunnerError(f"invalid JSON output: {exc}") from exc
    return document


def parse_output(text: str, schema: dict[str, Any]) -> dict[str, Any]:
    document = _decode_output(text)
    validate(document, schema)
    return document


def _operation_source_bindings(facts: dict[str, Any]) -> dict[str, str]:
    return {item["operation_id"]: item["source_id"] for item in facts.get("operations", [])
            if isinstance(item, dict) and isinstance(item.get("operation_id"), str)
            and isinstance(item.get("source_id"), str)}


def canonicalize_citations(document: Any, sources: dict[str, str], *,
                           operation_sources: dict[str, str] | None = None) -> tuple[Any, dict[str, Any]]:
    """Repair only citation spans using exact quotes and deterministic location."""
    metadata = {"version": "exact-quote-span-v1", "references_checked": 0,
                "references_changed": 0, "changes": []}

    operation_sources = operation_sources or {}

    def visit(value: Any, path: str, preferred_source: str | None = None) -> Any:
        if isinstance(value, list):
            return [visit(child, f"{path}[{index}]", preferred_source) for index, child in enumerate(value)]
        if not isinstance(value, dict):
            return value
        local_preferred = preferred_source
        operation_id = value.get("operation_id")
        operation_ids = value.get("operation_ids")
        if isinstance(operation_id, str) and operation_id in operation_sources:
            local_preferred = operation_sources[operation_id]
        elif isinstance(operation_ids, list) and operation_ids:
            bound_sources = {operation_sources[child] for child in operation_ids if child in operation_sources}
            if len(bound_sources) == 1 and all(child in operation_sources for child in operation_ids):
                local_preferred = next(iter(bound_sources))
        if set(SOURCE_REF_FIELDS) <= set(value):
            identity, quote = value["source_id"], value["quote"]
            source = sources.get(identity) if isinstance(identity, str) else None
            if not isinstance(source, str) or not isinstance(quote, str) or not quote:
                raise RunnerError(f"invalid citation source/quote at {path}")

            def locate(text: str) -> list[tuple[int, int]]:
                found = []
                cursor = 0
                while (offset := text.find(quote, cursor)) >= 0:
                    start = text.count("\n", 0, offset) + 1
                    end = text.count("\n", 0, offset + len(quote) - 1) + 1
                    found.append((start, end))
                    cursor = offset + 1
                return found

            matches = locate(source)
            start, end = value["start_line"], value["end_line"]
            selection = "unique_exact_quote"
            selected_identity = identity
            if not matches:
                preferred_matches = locate(sources[local_preferred]) if local_preferred in sources else []
                if len(preferred_matches) == 1:
                    selected_identity, chosen = local_preferred, preferred_matches[0]
                    matches = preferred_matches
                    selection = "operation_bound_exact_quote"
                else:
                    cross_source = [(candidate_id, match) for candidate_id, text in sources.items()
                                    for match in locate(text)]
                    if len(cross_source) != 1:
                        raise RunnerError(
                            f"citation quote is not verbatim in its declared source and is not uniquely attributable at {path}")
                    selected_identity, chosen = cross_source[0]
                    matches = [chosen]
                    selection = "unique_exact_quote_across_sources"
            elif len(matches) == 1:
                chosen = matches[0]
            else:
                if not isinstance(start, int) or isinstance(start, bool) or not isinstance(end, int) or isinstance(end, bool) or start < 1 or end < start:
                    raise RunnerError(f"ambiguous citation has no valid declared span at {path}")
                candidates = [match for match in matches if match[0] <= end and match[1] >= start]
                if len(candidates) != 1:
                    raise RunnerError(f"ambiguous citation quote cannot be uniquely located at {path}")
                chosen = candidates[0]
                selection = "unique_declared_span_overlap"
            metadata["references_checked"] += 1
            result = dict(value)
            result["source_id"] = selected_identity
            result["start_line"], result["end_line"] = chosen
            if identity != selected_identity or (start, end) != chosen:
                metadata["references_changed"] += 1
                change = {"path": path, "source_id": selected_identity,
                    "original_start_line": start, "original_end_line": end,
                    "start_line": chosen[0], "end_line": chosen[1],
                    "quote_sha256": sha256(quote), "exact_match_count": len(matches), "selection": selection}
                if identity != selected_identity:
                    change["original_source_id"] = identity
                metadata["changes"].append(change)
            return result
        return {key: visit(child, f"{path}.{key}", local_preferred) for key, child in value.items()}

    return visit(document, "$"), metadata


def _bundle(sample_id: str) -> tuple[Path, str]:
    path = HERE / "inputs" / sample_id / "bundle.txt"
    try:
        return path, path.read_bytes().decode("utf-8")
    except (OSError, UnicodeError) as exc:
        raise RunnerError(f"prepared input missing for {sample_id}; run tools/prepare.py") from exc


def _instructions(stage: str, *, prompt_version: str | None = None) -> tuple[Path, str]:
    version = _prompt_version(stage) if prompt_version is None else prompt_version
    if not isinstance(version, str) or not re.fullmatch(r"v[1-9][0-9]*", version):
        raise RunnerError("invalid instruction prompt version")
    path = HERE / "prompts" / f"{stage}-{version}.md"
    try:
        return path, path.read_bytes().decode("utf-8")
    except (OSError, UnicodeError) as exc:
        raise RunnerError(f"stage instructions missing: {path}") from exc


def _prompt_hashes(versions: dict[str, str] | None = None) -> dict[str, str]:
    selected = versions or {stage: _prompt_version(stage) for stage in STAGES}
    return {stage: sha256(_instructions(stage, prompt_version=selected[stage])[1]) for stage in STAGES}


def _source_texts(bundle: str, facts: dict[str, Any]) -> dict[str, str]:
    """Bind neutral fact source IDs to the exact source bytes in the bundle."""
    marker = re.compile(r"\n?BEGIN SOLIDITY SOURCE (.+?) SHA256 ([0-9a-f]{64})\n")
    matches = list(marker.finditer(bundle))
    if not matches:
        raise RunnerError("neutral bundle contains no Solidity sources")
    by_file = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(bundle)
        text = bundle[match.end():end]
        ending = "\nEND SOLIDITY SOURCE\n"
        if not text.endswith(ending):
            raise RunnerError(f"source terminator missing from bundle: {match.group(1)}")
        text = text[:-len(ending)]
        if sha256(text) != match.group(2) or match.group(1) in by_file:
            raise RunnerError(f"source digest/identity mismatch in bundle: {match.group(1)}")
        by_file[match.group(1)] = (text, match.group(2))
    if not isinstance(facts["sources"], list):
        raise RunnerError("facts sources must be an array")
    result, seen = {}, set()
    for source in facts["sources"]:
        if not isinstance(source, dict):
            raise RunnerError("facts source must be an object")
        identity, file = source.get("source_id"), source.get("file", source.get("display_name"))
        digest = source.get("source_sha256", source.get("sha256"))
        if not isinstance(identity, str) or not identity.strip() or identity in result:
            raise RunnerError("facts source_id is missing or duplicated")
        if not isinstance(file, str) or file not in by_file or file in seen or digest != by_file[file][1]:
            raise RunnerError(f"facts source does not match the frozen bundle: {file}")
        text = by_file[file][0]
        if "text" in source and source["text"] != text:
            raise RunnerError(f"facts source text differs from the frozen bundle: {file}")
        result[identity] = text
        seen.add(file)
    if seen != set(by_file):
        raise RunnerError("facts source inventory does not cover the frozen bundle")
    return result


def _facts_result(sample_id: str, bundle_sha256: str) -> tuple[Path, dict[str, Any]]:
    path = FACT_RESULTS / f"{sample_id}.json"
    facts = _read_json(path, "source-derived facts; run tools/facts.py")
    required = {"sample_id", "input_bundle_sha256", "operations", "effects", "parser_facts", "sources", "diagnostics"}
    missing = sorted(required - set(facts))
    if missing:
        raise RunnerError(f"facts missing required fields: {missing}")
    if facts["sample_id"] != sample_id:
        raise RunnerError(f"facts sample mismatch for {sample_id}")
    if facts["input_bundle_sha256"] != bundle_sha256:
        raise RunnerError(f"facts do not match the frozen bundle for {sample_id}")
    for field, key in (("operations", "operation_id"), ("effects", "effect_id"), ("parser_facts", "fact_id")):
        records = facts[field]
        if not isinstance(records, list):
            raise RunnerError(f"facts {field} must be an array")
        ids = []
        for item in records:
            identity = item.get(key) if isinstance(item, dict) else None
            if not isinstance(identity, str) or not identity.strip():
                raise RunnerError(f"facts {field} contains a missing {key}")
            ids.append(identity)
        if len(ids) != len(set(ids)):
            raise RunnerError(f"facts {field} contains duplicate {key}")
    operation_ids = {item["operation_id"] for item in facts["operations"]}
    for effect in facts["effects"]:
        if effect.get("operation_id") not in operation_ids:
            raise RunnerError(f"facts effect has unknown operation_id: {effect['effect_id']}")
    _source_texts(_bundle(sample_id)[1], facts)
    return path, facts


def _check_stage_output(stage: str, document: dict[str, Any], facts: dict[str, Any], *,
                        policy: dict[str, Any] | None = None,
                        hypotheses: dict[str, Any] | None = None,
                        projection_version: str = FACTS_PROJECTION_VERSION,
                        wire_version: str = WIRE_SCHEMA_VERSION) -> None:
    try:
        bundle = _bundle(facts["sample_id"])[1]
        if sha256(bundle) != facts["input_bundle_sha256"]:
            raise RunnerError("facts bundle hash changed before output validation")
        sources = _source_texts(bundle, facts)
        canonical, _ = canonicalize_citations(
            document, sources, operation_sources=_operation_source_bindings(facts))
        if canonical != document:
            raise RunnerError(f"{stage} document has noncanonical citation spans")
        validate(document, bound_schema(stage, facts, policy=policy, hypotheses=hypotheses,
                                        projection_version=projection_version,
                                        wire_version=wire_version))
        # Exact quote bytes and canonical spans have been checked above. This
        # also handles trailing newlines/CRLF without changing quoted text.
        stage_schemas.validate_stage_output(stage, document, facts, policy=policy,
                                           hypotheses=hypotheses,
                                           wire_version=wire_version)
    except (ValueError, KeyError, TypeError) as exc:
        raise RunnerError(f"{stage} output validation failed: {exc}") from exc


def _dependency(path: Path) -> dict[str, str]:
    return {"path": _relative(path), "sha256": sha256(path.read_bytes())}


def _fact_is_covered(fact: dict[str, Any], record: dict[str, Any]) -> bool:
    """Check payload equality, rather than deleting by type or ID alone."""
    for key, value in fact.items():
        if key in {"fact_id", "fact_type"}:
            continue
        if key == "source_id" and key not in record:
            if record.get("source_ref", {}).get("source_id") != value:
                return False
        elif key not in record or record[key] != value:
            return False
    return True


def _project_facts(facts: dict[str, Any], *, version: str = FACTS_PROJECTION_VERSION) -> tuple[dict[str, Any], dict[str, Any]]:
    compact_versions = {FACTS_PROJECTION_VERSION_V3, FACTS_PROJECTION_VERSION}
    if version not in {"compact-fact-inventory-v2", *compact_versions}:
        raise RunnerError(f"unsupported facts projection version: {version}")
    ref_fields = SOURCE_REF_FIELDS_V2 if version == "compact-fact-inventory-v2" else SOURCE_REF_FIELDS
    operations = {item["operation_id"]: item for item in facts["operations"]}
    effects = {item["effect_id"]: item for item in facts["effects"]}
    parameters = {}
    for operation in operations.values():
        for parameter in operation.get("parameters", []):
            key = (parameter.get("id"), operation["operation_id"])
            if key in parameters:
                raise RunnerError(f"ambiguous parameter identity in facts projection: {key}")
            parameters[key] = parameter
    counts = {"operation_context": 0, "parameter": 0, "effect": 0}
    nested_inventory = {
        "operation_context": set(operations),
        "parameter": {parameter.get("id") for parameter in parameters.values()},
        "effect": set(effects),
        "guard": {item for op in operations.values() for item in op.get("guards", [])},
        "call": {item for op in operations.values() for item in op.get("calls", [])},
        "identity_context": {item for op in operations.values() for item in op.get("contexts", [])},
        "state_read": {item for op in operations.values() for item in op.get("reads", [])},
    }
    retained = []
    for fact in facts["parser_facts"]:
        kind, identity = fact.get("fact_type"), fact["fact_id"]
        operation = operations.get(fact.get("operation_id"))
        record = None
        if kind == "operation_context":
            record = operations.get(identity)
        elif kind == "parameter":
            record = parameters.get((identity, fact.get("operation_id")))
        elif kind == "effect":
            record = effects.get(identity)
        if record is not None and _fact_is_covered(fact, record):
            counts[kind] += 1
        elif (version in compact_versions and operation is not None
              and record is None and kind in nested_inventory and identity in nested_inventory[kind]):
            # For an inventoried target operation, these parser details are
            # already present in operations/effects/parameters. Preserve the
            # relational edge inventory and all facts for other operations.
            counts[kind] = counts.get(kind, 0) + 1
        else:
            retained.append(fact)
    stats = {"parser_facts_before": len(facts["parser_facts"]), "parser_facts_after": len(retained),
             "duplicate_parser_facts_omitted": counts, "source_refs_normalized": 0,
             "source_ref_fields_omitted": 0}
    if version in compact_versions:
        stats["source_ref_quotes_omitted"] = 0
        def count_refs(value: Any) -> None:
            if isinstance(value, list):
                for child in value:
                    count_refs(child)
            elif isinstance(value, dict):
                if isinstance(value.get("source_ref"), dict):
                    ref = value["source_ref"]
                    stats["source_refs_normalized"] += 1
                    stats["source_ref_fields_omitted"] += max(0, len(ref) - len(SOURCE_REF_FIELDS))
                    stats["source_ref_quotes_omitted"] += int(isinstance(ref.get("quote"), str))
                for child in value.values():
                    count_refs(child)
        count_refs(facts["operations"])
        count_refs(facts["effects"])

    def normalize(value: Any) -> Any:
        if isinstance(value, list):
            return [normalize(child) for child in value]
        if isinstance(value, dict):
            if set(ref_fields) <= set(value):
                stats["source_refs_normalized"] += 1
                stats["source_ref_fields_omitted"] += len(set(value) - set(ref_fields))
                if version in compact_versions and isinstance(value.get("quote"), str):
                    stats["source_ref_quotes_omitted"] += 1
                return {key: value[key] for key in ref_fields}
            return {key: normalize(child) for key, child in value.items()}
        return value

    compact_parser_facts = []
    tuple_fields = {
        "contract": ("fact_id", "fact_type", "name", "kind", "scope_role", "source_id", "source_ref.start_line", "source_ref.end_line"),
        "operation_context": ("fact_id", "fact_type", "contract_id", "name", "kind", "visibility", "externally_reachable", "body_present", "in_scope_target", "auditable_target", "scope_role", "source_id", "source_ref.start_line", "source_ref.end_line"),
        "parameter": ("fact_id", "fact_type", "operation_id", "position", "name", "declaration", "source_id", "source_ref.start_line", "source_ref.end_line"),
        "effect": ("fact_id", "fact_type", "operation_id", "kind", "target", "value", "source_id", "source_ref.start_line", "source_ref.end_line"),
        "guard": ("fact_id", "fact_type", "operation_id", "kind", "expression", "source_id", "source_ref.start_line", "source_ref.end_line"),
        "call": ("fact_id", "fact_type", "operation_id", "target_expression", "callee", "kind", "arguments", "source_id", "source_ref.start_line", "source_ref.end_line"),
        "identity_context": ("fact_id", "fact_type", "operation_id", "expression", "source_id", "source_ref.start_line", "source_ref.end_line"),
        "relation": ("fact_id", "fact_type", "type", "from", "to", "certainty", "source_id"),
        "state_read": ("fact_id", "fact_type", "operation_id", "kind", "target", "source_id", "source_ref.start_line", "source_ref.end_line"),
        "state_variable": ("fact_id", "fact_type", "name", "contract_id", "declaration", "scope_role", "source_id", "source_ref.start_line", "source_ref.end_line"),
    }
    def dotted(fact: dict[str, Any], field: str) -> Any:
        if "." not in field:
            return fact.get(field)
        base, child = field.split(".", 1)
        return fact.get(base, {}).get(child) if isinstance(fact.get(base), dict) else None
    for fact in retained:
        if version in compact_versions:
            fields = tuple_fields.get(fact.get("fact_type"))
            compact_parser_facts.append([dotted(fact, field) for field in fields] if fields else
                                        [fact.get("fact_id"), fact.get("fact_type"), fact.get("operation_id"), fact.get("source_id")])
        else:
            compact_parser_facts.append(fact)
    visible = {key: (compact_parser_facts if version in compact_versions else retained) if key == "parser_facts" else value
               for key, value in facts.items() if key != "source_details"}
    if version in compact_versions:
        from collections import Counter
        def refpart(record: dict[str, Any], key: str) -> Any:
            return record.get("source_ref", {}).get(key) if isinstance(record.get("source_ref"), dict) else None
        visible["operations"] = [[item.get("operation_id"), item.get("contract_id"), item.get("name"), item.get("kind"),
                                  item.get("visibility"), item.get("externally_reachable"), item.get("body_present"),
                                  item.get("in_scope_target"), item.get("auditable_target"), item.get("scope_role"),
                                  item.get("source_id"), refpart(item, "start_line"), refpart(item, "end_line"),
                                  [[p.get("id"), p.get("position"), p.get("name"), p.get("declaration"),
                                    refpart(p, "start_line"), refpart(p, "end_line")]
                                   for p in item.get("parameters", [])],
                                  item.get("modifiers", []), item.get("guards", []), item.get("effects", []),
                                  item.get("calls", []), item.get("reads", []), item.get("contexts", [])]
                                 for item in facts["operations"]]
        visible["effects"] = [[item.get("effect_id"), item.get("operation_id"), item.get("kind"), item.get("target"),
                               item.get("operator"), item.get("target_is_state"), item.get("value"), item.get("source_id"),
                               refpart(item, "start_line"), refpart(item, "end_line"), item.get("certainty"),
                               item.get("security_relevance")] for item in facts["effects"]]
        def all_strings(value: Any):
            if isinstance(value, str):
                yield value
            elif isinstance(value, dict):
                for child in value.values():
                    yield from all_strings(child)
            elif isinstance(value, list):
                for child in value:
                    yield from all_strings(child)
        strings = Counter(all_strings(visible))
        stable_identity = re.compile(
            r"^(?:contract|operation|effect|guard|call|context|parameter|fact|source|relation|state|read|"
            r"modifier|event|error|inheritance|struct|enum)-[0-9a-f]{8,}$")
        symbols = sorted(value for value, count in strings.items()
                         if count >= 3 and len(value) >= 8
                         and not (version == FACTS_PROJECTION_VERSION and stable_identity.fullmatch(value)))
        symbol_ids = {value: index for index, value in enumerate(symbols)}
        def intern(value: Any):
            if isinstance(value, str):
                if version == FACTS_PROJECTION_VERSION and stable_identity.fullmatch(value):
                    return value
                return ("~" + str(symbol_ids[value])) if value in symbol_ids else ("~~" + value if value.startswith("~") else value)
            if isinstance(value, list):
                return [intern(child) for child in value]
            if isinstance(value, dict):
                return {key: intern(child) for key, child in value.items()}
            return value
        visible = intern(visible)
        visible["symbols"] = symbols
    return normalize(visible), stats


def model_visible_facts(facts: dict[str, Any], *, version: str = FACTS_PROJECTION_VERSION) -> dict[str, Any]:
    """Compact duplicate facts and repeated quote payloads without topic filtering.

    Parser operation/parameter/effect copies are omitted only when the same
    ID and payload are present in a top-level inventory. Independent facts and
    conflicting records remain. Exact source text remains available in the
    complete neutral bundle; source-reference IDs and line spans remain in the
    fact index so the model can navigate and quote the source directly. The
    full facts file is hash-bound and used by validation, including all IDs.
    """
    return _project_facts(facts, version=version)[0]


def _facts_projection(facts: dict[str, Any], *, version: str = FACTS_PROJECTION_VERSION) -> dict[str, Any]:
    visible, stats = _project_facts(facts, version=version)
    text = json.dumps(visible, ensure_ascii=False, separators=(",", ":"))
    ref_fields = SOURCE_REF_FIELDS_V2 if version == "compact-fact-inventory-v2" else SOURCE_REF_FIELDS
    return {"version": version, "omitted_top_level_fields": ["source_details"],
            "source_ref_fields": list(ref_fields), **stats,
            "sha256": sha256(text), "bytes": len(text.encode())}


def _context_protocol(version: str = "explicit-luna-context-v2") -> dict[str, Any]:
    result = {"version": version, "model_context_window": MODEL_CONTEXT_WINDOW,
            "effective_context_window_percent": 95,
            "input_utf8_soft_limit_bytes": CONTEXT_INPUT_SOFT_LIMIT_BYTES,
            "counted_inputs": ["instructions", "prompt", "schema"],
            "measurement": "UTF-8 bytes; not a tokenizer-derived context-fit guarantee"}
    if version != "explicit-luna-context-v1":
        result.update(server_character_hard_limit=CONTEXT_INPUT_HARD_LIMIT_CHARS,
                      character_soft_limit=CONTEXT_INPUT_SOFT_LIMIT_CHARS)
    return result


def _input_context(instructions: str, prompt: str, schema: dict[str, Any]) -> dict[str, int]:
    measured = {"instructions_bytes": len(instructions.encode()), "prompt_bytes": len(prompt.encode()),
                "schema_bytes": len(json.dumps(schema, ensure_ascii=False, separators=(",", ":")).encode())}
    measured["total_input_bytes"] = sum(measured.values())
    measured["soft_limit_bytes"] = CONTEXT_INPUT_SOFT_LIMIT_BYTES
    if measured["total_input_bytes"] > CONTEXT_INPUT_SOFT_LIMIT_BYTES:
        raise RunnerError(f"offline input context soft limit exceeded: {measured['total_input_bytes']} > {CONTEXT_INPUT_SOFT_LIMIT_BYTES} UTF-8 bytes; no inference started")
    return measured


def _stage_result(sample_id: str, stage: str, run_label: str, facts: dict[str, Any], *,
                  policy: dict[str, Any] | None = None,
                  hypotheses: dict[str, Any] | None = None) -> tuple[Path, dict[str, Any]]:
    candidates = []
    for candidate in REQUESTS.glob(f"{sample_id}-{stage}-v*.json"):
        document = _read_json(candidate, "parent request")
        if document.get("sample_id") == sample_id and document.get("stage") == stage and document.get("run_label", "") == run_label:
            candidates.append(candidate)
    if not candidates:
        raise RunnerError(f"successful {stage} output missing for {sample_id} with parent label {run_label!r}")
    if len(candidates) != 1:
        raise RunnerError(f"ambiguous {stage} parent versions for label {run_label!r}")
    request_path = candidates[0]
    previous = _read_request(request_path)
    projection_version = previous.get("facts_projection", {}).get("version", "compact-fact-inventory-v2")
    request_id = previous["request_id"]
    path = RAW_RESULTS / request_id / "parsed.json"
    if not path.is_file():
        raise RunnerError(f"successful {stage} output missing for {sample_id}")
    meta = _read_json(path.parent / "metadata.json", f"{stage} metadata")
    if (meta.get("request_id"), meta.get("sample_id"), meta.get("stage")) != (request_id, sample_id, stage):
        raise RunnerError(f"{stage} parent sample/stage identity mismatch")
    if meta.get("status") != "ok":
        raise RunnerError(f"{stage} stage not successful for {sample_id}: {meta.get('status')}")
    parent_wire_version = previous.get("wire_schema_version")
    if parent_wire_version not in WIRE_SCHEMA_VERSIONS:
        raise RunnerError(f"{stage} parent wire protocol is missing or unknown")
    expected_schema = wire_schema(stage, facts, policy=policy, hypotheses=hypotheses,
                                  projection_version=projection_version,
                                  wire_version=parent_wire_version)
    if previous["schema"] != expected_schema:
        raise RunnerError(f"{stage} parent bound schema differs from its frozen inputs")
    if meta.get("request_sha256") != sha256(request_path.read_bytes()):
        raise RunnerError(f"{stage} result request hash mismatch")
    if meta.get("parsed_sha256") != sha256(path.read_bytes()):
        raise RunnerError(f"{stage} result parsed hash mismatch")
    hashes = _read_json(path.parent / "hashes.json", f"{stage} artifact hashes")
    required_artifacts = ("events.jsonl", "stderr.log", "output.txt", "parsed.json", "usage.json", "metadata.json")
    recorded = hashes.get("artifacts", {})
    for name in required_artifacts:
        artifact = path.parent / name
        if not artifact.is_file() or recorded.get(name) != sha256(artifact.read_bytes()):
            raise RunnerError(f"{stage} parent artifact hash mismatch: {name}")
    if hashes.get("request_sha256") != meta["request_sha256"]:
        raise RunnerError(f"{stage} artifact request hash mismatch")
    instructions_path, instructions = _instructions(stage, prompt_version=_request_prompt_version(previous))
    if previous.get("instructions_path") != _relative(instructions_path) or previous["instructions"] != instructions:
        raise RunnerError(f"{stage} parent belongs to a different three-stage prompt protocol")
    parent_label = _parent_label(sample_id, stage, run_label, previous.get("parent_run_label"))
    if "parent_run_label" in previous and any(record.get("parent_run_label") != parent_label for record in (previous["dependencies"], meta, hashes)):
        raise RunnerError(f"{stage} parent label provenance mismatch")
    if previous.get("facts_projection") != _facts_projection(facts, version=projection_version):
        raise RunnerError(f"{stage} parent belongs to a different facts projection")
    facts_path = FACT_RESULTS / f"{sample_id}.json"
    if previous.get("source_bundle_sha256") != facts["input_bundle_sha256"] or previous.get("dependencies", {}).get("facts_result") != _dependency(facts_path):
        raise RunnerError(f"{stage} result belongs to a different frozen facts/bundle input")
    if stage == "hypothesis":
        if parent_label != run_label:
            raise RunnerError("validation requires policy and hypothesis from the same parent_run_label")
        policy_path, _ = _stage_result(sample_id, "policy", run_label, facts)
        if previous.get("dependencies", {}).get("policy_result") != _dependency(policy_path):
            raise RunnerError("hypothesis result belongs to a different policy output")
    document = _read_json(path, f"{stage} parsed output")
    _check_stage_output(stage, document, facts, policy=policy, hypotheses=hypotheses,
                        projection_version=projection_version, wire_version=parent_wire_version)
    if document["status"] != "completed":
        raise RunnerError(f"{stage} stage not completed for {sample_id}: {document['status']}")
    return path, document


def _render_prompt(bundle: str, facts: dict[str, Any], policy: dict[str, Any] | None,
                   hypotheses: dict[str, Any] | None, *, projection_version: str = FACTS_PROJECTION_VERSION,
                   wire_version: str = WIRE_SCHEMA_VERSION) -> str:
    def block(name: str, value: dict[str, Any]) -> str:
        return f"\nBEGIN {name}\n" + json.dumps(value, ensure_ascii=False, separators=(",", ":")) + f"\nEND {name}\n"
    if projection_version == "compact-fact-inventory-v2":
        projection_note = (
        "\nFACT PROJECTION: source_ref objects retain source_id, start_line, end_line and the exact quote. "
        "Duplicate operation_context, parameter and effect parser records are omitted only when the same ID "
        "and payload are present in operations, operations[].parameters or effects. Their original parser fact "
        "IDs remain the operation_id, parameter id or effect_id and may still be cited as parser_fact_ids. "
        "All other parser records remain; no vulnerability or policy filtering is applied.\n"
        )
    elif projection_version == "compact-fact-inventory-v3":
        # Frozen compact-fact-inventory-v3 wording. Its projection semantics
        # symbol-interned IDs, so keep the original instruction text for saved
        # requests even though v4 preserves stable IDs literally.
        projection_note = (
        "\nFACT PROJECTION: source_ref objects retain source_id, start_line and end_line; repeated quote payloads are omitted "
        "from this index because the complete, hash-bound source bundle is supplied above. Cite exact contiguous quotes copied "
        "from that bundle and use the indexed source_id/line span to locate them. "
        "Operations use tuples [id,contract,name,kind,visibility,external,body,in_scope,auditable,scope,source,start,end,parameters,modifiers,guard_ids,effect_ids,call_ids,read_ids,context_ids]; "
        "parameters are [id,position,name,declaration,start,end]. Effects are [id,operation,kind,target,operator,is_state,value,source,start,end,certainty,relevance]. "
        "Duplicate parser records represented in operation/effect inventories are omitted. Parser facts use positional tuples "
        "with type tags: ctr[id,type,name,kind,scope,src,start,end]; op[id,type,contract,name,kind,visibility,external,body,in_scope,auditable,scope,src,start,end]; "
        "param[id,type,operation,position,name,declaration,src,start,end]; eff[id,type,operation,kind,target,value,src,start,end]; "
        "guard[id,type,operation,kind,expression,src,start,end]; call[id,type,operation,target_expression,callee,kind,args,src,start,end]; "
        "identity[id,type,operation,expression,src,start,end]; relation[id,type,relation_type,from,to,certainty,src]; "
        "read[id,type,operation,kind,target,src,start,end]; state[id,type,name,contract,declaration,scope,src,start,end]. "
        "Other parser facts are [id,type,operation,source]. `symbols` maps repeated strings used throughout the facts JSON; `~N` references index N and `~~` escapes a literal leading tilde. "
        "No topic filtering is applied.\n"
    )
    else:
        projection_note = (
        "\nFACT PROJECTION: source_ref objects retain source_id, start_line and end_line; repeated quote payloads are omitted "
        "from this index because the complete, hash-bound source bundle is supplied above. Cite exact contiguous quotes copied "
        "from that bundle and use the indexed source_id/line span to locate them. "
        "Operations use tuples [id,contract,name,kind,visibility,external,body,in_scope,auditable,scope,source,start,end,parameters,modifiers,guard_ids,effect_ids,call_ids,read_ids,context_ids]; "
        "parameters are [id,position,name,declaration,start,end]. Effects are [id,operation,kind,target,operator,is_state,value,source,start,end,certainty,relevance]. "
        "Duplicate parser records represented in operation/effect inventories are omitted. Parser facts use positional tuples "
        "with type tags: ctr[id,type,name,kind,scope,src,start,end]; op[id,type,contract,name,kind,visibility,external,body,in_scope,auditable,scope,src,start,end]; "
        "param[id,type,operation,position,name,declaration,src,start,end]; eff[id,type,operation,kind,target,value,src,start,end]; "
        "guard[id,type,operation,kind,expression,src,start,end]; call[id,type,operation,target_expression,callee,kind,args,src,start,end]; "
        "identity[id,type,operation,expression,src,start,end]; relation[id,type,relation_type,from,to,certainty,src]; "
        "read[id,type,operation,kind,target,src,start,end]; state[id,type,name,contract,declaration,scope,src,start,end]. "
        "Other parser facts are [id,type,operation,source]. `symbols` maps repeated descriptive strings used throughout the facts JSON; `~N` references index N and `~~` escapes a literal leading tilde. Stable source/operation/effect/guard/call/context/parameter/fact/contract IDs remain literal and are never symbol-interned. No topic filtering is applied.\n"
    )
    if wire_version == WIRE_SCHEMA_VERSION:
        wire_note = (
        "OUTPUT WIRE PROTOCOL: Follow the supplied schema. Complete operation/effect coverage and hypothesis/validation reviews "
        "are required objects keyed by their stable inventory IDs. Policy operations are a sparse array of optional details; "
        "policy relations, policy_evidence, hypotheses and additional_items are arrays. Do not put IDs inside keyed values. "
        "Validation obligations are keyed by each of the ten required obligation names.\n"
    )
    else:
        # Frozen wording for all historical keyed-required-id-collections-v1
        # and sparse-policy-operations-v2 requests.
        wire_note = (
        "OUTPUT WIRE PROTOCOL: Follow the supplied schema. Fixed inventories are required objects keyed by "
        "stable IDs: policy operation_coverage/effect_coverage/operations, hypothesis operation_reviews/effect_reviews, "
        "and validation hypothesis_reviews. Supply every required key exactly once and omit its identity field "
        "inside the value. Validation obligations are likewise keyed by each of the ten required obligation names. "
        "Generated relations, policy_evidence, hypotheses and additional_items remain arrays.\n"
    )
    prompt = bundle + projection_note + wire_note + block("SOURCE-DERIVED AUTHORIZATION FACTS", model_visible_facts(facts, version=projection_version))
    if policy is not None:
        prompt += block("RECOVERED AUTHORIZATION POLICY", policy)
    if hypotheses is not None:
        prompt += block("AUTHORIZATION HYPOTHESES", hypotheses)
    return prompt


def _context(sample_id: str, stage: str, run_label: str, parent_run_label: str | None = None) -> tuple[Path, str, dict, dict, dict | None, dict | None]:
    bundle_path, bundle = _bundle(sample_id)
    facts_path, facts = _facts_result(sample_id, sha256(bundle))
    parent = _parent_label(sample_id, stage, run_label, parent_run_label)
    dependencies = {"facts_result": _dependency(facts_path), "parent_run_label": parent}
    policy = hypotheses = None
    if stage in {"hypothesis", "validation"}:
        policy_path, policy = _stage_result(sample_id, "policy", parent, facts)
        dependencies["policy_result"] = _dependency(policy_path)
    if stage == "validation":
        hypotheses_path, hypotheses = _stage_result(sample_id, "hypothesis", parent, facts, policy=policy)
        dependencies["hypothesis_result"] = _dependency(hypotheses_path)
    return bundle_path, bundle, facts, dependencies, policy, hypotheses


def prepare_request(sample_id: str, stage: str, *, run_label: str = "", parent_run_label: str | None = None) -> Path:
    _check_protocol()
    _check_identity(sample_id, stage, run_label)
    parent = _parent_label(sample_id, stage, run_label, parent_run_label)
    bundle_path, bundle, facts, dependencies, policy, hypotheses = _context(sample_id, stage, run_label, parent)
    instructions_path, instructions = _instructions(stage)
    schema = wire_schema(stage, facts, policy=policy, hypotheses=hypotheses)
    prompt = _render_prompt(bundle, facts, policy, hypotheses)
    input_context = _input_context(instructions, prompt, schema)
    char_count = len(prompt)
    if char_count >= CONTEXT_INPUT_SOFT_LIMIT_CHARS:
        raise RunnerError(f"model prompt exceeds the {CONTEXT_INPUT_SOFT_LIMIT_CHARS}-character soft limit: {char_count}")
    request_id = _request_id(sample_id, stage, run_label)
    request = {
        "request_id": request_id, "sample_id": sample_id, "stage": stage,
        "prompt_version": _prompt_version(stage), "prompt_versions": {name: _prompt_version(name) for name in STAGES},
        "parent_run_label": parent,
        "model": "gpt-6-luna", "reasoning_effort": "high", "tools": False, "automatic_retries": 0,
        "model_context_window": MODEL_CONTEXT_WINDOW, "context_protocol": _context_protocol(),
        "input_context": input_context,
        "instructions": instructions, "instructions_path": _relative(instructions_path),
        "instructions_sha256": sha256(instructions), "prompt": prompt, "prompt_sha256": sha256(prompt),
        "protocol_prompt_sha256": _prompt_hashes(),
        "source_bundle_path": _relative(bundle_path), "source_bundle_sha256": sha256(bundle),
        "schema": schema, "schema_sha256": sha256(json.dumps(schema, sort_keys=True, separators=(",", ":"))),
        "schema_binding_version": SCHEMA_BINDING_VERSION,
        "wire_schema_version": WIRE_SCHEMA_VERSION,
        "dependencies": dependencies, "facts_projection": _facts_projection(facts),
            "model_visible": "stage instructions, complete neutral source bundle and unfiltered fact inventory with compact source ID/line references (duplicate parser copies and repeated quote payloads omitted); hypothesis additionally receives policy; validation additionally receives policy and hypotheses",
    }
    if run_label:
        request["run_label"] = run_label
    path = REQUESTS / f"{request_id}.json"
    save_json(path, request, immutable=True)
    return path


def prepare_all_policy(run_label: str | None = None) -> list[Path]:
    label = MANIFEST["detector"].get("primary_run_label", "") if run_label is None else run_label
    return [prepare_request(sample_id, "policy", run_label=label) for sample_id in sorted(_sample_ids())]


def _read_request(path: Path) -> dict[str, Any]:
    request = _read_json(path, "frozen request")
    if request.get("model") != "gpt-6-luna" or request.get("reasoning_effort") != "high":
        raise RunnerError("request differs from the primary detector gpt-6-luna / high")
    if request.get("tools") is not False or request.get("automatic_retries") != 0:
        raise RunnerError("request isolation settings differ from the experiment protocol")
    context_version = request.get("context_protocol", {}).get("version", "explicit-luna-context-v1")
    if request.get("model_context_window") != MODEL_CONTEXT_WINDOW or request.get("context_protocol") != _context_protocol(context_version):
        raise RunnerError("request context window/protocol differs from the explicit 872000 configuration")
    required = {"request_id", "sample_id", "stage", "instructions", "instructions_sha256", "protocol_prompt_sha256", "prompt", "prompt_sha256", "schema", "schema_sha256", "dependencies", "facts_projection", "input_context"}
    missing = sorted(required - set(request))
    if missing:
        raise RunnerError(f"request missing fields: {missing}")
    expected_id = _request_id(request["sample_id"], request["stage"], request.get("run_label", ""),
                              prompt_version=_request_prompt_version(request))
    _parent_label(request["sample_id"], request["stage"], request.get("run_label", ""), request.get("parent_run_label"))
    if request["request_id"] != expected_id or path.resolve() != (REQUESTS / f"{expected_id}.json").resolve():
        raise RunnerError("request identity/path mismatch")
    for field in ("instructions", "prompt"):
        if not isinstance(request[field], str) or sha256(request[field]) != request[f"{field}_sha256"]:
            raise RunnerError(f"request {field} hash mismatch")
    if sha256(json.dumps(request["schema"], sort_keys=True, separators=(",", ":"))) != request["schema_sha256"]:
        raise RunnerError("request schema hash mismatch")
    if request["input_context"] != _input_context(request["instructions"], request["prompt"], request["schema"]):
        raise RunnerError("request input context measurement mismatch")
    return request


def process_alive(pid: Any) -> bool:
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _valid_usage(value: Any) -> bool:
    return isinstance(value, dict) and all(
        isinstance(value.get(key), int) and not isinstance(value[key], bool) and value[key] >= 0
        for key in ("input_tokens", "output_tokens")
    )


def _task_count() -> int:
    return sum(1 for _ in RAW_RESULTS.glob("*/metadata.json"))


def known_pre_inference_environment_failure(metadata_path: Path) -> dict[str, Any] | None:
    """Derive a narrow bootstrap-failure exception from frozen artifacts.

    This never changes the original missing-usage/global-stop record. An exact
    app-server EPERM signature, no observable model/tool output, and a complete
    valid artifact/request hash chain are all required. Every such launch still
    consumes one CLI attempt and its request remains non-retryable.
    """
    try:
        meta = _read_json(metadata_path, "attempt metadata")
        exit_code = meta.get("exit_code")
        if meta.get("status") != "failed" or not isinstance(exit_code, int) or isinstance(exit_code, bool) or exit_code == 0:
            return None
        if meta.get("usage") != {} or meta.get("tool_events") != []:
            return None
        if meta.get("errors") != ["execution/isolation/output completeness check failed"]:
            return None
        destination = metadata_path.parent
        request_id = meta.get("request_id")
        if not isinstance(request_id, str) or request_id != destination.name:
            return None
        required = {"events.jsonl", "output.txt", "stderr.log", "usage.json", "metadata.json"}
        if {path.name for path in destination.iterdir()} != required | {"hashes.json"}:
            return None
        hashes_path = destination / "hashes.json"
        if hashes_path.is_symlink():
            return None
        hashes = _read_json(hashes_path, "attempt artifact hashes")
        recorded = hashes.get("artifacts")
        if not isinstance(recorded, dict) or set(recorded) != required:
            return None
        for name in required:
            artifact = destination / name
            if artifact.is_symlink() or not artifact.is_file() or recorded[name] != sha256(artifact.read_bytes()):
                return None
        if (destination / "events.jsonl").read_bytes() != b"" or (destination / "output.txt").read_bytes() != b"":
            return None
        if _read_json(destination / "usage.json", "attempt usage") != {}:
            return None
        if meta.get("output_sha256") != sha256(b""):
            return None
        error = "Error: failed to initialize in-process app-server client: Operation not permitted (os error 1)"
        warning = "WARNING: proceeding, even though we could not create PATH aliases: Operation not permitted (os error 1)"
        lines = (destination / "stderr.log").read_text(encoding="utf-8").splitlines()
        if lines not in ([error], [warning, error]):
            return None
        request_path = REQUESTS / f"{request_id}.json"
        if request_path.is_symlink() or not request_path.is_file() or meta.get("request_path") != _relative(request_path):
            return None
        request_hash = sha256(request_path.read_bytes())
        if meta.get("request_sha256") != request_hash or hashes.get("request_sha256") != request_hash:
            return None
        request = _read_json(request_path, "frozen request")
        if request.get("request_id") != request_id:
            return None
        return {
            "classification": "known_pre_inference_environment_failure",
            "rule_version": "app-server-initialization-eperm-v1",
            "request_sha256": request_hash,
            "metadata_sha256": recorded["metadata.json"],
            "stderr_sha256": recorded["stderr.log"],
            "artifact_hashes_verified": True,
            "cli_attempt_counted": True,
        }
    except (RunnerError, OSError, UnicodeError, ValueError, KeyError, TypeError):
        return None


def known_pre_inference_input_too_large(metadata_path: Path) -> dict[str, Any] | None:
    """Classify only the exact server-side input_too_large rejection signature."""
    try:
        meta = _read_json(metadata_path, "attempt metadata")
        if (meta.get("status") != "failed" or not isinstance(meta.get("exit_code"), int)
                or isinstance(meta.get("exit_code"), bool) or meta["exit_code"] == 0
                or meta.get("usage") != {} or meta.get("tool_events") != []
                or meta.get("errors") != ["execution/isolation/output completeness check failed"]):
            return None
        destination = metadata_path.parent
        request_id = meta.get("request_id")
        if not isinstance(request_id, str) or request_id != destination.name:
            return None
        required = {"events.jsonl", "output.txt", "stderr.log", "usage.json", "metadata.json"}
        if {path.name for path in destination.iterdir()} != required | {"hashes.json"}:
            return None
        hashes_path = destination / "hashes.json"
        hashes = _read_json(hashes_path, "attempt artifact hashes")
        recorded = hashes.get("artifacts")
        if not isinstance(recorded, dict) or set(recorded) != required:
            return None
        for name in required:
            artifact = destination / name
            if artifact.is_symlink() or not artifact.is_file() or recorded[name] != sha256(artifact.read_bytes()):
                return None
        if (destination / "output.txt").read_bytes() or _read_json(destination / "usage.json", "attempt usage") != {}:
            return None
        event_lines = (destination / "events.jsonl").read_text(encoding="utf-8").splitlines()
        events = [json.loads(line) for line in event_lines if line]
        # This observed Codex protocol emits a thread ID, then rejects turn/start;
        # no turn.started/completed or tool/result event may be present.
        if len(events) != 1 or events[0].get("type") != "thread.started" or not isinstance(events[0].get("thread_id"), str):
            return None
        stderr = (destination / "stderr.log").read_text(encoding="utf-8")
        match = re.fullmatch(
            r'Error: turn/start: turn/start failed: Input exceeds the maximum length of (\d+) characters\. '
            r'\(code -32602\), data: \{"input_error_code":"input_too_large","max_chars":(\d+),"actual_chars":(\d+)\}\n?',
            stderr)
        if not match:
            return None
        maximum, body_maximum, actual = map(int, match.groups())
        if (maximum != CONTEXT_INPUT_HARD_LIMIT_CHARS or body_maximum != maximum or actual <= maximum):
            return None
        request_path = REQUESTS / f"{request_id}.json"
        if request_path.is_symlink() or not request_path.is_file() or meta.get("request_path") != _relative(request_path):
            return None
        request_hash = sha256(request_path.read_bytes())
        if (meta.get("request_sha256") != request_hash or hashes.get("request_sha256") != request_hash
                or meta.get("output_sha256") != sha256(b"")):
            return None
        request = _read_json(request_path, "frozen request")
        if (request.get("request_id") != request_id or len(request.get("prompt", "")) != actual
                or request.get("context_protocol", {}).get("server_character_hard_limit", maximum) != maximum):
            return None
        return {"classification": "known_pre_inference_input_too_large", "rule_version": "codex-turn-start-length-rejection-v1",
                "request_sha256": request_hash, "metadata_sha256": recorded["metadata.json"],
                "stderr_sha256": recorded["stderr.log"], "artifact_hashes_verified": True,
                "cli_attempt_counted": True, "model_inference_tasks": 0,
                "resolved_usage": {"input_tokens": 0, "output_tokens": 0},
                "actual_characters": actual, "server_limit_characters": maximum}
    except (RunnerError, OSError, UnicodeError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


def authorized_unknown_usage_timeout(metadata_path: Path) -> dict[str, Any] | None:
    """Recognize only the user-authorized, sealed post-turn timeout.

    Unlike the two pre-inference classifications, this attempt may have used
    model tokens. Its usage stays unknown and its frozen global_stop stays
    true. The returned observation merely permits later tasks because the user
    explicitly authorized this exact request and exact artifact chain.
    """
    try:
        meta = _read_json(metadata_path, "attempt metadata")
        request_id = meta.get("request_id")
        waiver = _missing_usage_waiver_configs().get(request_id)
        if waiver is None:
            return None
        destination = metadata_path.parent
        if (request_id != destination.name
                or meta.get("status") != "failed"
                or meta.get("stage") != "policy"
                or meta.get("prompt_version") != "v1"
                or meta.get("model") != "gpt-6-luna"
                or meta.get("reasoning_effort") != "high"
                or meta.get("timeout_seconds") != 900
                or meta.get("exit_code") != -15
                or meta.get("usage") != {}
                or meta.get("tool_events") != []
                or meta.get("errors") != ["request_timeout", "execution/isolation/output completeness check failed"]
                or meta.get("global_stop") is not True
                or meta.get("output_sha256") != sha256(b"")):
            return None
        latency = meta.get("latency_seconds")
        if (not isinstance(latency, (int, float)) or isinstance(latency, bool)
                or latency < meta["timeout_seconds"] or latency > meta["timeout_seconds"] + 15):
            return None
        required = {"events.jsonl", "output.txt", "stderr.log", "usage.json", "metadata.json"}
        if {path.name for path in destination.iterdir()} != required | {"hashes.json"}:
            return None
        hashes_path = destination / "hashes.json"
        if (metadata_path.is_symlink() or hashes_path.is_symlink()
                or sha256(hashes_path.read_bytes()) != waiver["hashes_sha256"]):
            return None
        hashes = _read_json(hashes_path, "attempt artifact hashes")
        recorded = hashes.get("artifacts")
        if (not isinstance(recorded, dict) or set(recorded) != required
                or recorded != waiver["artifact_sha256"]):
            return None
        for name in required:
            artifact = destination / name
            if artifact.is_symlink() or not artifact.is_file() or sha256(artifact.read_bytes()) != recorded[name]:
                return None
        if (destination / "output.txt").read_bytes() or _read_json(destination / "usage.json", "attempt usage") != {}:
            return None
        events = [json.loads(line) for line in (destination / "events.jsonl").read_text(encoding="utf-8").splitlines() if line]
        if (sum(event.get("type") == "turn.started" for event in events) != 1
                or any(event.get("type") == "turn.completed" for event in events)
                or not events or events[0].get("type") != "thread.started"
                or not isinstance(events[0].get("thread_id"), str)):
            return None
        stderr = (destination / "stderr.log").read_text(encoding="utf-8")
        if _global_failure(meta, stderr):
            return None
        request_path = REQUESTS / f"{request_id}.json"
        if (request_path.is_symlink() or not request_path.is_file()
                or meta.get("request_path") != _relative(request_path)
                or sha256(request_path.read_bytes()) != waiver["request_sha256"]
                or meta.get("request_sha256") != waiver["request_sha256"]
                or hashes.get("request_sha256") != waiver["request_sha256"]):
            return None
        request = _read_json(request_path, "frozen request")
        if (request.get("request_id") != request_id
                or request.get("stage") != "policy"
                or request.get("prompt_version") != "v1"
                or request.get("model") != "gpt-6-luna"
                or request.get("reasoning_effort") != "high"
                or request.get("sample_id") != meta.get("sample_id")):
            return None
        return {
            "classification": waiver["classification"],
            "rule_version": "exact-sealed-post-turn-timeout-waiver-v1",
            "authorized_scope": waiver["authorized_scope"],
            "request_sha256": waiver["request_sha256"],
            "hashes_sha256": waiver["hashes_sha256"],
            "artifact_hashes_verified": True,
            "cli_attempt_counted": True,
            "turn_started": True,
            "model_inference_tasks": "unknown",
            "usage_resolution": "authorized_unknown_usage",
        }
    except (RunnerError, OSError, UnicodeError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


def _with_failure_classification(meta: dict[str, Any], metadata_path: Path) -> dict[str, Any]:
    evidence = known_pre_inference_environment_failure(metadata_path)
    if evidence is None:
        evidence = known_pre_inference_input_too_large(metadata_path)
    if evidence is not None:
        # Only the returned observation is annotated. Frozen metadata is never
        # rewritten, including its original global_stop=True and usage={}.
        meta = {**meta, "failure_classification": evidence["classification"],
                "pre_inference_failure_evidence": evidence}
    else:
        evidence = authorized_unknown_usage_timeout(metadata_path)
        if evidence is not None:
            meta = {**meta, "failure_classification": evidence["classification"],
                    "missing_usage_waiver_evidence": evidence}
    return meta


def _check_budget() -> None:
    if _task_count() >= CLI_TASK_BUDGET:
        raise RunnerError(f"experiment CLI task budget exhausted ({CLI_TASK_BUDGET} total attempts)")
    for path in RAW_RESULTS.glob("*/metadata.json"):
        meta = _read_json(path, "prior attempt metadata")
        if meta.get("status") in {"starting", "running"}:
            raise RunnerError("prior attempt is active or interrupted; resolve its usage before new inference")
        if (known_pre_inference_environment_failure(path) is not None
                or known_pre_inference_input_too_large(path) is not None):
            continue
        if authorized_unknown_usage_timeout(path) is not None:
            continue
        if not _valid_usage(meta.get("usage")):
            raise RunnerError("prior attempt usage missing; budget safety stop")
        if meta.get("global_stop"):
            raise RunnerError("prior attempt reported a global authentication/resource failure")


def _prior_attempt(request_path: Path, request: dict[str, Any]) -> dict[str, Any] | None:
    path = RAW_RESULTS / request["request_id"] / "metadata.json"
    if not path.exists():
        return None
    prior = _read_json(path, "prior attempt metadata")
    if prior.get("request_sha256") != sha256(request_path.read_bytes()):
        raise RunnerError("existing attempt belongs to another frozen request")
    prior["observed_process_alive"] = process_alive(prior.get("child_pid"))
    return _with_failure_classification(prior, path)


def _events(path: Path, meta: dict[str, Any]) -> None:
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
            if not isinstance(event, dict):
                raise ValueError("event is not an object")
        except (json.JSONDecodeError, ValueError):
            meta["errors"].append("malformed_event")
            continue
        kind = event.get("type", "")
        if kind == "turn.completed":
            meta["usage"] = event.get("usage", {})
        if kind in {"error", "turn.failed"}:
            meta["errors"].append(event)
        item = event.get("item", {})
        if not isinstance(item, dict) or item.get("type") not in {None, "agent_message", "reasoning", "error"}:
            meta["tool_events"].append(item)
        if any(token in str(kind).lower() for token in ("tool_call", "function_call", "command_execution", "mcp_call")):
            meta["tool_events"].append(event)


def _global_failure(meta: dict[str, Any], stderr: str) -> bool:
    text = json.dumps(meta["errors"], ensure_ascii=False).lower() + "\n" + stderr.lower()
    return any(marker in text for marker in (
        "unauthorized", "authentication", "invalid_api_key", "not logged in", "refresh token",
        "usage limit", "usage_limit", "rate limit", "rate_limit", "quota exceeded", "quota_exceeded",
        "insufficient_quota", "resource_exhausted", "credits exhausted", "insufficient credits",
    ))


def _run_request_serialized(request_path: Path) -> dict[str, Any]:
    request = _read_request(request_path)
    prior = _prior_attempt(request_path, request)
    if prior is not None:
        return prior
    stage = request["stage"]
    bundle_path, bundle, facts, dependencies, policy, hypotheses = _context(request["sample_id"], stage, request.get("run_label", ""), request.get("parent_run_label"))
    if _request_prompt_version(request) != _prompt_version(stage):
        raise RunnerError("unexecuted request prompt version differs from the active stage version")
    instructions_path, instructions = _instructions(stage)
    if request.get("source_bundle_path") != _relative(bundle_path) or request.get("source_bundle_sha256") != sha256(bundle):
        raise RunnerError("request source bundle changed after preparation")
    projection_version = request.get("facts_projection", {}).get("version", "compact-fact-inventory-v2")
    if request["dependencies"] != dependencies or request["prompt"] != _render_prompt(
            bundle, facts, policy, hypotheses, projection_version=projection_version,
            wire_version=request.get("wire_schema_version", WIRE_SCHEMA_VERSION_V1)):
        raise RunnerError("request frozen stage inputs/dependencies changed after preparation")
    if request["facts_projection"] != _facts_projection(facts, version=projection_version):
        raise RunnerError("request facts projection hash/version changed after preparation")
    request_wire_version = request.get("wire_schema_version")
    if request_wire_version not in WIRE_SCHEMA_VERSIONS:
        raise RunnerError("request wire schema version is missing or unknown")
    if request.get("instructions_path") != _relative(instructions_path) or request["instructions"] != instructions or request["schema"] != wire_schema(stage, facts, policy=policy, hypotheses=hypotheses, wire_version=request_wire_version):
        raise RunnerError("stage prompt/schema changed; use a new protocol/request version")
    if request.get("schema_binding_version") != SCHEMA_BINDING_VERSION:
        raise RunnerError("request schema binding version differs from the current protocol")
    if request_wire_version != WIRE_SCHEMA_VERSION:
        raise RunnerError("request wire schema version differs from the current protocol")
    if request["protocol_prompt_sha256"] != _prompt_hashes(request.get("prompt_versions", {name: "v1" for name in STAGES})):
        raise RunnerError("three-stage prompt hashes changed after preparation")
    _check_budget()
    if not CODEX.is_file():
        raise RunnerError(f"Codex CLI not found: {CODEX}")
    env = {key: value for key, value in os.environ.items() if key in SAFE_ENV}
    version = subprocess.run([str(CODEX), "--version"], env=env, capture_output=True, text=True)
    login = subprocess.run([str(CODEX), "login", "status"], env=env, capture_output=True, text=True)
    if version.returncode or login.returncode or "Logged in using ChatGPT" not in login.stdout + login.stderr:
        raise RunnerError("working ChatGPT subscription login required; inference not started")
    destination = RAW_RESULTS / request["request_id"]
    if destination.exists() and any(destination.iterdir()):
        raise RunnerError("orphaned raw artifacts exist without metadata; refusing to overwrite")
    destination.mkdir(parents=True, exist_ok=True)
    timeout = MANIFEST["detector"]["timeout_seconds"]
    meta: dict[str, Any] = {
        "status": "starting", "request_id": request["request_id"], "sample_id": request["sample_id"],
        "stage": stage, "request_path": _relative(request_path), "request_sha256": sha256(request_path.read_bytes()),
        "parent_run_label": request.get("parent_run_label"), "prompt_version": _request_prompt_version(request),
        "prompt_versions": request.get("prompt_versions"),
        "model": request["model"], "reasoning_effort": request["reasoning_effort"],
        "model_context_window": request["model_context_window"], "context_protocol": request["context_protocol"],
        "input_context": request["input_context"], "facts_projection": request["facts_projection"],
        "schema_binding_version": request["schema_binding_version"],
        "wire_schema_version": request["wire_schema_version"],
        "cli_version": version.stdout.strip(), "started_at": utc(), "runner_pid": os.getpid(),
        "timeout_seconds": timeout, "attempt": 1, "automatic_retries": 0,
        "tools_disabled": DISABLED, "tool_events": [], "errors": [], "usage": {},
    }
    meta_path = destination / "metadata.json"
    save_json(meta_path, meta)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="ac13-isolated-") as temp_name:
        work = Path(temp_name)
        instructions_file, schema_file, final_file = work / "instructions.md", work / "response.schema.json", work / "response.txt"
        instructions_file.write_text(request["instructions"], encoding="utf-8")
        schema_file.write_text(json.dumps(request["schema"], ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        cmd = [
            str(CODEX), "exec", "--strict-config", "--ignore-user-config", "--ignore-rules",
            "--skip-git-repo-check", "--ephemeral", "--sandbox", "read-only", "--json",
            "--color", "never", "--model", "gpt-6-luna", "--cd", str(work),
            "--output-schema", str(schema_file), "--output-last-message", str(final_file),
        ]
        settings = {
            "model_reasoning_effort": "high", "forced_login_method": "chatgpt", "model_provider": "openai",
            "model_context_window": request["model_context_window"],
            "approval_policy": "never", "web_search": "disabled", "project_doc_max_bytes": 0,
            "skills.max_context_tokens": 1, "model_instructions_file": str(instructions_file),
            "developer_instructions": "", "mcp_servers": {}, "check_for_update_on_startup": False,
        }
        for key, value in settings.items():
            cmd += ["-c", f"{key}=" + ("{}" if value == {} else json.dumps(value))]
        for feature in DISABLED:
            cmd += ["--disable", feature]
        cmd += ["--enable", "skip_host_skill_discovery", "-"]
        meta["cli_arguments"] = [part.replace(temp_name, "<isolated-temp-dir>") for part in cmd[1:]]
        try:
            with (destination / "events.jsonl").open("x", encoding="utf-8") as events, \
                    (destination / "stderr.log").open("x", encoding="utf-8") as stderr:
                child = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=events, stderr=stderr,
                                         env=env, cwd=work, text=True, start_new_session=True)
                meta.update(status="running", child_pid=child.pid)
                save_json(meta_path, meta)
                try:
                    child.communicate(request["prompt"], timeout=timeout)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGTERM)
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait()
                    meta["errors"].append("request_timeout")
                meta["exit_code"] = child.returncode
            _events(destination / "events.jsonl", meta)
            text = final_file.read_text(encoding="utf-8") if final_file.exists() else ""
            with (destination / "output.txt").open("x", encoding="utf-8") as handle:
                handle.write(text)
            meta["output_sha256"] = sha256(text)
            if meta.get("exit_code") or meta["errors"] or meta["tool_events"] or not text:
                raise RunnerError("execution/isolation/output completeness check failed")
            if not _valid_usage(meta["usage"]):
                raise RunnerError("usage missing or invalid; budget safety stop")
            raw_parsed = _decode_output(text)
            validate(raw_parsed, request["schema"])
            canonical, wire_normalization = normalize_wire_output(stage, raw_parsed, facts, policy=policy,
                                                                   hypotheses=hypotheses,
                                                                   wire_version=request["wire_schema_version"])
            meta["wire_normalization"] = wire_normalization
            parsed, normalization = canonicalize_citations(
                canonical, _source_texts(bundle, facts), operation_sources=_operation_source_bindings(facts))
            meta["citation_normalization"] = normalization
            save_json(destination / "parsed.json", parsed, immutable=True)
            meta["parsed_sha256"] = sha256((destination / "parsed.json").read_bytes())
            validate(parsed, bound_schema(stage, facts, policy=policy, hypotheses=hypotheses,
                                          wire_version=request["wire_schema_version"]))
            _check_stage_output(stage, parsed, facts, policy=policy, hypotheses=hypotheses,
                                wire_version=request["wire_schema_version"])
            meta["coverage_validated"] = True
            meta["model_status"] = parsed["status"]
            meta["hypothesis_count"] = len(parsed.get("hypotheses", []))
            meta["supported_count"] = sum(item["disposition"] == "supported" for item in parsed.get("hypothesis_reviews", []))
            meta["status"] = "ok" if parsed["status"] == "completed" else parsed["status"]
        except Exception as exc:
            meta["status"] = "failed"
            meta["errors"].append(str(exc))
        finally:
            # Even a failed launch keeps explicit empty output/events plus all
            # obtainable usage. A completed or failed attempt is never retried.
            for name in ("events.jsonl", "stderr.log", "output.txt"):
                path = destination / name
                if not path.exists():
                    path.touch(exist_ok=False)
            stderr_text = (destination / "stderr.log").read_text(encoding="utf-8")
            meta["global_stop"] = not _valid_usage(meta["usage"]) or _global_failure(meta, stderr_text)
            save_json(destination / "usage.json", meta["usage"], immutable=True)
            meta["completed_at"] = utc()
            meta["latency_seconds"] = round(time.monotonic() - started, 3)
            save_json(meta_path, meta)
            artifacts = {p.name: sha256(p.read_bytes()) for p in sorted(destination.iterdir()) if p.is_file() and p.name != "hashes.json"}
            save_json(destination / "hashes.json", {
                "request_sha256": meta["request_sha256"], "instructions_sha256": request["instructions_sha256"],
                "prompt_sha256": request["prompt_sha256"], "schema_sha256": request["schema_sha256"],
                "protocol_prompt_sha256": request["protocol_prompt_sha256"],
                "model_context_window": request["model_context_window"], "context_protocol": request["context_protocol"],
                "input_context": request["input_context"],
                "schema_binding_version": request["schema_binding_version"],
                "wire_schema_version": request["wire_schema_version"],
                "dependencies": dependencies, "facts_projection": request["facts_projection"], "artifacts": artifacts,
                "parent_run_label": request.get("parent_run_label"), "prompt_version": _request_prompt_version(request),
                "prompt_versions": request.get("prompt_versions"),
            }, immutable=True)
    return _with_failure_classification(meta, meta_path)


@contextmanager
def _exclusive_runner_slot():
    _check_protocol()
    lock_path = HERE / "results" / ".runner.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RunnerError("another experiment-13 model task is already running") from exc
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def run_request(request_path: Path) -> dict[str, Any]:
    _check_protocol()
    request = _read_request(request_path)
    prior = _prior_attempt(request_path, request)
    if prior is not None:
        return prior
    with _exclusive_runner_slot():
        return _run_request_serialized(request_path)


def run_sample(sample_id: str, *, run_label: str | None = None) -> list[dict[str, Any]]:
    label = MANIFEST["detector"].get("primary_run_label", "") if run_label is None else run_label
    outcomes = []
    for stage in STAGES:
        outcome = run_request(prepare_request(sample_id, stage, run_label=label))
        outcomes.append(outcome)
        if outcome.get("status") != "ok":
            break
    return outcomes


def run_stage(sample_id: str, stage: str, *, run_label: str,
              parent_run_label: str | None = None) -> dict[str, Any]:
    """Execute one new request, reusing only explicitly bound successful parents."""
    path = prepare_request(sample_id, stage, run_label=run_label, parent_run_label=parent_run_label)
    return run_request(path)


def status() -> dict[str, Any]:
    attempts = []
    pre_inference_failures = []
    authorized_missing_usage = []
    unresolved_missing_usage = []
    for path in sorted(RAW_RESULTS.glob("*/metadata.json")):
        meta = _read_json(path, "attempt metadata")
        evidence = known_pre_inference_environment_failure(path)
        if evidence is None:
            evidence = known_pre_inference_input_too_large(path)
        waiver_evidence = authorized_unknown_usage_timeout(path) if evidence is None else None
        item = {key: meta.get(key) for key in (
            "request_id", "sample_id", "stage", "status", "hypothesis_count", "supported_count",
            "usage", "global_stop", "latency_seconds",
        )}
        if evidence is not None:
            item["failure_classification"] = evidence["classification"]
            item["pre_inference_failure_evidence"] = evidence
            pre_inference_failures.append({"request_id": meta.get("request_id"), **evidence})
        elif waiver_evidence is not None:
            item["failure_classification"] = waiver_evidence["classification"]
            item["missing_usage_waiver_evidence"] = waiver_evidence
            authorized_missing_usage.append({"request_id": meta.get("request_id"), **waiver_evidence})
        elif not _valid_usage(meta.get("usage")):
            unresolved_missing_usage.append(meta.get("request_id"))
        attempts.append(item)
    return {"attempts": attempts, "task_count": len(attempts), "max_cli_tasks": CLI_TASK_BUDGET,
            "known_pre_inference_failure_count": len(pre_inference_failures),
            "known_pre_inference_failures": pre_inference_failures,
            "authorized_missing_usage_count": len(authorized_missing_usage),
            "authorized_missing_usage_attempts": authorized_missing_usage,
            "unresolved_missing_usage_attempts": unresolved_missing_usage,
            "context_protocol": _context_protocol()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--run-label", default=None)
    run = sub.add_parser("run")
    run.add_argument("--sample", required=True, choices=sorted(_sample_ids()))
    run.add_argument("--run-label", default=None)
    single = sub.add_parser("run-stage")
    single.add_argument("--sample", required=True, choices=sorted(_sample_ids()))
    single.add_argument("--stage", required=True, choices=STAGES)
    single.add_argument("--run-label", required=True)
    single.add_argument("--parent-run-label", default=None)
    sub.add_parser("status")
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            print(json.dumps({"prepared_policy_requests": [_relative(path) for path in prepare_all_policy(args.run_label)]}, ensure_ascii=False))
            return 0
        if args.command == "status":
            print(json.dumps(status(), ensure_ascii=False, indent=2))
            return 0
        if args.command == "run-stage":
            outcome = run_stage(args.sample, args.stage, run_label=args.run_label, parent_run_label=args.parent_run_label)
            print(json.dumps({"sample_id": args.sample, "stage": args.stage,
                              "outcome": {key: outcome.get(key) for key in (
                                  "request_id", "stage", "status", "parent_run_label", "prompt_version", "usage", "errors")}},
                             ensure_ascii=False, indent=2))
            return 0 if outcome.get("status") == "ok" else 1
        outcomes = run_sample(args.sample, run_label=args.run_label)
        print(json.dumps({"sample_id": args.sample, "outcomes": [
            {key: item.get(key) for key in ("request_id", "stage", "status", "usage", "errors")}
            for item in outcomes
        ]}, ensure_ascii=False, indent=2))
        return 0 if len(outcomes) == 3 and all(item["status"] == "ok" for item in outcomes) else 1
    except RunnerError as exc:
        print(json.dumps({"status": "stopped", "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
