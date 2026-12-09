#!/usr/bin/env python3
"""Read-only, offline verification of experiment 13 and its staged evidence.

Preparation and facts are replayed in memory. No CLI, model, network, or
evaluation document is used to reconstruct detector inputs.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
from typing import Any


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
STAGES = ("policy", "hypothesis", "validation")
TERMINAL = {"ok", "failed", "refused", "insufficient_input"}
UNRECORDED = object()
LEAK_FIELDS = {
    "case_id", "case_ids", "finding_id", "finding_ids", "gt_id", "gt_ids",
    "reference_id", "reference_ids", "gt", "ground_truth", "groundtruth",
    "canonical_gt_count", "canonical_gt_total", "evaluation", "evaluation_reference",
    "evaluation_references", "expected_findings", "known_tp", "known_fn", "actaint_results",
}


def sha256(value: bytes | str) -> str:
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


def _module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ValueError(f"module unavailable: {path}")
    module = importlib.util.module_from_spec(spec)
    # dataclasses resolves annotations through the module registry.
    sys.modules[name] = module
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def _read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def _path(root: Path, relative: Any) -> Path:
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise ValueError(f"invalid repository-relative artifact path: {relative!r}")
    candidate = root / relative
    candidate.resolve().relative_to(root.resolve())
    if candidate.is_symlink():
        raise ValueError(f"artifact cannot be a symbolic link: {relative}")
    return candidate


def _scan_for_leaks(text: str, case_ids: set[str], label: str, errors: list[str]) -> None:
    lowered = text.lower()
    if any(identity.lower() in lowered for identity in case_ids):
        errors.append(f"{label}: selected case identity leaked into model-visible text")
    keys = set(re.findall(r'"([^"\n]+)"\s*:', text))
    normalized = {key.lower() for key in keys} | {
        re.sub(r"(?<!^)(?=[A-Z])", "_", key).lower() for key in keys}
    leaked = {key for key in normalized if key in LEAK_FIELDS
              or re.search(r"(?:^|_)(?:gt|ground_truth|evaluation|actaint)(?:_|$)", key)}
    if leaked:
        errors.append(f"{label}: evaluation/GT fields leaked: {sorted(leaked)}")
    if re.search(r"(?i)ground[ _-]?truth|evaluation-reference|actaint|datasets/(?:test_cases|excluded_cases)/|/evaluation/", text):
        errors.append(f"{label}: evaluation-only material marker leaked")
    if re.search(r"(?<![A-Za-z0-9])(?:H|M|L|F)-\d{1,3}(?![A-Za-z0-9])", text):
        errors.append(f"{label}: audit finding identifier leaked")


def _timestamp(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("attempt timestamp is missing")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("attempt timestamp has no timezone")
    return result


def _has_tool_event(value: Any) -> bool:
    if isinstance(value, dict):
        kind = value.get("type")
        if isinstance(kind, str) and re.search(r"tool|function_call|command_execution|mcp_call|web_search|exec_command", kind, re.I):
            return True
        return any(_has_tool_event(child) for child in value.values())
    if isinstance(value, list):
        return any(_has_tool_event(child) for child in value)
    return False


def _pre_wire_prompt(prompt: str, bundle: str) -> str:
    """Reconstruct the frozen prompt immediately before the wire note existed."""
    start = prompt.find("OUTPUT WIRE PROTOCOL: ", len(bundle))
    if start < 0:
        return prompt
    end = prompt.index("\nBEGIN SOURCE-DERIVED AUTHORIZATION FACTS\n", start)
    return prompt[:start] + prompt[end:]


def verify(root: Path = ROOT, experiment_dir: Path = HERE) -> dict[str, Any]:
    root, here = Path(root).resolve(), Path(experiment_dir).resolve()
    errors: list[str] = []
    incomplete: list[str] = []
    digests: dict[str, str] = {}
    attempts: list[dict[str, Any]] = []
    authorized_usage_waivers: list[dict[str, Any]] = []
    samples: dict[str, dict[str, Any]] = {}
    requests: dict[str, tuple[Path, dict[str, Any]]] = {}
    historical_requests: set[str] = set()
    prepared_outputs: dict[Path, bytes] = {}
    checks = 0

    def record(path: Path, expected: Any = UNRECORDED) -> bytes:
        nonlocal checks
        path.resolve().relative_to(root)
        if path.is_symlink():
            raise ValueError(f"artifact cannot be a symbolic link: {path}")
        data = path.read_bytes()
        digest = sha256(data)
        digests[str(path.relative_to(root))] = digest
        checks += 1
        if expected is not UNRECORDED and (not isinstance(expected, str) or digest != expected):
            raise ValueError(f"SHA-256 mismatch: {path.relative_to(root)}")
        return data

    def check(label: str, action):
        try:
            return action()
        except (OSError, UnicodeError, ValueError, KeyError, TypeError, RuntimeError, StopIteration) as exc:
            errors.append(f"{label}: {exc}")
            return None

    def request_prompt_hashes(req: dict[str, Any]) -> dict[str, str]:
        """Bind each frozen request to its own three prompt file versions."""
        versions = req.get("prompt_versions")
        frozen = req["protocol_prompt_sha256"]
        if not isinstance(frozen, dict) or set(frozen) != set(STAGES):
            raise ValueError("frozen request prompt hash inventory differs from the three stages")
        if versions is not None and (not isinstance(versions, dict) or set(versions) != set(STAGES)):
            raise ValueError("frozen request prompt version inventory differs from the three stages")
        expected = {}
        for stage in STAGES:
            if versions is None:
                candidates = [path for path in (here / "prompts").glob(f"{stage}-v*.md")
                              if sha256(path.read_bytes()) == frozen[stage]]
                if len(candidates) != 1:
                    raise ValueError(f"cannot uniquely identify historical {stage} prompt by its frozen hash")
                version = candidates[0].stem[len(stage) + 1:]
            else:
                version = versions[stage]
            path, text = runner._instructions(stage, prompt_version=version)
            expected[stage] = sha256(record(path))
            if stage == req["stage"] and version != runner._request_prompt_version(req):
                raise ValueError("request prompt version disagrees with its own stage identity")
        return expected

    manifest_path = here / "manifest.json"
    manifest = check("experiment manifest", lambda: json.loads(record(manifest_path)))
    if not isinstance(manifest, dict):
        return {"status": "failed", "errors": errors or ["experiment manifest must be an object"],
                "checks": checks, "artifact_sha256": digests, "model_execution_complete": False}

    # Loading these modules only defines functions. All execution entry points
    # (including run_request and subprocess APIs) remain unused.
    runner = check("runner module", lambda: _module("ac13_verify_runner", here / "tools" / "run.py"))
    extractor = check("facts module", lambda: _module("ac13_verify_facts", here / "tools" / "facts.py"))
    if runner is None or extractor is None:
        return {"status": "failed", "errors": errors, "checks": checks,
                "artifact_sha256": digests, "model_execution_complete": False}
    runner.ROOT, runner.HERE, runner.MANIFEST = root, here, manifest
    runner.REQUESTS, runner.RAW_RESULTS = here / "requests", here / "results" / "raw"
    runner.FACT_RESULTS = here / "results" / "facts"
    extractor.ROOT = root

    def protocol() -> None:
        runner._check_protocol()
        if manifest["id"] != "13-general-authorization":
            raise ValueError("wrong experiment identity")
        if manifest["detector"].get("stages") != ["fact_extraction", *STAGES]:
            raise ValueError("detector stages must preserve the three-stage dependency order")
        if manifest["dataset"]["selection_kind"] != "known development regression; not blind validation":
            raise ValueError("known development samples cannot be marked blind")
        groups = manifest["groups"]
        sample_ids = [group["sample_id"] for group in groups]
        if len(sample_ids) != len(set(sample_ids)) or any(not re.fullmatch(r"sample-\d{2}", sid) for sid in sample_ids):
            raise ValueError("sample identities must be unique neutral IDs")
        for sid in sample_ids:
            runner._check_identity(sid, "policy", manifest["detector"].get("primary_run_label", ""))
        budget = manifest["budget"]
        if (budget.get("planned_primary_tasks") != 3 * len(groups)
                or budget.get("fault_or_protocol_revision_reserve") != 7
                or budget.get("max_cli_tasks") != budget.get("planned_primary_tasks") + budget.get("fault_or_protocol_revision_reserve")
                or budget.get("max_cli_tasks") != 22):
            raise ValueError("primary/reserve task budget must remain 15 + 7 = 22")
        runner._missing_usage_waiver_configs()
        if manifest["evaluation"].get("blind_validation") is not False:
            raise ValueError("blind_validation must be false")
        if sum(g["canonical_gt_count"] for g in groups) != manifest["evaluation"]["canonical_gt_total"]:
            raise ValueError("canonical GT totals differ in host-only manifest")
    check("experiment protocol", protocol)
    case_ids = {cid for group in manifest.get("groups", []) for cid in group.get("case_ids", [])}

    def preparation() -> None:
        cfg = manifest["dataset"]
        dataset = json.loads(record(_path(root, cfg["manifest_path"]), cfg["manifest_sha256"]))
        if dataset["registry_version"] != cfg["registry_version"]:
            raise ValueError("dataset registry version mismatch")
        by_case = {case["case_id"]: case for case in dataset["cases"]}
        for cid in case_ids:
            case = by_case[cid]
            if case.get("directory") != f"datasets/test_cases/{cid}" or case.get("status") != "classified":
                raise ValueError(f"selected case is not an included classified sample: {cid}")
            for source in case["source_files"]:
                if not source["path"].startswith(f"datasets/test_cases/{cid}/buggy/"):
                    raise ValueError("selected source is outside its registered buggy tree")
                if "target_scope" not in source and source.get("source_flags") == ["dependency-only"]:
                    raise ValueError("dependency source has no target_scope")
                record(_path(root, source["path"]), source["sha256"])
        builder_path = _path(root, manifest["input"]["builder_implementation"])
        record(builder_path, manifest["input"]["builder_implementation_sha256"])
        builder = _module("ac13_verify_neutral_builder", builder_path)

        def capture(path: Path, data: bytes) -> None:
            if path in prepared_outputs and prepared_outputs[path] != data:
                raise ValueError("preparation produced conflicting artifact bytes")
            prepared_outputs[path] = data

        builder.write_frozen = capture
        index = builder.prepare(root=root, here=here)
        for path, expected in prepared_outputs.items():
            if record(path) != expected:
                raise ValueError(f"prepared artifact differs from deterministic replay: {path.relative_to(root)}")
        for group in index["groups"]:
            sid = group["sample_id"]
            bundle = (root / group["bundle_path"]).read_text(encoding="utf-8")
            _scan_for_leaks(bundle, case_ids, f"{sid} bundle", errors)
            samples[sid] = {"bundle": bundle, "group": group}
    check("preparation", preparation)

    for path in (here / "tools" / name for name in ("prepare.py", "facts.py", "run.py", "schema.py")):
        check(f"implementation {path.name}", lambda path=path: record(path))
    for stage in STAGES:
        path = here / "prompts" / f"{stage}-{runner._prompt_version(stage)}.md"
        text = check(f"{stage} instructions", lambda path=path: record(path).decode("utf-8"))
        if text is not None:
            _scan_for_leaks(text, case_ids, f"{stage} instructions", errors)

    for sid, sample in samples.items():
        def facts(sid=sid, sample=sample) -> None:
            path = runner.FACT_RESULTS / f"{sid}.json"
            saved = json.loads(record(path))
            expected = extractor.facts_for_sample(sid, index_path=here / "inputs" / "index.json")
            if saved.get("schema_version") != manifest["input"].get("fact_version"):
                raise ValueError("facts version differs from the experiment manifest")
            if saved != expected:
                raise ValueError("source-derived facts differ from deterministic replay")
            runner._facts_result(sid, sha256(sample["bundle"]))
            _scan_for_leaks(json.dumps(saved, ensure_ascii=False), case_ids, f"{sid} facts", errors)
            sample["facts"] = saved
            sample["sources"] = runner._source_texts(sample["bundle"], saved)
        check(f"{sid} facts", facts)

    request_paths = sorted(runner.REQUESTS.glob("*.json"))
    for path in request_paths:
        def request(path=path) -> None:
            record(path)
            req = runner._read_request(path)
            rid = req["request_id"]
            if rid in requests:
                raise ValueError("duplicate request identity")
            requests[rid] = (path, req)
            # The three frozen pre-wire runs remain audit records, never
            # successful parents of the current wire protocol. Their
            # unused prepared requests also remain part of that history.
            meta_path = runner.RAW_RESULTS / rid / "metadata.json"
            historical = (req.get("run_label") in {"luna1", "luna2", "luna3"}
                          and req.get("run_label") != manifest["detector"].get("primary_run_label", "")
                          and "wire_schema_version" not in req
                          and (not meta_path.exists() or _read(meta_path).get("status") == "failed"))
            if historical:
                historical_requests.add(rid)
            for field in ("instructions", "prompt", "schema"):
                text = req[field] if isinstance(req[field], str) else json.dumps(req[field])
                _scan_for_leaks(text, case_ids, f"{rid} {field}", errors)
            bundle_path, bundle, facts, dependencies, policy, hypotheses = runner._context(
                req["sample_id"], req["stage"], req.get("run_label", ""), req.get("parent_run_label"))
            instructions_path, instructions = runner._instructions(
                req["stage"], prompt_version=runner._request_prompt_version(req))
            if (req.get("source_bundle_path") != runner._relative(bundle_path)
                    or req.get("source_bundle_sha256") != sha256(bundle)):
                raise ValueError("request source bundle identity/hash mismatch")
            if "parent_run_label" not in req:
                dependencies = {key: value for key, value in dependencies.items() if key != "parent_run_label"}
            if req["dependencies"] != dependencies:
                raise ValueError("request dependency chain differs from its sample/run/stage")
            for name, dependency in req["dependencies"].items():
                if name != "parent_run_label":
                    record(_path(root, dependency["path"]), dependency["sha256"])
            projection = req.get("facts_projection")
            if not isinstance(projection, dict) or not isinstance(projection.get("version"), str):
                raise ValueError("request facts projection version is missing")
            projection_version = projection["version"]
            expected_projection = runner._facts_projection(facts, version=projection_version)
            if projection != expected_projection:
                raise ValueError("request facts projection differs from deterministic versioned replay")
            context_protocol = req.get("context_protocol")
            if not isinstance(context_protocol, dict) or not isinstance(context_protocol.get("version"), str):
                raise ValueError("request context protocol version is missing")
            if context_protocol != runner._context_protocol(context_protocol["version"]):
                raise ValueError("request context protocol differs from its declared version")
            request_wire_version = req.get("wire_schema_version")
            if request_wire_version not in runner.WIRE_SCHEMA_VERSIONS:
                # Pre-wire historical requests had no version field. Current or
                # downgraded requests without one are checked against the active
                # prompt, then rejected by the protocol binding check below.
                request_wire_version = (runner.WIRE_SCHEMA_VERSION_V1 if historical
                                        else runner.WIRE_SCHEMA_VERSION)
            expected_prompt = runner._render_prompt(bundle, facts, policy, hypotheses,
                                                    projection_version=projection_version,
                                                    wire_version=request_wire_version)
            if historical:
                expected_prompt = _pre_wire_prompt(expected_prompt, bundle)
            if req["prompt"] != expected_prompt:
                raise ValueError("model-visible prompt differs from exact allowed stage inputs")
            if (req.get("instructions_path") != runner._relative(instructions_path)
                    or req["instructions"] != instructions
                    or (not historical and req["schema"] != runner.wire_schema(
                        req["stage"], facts, policy=policy, hypotheses=hypotheses,
                        projection_version=projection_version,
                        wire_version=request_wire_version))
                    or (not historical and req.get("schema_binding_version") != runner.SCHEMA_BINDING_VERSION)
                    or (not historical and req.get("wire_schema_version") not in runner.WIRE_SCHEMA_VERSIONS)
                    or req["protocol_prompt_sha256"] != request_prompt_hashes(req)):
                raise ValueError("frozen prompt/schema protocol differs from current stage protocol")
        check(f"request {path.name}", request)

    directories = sorted(path for path in runner.RAW_RESULTS.iterdir() if path.is_dir()) if runner.RAW_RESULTS.exists() else []
    if runner.RAW_RESULTS.exists() and any(path.is_file() for path in runner.RAW_RESULTS.iterdir()):
        errors.append("raw results root contains orphaned files outside an attempt directory")
    cli_task_budget = manifest["budget"]["max_cli_tasks"]
    if len(directories) > cli_task_budget:
        errors.append(f"CLI task count exceeds the global {cli_task_budget}-task budget")
    for directory in directories:
        def result(directory=directory) -> None:
            meta_path = directory / "metadata.json"
            meta = json.loads(record(meta_path))
            rid = meta["request_id"]
            entry = {"request_id": rid, "status": meta.get("status"), "usage": meta.get("usage"),
                     "sample_id": meta.get("sample_id"), "stage": meta.get("stage")}
            attempts.append(entry)
            if rid not in requests or directory.name != rid:
                raise ValueError("raw result has no corresponding frozen request identity")
            request_path, req = requests[rid]
            projection_version = req.get("facts_projection", {}).get("version", "compact-fact-inventory-v2")
            request_digest = sha256(request_path.read_bytes())
            if (meta.get("request_sha256") != request_digest
                    or meta.get("request_path") != runner._relative(request_path)
                    or any(meta.get(k) != req[k] for k in ("sample_id", "stage", "model", "reasoning_effort"))):
                raise ValueError("result identity/request SHA-256 mismatch")
            for field in ("facts_projection", "context_protocol", "input_context"):
                if meta.get(field) != req.get(field):
                    raise ValueError(f"result {field} differs from frozen request")
            if rid not in historical_requests and meta.get("wire_schema_version") != req.get("wire_schema_version"):
                raise ValueError("result wire protocol version differs from frozen request")
            if "parent_run_label" in req and meta.get("parent_run_label") != req["parent_run_label"]:
                raise ValueError("result parent_run_label differs from frozen request")
            for field in ("prompt_version", "prompt_versions"):
                if field in req and meta.get(field) != req[field]:
                    raise ValueError(f"result {field} differs from frozen request")
            if (type(meta.get("attempt")) is not int or meta.get("attempt") != 1
                    or type(meta.get("automatic_retries")) is not int or meta.get("automatic_retries") != 0
                    or meta.get("timeout_seconds") != manifest["detector"]["timeout_seconds"]
                    or set(meta.get("tools_disabled", [])) != set(runner.DISABLED)):
                raise ValueError("attempt isolation/retry/timeout policy differs")
            if not isinstance(meta.get("errors"), list) or not isinstance(meta.get("tool_events"), list):
                raise ValueError("attempt errors/tool_events must be explicit arrays")
            start = _timestamp(meta.get("started_at"))
            entry["started_at"] = start.isoformat()
            status = meta.get("status")
            if status in {"starting", "running"}:
                incomplete.append(f"{rid}: active or interrupted attempt; usage not final")
                return
            if status not in TERMINAL:
                raise ValueError(f"unknown attempt status: {status!r}")
            finish = _timestamp(meta.get("completed_at"))
            if finish < start:
                raise ValueError("completion precedes start")
            entry["completed_at"] = finish.isoformat()
            seal = json.loads(record(directory / "hashes.json"))
            artifacts = seal.get("artifacts")
            if not isinstance(artifacts, dict):
                raise ValueError("raw artifact hash inventory is missing")
            actual = {path.name for path in directory.iterdir() if path.is_file() and path.name != "hashes.json"}
            required = {"events.jsonl", "stderr.log", "output.txt", "usage.json", "metadata.json"}
            if (not required <= set(artifacts) or actual != set(artifacts)
                    or any(path.is_dir() for path in directory.iterdir())):
                raise ValueError("raw artifact inventory is incomplete or contains unsealed files")
            for name, digest in artifacts.items():
                if Path(name).name != name:
                    raise ValueError("raw hash inventory contains a non-local path")
                record(directory / name, digest)
            for field, expected in {
                "request_sha256": request_digest,
                "instructions_sha256": req["instructions_sha256"], "prompt_sha256": req["prompt_sha256"],
                "schema_sha256": req["schema_sha256"], "protocol_prompt_sha256": req["protocol_prompt_sha256"],
                "dependencies": req["dependencies"], "facts_projection": req["facts_projection"],
                "context_protocol": req["context_protocol"], "input_context": req["input_context"],
            }.items():
                if seal.get(field) != expected:
                    raise ValueError(f"raw seal {field} differs from its frozen request")
            if rid not in historical_requests and seal.get("wire_schema_version") != req.get("wire_schema_version"):
                raise ValueError("raw seal wire protocol version differs from frozen request")
            for field in ("parent_run_label", "prompt_version", "prompt_versions"):
                if field in req and seal.get(field) != req[field]:
                    raise ValueError(f"raw seal {field} differs from frozen request")
            observed = {"usage": {}, "errors": [], "tool_events": []}
            runner._events(directory / "events.jsonl", observed)
            if observed["tool_events"] or meta.get("tool_events"):
                raise ValueError("tool events violate the no-tools protocol")
            if "malformed_event" in observed["errors"]:
                raise ValueError("malformed raw CLI event")
            events = [json.loads(line) for line in (directory / "events.jsonl").read_text(encoding="utf-8").splitlines()]
            if _has_tool_event(events):
                raise ValueError("tool events violate the no-tools protocol")
            if sum(event.get("type") == "turn.completed" for event in events) > 1:
                raise ValueError("multiple completed turns would undercount task usage")
            usage = _read(directory / "usage.json")
            if usage != meta.get("usage") or usage != observed["usage"]:
                raise ValueError("usage differs between events, metadata and usage.json")
            valid_usage = runner._valid_usage(usage)
            if "cached_input_tokens" in usage and (type(usage["cached_input_tokens"]) is not int
                    or usage["cached_input_tokens"] < 0
                    or valid_usage and usage["cached_input_tokens"] > usage["input_tokens"]):
                raise ValueError("cached input usage must be a nonnegative subset of input tokens")
            global_stop = not valid_usage or runner._global_failure(meta, (directory / "stderr.log").read_text(encoding="utf-8"))
            if meta.get("global_stop") != global_stop:
                raise ValueError("global stop flag disagrees with usage/authentication/resource evidence")
            # Reuse the runner's exact, sealed bootstrap exception. Neither the
            # original empty usage nor its global_stop=True record is changed.
            pre_inference = runner.known_pre_inference_environment_failure(meta_path)
            if pre_inference is None:
                pre_inference = runner.known_pre_inference_input_too_large(meta_path)
            usage_waiver = runner.authorized_unknown_usage_timeout(meta_path) if pre_inference is None else None
            entry["recorded_global_stop"] = global_stop
            entry["global_stop"] = global_stop and pre_inference is None and usage_waiver is None
            if pre_inference is not None:
                entry["failure_classification"] = pre_inference["classification"]
                entry["usage_resolution"] = "resolved_zero_usage"
                entry["pre_inference_failure_evidence"] = pre_inference
                incomplete.append(f"{rid}: known pre-inference rejection; resolved_zero_usage; CLI launch counted")
            elif usage_waiver is not None:
                entry["failure_classification"] = usage_waiver["classification"]
                entry["usage_resolution"] = "authorized_unknown_usage"
                entry["missing_usage_waiver_evidence"] = usage_waiver
                authorized_usage_waivers.append({"request_id": rid, **usage_waiver})
                incomplete.append(f"{rid}: usage is unknown; exact sealed timeout waiver authorizes later tasks")
            elif not valid_usage:
                incomplete.append(f"{rid}: usage is unknown; later tasks must remain stopped")
            output = (directory / "output.txt").read_text(encoding="utf-8")
            if meta.get("output_sha256") is not None and meta["output_sha256"] != sha256(output):
                raise ValueError("raw output SHA-256 mismatch")
            if status == "failed":
                if not isinstance(meta.get("errors"), list) or not meta["errors"]:
                    raise ValueError("failed attempt has no recorded failure reason")
                incomplete.append(f"{rid}: failed attempt retained; not a no-finding result")
            else:
                if not valid_usage or meta.get("exit_code") != 0 or meta.get("errors") or observed["errors"] or not output:
                    raise ValueError("successful/refused attempt has incomplete execution or usage evidence")
                if meta.get("output_sha256") != sha256(output):
                    raise ValueError("raw output digest is missing")
            parsed_path = directory / "parsed.json"
            if parsed_path.exists():
                parsed = _read(parsed_path)
                if meta.get("parsed_sha256") != sha256(parsed_path.read_bytes()):
                    raise ValueError("parsed output SHA-256 mismatch")
                sid, stage = req["sample_id"], req["stage"]
                sample = samples[sid]
                policy = hypotheses = None
                if stage in {"hypothesis", "validation"}:
                    dep = req["dependencies"]["policy_result"]
                    policy = _read(_path(root, dep["path"]))
                if stage == "validation":
                    dep = req["dependencies"]["hypothesis_result"]
                    hypotheses = _read(_path(root, dep["path"]))
                raw_document = runner._decode_output(output)
                if rid in historical_requests:
                    canonical = raw_document
                    if meta.get("citation_normalization") is not None:
                        canonical, normalization = runner.canonicalize_citations(
                            raw_document, sample["sources"],
                            operation_sources=runner._operation_source_bindings(sample["facts"]))
                        if meta["citation_normalization"] != normalization:
                            raise ValueError("historical citation normalization differs from frozen raw replay")
                    if canonical != parsed:
                        raise ValueError("historical parsed output differs from its frozen raw output")
                    # Historical canonical-array outputs retain the schema
                    # in their own request, including pre-wire ID bounds.
                    runner.validate(parsed, req["schema"])
                else:
                    runner.validate(raw_document, req["schema"])
                    canonical, wire_normalization = runner.normalize_wire_output(
                        stage, raw_document, sample["facts"], policy=policy, hypotheses=hypotheses,
                        wire_version=req["wire_schema_version"])
                    if meta.get("wire_normalization") != wire_normalization:
                        raise ValueError("wire normalization differs from deterministic raw replay")
                    canonical, normalization = runner.canonicalize_citations(
                        canonical, sample["sources"],
                        operation_sources=runner._operation_source_bindings(sample["facts"]))
                    if canonical != parsed or meta.get("citation_normalization") != normalization:
                        raise ValueError("parsed output/citation normalization differs from deterministic raw replay")
                if rid in historical_requests:
                    try:
                        runner.stage_schemas.validate_stage_output(stage, parsed, sample["facts"], policy=policy,
                                                                   hypotheses=hypotheses, sources=sample["sources"],
                                                                   wire_version=req.get("wire_schema_version", runner.WIRE_SCHEMA_VERSION_V1))
                    except ValueError as exc:
                        entry["historical_output_validation_error"] = str(exc)
                        incomplete.append(f"{rid}: historical failed output retains its validation failure: {exc}")
                else:
                    runner._check_stage_output(stage, parsed, sample["facts"], policy=policy,
                                               hypotheses=hypotheses, projection_version=projection_version,
                                               wire_version=req["wire_schema_version"])
                expected_status = "ok" if parsed["status"] == "completed" else parsed["status"]
                if status != "failed" and (status != expected_status or meta.get("coverage_validated") is not True
                                           or meta.get("model_status") != parsed["status"]):
                    raise ValueError("metadata status disagrees with validated stage output")
                entry["output_validated"] = "historical_output_validation_error" not in entry
                if status in {"refused", "insufficient_input"}:
                    incomplete.append(f"{rid}: {status}; stage chain incomplete")
            elif status != "failed":
                raise ValueError("terminal task is missing its parsed output")
        check(f"raw result {directory.name}", result)

    configured_waivers = set(runner._missing_usage_waiver_configs())
    recognized_waivers = {entry["request_id"] for entry in authorized_usage_waivers}
    if configured_waivers != recognized_waivers:
        errors.append(
            "configured missing-usage waiver does not match its exact sealed attempt; "
            f"missing={sorted(configured_waivers-recognized_waivers)}, extra={sorted(recognized_waivers-configured_waivers)}")

    ordered = sorted((entry for entry in attempts if "started_at" in entry), key=lambda entry: _timestamp(entry["started_at"]))
    for previous, current in zip(ordered, ordered[1:]):
        if "completed_at" not in previous or _timestamp(current["started_at"]) < _timestamp(previous["completed_at"]):
            errors.append("CLI attempts overlap despite concurrency-one protocol")
        if previous.get("global_stop"):
            errors.append("a CLI task started after a global usage/authentication/resource stop")
    # Parent results must finish before their dependent model request starts.
    by_request = {entry["request_id"]: entry for entry in attempts}
    for entry in attempts:
        if "started_at" not in entry or entry["request_id"] not in requests:
            continue
        req = requests[entry["request_id"]][1]
        for key in ("policy_result", "hypothesis_result"):
            if key in req["dependencies"]:
                parent_id = Path(req["dependencies"][key]["path"]).parent.name
                parent = by_request.get(parent_id, {})
                if parent.get("status") != "ok" or not parent.get("completed_at"):
                    errors.append(f"{entry['request_id']}: dependency has no successful completed attempt")
                elif _timestamp(parent["completed_at"]) > _timestamp(entry["started_at"]):
                    errors.append(f"{entry['request_id']}: stage started before dependency completed")

    primary_label = manifest.get("detector", {}).get("primary_run_label", "")
    complete_samples = []
    for sid in samples:
        expected = check(f"{sid} primary stage identities",
                         lambda sid=sid: [runner._request_id(sid, stage, primary_label) for stage in STAGES])
        if expected is None:
            continue
        if all(by_request.get(rid, {}).get("status") == "ok" and by_request[rid].get("output_validated") for rid in expected):
            complete_samples.append(sid)
    complete = bool(samples) and len(complete_samples) == len(manifest.get("groups", []))
    accounted = [entry for entry in attempts if "completed_at" in entry and runner._valid_usage(entry.get("usage"))]
    pre_inference_failures = [entry for entry in attempts if entry.get("usage_resolution") == "resolved_zero_usage"]
    authorized_unknown = [entry for entry in attempts if entry.get("usage_resolution") == "authorized_unknown_usage"]
    unknown_usage = len(directories) - len(accounted) - len(pre_inference_failures)
    if errors:
        status = "failed"
    elif not directories:
        status = "prepared"
    elif complete and not incomplete:
        status = "passed"
    else:
        status = "incomplete"
    return {
        "status": status, "checks": checks, "prepared_samples": len(samples),
        "facts_samples": sum("facts" in sample for sample in samples.values()),
        "requests": len(request_paths), "cli_tasks": len(directories), "cli_task_budget": cli_task_budget,
        "historical_non_wire_requests": sorted(historical_requests),
        "historical_unbound_requests": sorted(rid for rid in historical_requests
                                              if "schema_binding_version" not in requests[rid][1]),
        "historical_failed_output_validations": [
            {"request_id": entry["request_id"], "validation_error": entry["historical_output_validation_error"]}
            for entry in attempts if "historical_output_validation_error" in entry],
        "remaining_cli_tasks": max(0, cli_task_budget - len(directories)),
        "pre_inference_environment_failures": len(pre_inference_failures),
        "pre_inference_environment_failure_details": [
            {"request_id": entry["request_id"], "classification": entry["failure_classification"],
             "usage_resolution": entry["usage_resolution"], "model_inference_tasks": 0,
             "recorded_global_stop": entry["recorded_global_stop"],
             "evidence": entry["pre_inference_failure_evidence"]}
            for entry in pre_inference_failures],
        "authorized_missing_usage_waivers": len(authorized_unknown),
        "authorized_missing_usage_waiver_details": [
            {"request_id": entry["request_id"], "classification": entry["failure_classification"],
             "usage_resolution": entry["usage_resolution"],
             "recorded_global_stop": entry["recorded_global_stop"],
             "evidence": entry["missing_usage_waiver_evidence"]}
            for entry in authorized_unknown],
        "model_inference_tasks": len(accounted) if unknown_usage == 0 else None,
        "known_model_inference_tasks": len(accounted), "unknown_model_inference_tasks": unknown_usage,
        "model_inference_tasks_lower_bound": len(accounted),
        "model_inference_tasks_upper_bound": len(accounted) + unknown_usage,
        "usage": {"known_cli_tasks": len(accounted) + len(pre_inference_failures),
                  "recorded_usage_cli_tasks": len(accounted),
                  "resolved_zero_usage_cli_tasks": len(pre_inference_failures),
                  "authorized_unknown_usage_cli_tasks": len(authorized_unknown),
                  "unknown_or_pending_cli_tasks": unknown_usage,
                  "known_input_tokens": sum(entry["usage"]["input_tokens"] for entry in accounted),
                  "known_output_tokens": sum(entry["usage"]["output_tokens"] for entry in accounted)},
        "attempt_statuses": dict(Counter(entry.get("status") for entry in attempts)),
        "completed_primary_samples": complete_samples,
        "model_execution_complete": complete and not errors,
        "integrity_valid": not errors, "new_model_calls": 0,
        "incomplete_reasons": incomplete, "errors": errors,
        "artifact_sha256": digests,
        "hash_basis": "Existing recorded hashes plus deterministic prepare/facts replay; manifest and implementation digests are observations, not an independent seal.",
    }


def main() -> int:
    report = verify()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] in {"prepared", "passed"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
