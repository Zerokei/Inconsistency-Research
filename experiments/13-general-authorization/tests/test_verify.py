from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest


EXPERIMENT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("ac13_verifier_tests", EXPERIMENT / "tools" / "verify.py")
assert SPEC and SPEC.loader
verifier = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verifier)
USAGE = {"input_tokens": 101, "cached_input_tokens": 0, "output_tokens": 29}
SOURCE = "contract Pool {\n address public target;\n function route(address dst) external { target = dst; }\n}\n"


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    root = tmp_path / "workspace"
    here = root / "experiments" / "13-general-authorization"
    (here / "tools").mkdir(parents=True)
    for name in ("prepare.py", "facts.py", "schema.py", "run.py"):
        shutil.copyfile(EXPERIMENT / "tools" / name, here / "tools" / name)
    manifest = json.loads((EXPERIMENT / "manifest.json").read_text())
    manifest["detector"]["primary_run_label"] = "luna1"
    manifest["detector"]["prompt_versions"] = {stage: "v1" for stage in verifier.STAGES}
    manifest["budget"]["missing_usage_waivers"] = []
    cases = []
    for number, group in enumerate(manifest["groups"], 1):
        cid = f"fixture-case-{number}"
        group["case_ids"] = [cid]
        source_path = f"datasets/test_cases/{cid}/buggy/Pool.sol"
        path = root / source_path
        path.parent.mkdir(parents=True)
        path.write_text(SOURCE, encoding="utf-8")
        cases.append({"case_id": cid, "directory": f"datasets/test_cases/{cid}", "status": "classified",
                      "source_files": [{"path": source_path, "sha256": verifier.sha256(SOURCE),
                                        "line_count": len(SOURCE.splitlines()), "target_scope": None}]})
    dataset = {"registry_version": 197, "cases": cases}
    dataset_path = root / "datasets" / "manifest.json"
    write(dataset_path, dataset)
    manifest["dataset"]["manifest_sha256"] = verifier.sha256(dataset_path.read_bytes())
    builder_path = root / manifest["input"]["builder_implementation"]
    builder_path.parent.mkdir(parents=True)
    shutil.copyfile(EXPERIMENT.parent / "12-relational-authorization" / "tools" / "prepare.py", builder_path)
    manifest["input"]["builder_implementation_sha256"] = verifier.sha256(builder_path.read_bytes())
    write(here / "manifest.json", manifest)
    builder = load("ac13_fixture_builder", builder_path)
    builder.prepare(root=root, here=here)
    extractor = load("ac13_fixture_extractor", here / "tools" / "facts.py")
    for group in manifest["groups"]:
        write(here / "results" / "facts" / f"{group['sample_id']}.json",
              extractor.facts_for_sample(group["sample_id"], index_path=here / "inputs" / "index.json"))
    for stage in verifier.STAGES:
        path = here / "prompts" / f"{stage}-v1.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"Neutral {stage} instructions.\n", encoding="utf-8")
    runner = load("ac13_fixture_runner", here / "tools" / "run.py")
    state = SimpleNamespace(root=root, here=here, manifest=manifest, runner=runner,
                            next_time=datetime(2026, 11, 6, 1, tzinfo=timezone.utc))

    def forbidden(*args, **kwargs):
        raise AssertionError("offline verification must never execute a CLI or model")

    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    return state


def verify(workspace):
    return verifier.verify(workspace.root, workspace.here)


def stage_document(workspace, sample_id, stage):
    facts = json.loads((workspace.here / "results" / "facts" / f"{sample_id}.json").read_text())
    if stage == "policy":
        return {"status": "completed",
                "operation_coverage": [{"operation_id": item["operation_id"], "disposition": "relation_present",
                                        "rationale": "Policy remains uncertain."} for item in facts["operations"]],
                "effect_coverage": [{"effect_id": item["effect_id"], "disposition": "unresolved",
                                     "rationale": "Policy remains uncertain."} for item in facts["effects"]],
                "operations": [{"operation_id": item["operation_id"], "principals": [], "resources": [],
                                "guards": [], "bindings": [], "paths": [], "legitimate_exceptions": [],
                                "parser_fact_ids": [], "source_refs": [{
                                    "source_id": item["source_id"], "start_line": item["source_ref"]["start_line"],
                                    "end_line": item["source_ref"]["end_line"], "quote": item["source_ref"]["quote"]}],
                                "uncertainties": ["Policy remains uncertain."]} for item in facts["operations"]],
                "relations": [], "policy_evidence": [], "additional_items": [],
                "coverage_summary": "All source-derived IDs reviewed.", "uncertainties": []}
    if stage == "hypothesis":
        return {"status": "completed",
                "operation_reviews": [{"operation_id": item["operation_id"], "disposition": "no_hypothesis",
                                       "rationale": "No supported discrepancy.", "hypothesis_ids": []}
                                      for item in facts["operations"]],
                "effect_reviews": [{"effect_id": item["effect_id"], "disposition": "no_hypothesis",
                                    "rationale": "No supported discrepancy.", "hypothesis_ids": []}
                                   for item in facts["effects"]],
                "hypotheses": [], "coverage_summary": "All source-derived IDs reviewed.", "uncertainties": []}
    return {"status": "completed", "hypothesis_reviews": [],
            "coverage_summary": "No hypotheses supplied.", "uncertainties": []}


def seal(workspace, request_path, metadata):
    request = json.loads(request_path.read_text())
    directory = workspace.here / "results" / "raw" / request["request_id"]
    write(directory / "metadata.json", metadata)
    artifacts = {p.name: verifier.sha256(p.read_bytes()) for p in sorted(directory.iterdir())
                 if p.is_file() and p.name != "hashes.json"}
    write(directory / "hashes.json", {
        **{key: request[key] for key in ("instructions_sha256", "prompt_sha256", "schema_sha256",
                                         "protocol_prompt_sha256", "dependencies")},
        "schema_binding_version": request.get("schema_binding_version"),
        "wire_schema_version": request.get("wire_schema_version"),
        **{key: request[key] for key in ("parent_run_label", "prompt_version", "prompt_versions") if key in request},
        **{key: request[key] for key in ("facts_projection", "context_protocol", "input_context") if key in request},
        "request_sha256": verifier.sha256(request_path.read_bytes()), "artifacts": artifacts})


def legacy_canonical_v1(document):
    result = deepcopy(document)
    for item in result.get("operation_coverage", []):
        if item["disposition"] == "relation_present":
            item["disposition"] = "reconstructed"
    for item in result.get("effect_coverage", []):
        if item["disposition"] == "relation_present":
            item["disposition"] = "reconstructed"
    for relation in result.get("relations", []):
        for field in ("principals", "resources", "authorization_constraints", "bindings", "paths"):
            relation.pop(field, None)
    return result


def as_wire(document, *, wire_v1=False):
    result = legacy_canonical_v1(document) if wire_v1 else deepcopy(document)
    fields = ({"operation_coverage": "operation_id", "effect_coverage": "effect_id"}
              if "operation_coverage" in result else
              {"operation_reviews": "operation_id", "effect_reviews": "effect_id"}
              if "operation_reviews" in result else {"hypothesis_reviews": "hypothesis_id"})
    if "operation_coverage" in result and wire_v1:
        fields["operations"] = "operation_id"
    for field, identity in fields.items():
        if isinstance(result.get(field), list):
            result[field] = {item[identity]: {key: value for key, value in item.items() if key != identity}
                             for item in result[field]}
    if isinstance(result.get("hypothesis_reviews"), dict):
        for review in result["hypothesis_reviews"].values():
            if isinstance(review.get("obligations"), list):
                review["obligations"] = {item["obligation"]: {key: value for key, value in item.items() if key != "obligation"}
                                         for item in review["obligations"]}
    return result


def attempt(workspace, sample_id="sample-01", stage="policy", label="luna1", document=None,
            *, status="ok", usage=None, tool_event=False, parent_run_label=None):
    runner = workspace.runner
    request_path = runner.prepare_request(sample_id, stage, run_label=label, parent_run_label=parent_run_label)
    request = json.loads(request_path.read_text())
    document = stage_document(workspace, sample_id, stage) if document is None else document
    usage = deepcopy(USAGE) if usage is None else usage
    directory = workspace.here / "results" / "raw" / request["request_id"]
    directory.mkdir(parents=True)
    facts = json.loads((workspace.here / "results" / "facts" / f"{sample_id}.json").read_text())
    bundle = (workspace.here / "inputs" / sample_id / "bundle.txt").read_text()
    policy = hypotheses = None
    if stage in {"hypothesis", "validation"}:
        policy = json.loads((workspace.root / request["dependencies"]["policy_result"]["path"]).read_text())
    if stage == "validation":
        hypotheses = json.loads((workspace.root / request["dependencies"]["hypothesis_result"]["path"]).read_text())
    wire = as_wire(document)
    output = json.dumps(wire)
    # Invalid fixtures may fail before normalization, just as real rejected
    # output does; keep their authored canonical artifact for verifier tests.
    try:
        canonical, wire_normalization = runner.normalize_wire_output(stage, wire, facts, policy=policy, hypotheses=hypotheses)
    except runner.RunnerError:
        canonical, wire_normalization = document, {}
    parsed, normalization = runner.canonicalize_citations(canonical, runner._source_texts(bundle, facts))
    (directory / "output.txt").write_text(output, encoding="utf-8")
    (directory / "stderr.log").write_text("", encoding="utf-8")
    events = [{"type": "turn.completed", "usage": usage}]
    if tool_event:
        events.insert(0, {"type": "item.completed", "item": {"type": "command_execution", "command": "pwd"}})
    (directory / "events.jsonl").write_text("".join(json.dumps(event) + "\n" for event in events))
    write(directory / "parsed.json", parsed)
    write(directory / "usage.json", usage)
    start = workspace.next_time
    workspace.next_time += timedelta(seconds=3)
    meta = {"status": status, "request_id": request["request_id"], "sample_id": sample_id, "stage": stage,
            "request_path": str(request_path.relative_to(workspace.root)),
            "request_sha256": verifier.sha256(request_path.read_bytes()),
            "model": "gpt-6-luna", "reasoning_effort": "high", "attempt": 1, "automatic_retries": 0,
            "timeout_seconds": 900, "tools_disabled": runner.DISABLED,
            "started_at": start.isoformat(), "completed_at": (start + timedelta(seconds=1)).isoformat(),
            "usage": usage, "errors": [], "tool_events": [], "exit_code": 0,
            "global_stop": not runner._valid_usage(usage), "coverage_validated": True,
            "wire_schema_version": request["wire_schema_version"], "wire_normalization": wire_normalization,
            "facts_projection": request["facts_projection"], "context_protocol": request["context_protocol"],
            "input_context": request["input_context"],
            **{key: request[key] for key in ("parent_run_label", "prompt_version", "prompt_versions") if key in request},
            "citation_normalization": normalization,
            "model_status": document["status"], "output_sha256": verifier.sha256(output),
            "parsed_sha256": verifier.sha256((directory / "parsed.json").read_bytes())}
    seal(workspace, request_path, meta)
    return SimpleNamespace(directory=directory, metadata=meta, request_path=request_path, request=request)


def pre_inference_failure(workspace):
    """Build a sealed failure fixture; classification belongs to the runner."""
    saved = attempt(workspace, status="failed", usage={})
    (saved.directory / "parsed.json").unlink()
    (saved.directory / "events.jsonl").write_bytes(b"")
    (saved.directory / "output.txt").write_bytes(b"")
    (saved.directory / "stderr.log").write_text(
        "Error: failed to initialize in-process app-server client: Operation not permitted (os error 1)\n")
    saved.metadata.update(exit_code=1, errors=["execution/isolation/output completeness check failed"],
                          output_sha256=verifier.sha256(b""))
    for key in ("parsed_sha256", "coverage_validated", "model_status", "citation_normalization", "wire_normalization"):
        saved.metadata.pop(key, None)
    seal(workspace, saved.request_path, saved.metadata)
    return saved


def authorized_timeout_failure(workspace):
    saved = attempt(workspace, status="failed", usage={})
    (saved.directory / "parsed.json").unlink()
    (saved.directory / "events.jsonl").write_text(
        '{"type":"thread.started","thread_id":"thread-timeout"}\n{"type":"turn.started"}\n')
    (saved.directory / "output.txt").write_bytes(b"")
    (saved.directory / "stderr.log").write_text("")
    saved.metadata.update(
        exit_code=-15, errors=["request_timeout", "execution/isolation/output completeness check failed"],
        output_sha256=verifier.sha256(b""), latency_seconds=900.031, global_stop=True,
    )
    for key in ("parsed_sha256", "coverage_validated", "model_status", "citation_normalization", "wire_normalization"):
        saved.metadata.pop(key, None)
    seal(workspace, saved.request_path, saved.metadata)
    hashes_path = saved.directory / "hashes.json"
    hashes = json.loads(hashes_path.read_text())
    waiver = {
        "request_id": saved.request["request_id"],
        "request_sha256": verifier.sha256(saved.request_path.read_bytes()),
        "hashes_sha256": verifier.sha256(hashes_path.read_bytes()),
        "artifact_sha256": hashes["artifacts"],
        "classification": "post_turn_started_timeout_usage_unknown",
        "authorized_scope": "one_exact_attempt",
    }
    workspace.manifest["budget"]["missing_usage_waivers"] = [waiver]
    workspace.runner.MANIFEST["budget"]["missing_usage_waivers"] = [waiver]
    write(workspace.here / "manifest.json", workspace.manifest)
    return saved


def use_legacy_schema(workspace, request_path, metadata=None):
    request = json.loads(request_path.read_text())
    request["schema"] = workspace.runner._schema(
        request["stage"], wire_version=workspace.runner.WIRE_SCHEMA_VERSION_V1)
    request.pop("schema_binding_version", None)
    request.pop("wire_schema_version", None)
    historical = (request.get("run_label") != workspace.manifest["detector"]["primary_run_label"]
                  and (metadata is None or metadata["status"] == "failed"))
    if historical:
        bundle = (workspace.root / request["source_bundle_path"]).read_text()
        request["prompt"] = verifier._pre_wire_prompt(request["prompt"], bundle)
        request["prompt_sha256"] = verifier.sha256(request["prompt"])
    request["schema_sha256"] = verifier.sha256(json.dumps(request["schema"], sort_keys=True, separators=(",", ":")))
    request["input_context"] = workspace.runner._input_context(
        request["instructions"], request["prompt"], request["schema"])
    write(request_path, request)
    if metadata is not None:
        metadata["request_sha256"] = verifier.sha256(request_path.read_bytes())
        metadata["facts_projection"] = request["facts_projection"]
        metadata["context_protocol"] = request["context_protocol"]
        metadata["input_context"] = request["input_context"]
        metadata.pop("citation_normalization", None)
        metadata.pop("wire_schema_version", None)
        metadata.pop("wire_normalization", None)
        directory = workspace.here / "results" / "raw" / request["request_id"]
        parsed_path = directory / "parsed.json"
        if parsed_path.exists():
            canonical = legacy_canonical_v1(json.loads(parsed_path.read_text()))
            (directory / "output.txt").write_text(json.dumps(canonical))
            write(parsed_path, canonical)
            metadata["output_sha256"] = verifier.sha256((directory / "output.txt").read_bytes())
            metadata["parsed_sha256"] = verifier.sha256(parsed_path.read_bytes())
        seal(workspace, request_path, metadata)


def set_primary_label(workspace, label):
    workspace.manifest["detector"]["primary_run_label"] = label
    workspace.runner.MANIFEST["detector"]["primary_run_label"] = label
    write(workspace.here / "manifest.json", workspace.manifest)


def assert_failed(report, fragment):
    assert report["status"] == "failed", report
    assert any(fragment in error for error in report["errors"]), report["errors"]


def rewrite_projection(workspace, saved, version):
    request = json.loads(saved.request_path.read_text())
    facts = json.loads((workspace.here / "results" / "facts" / f"{request['sample_id']}.json").read_text())
    bundle = (workspace.root / request["source_bundle_path"]).read_text()
    policy = hypotheses = None
    if request["stage"] in {"hypothesis", "validation"}:
        policy = json.loads((workspace.root / request["dependencies"]["policy_result"]["path"]).read_text())
    if request["stage"] == "validation":
        hypotheses = json.loads((workspace.root / request["dependencies"]["hypothesis_result"]["path"]).read_text())
    request["facts_projection"] = workspace.runner._facts_projection(facts, version=version)
    request["wire_schema_version"] = workspace.runner.WIRE_SCHEMA_VERSION
    request["prompt"] = workspace.runner._render_prompt(
        bundle, facts, policy, hypotheses, projection_version=version)
    request["prompt_sha256"] = verifier.sha256(request["prompt"])
    request["input_context"] = workspace.runner._input_context(
        request["instructions"], request["prompt"], request["schema"])
    write(saved.request_path, request)
    saved.metadata.update(
        request_sha256=verifier.sha256(saved.request_path.read_bytes()),
        facts_projection=request["facts_projection"], context_protocol=request["context_protocol"],
        input_context=request["input_context"], output_sha256=verifier.sha256((saved.directory / "output.txt").read_bytes()))
    seal(workspace, saved.request_path, saved.metadata)
    return request


def test_historical_fact_projection_v2_is_replayed_after_v3_upgrade(workspace):
    saved = attempt(workspace)
    request = rewrite_projection(workspace, saved, "compact-fact-inventory-v2")

    report = verify(workspace)

    assert report["errors"] == [], report["errors"]
    assert request["facts_projection"]["version"] == "compact-fact-inventory-v2"


def test_fact_projection_hash_tampering_is_rejected(workspace):
    saved = attempt(workspace)
    request = json.loads(saved.request_path.read_text())
    request["facts_projection"]["sha256"] = "0" * 64
    write(saved.request_path, request)

    report = verify(workspace)

    assert_failed(report, "facts projection differs from deterministic versioned replay")


def test_prepared_without_requests_or_results_is_not_inference_success(workspace):
    for path in workspace.root.rglob("__pycache__"):
        shutil.rmtree(path)
    before = sorted(p.relative_to(workspace.root) for p in workspace.root.rglob("*") if p.is_file())
    report = verify(workspace)
    after = sorted(p.relative_to(workspace.root) for p in workspace.root.rglob("*") if p.is_file())
    assert report["status"] == "prepared", report["errors"]
    assert report["integrity_valid"] is True
    assert report["model_execution_complete"] is False
    assert report["facts_samples"] == report["prepared_samples"] == 5
    assert report["requests"] == report["cli_tasks"] == report["new_model_calls"] == 0
    assert before == after
    assert "experiments/13-general-authorization/manifest.json" in report["artifact_sha256"]


def test_prepared_requests_still_do_not_count_as_completed_model_work(workspace):
    workspace.runner.prepare_all_policy()
    report = verify(workspace)
    assert report["status"] == "prepared", report["errors"]
    assert report["requests"] == 5 and report["cli_tasks"] == 0
    assert report["model_execution_complete"] is False


def test_fully_sealed_three_stage_execution_calls_shared_stage_validator(workspace, monkeypatch):
    for sid in sorted(workspace.runner._sample_ids()):
        for stage in verifier.STAGES:
            attempt(workspace, sid, stage)
    called = []
    original_load = verifier._module

    def audited_load(name, path):
        module = original_load(name, path)
        if name == "ac13_verify_runner":
            original = module.stage_schemas.validate_stage_output

            def validate(stage, document, facts, **kwargs):
                called.append((stage, kwargs))
                return original(stage, document, facts, **kwargs)

            module.stage_schemas.validate_stage_output = validate
        return module

    monkeypatch.setattr(verifier, "_module", audited_load)
    report = verify(workspace)
    assert report["status"] == "passed", report["errors"]
    assert report["model_execution_complete"] is True and report["cli_tasks"] == 15
    assert set(report["completed_primary_samples"]) == workspace.runner._sample_ids()
    assert set(stage for stage, _ in called) == set(verifier.STAGES)
    assert all(kwargs.get("policy") is not None and kwargs.get("hypotheses") is not None
               for stage, kwargs in called if stage == "validation")


@pytest.mark.parametrize("artifact", ["manifest", "builder", "bundle", "scope", "index", "facts"])
def test_tampering_prepared_artifacts_is_rejected(workspace, artifact):
    if artifact == "manifest":
        path = workspace.here / "manifest.json"
        data = json.loads(path.read_text())
        data["dataset"]["manifest_sha256"] = "0" * 64
    elif artifact == "builder":
        path = workspace.root / workspace.manifest["input"]["builder_implementation"]
        path.write_text(path.read_text() + "\n# tamper\n")
        assert_failed(verify(workspace), "SHA-256 mismatch")
        return
    elif artifact == "bundle":
        path = workspace.here / "inputs" / "sample-01" / "bundle.txt"
        path.write_text(path.read_text() + "Answer material")
        assert_failed(verify(workspace), "deterministic replay")
        return
    elif artifact == "scope":
        path = workspace.here / "inputs" / "sample-01" / "scope.json"
        data = json.loads(path.read_text())
        data["sources"][0]["target_scope"] = {"schema_version": 1}
    elif artifact == "index":
        path = workspace.here / "inputs" / "index.json"
        data = json.loads(path.read_text())
        data["groups"][0]["canonical_gt_count"] += 1
    else:
        path = workspace.here / "results" / "facts" / "sample-01.json"
        data = json.loads(path.read_text())
        data["operations"] = []
    write(path, data)
    assert verify(workspace)["status"] == "failed"


@pytest.mark.parametrize("field,leak", [
    ("prompt", '\n{"canonical_gt_count": 2}'),
    ("prompt", '\n{"gt": 2}'),
    ("prompt", '\n{"evaluation_reference": "H-02"}'),
    ("prompt", "\nfixture-case-1"),
    ("instructions", '\n{"finding_id":"answer"}'),
])
def test_model_visible_gt_leaks_fail_even_when_request_digest_is_updated(workspace, field, leak):
    path = workspace.runner.prepare_all_policy()[0]
    request = json.loads(path.read_text())
    request[field] += leak
    request[f"{field}_sha256"] = verifier.sha256(request[field])
    request["input_context"] = workspace.runner._input_context(
        request["instructions"], request["prompt"], request["schema"])
    write(path, request)
    assert_failed(verify(workspace), "leaked")


def test_prompt_change_rejects_existing_frozen_request(workspace):
    workspace.runner.prepare_all_policy()
    path = workspace.here / "prompts" / "hypothesis-v1.md"
    path.write_text("Different neutral instructions.")
    assert_failed(verify(workspace), "prompt/schema protocol")


def test_saved_prompt_replay_uses_request_wire_version(workspace):
    # Simulate a request frozen under wire v2 while the verifier code has since
    # advanced to wire v3. Its prompt must be replayed with the request's own
    # protocol version, not the verifier's current default.
    set_primary_label(workspace, "luna4")
    paths = workspace.runner.prepare_all_policy("luna3")
    wire_version = workspace.runner.WIRE_SCHEMA_VERSION_V2
    for path in paths:
        request = json.loads(path.read_text())
        bundle_path = workspace.root / request["source_bundle_path"]
        bundle = bundle_path.read_text()
        facts = json.loads((workspace.here / "results" / "facts" / f"{request['sample_id']}.json").read_text())
        request["wire_schema_version"] = wire_version
        request["schema"] = workspace.runner.wire_schema("policy", facts, wire_version=wire_version)
        request["schema_sha256"] = verifier.sha256(
            json.dumps(request["schema"], sort_keys=True, separators=(",", ":")))
        request["prompt"] = workspace.runner._render_prompt(
            bundle, facts, None, None, projection_version=request["facts_projection"]["version"],
            wire_version=wire_version)
        request["prompt_sha256"] = verifier.sha256(request["prompt"])
        request["input_context"] = workspace.runner._input_context(
            request["instructions"], request["prompt"], request["schema"])
        write(path, request)

    report = verify(workspace)

    assert report["status"] == "prepared", report["errors"]
    assert report["errors"] == [], report["errors"]
    requests = [json.loads(path.read_text()) for path in (workspace.here / "requests").glob("*.json")]
    assert requests and {request["wire_schema_version"] for request in requests} == {
        wire_version
    }


def test_current_request_cannot_downgrade_to_unbound_schema(workspace):
    path = workspace.runner.prepare_all_policy()[0]
    use_legacy_schema(workspace, path)
    report = verify(workspace)
    assert_failed(report, "prompt/schema protocol")
    assert report["historical_unbound_requests"] == []


def test_legacy_prepared_requests_remain_history_and_cannot_count_as_current_success(workspace):
    paths = workspace.runner.prepare_all_policy("luna1")
    set_primary_label(workspace, "luna3")
    for path in paths:
        use_legacy_schema(workspace, path)
    report = verify(workspace)
    assert report["status"] == "prepared", report["errors"]
    assert len(report["historical_unbound_requests"]) == 5
    assert report["model_execution_complete"] is False


def test_successful_legacy_label_is_not_an_exception_to_bound_parent_protocol(workspace):
    saved = attempt(workspace, label="luna2")
    use_legacy_schema(workspace, saved.request_path, saved.metadata)
    report = verify(workspace)
    assert_failed(report, "prompt/schema protocol")
    assert report["historical_unbound_requests"] == []


def test_historical_failed_output_uses_frozen_schema_and_preserves_coverage_failure(workspace):
    set_primary_label(workspace, "luna3")
    document = stage_document(workspace, "sample-01", "policy")
    document["effect_coverage"].append({"effect_id": "historical-extra-effect", "disposition": "unresolved",
                                        "rationale": "Preserved erroneous model output."})
    saved = attempt(workspace, label="luna2", status="failed", document=document)
    saved.metadata["errors"] = ["policy output validation failed: effect_id coverage mismatch"]
    saved.metadata.pop("coverage_validated", None)
    saved.metadata.pop("model_status", None)
    use_legacy_schema(workspace, saved.request_path, saved.metadata)
    before = {path: path.read_bytes() for path in saved.directory.iterdir()}
    report = verify(workspace)
    assert report["status"] == "incomplete", report["errors"]
    assert report["errors"] == [] and report["integrity_valid"] is True
    assert report["historical_unbound_requests"] == [saved.request["request_id"]]
    assert "coverage mismatch" in report["historical_failed_output_validations"][0]["validation_error"]
    assert report["completed_primary_samples"] == [] and report["model_inference_tasks"] == 1
    assert all(path.read_bytes() == content for path, content in before.items())


def test_historical_output_must_still_satisfy_its_own_frozen_schema(workspace):
    set_primary_label(workspace, "luna3")
    document = stage_document(workspace, "sample-01", "policy")
    document.pop("effect_coverage")
    saved = attempt(workspace, status="failed", document=document)
    saved.metadata["errors"] = ["schema validation failed"]
    use_legacy_schema(workspace, saved.request_path, saved.metadata)
    assert_failed(verify(workspace), "missing=")


def test_new_citation_spans_are_replayed_before_comparing_parsed_output(workspace):
    facts = json.loads((workspace.here / "results" / "facts" / "sample-01.json").read_text())
    document = stage_document(workspace, "sample-01", "policy")
    document["relations"] = [{
        "relation_id": "local-relation", "statement": "Caller supplies the stored destination.",
        "evidence_kind": "source_fact", "operation_ids": [facts["operations"][0]["operation_id"]],
        "effect_ids": [facts["effects"][0]["effect_id"]], "parser_fact_ids": [],
        "principals": [], "resources": [], "authorization_constraints": [], "bindings": [], "paths": [],
        "source_refs": [{"source_id": facts["sources"][0]["source_id"], "start_line": 99,
                         "end_line": 99, "quote": "target = dst;"}],
        "confidence": "high", "assumptions": [],
    }]
    document["effect_coverage"][0]["disposition"] = "relation_present"
    saved = attempt(workspace, document=document)
    assert saved.metadata["citation_normalization"]["references_changed"] == 1
    report = verify(workspace)
    assert report["status"] == "incomplete", report["errors"]
    assert report["errors"] == []
    saved.metadata["citation_normalization"]["references_changed"] = 0
    seal(workspace, saved.request_path, saved.metadata)
    assert_failed(verify(workspace), "citation normalization")


def test_current_wire_raw_is_validated_then_normalized_to_canonical_parsed(workspace):
    saved = attempt(workspace)
    raw = json.loads((saved.directory / "output.txt").read_text())
    parsed = json.loads((saved.directory / "parsed.json").read_text())
    assert isinstance(raw["operation_coverage"], dict)
    assert isinstance(parsed["operation_coverage"], list)
    report = verify(workspace)
    assert report["status"] == "incomplete" and report["errors"] == []
    saved.metadata["wire_normalization"]["identity_fields_inserted"] += 1
    seal(workspace, saved.request_path, saved.metadata)
    assert_failed(verify(workspace), "wire normalization")


def test_stage_only_validation_uses_explicit_parent_label(workspace):
    attempt(workspace, stage="policy")
    attempt(workspace, stage="hypothesis")
    saved = attempt(workspace, stage="validation", label="validation-revision", parent_run_label="luna1")
    report = verify(workspace)
    assert report["status"] == "incomplete", report["errors"]
    assert report["errors"] == [] and saved.request["parent_run_label"] == "luna1"
    saved.metadata["parent_run_label"] = "other-parent"
    seal(workspace, saved.request_path, saved.metadata)
    assert_failed(verify(workspace), "parent_run_label")


def test_frozen_prompt_versions_survive_a_validation_only_prompt_upgrade(workspace):
    attempt(workspace, stage="policy")
    attempt(workspace, stage="hypothesis")
    previous = attempt(workspace, stage="validation")
    versions = {**workspace.manifest["detector"]["prompt_versions"], "validation": "v2"}
    workspace.manifest["detector"]["prompt_versions"] = versions
    workspace.runner.MANIFEST["detector"]["prompt_versions"] = versions
    write(workspace.here / "manifest.json", workspace.manifest)
    (workspace.here / "prompts" / "validation-v2.md").write_text("Revised neutral validation instructions.\n")
    revised = attempt(workspace, stage="validation", label="validation-revision", parent_run_label="luna1")
    assert previous.request["prompt_version"] == "v1" and revised.request["prompt_version"] == "v2"
    report = verify(workspace)
    assert report["status"] == "incomplete", report["errors"]
    assert report["errors"] == []


def test_old_wire_request_can_infer_its_frozen_prompt_versions_without_new_provenance_fields(workspace):
    saved = attempt(workspace)
    request = json.loads(saved.request_path.read_text())
    for key in ("parent_run_label", "prompt_version", "prompt_versions"):
        request.pop(key)
        saved.metadata.pop(key)
    request["dependencies"].pop("parent_run_label")
    write(saved.request_path, request)
    saved.metadata["request_sha256"] = verifier.sha256(saved.request_path.read_bytes())
    seal(workspace, saved.request_path, saved.metadata)
    report = verify(workspace)
    assert report["status"] == "incomplete", report["errors"]
    assert report["errors"] == []


def test_canonical_array_raw_cannot_bypass_current_wire_schema(workspace):
    saved = attempt(workspace)
    path = saved.directory / "output.txt"
    path.write_text(json.dumps(json.loads((saved.directory / "parsed.json").read_text())))
    saved.metadata["output_sha256"] = verifier.sha256(path.read_bytes())
    seal(workspace, saved.request_path, saved.metadata)
    assert_failed(verify(workspace), "expected object")


def test_current_request_cannot_downgrade_wire_schema_to_bound_array_schema(workspace):
    path = workspace.runner.prepare_all_policy()[0]
    request = json.loads(path.read_text())
    facts = json.loads((workspace.here / "results" / "facts" / "sample-01.json").read_text())
    request["schema"] = workspace.runner.bound_schema("policy", facts)
    request["schema_sha256"] = verifier.sha256(json.dumps(request["schema"], sort_keys=True, separators=(",", ":")))
    request["input_context"] = workspace.runner._input_context(request["instructions"], request["prompt"], request["schema"])
    write(path, request)
    assert_failed(verify(workspace), "prompt/schema protocol")


def test_historical_luna3_keeps_bound_array_schema_citation_replay_and_failed_coverage(workspace):
    set_primary_label(workspace, "luna4")
    saved = attempt(workspace, label="luna3", status="failed")
    facts = json.loads((workspace.here / "results" / "facts" / "sample-01.json").read_text())
    bundle = (workspace.here / "inputs" / "sample-01" / "bundle.txt").read_text()
    request = json.loads(saved.request_path.read_text())
    request.pop("wire_schema_version")
    request["schema"] = workspace.runner.bound_schema(
        "policy", facts, wire_version=workspace.runner.WIRE_SCHEMA_VERSION_V1)
    request["schema_sha256"] = verifier.sha256(json.dumps(request["schema"], sort_keys=True, separators=(",", ":")))
    request["prompt"] = verifier._pre_wire_prompt(request["prompt"], bundle)
    request["prompt_sha256"] = verifier.sha256(request["prompt"])
    request["input_context"] = workspace.runner._input_context(request["instructions"], request["prompt"], request["schema"])
    write(saved.request_path, request)
    document = legacy_canonical_v1(stage_document(workspace, "sample-01", "policy"))
    document["effect_coverage"].append(deepcopy(document["effect_coverage"][0]))
    document["operations"][0]["source_refs"][0].update(start_line=99, end_line=99)
    parsed, normalization = workspace.runner.canonicalize_citations(
        document, workspace.runner._source_texts(bundle, facts))
    (saved.directory / "output.txt").write_text(json.dumps(document))
    write(saved.directory / "parsed.json", parsed)
    saved.metadata.update(
        errors=["policy output validation failed: effect_id coverage duplicate"],
        request_sha256=verifier.sha256(saved.request_path.read_bytes()),
            input_context=request["input_context"], facts_projection=request["facts_projection"],
            context_protocol=request["context_protocol"],
        output_sha256=verifier.sha256((saved.directory / "output.txt").read_bytes()),
        parsed_sha256=verifier.sha256((saved.directory / "parsed.json").read_bytes()),
        citation_normalization=normalization,
    )
    for key in ("wire_schema_version", "wire_normalization", "coverage_validated", "model_status"):
        saved.metadata.pop(key, None)
    seal(workspace, saved.request_path, saved.metadata)
    report = verify(workspace)
    assert report["status"] == "incomplete", report["errors"]
    assert report["errors"] == []
    assert report["historical_non_wire_requests"] == [saved.request["request_id"]]
    assert report["historical_unbound_requests"] == []
    assert "duplicate" in report["historical_failed_output_validations"][0]["validation_error"]


@pytest.mark.parametrize("stage", verifier.STAGES)
def test_saved_stage_outputs_are_rechecked_with_coverage_validation(workspace, stage):
    if stage in {"hypothesis", "validation"}:
        attempt(workspace, stage="policy")
    if stage == "validation":
        attempt(workspace, stage="hypothesis")
    document = stage_document(workspace, "sample-01", stage)
    if stage == "policy":
        document["operation_coverage"] = []
    elif stage == "hypothesis":
        document["effect_reviews"] = []
    else:
        document["hypothesis_reviews"] = [{"hypothesis_id": "invented"}]
    attempt(workspace, stage=stage, document=document)
    assert verify(workspace)["status"] == "failed"


def test_changed_raw_bytes_fail_the_raw_artifact_hash_seal(workspace):
    saved = attempt(workspace)
    (saved.directory / "output.txt").write_text("{}")
    assert_failed(verify(workspace), "SHA-256 mismatch")


def test_unsealed_extra_raw_artifact_is_rejected(workspace):
    saved = attempt(workspace)
    (saved.directory / "extra.txt").write_text("unsealed")
    assert_failed(verify(workspace), "unsealed files")


def test_null_digest_cannot_bypass_a_recorded_raw_hash(workspace):
    saved = attempt(workspace)
    path = saved.directory / "hashes.json"
    value = json.loads(path.read_text())
    value["artifacts"]["output.txt"] = None
    write(path, value)
    assert_failed(verify(workspace), "SHA-256 mismatch")


def test_forged_empty_tool_event_metadata_cannot_hide_event_log_tool_call(workspace):
    attempt(workspace, tool_event=True)
    assert_failed(verify(workspace), "tool events")


def test_nested_tool_result_event_cannot_hide_in_an_allowed_agent_message(workspace):
    saved = attempt(workspace)
    path = saved.directory / "events.jsonl"
    event = {"type": "item.completed", "item": {"type": "agent_message", "nested": {"type": "tool_result"}}}
    path.write_text(json.dumps(event) + "\n" + path.read_text())
    seal(workspace, saved.request_path, saved.metadata)
    assert_failed(verify(workspace), "tool events")


def test_usage_must_match_events_metadata_and_usage_artifact(workspace):
    saved = attempt(workspace)
    write(saved.directory / "usage.json", {**USAGE, "input_tokens": 1})
    seal(workspace, saved.request_path, saved.metadata)
    assert_failed(verify(workspace), "usage differs")


def test_duplicate_completed_turn_cannot_hide_usage_with_a_last_event(workspace):
    saved = attempt(workspace)
    path = saved.directory / "events.jsonl"
    path.write_text(path.read_text() * 2)
    seal(workspace, saved.request_path, saved.metadata)
    assert_failed(verify(workspace), "multiple completed turns")


def test_invalid_cached_usage_is_rejected(workspace):
    attempt(workspace, usage={**USAGE, "cached_input_tokens": 102})
    assert_failed(verify(workspace), "cached input usage")


def test_failed_unknown_usage_is_retained_as_incomplete(workspace):
    saved = attempt(workspace, status="failed", usage={})
    saved.metadata["errors"] = ["launch failed"]
    seal(workspace, saved.request_path, saved.metadata)
    report = verify(workspace)
    assert report["status"] == "incomplete", report["errors"]
    assert report["cli_tasks"] == 1 and report["model_execution_complete"] is False
    assert report["usage"]["unknown_or_pending_cli_tasks"] == 1
    assert report["model_inference_tasks"] is None
    assert any("usage is unknown" in reason for reason in report["incomplete_reasons"])


def test_exact_timeout_waiver_preserves_unknown_usage_and_allows_later_attempt(workspace):
    saved = authorized_timeout_failure(workspace)
    attempt(workspace, sample_id="sample-02")
    report = verify(workspace)
    assert report["status"] == "incomplete", report["errors"]
    assert report["errors"] == [] and report["integrity_valid"] is True
    assert report["authorized_missing_usage_waivers"] == 1
    detail = report["authorized_missing_usage_waiver_details"][0]
    assert detail["request_id"] == saved.request["request_id"]
    assert detail["usage_resolution"] == "authorized_unknown_usage"
    assert detail["recorded_global_stop"] is True
    assert report["usage"]["authorized_unknown_usage_cli_tasks"] == 1
    assert report["usage"]["unknown_or_pending_cli_tasks"] == 1
    assert report["model_inference_tasks"] is None
    assert report["model_inference_tasks_lower_bound"] == 1
    assert report["model_inference_tasks_upper_bound"] == 2


def test_strict_pre_inference_failure_reuses_runner_and_resolves_only_usage(workspace, monkeypatch):
    saved = pre_inference_failure(workspace)
    snapshot = {path: path.read_bytes() for path in saved.directory.iterdir()}
    called = []
    original_load = verifier._module

    def audited_load(name, path):
        module = original_load(name, path)
        if name == "ac13_verify_runner":
            original = module.known_pre_inference_environment_failure

            def classify(path):
                called.append(path)
                return original(path)

            module.known_pre_inference_environment_failure = classify
        return module

    monkeypatch.setattr(verifier, "_module", audited_load)
    report = verify(workspace)
    assert report["status"] == "incomplete", report["errors"]
    assert report["errors"] == [] and report["integrity_valid"] is True
    assert report["pre_inference_environment_failures"] == 1
    assert report["cli_tasks"] == 1 and report["remaining_cli_tasks"] == 21
    assert report["model_inference_tasks"] == report["unknown_model_inference_tasks"] == 0
    assert report["usage"]["resolved_zero_usage_cli_tasks"] == 1
    assert report["usage"]["unknown_or_pending_cli_tasks"] == 0
    assert report["usage"]["recorded_usage_cli_tasks"] == 0
    assert not any("usage is unknown" in reason for reason in report["incomplete_reasons"])
    detail = report["pre_inference_environment_failure_details"][0]
    assert detail["usage_resolution"] == "resolved_zero_usage"
    assert detail["recorded_global_stop"] is True and detail["model_inference_tasks"] == 0
    assert saved.directory / "metadata.json" in called
    assert report["model_execution_complete"] is False
    assert all(path.read_bytes() == content for path, content in snapshot.items())


def test_new_request_after_resolved_environment_failure_still_counts_both_cli_launches(workspace):
    pre_inference_failure(workspace)
    attempt(workspace, sample_id="sample-02")
    report = verify(workspace)
    assert report["status"] == "incomplete", report["errors"]
    assert report["errors"] == [] and report["cli_tasks"] == 2
    assert report["pre_inference_environment_failures"] == report["model_inference_tasks"] == 1
    assert report["usage"]["unknown_or_pending_cli_tasks"] == 0
    assert report["remaining_cli_tasks"] == 20


@pytest.mark.parametrize("damage", ["stderr_generic", "stderr_extra", "events_started", "events_whitespace",
                                    "output_whitespace", "parsed_artifact", "extra_error", "unsealed_metadata"])
def test_non_exact_pre_inference_conditions_stay_unknown_and_block(workspace, damage):
    saved = pre_inference_failure(workspace)
    if damage == "stderr_generic":
        (saved.directory / "stderr.log").write_text("Error: Operation not permitted (os error 1)\n")
    elif damage == "stderr_extra":
        path = saved.directory / "stderr.log"
        path.write_text(path.read_text() + "Possibly submitted a model request.\n")
    elif damage == "events_started":
        (saved.directory / "events.jsonl").write_text('{"type":"turn.started"}\n')
    elif damage == "events_whitespace":
        (saved.directory / "events.jsonl").write_text("\n")
    elif damage == "output_whitespace":
        (saved.directory / "output.txt").write_text(" ")
        saved.metadata["output_sha256"] = verifier.sha256(" ")
    elif damage == "parsed_artifact":
        write(saved.directory / "parsed.json", {})
    elif damage == "extra_error":
        saved.metadata["errors"].append("unexplained failure")
    else:
        path = saved.directory / "metadata.json"
        path.write_text(path.read_text() + "\n")
    if damage != "unsealed_metadata":
        seal(workspace, saved.request_path, saved.metadata)
    report = verify(workspace)
    assert report["status"] in {"incomplete", "failed"}
    assert report["pre_inference_environment_failures"] == 0
    assert report["usage"]["unknown_or_pending_cli_tasks"] == 1
    assert report["model_inference_tasks"] is None
    assert report["model_execution_complete"] is False
    if report["status"] == "incomplete":
        assert any("usage is unknown" in reason for reason in report["incomplete_reasons"])


def test_refusal_does_not_become_completed_chain_or_no_finding(workspace):
    document = stage_document(workspace, "sample-01", "policy")
    document["status"] = "refused"
    attempt(workspace, status="refused", document=document)
    report = verify(workspace)
    assert report["status"] == "incomplete", report["errors"]
    assert report["completed_primary_samples"] == []


def test_later_task_after_global_stop_is_detected_offline(workspace):
    saved = attempt(workspace, status="failed", usage={})
    saved.metadata["errors"] = ["unknown usage"]
    seal(workspace, saved.request_path, saved.metadata)
    attempt(workspace, sample_id="sample-02")
    assert_failed(verify(workspace), "after a global")


def test_task_overlap_violates_serial_execution(workspace):
    first = attempt(workspace)
    workspace.next_time = datetime.fromisoformat(first.metadata["started_at"])
    attempt(workspace, sample_id="sample-02")
    assert_failed(verify(workspace), "overlap")


def test_different_run_label_does_not_reset_twenty_two_task_budget(workspace):
    for number in range(23):
        attempt(workspace, label=f"attempt-{number:02d}")
    report = verify(workspace)
    assert_failed(report, "22-task budget")
    assert report["cli_tasks"] == 23 and report["remaining_cli_tasks"] == 0


def test_hypothesis_dependency_must_use_its_own_sample_run_and_exact_policy(workspace):
    attempt(workspace, stage="policy")
    saved = attempt(workspace, stage="hypothesis")
    request = json.loads(saved.request_path.read_text())
    request["dependencies"]["policy_result"]["sha256"] = "0" * 64
    write(saved.request_path, request)
    assert_failed(verify(workspace), "dependency chain")


def test_running_attempt_is_incomplete_without_requiring_terminal_seal(workspace):
    saved = attempt(workspace)
    meta = saved.metadata
    meta["status"] = "running"
    del meta["completed_at"]
    write(saved.directory / "metadata.json", meta)
    (saved.directory / "hashes.json").unlink()
    report = verify(workspace)
    assert report["status"] == "incomplete", report["errors"]
    assert report["model_execution_complete"] is False


def test_orphan_raw_directory_is_not_ignored(workspace):
    directory = workspace.here / "results" / "raw" / "orphan"
    directory.mkdir(parents=True)
    (directory / "events.jsonl").write_text("{}\n")
    report = verify(workspace)
    assert_failed(report, "metadata.json")
    assert report["cli_tasks"] == 1


def test_orphan_raw_root_file_is_not_ignored(workspace):
    directory = workspace.here / "results" / "raw"
    directory.mkdir(parents=True)
    (directory / "unbound-events.jsonl").write_text("{}\n")
    assert_failed(verify(workspace), "orphaned files")
