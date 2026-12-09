from __future__ import annotations

from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest


EXPERIMENT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ac13_runner_tests", EXPERIMENT / "tools" / "run.py")
assert spec and spec.loader
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

USAGE = {"input_tokens": 101, "cached_input_tokens": 0, "output_tokens": 29}
SOURCE = "contract Pool {\n    function route(address dst) external { target = dst; }\n}\n"
REF = {"source_id": "source-1", "start_line": 2, "end_line": 2,
       "quote": "function route(address dst) external { target = dst; }"}
BOOTSTRAP_WARNING = "WARNING: proceeding, even though we could not create PATH aliases: Operation not permitted (os error 1)"
BOOTSTRAP_ERROR = "Error: failed to initialize in-process app-server client: Operation not permitted (os error 1)"


def test_current_validation_prompt_uses_generic_relation_existence_rules():
    assert runner._prompt_version("validation") == "v5"
    _, prompt = runner._instructions("validation")
    lowered = prompt.lower()
    for special_case in ("solidity", "mapping", "address(0)", "all-default", "zero address"):
        assert special_case not in lowered
    assert "relation existence and boundary states" in lowered
    assert "not a checklist to apply mechanically" in lowered
    assert "a value collision alone does not establish a vulnerability" in lowered


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    root = tmp_path / "workspace"
    here = root / "experiments" / "13-general-authorization"
    for name, value in (("ROOT", root), ("HERE", here), ("REQUESTS", here / "requests"),
                        ("RAW_RESULTS", here / "results" / "raw"), ("FACT_RESULTS", here / "results" / "facts")):
        monkeypatch.setattr(runner, name, value)
    manifest = deepcopy(runner.MANIFEST)
    manifest["groups"] = [{"sample_id": "sample-01"}]
    manifest["detector"]["prompt_versions"] = {stage: "v1" for stage in runner.STAGES}
    manifest["budget"]["missing_usage_waivers"] = []
    monkeypatch.setattr(runner, "MANIFEST", manifest)
    for stage in runner.STAGES:
        path = here / "prompts" / f"{stage}-v1.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"Neutral {stage} instructions.\n", encoding="utf-8")
    bundle = (
        'BEGIN NEUTRAL SMART-CONTRACT SAMPLE\n{"sample_id":"sample-01"}\nEND SAMPLE METADATA\n'
        f"\nBEGIN SOLIDITY SOURCE Pool.sol SHA256 {runner.sha256(SOURCE)}\n"
        + SOURCE + "\nEND SOLIDITY SOURCE\n"
    )
    bundle_path = here / "inputs" / "sample-01" / "bundle.txt"
    bundle_path.parent.mkdir(parents=True)
    bundle_path.write_bytes(bundle.encode())
    facts = {
        "schema_version": "authorization-facts-v1", "sample_id": "sample-01",
        "input_bundle_sha256": runner.sha256(bundle),
        "sources": [{"source_id": "source-1", "file": "Pool.sol", "source_sha256": runner.sha256(SOURCE)}],
        "operations": [{"operation_id": "operation-1", "scope_role": "target", "source_ref": deepcopy(REF)},
                       {"operation_id": "operation-2", "scope_role": "target"}],
        "effects": [{"effect_id": "effect-1", "operation_id": "operation-1", "source_ref": deepcopy(REF)}],
        "parser_facts": [{"fact_id": "fact-1", "source_id": "source-1", "source_ref": deepcopy(REF)}],
        "source_details": [{"duplicate_tree": "Host-side duplicate source graph.", "source_ref": deepcopy(REF)}],
        "diagnostics": [],
    }
    facts_path = runner.FACT_RESULTS / "sample-01.json"
    write(facts_path, facts)
    executable = root / "fake-codex"
    executable.write_text("never executed", encoding="utf-8")
    monkeypatch.setattr(runner, "CODEX", executable)
    monkeypatch.setattr(runner, "process_alive", lambda pid: False)
    return SimpleNamespace(root=root, here=here, facts=facts, facts_path=facts_path,
                           bundle=bundle, bundle_path=bundle_path)


def policy(*, evidence: bool = False) -> dict:
    document = {
        "status": "completed",
        "operation_coverage": [{"operation_id": key, "disposition": "relation_present", "rationale": "Caller and guarded effect are source-grounded."}
                               for key in ("operation-1", "operation-2")],
        "effect_coverage": [{"effect_id": "effect-1", "disposition": "relation_present" if evidence else "unresolved",
                             "rationale": "Policy is not established."}],
        "operations": [{"operation_id": key, "principals": [], "resources": [], "guards": [], "bindings": [],
                        "paths": [], "legitimate_exceptions": [], "parser_fact_ids": [],
                        "source_refs": [deepcopy(REF)], "uncertainties": ["Fixture operation model."]}
                       for key in ("operation-1", "operation-2")],
        "relations": [], "policy_evidence": [], "additional_items": [],
        "coverage_summary": "Every inventory ID reviewed.", "uncertainties": [],
    }
    if evidence:
        common = {"statement": "The destination is caller supplied.", "evidence_kind": "inference",
                  "operation_ids": ["operation-1"], "effect_ids": ["effect-1"],
                  "parser_fact_ids": ["fact-1"], "source_refs": [deepcopy(REF)],
                  "confidence": "low", "assumptions": ["Expected policy requires confirmation."]}
        document["relations"] = [{"relation_id": "relation-1", "principals": [], "resources": [],
                                   "authorization_constraints": [], "bindings": [], "paths": [], **deepcopy(common)}]
        document["policy_evidence"] = [{"policy_id": "policy-1", "scope": "route", **deepcopy(common)}]
    return document


def legacy_policy_v1() -> dict:
    """Frozen pre-v3 canonical fixture for historical schema replay tests."""
    document = policy()
    for row in document["operation_coverage"]:
        if row["disposition"] == "relation_present":
            row["disposition"] = "reconstructed"
    for row in document["effect_coverage"]:
        if row["disposition"] == "relation_present":
            row["disposition"] = "reconstructed"
    for relation in document["relations"]:
        for field in ("principals", "resources", "authorization_constraints", "bindings", "paths"):
            relation.pop(field, None)
    return document


def hypotheses(*, generated: bool = False) -> dict:
    document = {
        "status": "completed",
        "operation_reviews": [{"operation_id": key, "disposition": "no_hypothesis", "rationale": "No established policy discrepancy.", "hypothesis_ids": []}
                              for key in ("operation-1", "operation-2")],
        "effect_reviews": [{"effect_id": "effect-1", "disposition": "no_hypothesis", "rationale": "No established policy discrepancy.", "hypothesis_ids": []}],
        "hypotheses": [], "coverage_summary": "Every operation and effect reviewed.", "uncertainties": [],
    }
    if generated:
        for review in (document["operation_reviews"][0], document["effect_reviews"][0]):
            review.update(disposition="hypotheses_generated", hypothesis_ids=["hypothesis-1"])
        document["hypotheses"] = [{
            "hypothesis_id": "hypothesis-1", "claim": "Check whether caller-selected routing violates policy.",
            "expected_relation": "authorized destination", "observed_relation": "caller-selected destination",
            "operation_ids": ["operation-1"], "effect_ids": ["effect-1"], "resource": "target",
            "principals": ["caller"], "path": ["route"], "policy_evidence_ids": ["policy-1"],
            "relation_ids": ["relation-1"], "parser_fact_ids": ["fact-1"],
            "attacker_control": "Caller supplies dst.", "preconditions": ["A deployed target exists."],
            "benign_alternative": "Routing may intentionally be public.",
            "falsification_conditions": ["Public routing is the documented policy."],
            "proof_obligations": {key: "Establish from source evidence." for key in runner.stage_schemas.PROOF_OBLIGATIONS},
            "source_refs": [deepcopy(REF)], "uncertainties": ["Expected policy is unknown."], "assumptions": [],
        }]
    return document


def validation(*, reviewed: bool = False) -> dict:
    document = {"status": "completed", "hypothesis_reviews": [],
                "coverage_summary": "No hypotheses supplied.", "uncertainties": []}
    if reviewed:
        document["coverage_summary"] = "Every hypothesis reviewed."
        document["hypothesis_reviews"] = [{
            "hypothesis_id": "hypothesis-1", "disposition": "unresolved_policy",
            "obligations": [{"obligation": key, "status": "unknown", "rationale": "Requires policy evidence.",
                             "source_refs": [], "tool_evidence_ids": []} for key in runner.stage_schemas.PROOF_OBLIGATIONS],
            "witness": {"principals": [], "preconditions": [], "controlled_inputs": [], "actions": [],
                        "call_frames": [], "guards": [], "effect": "", "resulting_state": "", "source_refs": []},
            "normal_control": "", "counterevidence": [], "impact": "", "source_refs": [],
            "rationale": "Caller control alone does not establish missing authority.",
            "missing_evidence": ["Confirm expected destination authorization policy."], "limitations": [],
        }]
    return document


def as_wire(document: dict, wire_version: str = runner.WIRE_SCHEMA_VERSION) -> dict:
    """Author mock model output in the production wire format."""
    result = deepcopy(document)
    if wire_version != runner.WIRE_SCHEMA_VERSION:
        # Historical wire snapshots use the v1/v2 coverage vocabulary and
        # relation fields. Keep those fixtures explicit at the wire boundary.
        for item in result.get("operation_coverage", []):
            if item["disposition"] == "relation_present":
                item["disposition"] = "reconstructed"
            elif item["disposition"] == "no_relation":
                item["disposition"] = ("no_authorization_relation"
                                        if wire_version == runner.WIRE_SCHEMA_VERSION_V2 else "reconstructed")
        for item in result.get("effect_coverage", []):
            if item["disposition"] == "relation_present":
                item["disposition"] = "reconstructed"
        for relation in result.get("relations", []):
            for field in ("principals", "resources", "authorization_constraints", "bindings", "paths"):
                relation.pop(field, None)
    else:
        for relation in result.get("relations", []):
            relation.setdefault("principals", [])
            relation.setdefault("resources", [])
            relation.setdefault("authorization_constraints", [])
            relation.setdefault("bindings", [])
            relation.setdefault("paths", [])
    if "operation_coverage" in result:
        fields = {"operation_coverage": "operation_id", "effect_coverage": "effect_id"}
        if wire_version == runner.WIRE_SCHEMA_VERSION_V1:
            fields["operations"] = "operation_id"
    elif "operation_reviews" in result:
        fields = {"operation_reviews": "operation_id", "effect_reviews": "effect_id"}
    else:
        fields = {"hypothesis_reviews": "hypothesis_id"}
    for field, identity in fields.items():
        if isinstance(result[field], list):
            result[field] = {item[identity]: {key: value for key, value in item.items() if key != identity} for item in result[field]}
    if "hypothesis_reviews" in result:
        for value in result["hypothesis_reviews"].values():
            if isinstance(value["obligations"], list):
                value["obligations"] = {item["obligation"]: {key: child for key, child in item.items() if key != "obligation"}
                                        for item in value["obligations"]}
    return result


@pytest.fixture
def fake_cli(monkeypatch):
    state = SimpleNamespace(outputs=[], calls=[], preflight=[], login_ok=True, signals=[])

    def preflight(cmd, **kwargs):
        state.preflight.append((cmd, kwargs))
        if cmd[-1] == "--version":
            return SimpleNamespace(returncode=0, stdout="codex-test", stderr="")
        return SimpleNamespace(returncode=0 if state.login_ok else 1,
                               stdout="Logged in using ChatGPT" if state.login_ok else "Not logged in", stderr="")

    class FakeProcess:
        def __init__(self, cmd, **kwargs):
            assert state.outputs, "unexpected model call"
            self.response = state.outputs.pop(0)
            self.cmd, self.kwargs, self.pid, self.returncode = cmd, kwargs, 987654, None
            state.calls.append(self)

        def communicate(self, prompt, timeout):
            self.prompt, self.timeout = prompt, timeout
            options = self.response if "document" in self.response else {"document": self.response}
            target = Path(self.cmd[self.cmd.index("--output-last-message") + 1])
            output = options["document"]
            target.write_text(output if isinstance(output, str) else json.dumps(as_wire(output)), encoding="utf-8")
            events = options.get("events", [{"type": "turn.completed", "usage": USAGE}])
            for event in events:
                self.kwargs["stdout"].write(json.dumps(event) + "\n")
            self.kwargs["stderr"].write(options.get("stderr", ""))
            if options.get("timeout"):
                raise subprocess.TimeoutExpired(self.cmd, timeout)
            self.returncode = options.get("exit_code", 0)

        def wait(self, timeout=None):
            self.returncode = -15

    monkeypatch.setattr(runner.subprocess, "run", preflight)
    monkeypatch.setattr(runner.subprocess, "Popen", FakeProcess)
    monkeypatch.setattr(runner.os, "killpg", lambda pid, sig: state.signals.append((pid, sig)))
    return state


def test_policy_request_contains_only_neutral_sources_and_facts(workspace):
    path = runner.prepare_all_policy()[0]
    request = json.loads(path.read_text())
    assert request["request_id"] == f"sample-01-policy-v1-{runner.MANIFEST['detector']['primary_run_label']}"
    assert request["model"] == "gpt-6-luna" and request["reasoning_effort"] == "high"
    assert request["tools"] is False and request["automatic_retries"] == 0
    assert request["dependencies"] == {"parent_run_label": None, "facts_result": {
        "path": str(workspace.facts_path.relative_to(workspace.root)),
        "sha256": runner.sha256(workspace.facts_path.read_bytes()),
    }}
    assert request["protocol_prompt_sha256"] == runner._prompt_hashes()
    assert "BEGIN SOURCE-DERIVED AUTHORIZATION FACTS" in request["prompt"]
    assert "BEGIN RECOVERED AUTHORIZATION POLICY" not in request["prompt"]
    assert "BEGIN AUTHORIZATION HYPOTHESES" not in request["prompt"]
    assert "canonical_gt" not in request["prompt"] and "case_ids" not in request["prompt"]
    assert request["source_bundle_sha256"] == runner.sha256(workspace.bundle_path.read_bytes())


def test_model_projection_binds_complete_facts_and_preserves_exact_quotes(workspace):
    original = workspace.facts_path.read_bytes()
    path = runner.prepare_request("sample-01", "policy")
    request = json.loads(path.read_text())
    text = request["prompt"].split("BEGIN SOURCE-DERIVED AUTHORIZATION FACTS\n", 1)[1].split("\nEND SOURCE-DERIVED AUTHORIZATION FACTS", 1)[0]
    visible = json.loads(text)
    expected = runner.model_visible_facts(workspace.facts)
    assert visible == expected
    assert visible["operations"][0][0] == "operation-1"
    assert visible["effects"][0][0] == "effect-1"
    assert visible["parser_facts"][0][0] == "fact-1"
    assert workspace.facts_path.read_bytes() == original
    assert request["dependencies"]["facts_result"]["sha256"] == runner.sha256(original)
    projection = request["facts_projection"]
    assert projection["version"] == runner.FACTS_PROJECTION_VERSION
    assert projection["omitted_top_level_fields"] == ["source_details"]
    assert projection["sha256"] == runner.sha256(text) and projection["bytes"] == len(text.encode())
    assert projection["duplicate_parser_facts_omitted"] == {"operation_context": 0, "parameter": 0, "effect": 0}
    assert projection["source_ref_fields"] == list(runner.SOURCE_REF_FIELDS)
    assert projection["version"] == "compact-fact-inventory-v4"


def test_projection_normalizes_all_source_refs_and_removes_only_covered_copies(workspace):
    facts = deepcopy(workspace.facts)
    source_ref = {**REF, "file": "Pool.sol", "source_sha256": runner.sha256(SOURCE), "start_offset": 16, "end_offset": 80}
    operation = facts["operations"][0]
    operation.update(name="route", source_ref=deepcopy(source_ref), parameters=[{
        "id": "parameter-1", "operation_id": "operation-1", "name": "dst", "source_ref": deepcopy(source_ref),
    }])
    facts["effects"][0]["source_ref"] = deepcopy(source_ref)
    context = {key: deepcopy(value) for key, value in operation.items() if key != "operation_id"}
    parameter = {key: deepcopy(value) for key, value in operation["parameters"][0].items() if key != "id"}
    effect = {key: deepcopy(value) for key, value in facts["effects"][0].items() if key != "effect_id"}
    facts["parser_facts"] = [
        {"fact_id": "operation-1", "fact_type": "operation_context", **context},
        {"fact_id": "parameter-1", "fact_type": "parameter", "source_id": "source-1", **parameter},
        {"fact_id": "effect-1", "fact_type": "effect", **effect},
        {"fact_id": "internal-operation", "fact_type": "operation_context", "name": "internal", "source_ref": deepcopy(source_ref)},
        {"fact_id": "other-parameter", "fact_type": "parameter", "operation_id": "internal-operation", "name": "unique", "source_ref": deepcopy(source_ref)},
        {"fact_id": "other-effect", "fact_type": "effect", "operation_id": "operation-1", "kind": "event", "source_ref": deepcopy(source_ref)},
    ] + [{"fact_id": kind, "fact_type": kind, "source_ref": deepcopy(source_ref), "semantics": kind}
         for kind in ("guard", "call", "identity_context", "relation")]
    original = deepcopy(facts)
    visible = runner.model_visible_facts(facts)
    assert facts == original
    assert [item[0] for item in visible["parser_facts"]] == [
        "internal-operation", "other-parameter", "other-effect", "guard", "call", "identity_context", "relation",
    ]
    assert [item[0] for item in visible["operations"]] == ["~0", "operation-2"]
    assert visible["symbols"][0] == "operation-1"
    assert [item[0] for item in visible["effects"]] == ["effect-1"]
    assert visible["operations"][0][13][0][0] == "parameter-1"

    assert "quote" not in json.dumps(visible)
    projection = runner._facts_projection(facts)
    assert {key: projection["duplicate_parser_facts_omitted"][key] for key in ("operation_context", "parameter", "effect")} == {"operation_context": 1, "parameter": 1, "effect": 1}
    assert projection["parser_facts_before"] == 10 and projection["parser_facts_after"] == 7
    assert projection["source_ref_fields_omitted"] > 0
    assert projection["source_ref_quotes_omitted"] > 0
    assert "complete, hash-bound source bundle" in runner._render_prompt(workspace.bundle, facts, None, None)
    legacy_visible = runner.model_visible_facts(facts, version="compact-fact-inventory-v2")
    assert legacy_visible["operations"][0]["source_ref"] == {key: REF[key] for key in runner.SOURCE_REF_FIELDS_V2}
    assert runner._facts_projection(facts, version="compact-fact-inventory-v2")["source_ref_fields"] == list(REF)


def test_projection_retains_conflicting_records_even_when_ids_match(workspace):
    facts = deepcopy(workspace.facts)
    facts["parser_facts"] = [{"fact_id": "operation-1", "fact_type": "operation_context",
                              "scope_role": "dependency_only", "source_ref": deepcopy(REF)}]
    visible = runner.model_visible_facts(facts)
    assert visible["parser_facts"][0][0] == "~0"
    assert visible["symbols"][0] == "operation-1"
    assert visible["parser_facts"][0][1] == "operation_context"
    assert visible["parser_facts"][0][10] == "dependency_only"
    assert runner._facts_projection(facts)["duplicate_parser_facts_omitted"]["operation_context"] == 0


def test_projection_v4_excludes_stable_ids_from_symbol_table(workspace):
    operation_id = "operation-0123456789abcdef"
    effect_id = "effect-0123456789abcdef"
    source_id = "source-0123456789abcdef"
    facts = deepcopy(workspace.facts)
    facts["operations"] = [{"operation_id": operation_id, "name": operation_id, "source_id": source_id,
                            "description": operation_id}]
    facts["effects"] = [{"effect_id": effect_id, "operation_id": operation_id, "source_id": source_id,
                         "target": operation_id}]
    facts["parser_facts"] = [{"fact_id": "fact-0123456789abcdef", "fact_type": "operation_context",
                              "operation_id": operation_id, "source_id": source_id, "name": operation_id}]

    visible_v4 = runner.model_visible_facts(facts, version="compact-fact-inventory-v4")
    symbols_v4 = visible_v4["symbols"]
    assert operation_id not in symbols_v4 and effect_id not in symbols_v4 and source_id not in symbols_v4
    assert visible_v4["operations"][0][0] == operation_id
    assert visible_v4["effects"][0][0] == effect_id
    assert visible_v4["parser_facts"][0][0] == "fact-0123456789abcdef"

    # v3 is immutable for historical replay; it used these IDs as interned symbols.
    visible_v3 = runner.model_visible_facts(facts, version="compact-fact-inventory-v3")
    assert operation_id in visible_v3["symbols"]
    assert visible_v3["operations"][0][0].startswith("~")


def test_projection_hash_is_checked_before_execution(workspace, fake_cli):
    path = runner.prepare_request("sample-01", "policy")
    request = json.loads(path.read_text())
    request["facts_projection"]["sha256"] = "0" * 64
    write(path, request)
    with pytest.raises(runner.RunnerError, match="projection hash/version changed"):
        runner.run_request(path)
    assert fake_cli.calls == [] and fake_cli.preflight == []


def test_prepared_request_is_immutable(workspace):
    path = runner.prepare_request("sample-01", "policy")
    original, modified_at = path.read_bytes(), path.stat().st_mtime_ns
    assert runner.prepare_request("sample-01", "policy") == path
    assert path.stat().st_mtime_ns == modified_at
    (workspace.here / "prompts" / "policy-v1.md").write_text("Changed instructions.")
    with pytest.raises(runner.RunnerError, match="frozen artifact differs"):
        runner.prepare_request("sample-01", "policy")
    assert path.read_bytes() == original


@pytest.mark.parametrize("mutation,match", [
    (lambda f: f.pop("effects"), "missing required fields"),
    (lambda f: f.update(sample_id="sample-02"), "sample mismatch"),
    (lambda f: f.update(input_bundle_sha256="0" * 64), "frozen bundle"),
    (lambda f: f["operations"].append(deepcopy(f["operations"][0])), "duplicate operation_id"),
    (lambda f: f["effects"][0].update(operation_id="unknown"), "unknown operation_id"),
    (lambda f: f["sources"][0].update(source_sha256="0" * 64), "source does not match"),
    (lambda f: f["sources"].append(deepcopy(f["sources"][0])), "source_id is missing or duplicated"),
])
def test_facts_are_checked_before_any_request(workspace, mutation, match):
    facts = deepcopy(workspace.facts)
    mutation(facts)
    write(workspace.facts_path, facts)
    with pytest.raises(runner.RunnerError, match=match):
        runner.prepare_request("sample-01", "policy")
    assert not runner.REQUESTS.exists()


@pytest.mark.parametrize("sample,stage,label,match", [
    ("unknown", "policy", "", "unknown neutral sample"),
    ("sample-01", "detect", "", "unknown detector stage"),
    ("sample-01", "policy", "../other", "run label"),
])
def test_unknown_execution_identities_are_rejected(workspace, sample, stage, label, match):
    with pytest.raises(runner.RunnerError, match=match):
        runner.prepare_request(sample, stage, run_label=label)


def test_later_stages_require_successful_parents(workspace):
    with pytest.raises(runner.RunnerError, match="successful policy output missing"):
        runner.prepare_request("sample-01", "hypothesis")
    with pytest.raises(runner.RunnerError, match="successful policy output missing"):
        runner.prepare_request("sample-01", "validation")


def test_three_stages_chain_exact_inputs_and_preserve_artifacts(workspace, fake_cli, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "must-not-reach-child")
    fake_cli.outputs = [policy(evidence=True), hypotheses(generated=True), validation(reviewed=True)]
    outcomes = runner.run_sample("sample-01")
    assert [item["stage"] for item in outcomes] == list(runner.STAGES)
    assert [item["status"] for item in outcomes] == ["ok"] * 3
    assert len(fake_cli.calls) == 3
    for index, (meta, call) in enumerate(zip(outcomes, fake_cli.calls)):
        assert "OPENAI_API_KEY" not in call.kwargs["env"]
        assert call.kwargs["cwd"] != workspace.root
        assert call.cmd[call.cmd.index("--model") + 1] == "gpt-6-luna"
        assert "model_context_window=872000" in call.cmd
        assert meta["model_context_window"] == 872000
        assert meta["context_protocol"] == runner._context_protocol()
        assert meta["input_context"]["total_input_bytes"] <= runner.CONTEXT_INPUT_SOFT_LIMIT_BYTES
        assert "--ignore-user-config" in call.cmd and "--ignore-rules" in call.cmd
        assert "--ephemeral" in call.cmd and "--strict-config" in call.cmd
        assert all(feature in call.cmd for feature in runner.DISABLED)
        assert "BEGIN SOURCE-DERIVED AUTHORIZATION FACTS" in call.prompt
        assert ("BEGIN RECOVERED AUTHORIZATION POLICY" in call.prompt) == (index > 0)
        assert ("BEGIN AUTHORIZATION HYPOTHESES" in call.prompt) == (index == 2)
        destination = runner.RAW_RESULTS / meta["request_id"]
        assert {p.name for p in destination.iterdir()} == {
            "events.jsonl", "stderr.log", "output.txt", "parsed.json", "metadata.json", "usage.json", "hashes.json",
        }
        assert json.loads((destination / "usage.json").read_text()) == USAGE
        hashes = json.loads((destination / "hashes.json").read_text())
        for name, digest in hashes["artifacts"].items():
            assert runner.sha256((destination / name).read_bytes()) == digest
        assert meta["coverage_validated"] is True
    assert outcomes[1]["hypothesis_count"] == 1
    assert outcomes[2]["supported_count"] == 0
    assert runner.status()["task_count"] == 3


def test_empty_hypothesis_set_still_runs_validation(workspace, fake_cli):
    fake_cli.outputs = [policy(), hypotheses(), validation()]
    assert [outcome["status"] for outcome in runner.run_sample("sample-01")] == ["ok"] * 3


def test_terminal_attempts_are_read_only_and_never_retried(workspace, fake_cli):
    fake_cli.outputs = [policy()]
    path = runner.prepare_request("sample-01", "policy")
    first = runner.run_request(path)
    snapshot = {p: p.read_bytes() for p in (runner.RAW_RESULTS / first["request_id"]).iterdir()}
    second = runner.run_request(path)
    assert second["status"] == "ok" and second["observed_process_alive"] is False
    assert len(fake_cli.calls) == 1
    assert all(p.read_bytes() == content for p, content in snapshot.items())


@pytest.mark.parametrize("stage", ["policy", "hypothesis", "validation"])
def test_every_stage_enforces_exact_id_coverage(workspace, fake_cli, stage):
    documents = [policy(evidence=True), hypotheses(generated=True), validation(reviewed=True)]
    if stage == "policy":
        documents[0]["operation_coverage"].pop()
    elif stage == "hypothesis":
        documents[1]["effect_reviews"] = []
    else:
        documents[2]["hypothesis_reviews"] = []
    fake_cli.outputs = documents
    outcomes = runner.run_sample("sample-01")
    assert len(outcomes) == runner.STAGES.index(stage) + 1
    assert outcomes[-1]["status"] == "failed"
    assert "coverage" in str(outcomes[-1]["errors"]) or "missing" in str(outcomes[-1]["errors"])
    destination = runner.RAW_RESULTS / outcomes[-1]["request_id"]
    assert not (destination / "parsed.json").exists()
    assert not outcomes[-1].get("coverage_validated")
    previous_calls = len(fake_cli.calls)
    runner.run_sample("sample-01")
    assert len(fake_cli.calls) == previous_calls


def test_source_quotes_are_verified_not_only_output_shape(workspace, fake_cli):
    document = policy(evidence=True)
    document["relations"][0]["source_refs"][0]["quote"] = "invented source quotation"
    fake_cli.outputs = [document]
    outcome = runner.run_sample("sample-01")[0]
    assert outcome["status"] == "failed"
    assert "quote is not verbatim" in str(outcome["errors"])


def test_supported_cannot_bypass_proof_obligations(workspace, fake_cli):
    document = validation(reviewed=True)
    document["hypothesis_reviews"][0]["disposition"] = "supported"
    fake_cli.outputs = [policy(evidence=True), hypotheses(generated=True), document]
    outcome = runner.run_sample("sample-01")[-1]
    assert outcome["status"] == "failed"
    assert "every proof obligation proved" in str(outcome["errors"])


@pytest.mark.parametrize("field,value", [
    ("model", "gpt-6.1-sol"), ("reasoning_effort", "low"), ("tools", True), ("automatic_retries", 1),
    ("model_context_window", 272000),
])
def test_request_cannot_change_model_or_isolation(workspace, fake_cli, field, value):
    path = runner.prepare_request("sample-01", "policy")
    request = json.loads(path.read_text())
    request[field] = value
    write(path, request)
    with pytest.raises(runner.RunnerError, match="primary detector|isolation|context window"):
        runner.run_request(path)
    assert fake_cli.calls == [] and fake_cli.preflight == []


def test_modified_facts_are_not_silently_used_by_frozen_request(workspace, fake_cli):
    path = runner.prepare_request("sample-01", "policy")
    facts = deepcopy(workspace.facts)
    facts["diagnostics"].append({"kind": "new context"})
    write(workspace.facts_path, facts)
    with pytest.raises(runner.RunnerError, match="frozen stage inputs/dependencies changed"):
        runner.run_request(path)
    assert fake_cli.calls == [] and fake_cli.preflight == []


def test_all_three_prompt_hashes_are_bound_before_execution(workspace, fake_cli):
    path = runner.prepare_request("sample-01", "policy")
    (workspace.here / "prompts" / "validation-v1.md").write_text("Changed later-stage instructions.")
    with pytest.raises(runner.RunnerError, match="three-stage prompt hashes changed"):
        runner.run_request(path)
    assert fake_cli.calls == [] and fake_cli.preflight == []


def test_input_context_counts_utf8_instructions_prompt_and_schema(workspace):
    path = runner.prepare_request("sample-01", "policy")
    request = json.loads(path.read_text())
    measured = request["input_context"]
    assert measured["instructions_bytes"] == len(request["instructions"].encode())
    assert measured["prompt_bytes"] == len(request["prompt"].encode())
    assert measured["schema_bytes"] == len(json.dumps(request["schema"], ensure_ascii=False, separators=(",", ":")).encode())
    assert measured["total_input_bytes"] == sum(measured[key] for key in ("instructions_bytes", "prompt_bytes", "schema_bytes"))
    assert request["context_protocol"]["model_context_window"] == 872000
    assert request["context_protocol"]["effective_context_window_percent"] == 95
    assert "not a tokenizer-derived" in request["context_protocol"]["measurement"]
    unicode_measurement = runner._input_context("中", "文", {})
    assert unicode_measurement["instructions_bytes"] == 3 and unicode_measurement["prompt_bytes"] == 3


def test_oversized_input_is_stopped_offline_without_truncation(workspace, fake_cli, monkeypatch):
    monkeypatch.setattr(runner, "CONTEXT_INPUT_SOFT_LIMIT_BYTES", 200)
    monkeypatch.setitem(runner.MANIFEST["detector"], "input_context_soft_limit_bytes", 200)
    original = workspace.facts_path.read_bytes()
    with pytest.raises(runner.RunnerError, match="offline input context soft limit exceeded"):
        runner.prepare_request("sample-01", "policy")
    assert not runner.REQUESTS.exists()
    assert workspace.facts_path.read_bytes() == original
    assert fake_cli.calls == [] and fake_cli.preflight == []


def test_later_stage_growth_is_checked_before_its_model_call(workspace, fake_cli, monkeypatch):
    monkeypatch.setattr(runner, "CONTEXT_INPUT_SOFT_LIMIT_BYTES", 30000)
    monkeypatch.setitem(runner.MANIFEST["detector"], "input_context_soft_limit_bytes", 30000)
    document = policy()
    document["coverage_summary"] = "x" * 40000
    fake_cli.outputs = [document]
    outcome = runner.run_request(runner.prepare_request("sample-01", "policy"))
    assert outcome["status"] == "ok"
    with pytest.raises(runner.RunnerError, match="offline input context soft limit exceeded"):
        runner.prepare_request("sample-01", "hypothesis")
    assert len(fake_cli.calls) == 1
    assert not (runner.REQUESTS / "sample-01-hypothesis-v1.json").exists()


def test_self_consistent_prompt_injection_is_rejected_by_context_binding(workspace, fake_cli):
    path = runner.prepare_request("sample-01", "policy")
    request = json.loads(path.read_text())
    request["prompt"] += "\nUnregistered prior detector output."
    request["prompt_sha256"] = runner.sha256(request["prompt"])
    request["input_context"] = runner._input_context(request["instructions"], request["prompt"], request["schema"])
    write(path, request)
    with pytest.raises(runner.RunnerError, match="frozen stage inputs/dependencies changed"):
        runner.run_request(path)
    assert fake_cli.calls == []


def test_tampered_parent_cannot_feed_later_stage(workspace, fake_cli):
    fake_cli.outputs = [policy()]
    path = runner.prepare_request("sample-01", "policy")
    meta = runner.run_request(path)
    parent = runner.RAW_RESULTS / meta["request_id"] / "parsed.json"
    document = json.loads(parent.read_text())
    document["coverage_summary"] = "Unfrozen modification."
    write(parent, document)
    with pytest.raises(runner.RunnerError, match="parsed hash mismatch"):
        runner.prepare_request("sample-01", "hypothesis")


def test_parent_event_and_metadata_provenance_is_verified(workspace, fake_cli):
    fake_cli.outputs = [policy()]
    meta = runner.run_request(runner.prepare_request("sample-01", "policy"))
    (runner.RAW_RESULTS / meta["request_id"] / "events.jsonl").write_text("modified event stream\n")
    with pytest.raises(runner.RunnerError, match="parent artifact hash mismatch: events.jsonl"):
        runner.prepare_request("sample-01", "hypothesis")


def test_stage_chain_cannot_mix_changed_prompt_protocol(workspace, fake_cli):
    fake_cli.outputs = [policy()]
    runner.run_request(runner.prepare_request("sample-01", "policy"))
    (workspace.here / "prompts" / "policy-v1.md").write_text("New protocol revision.")
    with pytest.raises(runner.RunnerError, match="different three-stage prompt protocol"):
        runner.prepare_request("sample-01", "hypothesis")


def test_source_reconstruction_preserves_crlf_bytes_and_multiple_sources(workspace):
    second = "contract Other {\r\n    uint256 count;\r\n}\r\n"
    bundle = workspace.bundle + f"\nBEGIN SOLIDITY SOURCE Other.sol SHA256 {runner.sha256(second)}\n" + second + "\nEND SOLIDITY SOURCE\n"
    facts = deepcopy(workspace.facts)
    facts["sources"].append({"source_id": "source-2", "file": "Other.sol", "source_sha256": runner.sha256(second)})
    assert runner._source_texts(bundle, facts) == {"source-1": SOURCE, "source-2": second}


def test_budget_is_twenty_two_attempts_across_run_labels(workspace, fake_cli):
    for index in range(22):
        write(runner.RAW_RESULTS / f"prior-{index}" / "metadata.json", {"status": "failed", "usage": USAGE})
    path = runner.prepare_request("sample-01", "policy", run_label="revision2")
    with pytest.raises(runner.RunnerError, match="budget exhausted"):
        runner.run_request(path)
    assert fake_cli.calls == [] and fake_cli.preflight == []
    assert runner.status()["task_count"] == 22


def test_single_runner_lock_prevents_parallel_inference(workspace):
    with runner._exclusive_runner_slot():
        with pytest.raises(runner.RunnerError, match="already running"):
            with runner._exclusive_runner_slot():
                pytest.fail("second execution lease acquired")


def test_missing_usage_stops_all_new_inference_without_retry(workspace, fake_cli):
    fake_cli.outputs = [{"document": policy(), "events": [{"type": "turn.completed"}]}]
    first = runner.run_sample("sample-01")[0]
    assert first["status"] == "failed" and first["global_stop"] is True
    assert runner.run_sample("sample-01")[0]["status"] == "failed"
    path = runner.prepare_request("sample-01", "policy", run_label="revision2")
    with pytest.raises(runner.RunnerError, match="usage missing"):
        runner.run_request(path)
    assert len(fake_cli.calls) == 1
    assert json.loads((runner.RAW_RESULTS / first["request_id"] / "usage.json").read_text()) == {}


def test_tool_activity_is_a_failed_attempt(workspace, fake_cli):
    fake_cli.outputs = [{"document": policy(), "events": [
        {"type": "item.completed", "item": {"type": "command_execution", "command": "unrequested"}},
        {"type": "turn.completed", "usage": USAGE},
    ]}]
    first = runner.run_sample("sample-01")[0]
    assert first["status"] == "failed" and len(first["tool_events"]) == 1
    assert len(fake_cli.calls) == 1


def test_authentication_failure_starts_no_model_task(workspace, fake_cli):
    fake_cli.login_ok = False
    path = runner.prepare_request("sample-01", "policy")
    with pytest.raises(runner.RunnerError, match="subscription login required"):
        runner.run_request(path)
    assert fake_cli.calls == [] and runner._task_count() == 0


def test_global_resource_failure_blocks_other_run_labels(workspace, fake_cli):
    fake_cli.outputs = [{"document": policy(), "events": [
        {"type": "error", "message": "usage_limit_reached"},
        {"type": "turn.completed", "usage": USAGE},
    ]}]
    first = runner.run_sample("sample-01")[0]
    assert first["status"] == "failed" and first["global_stop"] is True
    path = runner.prepare_request("sample-01", "policy", run_label="reserve")
    with pytest.raises(runner.RunnerError, match="global authentication/resource failure"):
        runner.run_request(path)
    assert len(fake_cli.calls) == 1


def test_timeout_keeps_evidence_and_does_not_retry(workspace, fake_cli):
    fake_cli.outputs = [{"document": policy(), "timeout": True}]
    first = runner.run_sample("sample-01")[0]
    assert first["status"] == "failed" and "request_timeout" in first["errors"]
    assert len(fake_cli.calls) == 1 and len(fake_cli.signals) == 1
    assert (runner.RAW_RESULTS / first["request_id"] / "hashes.json").is_file()


def authorize_exact_timeout(request_path: Path, destination: Path) -> dict:
    metadata_path = destination / "metadata.json"
    metadata = json.loads(metadata_path.read_text())
    metadata["latency_seconds"] = metadata["timeout_seconds"]
    write(metadata_path, metadata)
    seal = json.loads((destination / "hashes.json").read_text())
    seal["artifacts"] = {path.name: runner.sha256(path.read_bytes())
                         for path in destination.iterdir() if path.name != "hashes.json" and path.is_file()}
    write(destination / "hashes.json", seal)
    waiver = {
        "request_id": destination.name,
        "request_sha256": runner.sha256(request_path.read_bytes()),
        "hashes_sha256": runner.sha256((destination / "hashes.json").read_bytes()),
        "artifact_sha256": seal["artifacts"],
        "classification": "post_turn_started_timeout_usage_unknown",
        "authorized_scope": "one_exact_attempt",
    }
    runner.MANIFEST["budget"]["missing_usage_waivers"] = [waiver]
    return waiver


def test_exact_post_turn_timeout_waiver_allows_later_task_but_keeps_usage_unknown(workspace, fake_cli):
    fake_cli.outputs = [{"document": "", "events": [
        {"type": "thread.started", "thread_id": "thread-timeout"}, {"type": "turn.started"}],
        "timeout": True}]
    request_path = runner.prepare_request("sample-01", "policy")
    first = runner.run_request(request_path)
    destination = runner.RAW_RESULTS / first["request_id"]
    authorize_exact_timeout(request_path, destination)
    evidence = runner.authorized_unknown_usage_timeout(destination / "metadata.json")
    assert evidence and evidence["usage_resolution"] == "authorized_unknown_usage"
    assert evidence["model_inference_tasks"] == "unknown"
    status = runner.status()
    assert status["authorized_missing_usage_count"] == 1
    assert status["unresolved_missing_usage_attempts"] == []
    fake_cli.outputs = [policy()]
    second = runner.run_request(runner.prepare_request("sample-01", "policy", run_label="after-timeout"))
    assert second["status"] == "ok" and len(fake_cli.calls) == 2
    assert json.loads((destination / "usage.json").read_text()) == {}


def test_timeout_waiver_fails_closed_if_any_bound_artifact_changes(workspace, fake_cli):
    fake_cli.outputs = [{"document": "", "events": [
        {"type": "thread.started", "thread_id": "thread-timeout"}, {"type": "turn.started"}],
        "timeout": True}]
    request_path = runner.prepare_request("sample-01", "policy")
    first = runner.run_request(request_path)
    destination = runner.RAW_RESULTS / first["request_id"]
    authorize_exact_timeout(request_path, destination)
    (destination / "stderr.log").write_text("changed after authorization\n")
    assert runner.authorized_unknown_usage_timeout(destination / "metadata.json") is None
    with pytest.raises(runner.RunnerError, match="usage missing"):
        runner._check_budget()


def test_interrupted_attempt_usage_must_be_resolved_before_another_task(workspace, fake_cli):
    write(runner.RAW_RESULTS / "interrupted" / "metadata.json", {"status": "running", "usage": {}})
    path = runner.prepare_request("sample-01", "policy")
    with pytest.raises(runner.RunnerError, match="active or interrupted"):
        runner.run_request(path)
    assert fake_cli.calls == []


def bootstrap_failure(workspace, fake_cli):
    fake_cli.outputs = [{"document": "", "events": [], "exit_code": 1,
                         "stderr": BOOTSTRAP_WARNING + "\n" + BOOTSTRAP_ERROR + "\n"}]
    request_path = runner.prepare_request("sample-01", "policy")
    outcome = runner.run_request(request_path)
    destination = runner.RAW_RESULTS / outcome["request_id"]
    return request_path, outcome, destination


def reseal_test_artifacts(destination: Path) -> None:
    """Create internally consistent negative fixtures, never real run data."""
    hashes_path = destination / "hashes.json"
    hashes = json.loads(hashes_path.read_text())
    hashes["artifacts"] = {path.name: runner.sha256(path.read_bytes())
                           for path in destination.iterdir() if path.name != "hashes.json" and path.is_file()}
    write(hashes_path, hashes)


def test_known_bootstrap_failure_allows_only_a_new_request_and_still_counts(workspace, fake_cli):
    request_path, first, destination = bootstrap_failure(workspace, fake_cli)
    assert first["status"] == "failed" and first["global_stop"] is True and first["usage"] == {}
    assert first["failure_classification"] == "known_pre_inference_environment_failure"
    assert first["pre_inference_failure_evidence"]["artifact_hashes_verified"] is True
    assert runner._task_count() == 1
    snapshot = {path: path.read_bytes() for path in destination.iterdir()}
    frozen = json.loads((destination / "metadata.json").read_text())
    assert frozen["global_stop"] is True and frozen["usage"] == {}
    assert "failure_classification" not in frozen
    assert runner.run_request(request_path)["failure_classification"] == first["failure_classification"]
    assert len(fake_cli.calls) == 1
    fake_cli.outputs = [policy()]
    second = runner.run_request(runner.prepare_request("sample-01", "policy", run_label="environment2"))
    assert second["status"] == "ok" and runner._task_count() == 2
    assert len(fake_cli.calls) == 2
    assert all(path.read_bytes() == value for path, value in snapshot.items())
    status = runner.status()
    assert status["task_count"] == 2 and status["known_pre_inference_failure_count"] == 1
    assert status["known_pre_inference_failures"][0]["request_id"] == first["request_id"]
    assert status["unresolved_missing_usage_attempts"] == []


def test_known_input_too_large_failure_requires_exact_preinference_artifact_chain(workspace, fake_cli):
    request_path = runner.prepare_request("sample-01", "policy")
    request = json.loads(request_path.read_text())
    request["prompt"] = "x" * (runner.CONTEXT_INPUT_HARD_LIMIT_CHARS + 7)
    request["prompt_sha256"] = runner.sha256(request["prompt"])
    write(request_path, request)
    request_hash = runner.sha256(request_path.read_bytes())
    actual = len(request["prompt"])
    destination = runner.RAW_RESULTS / request["request_id"]
    destination.mkdir(parents=True)
    (destination / "events.jsonl").write_text('{"type":"thread.started","thread_id":"thread-test"}\n')
    (destination / "output.txt").write_text("")
    (destination / "usage.json").write_text("{}\n")
    (destination / "stderr.log").write_text(
        f'Error: turn/start: turn/start failed: Input exceeds the maximum length of {runner.CONTEXT_INPUT_HARD_LIMIT_CHARS} characters. '
        f'(code -32602), data: {{"input_error_code":"input_too_large","max_chars":{runner.CONTEXT_INPUT_HARD_LIMIT_CHARS},"actual_chars":{actual}}}\n')
    meta = {"status": "failed", "request_id": request["request_id"], "sample_id": "sample-01", "stage": "policy",
            "request_path": str(request_path.relative_to(workspace.root)), "request_sha256": request_hash,
            "usage": {}, "tool_events": [], "errors": ["execution/isolation/output completeness check failed"],
            "exit_code": 1, "output_sha256": runner.sha256(b""), "global_stop": True}
    write(destination / "metadata.json", meta)
    artifacts = {p.name: runner.sha256(p.read_bytes()) for p in destination.iterdir() if p.is_file()}
    write(destination / "hashes.json", {"request_sha256": request_hash, "artifacts": artifacts})
    metadata_path = destination / "metadata.json"
    evidence = runner.known_pre_inference_input_too_large(metadata_path)
    assert evidence and evidence["classification"] == "known_pre_inference_input_too_large"
    assert evidence["model_inference_tasks"] == 0 and evidence["resolved_usage"] == {"input_tokens": 0, "output_tokens": 0}
    assert runner._task_count() == 1
    assert runner.status()["unresolved_missing_usage_attempts"] == []
    (destination / "stderr.log").write_text("different error\n")
    assert runner.known_pre_inference_input_too_large(metadata_path) is None


@pytest.mark.parametrize("case", [
    "status_ok", "exit_zero", "exit_boolean", "exit_missing", "events_whitespace", "output_whitespace",
    "usage_present", "usage_file_nonempty", "tool_event", "generic_permission_error", "other_appserver_error",
    "extra_stderr_line", "warning_without_error", "extra_error", "parsed_artifact", "request_hash_mismatch",
])
def test_pre_inference_exception_requires_every_condition_even_with_valid_hashes(workspace, fake_cli, case):
    request_path, first, destination = bootstrap_failure(workspace, fake_cli)
    meta_path = destination / "metadata.json"
    meta = json.loads(meta_path.read_text())
    if case == "status_ok":
        meta["status"] = "ok"
    elif case == "exit_zero":
        meta["exit_code"] = 0
    elif case == "exit_boolean":
        meta["exit_code"] = True
    elif case == "exit_missing":
        meta.pop("exit_code")
    elif case == "events_whitespace":
        (destination / "events.jsonl").write_text("\n")
    elif case == "output_whitespace":
        (destination / "output.txt").write_text(" ")
        meta["output_sha256"] = runner.sha256(" ")
    elif case == "usage_present":
        meta["usage"] = {"input_tokens": 0, "output_tokens": 0}
        write(destination / "usage.json", meta["usage"])
    elif case == "usage_file_nonempty":
        write(destination / "usage.json", {"input_tokens": 1})
    elif case == "tool_event":
        meta["tool_events"] = [{"type": "command_execution"}]
    elif case == "generic_permission_error":
        (destination / "stderr.log").write_text("Error: Operation not permitted (os error 1)\n")
    elif case == "other_appserver_error":
        (destination / "stderr.log").write_text(BOOTSTRAP_ERROR.replace("Operation not permitted (os error 1)", "Permission denied (os error 13)") + "\n")
    elif case == "extra_stderr_line":
        (destination / "stderr.log").write_text(BOOTSTRAP_ERROR + "\nModel request failed with unknown usage.\n")
    elif case == "warning_without_error":
        (destination / "stderr.log").write_text(BOOTSTRAP_WARNING + "\n")
    elif case == "extra_error":
        meta["errors"].append({"type": "rate_limit"})
    elif case == "parsed_artifact":
        write(destination / "parsed.json", policy())
    elif case == "request_hash_mismatch":
        request_path.write_text(request_path.read_text() + "\n")
    write(meta_path, meta)
    reseal_test_artifacts(destination)
    assert runner.known_pre_inference_environment_failure(meta_path) is None
    with pytest.raises(runner.RunnerError):
        runner._check_budget()
    status = runner.status()
    assert status["known_pre_inference_failure_count"] == 0
    assert len(fake_cli.calls) == 1


@pytest.mark.parametrize("damage", ["missing_hash_file", "missing_hash_entry", "changed_metadata", "changed_stderr"])
def test_pre_inference_classification_requires_valid_artifact_hashes(workspace, fake_cli, damage):
    _, _, destination = bootstrap_failure(workspace, fake_cli)
    hashes_path = destination / "hashes.json"
    if damage == "missing_hash_file":
        hashes_path.unlink()
    elif damage == "missing_hash_entry":
        hashes = json.loads(hashes_path.read_text())
        hashes["artifacts"].pop("stderr.log")
        write(hashes_path, hashes)
    elif damage == "changed_metadata":
        meta_path = destination / "metadata.json"
        meta_path.write_text(meta_path.read_text() + "\n")
    else:
        (destination / "stderr.log").write_text(BOOTSTRAP_ERROR + "\n")
    assert runner.known_pre_inference_environment_failure(destination / "metadata.json") is None
    with pytest.raises(runner.RunnerError, match="usage missing"):
        runner._check_budget()


def test_known_pre_inference_launches_do_not_reset_the_twenty_two_task_budget(workspace, fake_cli):
    bootstrap_failure(workspace, fake_cli)
    for index in range(21):
        write(runner.RAW_RESULTS / f"other-{index}" / "metadata.json", {"status": "failed", "usage": USAGE})
    path = runner.prepare_request("sample-01", "policy", run_label="environment2")
    with pytest.raises(runner.RunnerError, match="budget exhausted"):
        runner.run_request(path)
    assert runner._task_count() == 22 and len(fake_cli.calls) == 1


def test_bound_policy_schema_separates_top_effects_from_parser_effects(workspace):
    facts = deepcopy(workspace.facts)
    facts["parser_facts"].append({"fact_id": "parser-only-effect", "fact_type": "effect", "source_ref": deepcopy(REF)})
    schema = runner.bound_schema("policy", facts)
    document = policy(evidence=True)
    document["relations"][0]["parser_fact_ids"] = ["parser-only-effect"]
    runner.validate(document, schema)
    runner._check_stage_output("policy", document, facts)
    assert schema["$defs"]["effect_id"]["enum"] == ["effect-1"]
    assert "parser-only-effect" in schema["$defs"]["parser_fact_id"]["enum"]
    for corrupt in ("coverage", "relation"):
        invalid = deepcopy(document)
        if corrupt == "coverage":
            invalid["effect_coverage"][0]["effect_id"] = "parser-only-effect"
        else:
            invalid["relations"][0]["effect_ids"] = ["parser-only-effect"]
        with pytest.raises(runner.RunnerError, match="outside enum"):
            runner.validate(invalid, schema)


@pytest.mark.parametrize("field", ["operation_ids", "effect_ids", "parser_fact_ids", "source_id"])
def test_bound_schema_checks_scalar_and_array_identity_fields(workspace, field):
    document = policy(evidence=True)
    if field == "source_id":
        document["relations"][0]["source_refs"][0][field] = "unknown"
    else:
        document["relations"][0][field] = ["unknown"]
    with pytest.raises(runner.RunnerError, match="outside enum"):
        runner.validate(document, runner.bound_schema("policy", workspace.facts))


def test_bound_schema_reuses_enum_definitions_and_never_mutates_base_schema(workspace):
    base_before = deepcopy(runner._schema("policy"))
    facts = deepcopy(workspace.facts)
    facts["parser_facts"] += [{"fact_id": f"parser-{index:05d}"} for index in range(4803)]
    schema = runner.bound_schema("policy", facts)
    text = json.dumps(schema, separators=(",", ":"))
    assert text.count('"parser-04802"') == 1
    assert len(text) < len(json.dumps(runner._resolve_schema(schema), separators=(",", ":"))) / 2
    assert runner._schema("policy") == base_before
    assert "enum" not in schema["properties"]["coverage_summary"]
    assert "enum" not in schema["properties"]["additional_items"]["items"]["properties"]["local_id"]
    assert schema["properties"]["relations"]["items"]["properties"]["parser_fact_ids"]["items"] == {"$ref": "#/$defs/parser_fact_id"}


def test_later_schema_binds_policy_relations_and_validated_additional_items(workspace):
    parent = policy(evidence=True)
    parent["additional_items"] = [{"local_id": "additional-effect", "item_kind": "effect", "symbol": "route",
                                   "description": "Source-grounded additional effect.", "source_refs": [deepcopy(REF)]}]
    runner._check_stage_output("policy", parent, workspace.facts)
    schema = runner.bound_schema("hypothesis", workspace.facts, policy=parent)
    assert schema["$defs"]["effect_id"]["enum"] == ["additional-effect", "effect-1"]
    assert schema["$defs"]["policy_id"]["enum"] == ["policy-1"]
    assert schema["$defs"]["relation_id"]["enum"] == ["relation-1"]
    for field in ("policy_evidence_ids", "relation_ids"):
        invalid = hypotheses(generated=True)
        invalid["hypotheses"][0][field] = ["unknown-parent-id"]
        with pytest.raises(runner.RunnerError, match="outside enum"):
            runner.validate(invalid, schema)
    validation_schema = runner.bound_schema("validation", workspace.facts, policy=parent, hypotheses=hypotheses(generated=True))
    invalid = validation(reviewed=True)
    invalid["hypothesis_reviews"][0]["hypothesis_id"] = "invented-hypothesis"
    with pytest.raises(runner.RunnerError, match="outside enum"):
        runner.validate(invalid, validation_schema)


def test_empty_identity_domains_forbid_arrays_without_empty_enums(workspace):
    schema = runner.bound_schema("validation", workspace.facts, policy=policy(), hypotheses=hypotheses())
    assert schema["properties"]["hypothesis_reviews"]["maxItems"] == 0
    assert '"enum": []' not in json.dumps(schema)
    runner.validate(validation(), schema)
    with pytest.raises(runner.RunnerError, match="maxItems"):
        runner.validate(validation(reviewed=True), schema)


def test_frozen_unbounded_request_cannot_execute(workspace, fake_cli):
    path = runner.prepare_request("sample-01", "policy")
    request = json.loads(path.read_text())
    request["schema"] = runner._schema("policy")
    request["schema_sha256"] = runner.sha256(json.dumps(request["schema"], sort_keys=True, separators=(",", ":")))
    request["input_context"] = runner._input_context(request["instructions"], request["prompt"], request["schema"])
    write(path, request)
    with pytest.raises(runner.RunnerError, match="prompt/schema changed"):
        runner.run_request(path)
    assert fake_cli.calls == [] and fake_cli.preflight == []


def test_parent_schema_is_rebound_before_consuming_its_output(workspace, fake_cli):
    fake_cli.outputs = [policy()]
    path = runner.prepare_request("sample-01", "policy")
    runner.run_request(path)
    request = json.loads(path.read_text())
    request["schema"] = runner._schema("policy")
    request["schema_sha256"] = runner.sha256(json.dumps(request["schema"], sort_keys=True, separators=(",", ":")))
    request["input_context"] = runner._input_context(request["instructions"], request["prompt"], request["schema"])
    write(path, request)
    with pytest.raises(runner.RunnerError, match="parent bound schema differs"):
        runner.prepare_request("sample-01", "hypothesis")
    assert len(fake_cli.calls) == 1


def test_unique_exact_citation_quote_repairs_span_without_mutating_other_fields():
    source = "header\nunique first\nunique second\nfooter\n"
    document = {"claim": "unchanged", "source_refs": [{"source_id": "s", "start_line": 2, "end_line": 2,
                                                      "quote": "unique first\nunique second"}]}
    original = deepcopy(document)
    canonical, metadata = runner.canonicalize_citations(document, {"s": source})
    assert document == original and canonical["claim"] == original["claim"]
    assert canonical["source_refs"][0] == {**original["source_refs"][0], "end_line": 3}
    assert metadata["references_checked"] == 1 and metadata["references_changed"] == 1
    assert metadata["changes"][0]["selection"] == "unique_exact_quote"
    assert metadata["changes"][0]["quote_sha256"] == runner.sha256(original["source_refs"][0]["quote"])
    assert "original_source_id" not in metadata["changes"][0]


def test_unique_exact_quote_can_repair_a_wrong_but_known_source_identity():
    ref = {"source_id": "wrong", "start_line": 90, "end_line": 91, "quote": "target line\nnext line"}
    canonical, metadata = runner.canonicalize_citations(
        ref, {"wrong": "unrelated source\n", "right": "head\ntarget line\nnext line\n"})
    assert canonical == {**ref, "source_id": "right", "start_line": 2, "end_line": 3}
    assert metadata["references_changed"] == 1
    assert metadata["changes"][0]["original_source_id"] == "wrong"
    assert metadata["changes"][0]["selection"] == "unique_exact_quote_across_sources"


def test_cross_source_citation_repair_requires_one_global_exact_match():
    ref = {"source_id": "wrong", "start_line": 1, "end_line": 1, "quote": "same"}
    with pytest.raises(runner.RunnerError, match="not uniquely attributable"):
        runner.canonicalize_citations(ref, {"wrong": "none", "a": "same", "b": "same"})


def test_operation_binding_disambiguates_duplicate_flattened_source_quote():
    document = {"operations": [{"operation_id": "op", "source_refs": [
        {"source_id": "wrong", "start_line": 90, "end_line": 90, "quote": "same"}]}]}
    canonical, metadata = runner.canonicalize_citations(
        document, {"wrong": "none", "preferred": "head\nsame\n", "duplicate": "same\n"},
        operation_sources={"op": "preferred"})
    ref = canonical["operations"][0]["source_refs"][0]
    assert ref["source_id"] == "preferred" and ref["start_line"] == ref["end_line"] == 2
    assert metadata["changes"][0]["selection"] == "operation_bound_exact_quote"


def test_repeated_quote_requires_declared_span_to_uniquely_disambiguate():
    source = "head\nsame\nbody\ngap\nsame\nbody\n"
    ref = {"source_id": "s", "start_line": 5, "end_line": 5, "quote": "same\nbody"}
    canonical, metadata = runner.canonicalize_citations(ref, {"s": source})
    assert canonical["start_line"] == 5 and canonical["end_line"] == 6
    assert metadata["changes"][0]["exact_match_count"] == 2
    assert metadata["changes"][0]["selection"] == "unique_declared_span_overlap"
    for span in ((1, 6), (1, 1), (0, 0)):
        with pytest.raises(runner.RunnerError, match="ambiguous citation"):
            runner.canonicalize_citations({**ref, "start_line": span[0], "end_line": span[1]}, {"s": source})


@pytest.mark.parametrize("quote", ["unique  first", "unique first ", ""])
def test_citation_canonicalization_never_repairs_nonverbatim_quote(quote):
    with pytest.raises(runner.RunnerError, match="quote"):
        runner.canonicalize_citations({"source_id": "s", "start_line": 1, "end_line": 1, "quote": quote}, {"s": "unique first\n"})


def test_raw_output_stays_frozen_while_parsed_spans_and_metadata_are_canonical(workspace, fake_cli):
    document = policy(evidence=True)
    for item in document["relations"] + document["policy_evidence"]:
        item["source_refs"][0].update(start_line=1, end_line=1)
    raw_copy = deepcopy(document)
    fake_cli.outputs = [document]
    outcome = runner.run_request(runner.prepare_request("sample-01", "policy"))
    assert outcome["status"] == "ok"
    destination = runner.RAW_RESULTS / outcome["request_id"]
    assert json.loads((destination / "output.txt").read_text()) == as_wire(raw_copy)
    parsed = json.loads((destination / "parsed.json").read_text())
    assert all(item["source_refs"][0]["start_line"] == 2 for item in parsed["relations"] + parsed["policy_evidence"])
    assert outcome["citation_normalization"]["references_changed"] == 2
    assert json.loads((destination / "metadata.json").read_text())["citation_normalization"] == outcome["citation_normalization"]
    assert outcome["output_sha256"] == runner.sha256((destination / "output.txt").read_bytes())
    runner.prepare_request("sample-01", "hypothesis")


def test_normalization_does_not_reassign_invalid_effect_ids(workspace, fake_cli):
    facts = deepcopy(workspace.facts)
    facts["parser_facts"].append({"fact_id": "parser-only-effect", "fact_type": "effect", "source_ref": deepcopy(REF)})
    write(workspace.facts_path, facts)
    document = policy()
    document["effect_coverage"][0]["effect_id"] = "parser-only-effect"
    fake_cli.outputs = [document]
    outcome = runner.run_request(runner.prepare_request("sample-01", "policy"))
    assert outcome["status"] == "failed" and "extra" in str(outcome["errors"])
    directory = runner.RAW_RESULTS / outcome["request_id"]
    assert "parser-only-effect" in json.loads((directory / "output.txt").read_text())["effect_coverage"]
    assert not (directory / "parsed.json").exists()


def test_policy_v2_wire_requires_complete_keyed_coverage_but_sparse_operation_array(workspace):
    schema = runner.wire_schema("policy", workspace.facts, wire_version=runner.WIRE_SCHEMA_VERSION_V2)
    for field, ids in (("operation_coverage", ["operation-1", "operation-2"]),
                       ("effect_coverage", ["effect-1"])):
        collection = schema["properties"][field]
        assert collection["type"] == "object" and collection["additionalProperties"] is False
        assert collection["required"] == ids and list(collection["properties"]) == ids
        references = {value["$ref"] for value in collection["properties"].values()}
        assert len(references) == 1
        value = schema["$defs"][next(iter(references)).split("/")[-1]]
    assert schema["properties"]["operations"]["type"] == "array"
    assert "operation_id" in schema["properties"]["operations"]["items"]["properties"]
    assert schema["properties"]["operation_coverage"]["properties"]["operation-1"]["$ref"]
    rationale = schema["$defs"]["wire_operation_coverage_value"]["properties"]["rationale"]
    assert rationale["maxLength"] == 160
    assert schema["properties"]["relations"]["type"] == "array"
    assert schema["properties"]["policy_evidence"]["type"] == "array"
    assert schema["properties"]["additional_items"]["type"] == "array"
    runner.validate(as_wire(policy(), wire_version=runner.WIRE_SCHEMA_VERSION_V2), schema)


@pytest.mark.parametrize("field", ["operation_coverage", "effect_coverage"])
@pytest.mark.parametrize("damage", ["missing", "extra", "identity_inside_value"])
def test_wire_schema_rejects_omitted_extra_and_shadow_identity_values(workspace, field, damage):
    document = as_wire(policy(), wire_version=runner.WIRE_SCHEMA_VERSION_V2)
    identity = "effect_id" if field == "effect_coverage" else "operation_id"
    key = next(iter(document[field]))
    if damage == "missing":
        document[field].pop(key)
    elif damage == "extra":
        document[field]["unknown-fixed-id"] = deepcopy(document[field][key])
    else:
        document[field][key][identity] = "unknown-fixed-id"
    with pytest.raises(runner.RunnerError, match="missing|extra"):
        runner.validate(document, runner.wire_schema("policy", workspace.facts,
                                                     wire_version=runner.WIRE_SCHEMA_VERSION_V2))


def test_policy_v1_wire_schema_and_normalization_remain_frozen(workspace):
    schema = runner.wire_schema("policy", workspace.facts, wire_version=runner.WIRE_SCHEMA_VERSION_V1)
    assert schema["properties"]["operations"]["type"] == "object"
    assert schema["properties"]["operation_coverage"]["properties"]["operation-1"]["$ref"]
    assert "maxLength" not in schema["$defs"]["wire_operation_coverage_value"]["properties"]["rationale"]
    wire = as_wire(policy(), wire_version=runner.WIRE_SCHEMA_VERSION_V1)
    canonical, metadata = runner.normalize_wire_output(
        "policy", wire, workspace.facts, wire_version=runner.WIRE_SCHEMA_VERSION_V1)
    assert canonical == legacy_policy_v1()
    assert metadata["version"] == runner.WIRE_SCHEMA_VERSION_V1


def test_policy_v2_allows_reviewed_nonauthorization_items_without_operation_models(workspace):
    value = legacy_policy_v1()
    value["operation_coverage"][1]["disposition"] = "no_authorization_relation"
    value["operation_coverage"][1]["rationale"] = "No caller/resource authority link in supplied path."
    value["operations"] = value["operations"][:1]
    runner.stage_schemas.validate_stage_output("policy", value, workspace.facts,
                                               wire_version=runner.WIRE_SCHEMA_VERSION_V2)
    invalid = deepcopy(value)
    invalid["operations"].append(policy()["operations"][1])
    with pytest.raises(runner.stage_schemas.SchemaError, match="operation models must match"):
        runner.stage_schemas.validate_stage_output("policy", invalid, workspace.facts,
                                                   wire_version=runner.WIRE_SCHEMA_VERSION_V2)
    too_long = deepcopy(value)
    too_long["operation_coverage"][0]["rationale"] = "x" * 161
    with pytest.raises(runner.stage_schemas.SchemaError, match="maxLength"):
        runner.stage_schemas.validate_stage_output("policy", too_long, workspace.facts,
                                                   wire_version=runner.WIRE_SCHEMA_VERSION_V2)


def test_json_duplicate_fixed_id_keys_are_not_silently_overwritten():
    for text in ('{"effect_coverage":{"effect-1":{},"effect-1":{}}}',
                 '{"obligations":{"scope":{},"scope":{}}}'):
        with pytest.raises(runner.RunnerError, match="duplicate JSON object key"):
            runner._decode_output(text)


def test_wire_normalization_is_deterministic_and_only_inserts_key_identity(workspace):
    wire = as_wire(policy())
    wire["operation_coverage"] = dict(reversed(list(wire["operation_coverage"].items())))
    wire["operation_coverage"]["operation-1"]["rationale"] = "First operation."
    wire["operation_coverage"]["operation-2"]["rationale"] = "Second operation."
    wire["relations"] = [{"relation_id": identity, "statement": "A relation reviewed in the fixture.",
                           "evidence_kind": "source_fact", "operation_ids": [], "effect_ids": [],
                           "parser_fact_ids": [], "source_refs": [deepcopy(REF)], "confidence": "low",
                           "assumptions": [], "principals": [], "resources": [], "authorization_constraints": [],
                           "bindings": [], "paths": []}
                          for identity in ("generated-b", "generated-a")]
    original = deepcopy(wire)
    canonical, metadata = runner.normalize_wire_output("policy", wire, workspace.facts)
    assert wire == original
    assert [item["operation_id"] for item in canonical["operation_coverage"]] == ["operation-1", "operation-2"]
    assert [item["rationale"] for item in canonical["operation_coverage"]] == ["First operation.", "Second operation."]
    assert canonical["relations"] == original["relations"]
    assert metadata["version"] == runner.WIRE_SCHEMA_VERSION
    assert canonical["operations"] == policy()["operations"]
    assert metadata["identity_fields_inserted"] == 3


def test_empty_wire_collections_require_empty_objects_and_normalize_to_arrays(workspace):
    facts = {**workspace.facts, "operations": [], "effects": []}
    canonical = policy()
    for field in ("operation_coverage", "effect_coverage"):
        canonical[field] = []
    canonical["operations"] = []
    wire = as_wire(canonical)
    schema = runner.wire_schema("policy", facts)
    runner.validate(wire, schema)
    result, metadata = runner.normalize_wire_output("policy", wire, facts)
    assert result == canonical and metadata["identity_fields_inserted"] == 0
    for field in ("operation_coverage", "effect_coverage"):
        assert schema["properties"][field]["properties"] == {}
        assert schema["properties"][field]["required"] == []
    assert schema["properties"]["operations"]["type"] == "array"
    empty_validation_schema = runner.wire_schema("validation", workspace.facts, policy=policy(), hypotheses=hypotheses())
    runner.validate(as_wire(validation()), empty_validation_schema)
    result, metadata = runner.normalize_wire_output("validation", as_wire(validation()), workspace.facts,
                                                   policy=policy(), hypotheses=hypotheses())
    assert result == validation() and metadata["identity_fields_inserted"] == 0


def test_validation_wire_requires_all_ten_obligations_once(workspace):
    parent_policy, parent_hypotheses = policy(evidence=True), hypotheses(generated=True)
    schema = runner.wire_schema("validation", workspace.facts, policy=parent_policy, hypotheses=parent_hypotheses)
    value = schema["$defs"]["wire_hypothesis_reviews_value"]
    obligations = value["properties"]["obligations"]
    assert obligations["required"] == list(runner.stage_schemas.PROOF_OBLIGATIONS)
    assert obligations["additionalProperties"] is False
    assert "obligation" not in schema["$defs"]["wire_obligation_value"]["properties"]
    document = as_wire(validation(reviewed=True))
    runner.validate(document, schema)
    canonical, metadata = runner.normalize_wire_output("validation", document, workspace.facts,
                                                       policy=parent_policy, hypotheses=parent_hypotheses)
    assert [item["obligation"] for item in canonical["hypothesis_reviews"][0]["obligations"]] == list(runner.stage_schemas.PROOF_OBLIGATIONS)
    assert metadata["identity_fields_inserted"] == 11
    for damage in ("missing", "unknown", "shadow"):
        invalid = deepcopy(document)
        values = invalid["hypothesis_reviews"]["hypothesis-1"]["obligations"]
        if damage == "missing":
            values.pop("scope")
        elif damage == "unknown":
            values["unknown-proof"] = values.pop("scope")
        else:
            values["scope"]["obligation"] = "impact"
        with pytest.raises(runner.RunnerError, match="missing|extra"):
            runner.validate(invalid, schema)


def test_pipeline_keeps_wire_raw_and_canonical_parsed_for_every_stage(workspace, fake_cli):
    documents = [policy(evidence=True), hypotheses(generated=True), validation(reviewed=True)]
    fake_cli.outputs = deepcopy(documents)
    outcomes = runner.run_sample("sample-01")
    assert [item["status"] for item in outcomes] == ["ok"] * 3
    for stage, document, meta in zip(runner.STAGES, documents, outcomes):
        directory = runner.RAW_RESULTS / meta["request_id"]
        assert json.loads((directory / "output.txt").read_text()) == as_wire(document)
        assert json.loads((directory / "parsed.json").read_text()) == document
        assert meta["wire_normalization"]["version"] == runner.WIRE_SCHEMA_VERSION
        assert meta["wire_schema_version"] == runner.WIRE_SCHEMA_VERSION
        assert meta["wire_normalization"]["identity_fields_inserted"] == {"policy": 3, "hypothesis": 3, "validation": 11}[stage]


def test_legacy_canonical_array_output_is_not_accepted_as_wire(workspace, fake_cli):
    fake_cli.outputs = [{"document": json.dumps(policy())}]
    outcome = runner.run_sample("sample-01")[0]
    assert outcome["status"] == "failed" and "expected object" in str(outcome["errors"])
    assert len(fake_cli.calls) == 1
    assert not (runner.RAW_RESULTS / outcome["request_id"] / "parsed.json").exists()


def test_wire_large_inventory_shares_values_and_stays_inside_soft_byte_limit(workspace):
    facts = {**workspace.facts,
             "operations": [{"operation_id": f"operation-{index:04d}"} for index in range(144)],
             "effects": [{"effect_id": f"effect-{index:04d}"} for index in range(255)],
             "parser_facts": [{"fact_id": f"fact-{index:04d}"} for index in range(4803)]}
    schema = runner.wire_schema("policy", facts)
    encoded = json.dumps(schema, ensure_ascii=False, separators=(",", ":"))
    assert '"wire_operations_value"' not in encoded
    assert encoded.count('"fact-4802"') == 1
    measured = runner._input_context("policy instructions", "x" * 2_356_340, schema)
    assert measured["total_input_bytes"] < runner.CONTEXT_INPUT_SOFT_LIMIT_BYTES


def successful_parents(workspace, fake_cli, label="parents"):
    fake_cli.outputs = [policy(evidence=True), hypotheses(generated=True)]
    first = runner.run_stage("sample-01", "policy", run_label=label)
    second = runner.run_stage("sample-01", "hypothesis", run_label=label, parent_run_label=label)
    assert first["status"] == second["status"] == "ok"
    return first, second


def test_stage_only_validation_v2_reuses_v1_parents_and_preserves_failed_v1(workspace, fake_cli):
    successful_parents(workspace, fake_cli)
    invalid = validation(reviewed=True)
    invalid["hypothesis_reviews"][0]["source_refs"] = [{**REF, "quote": "not verbatim"}]
    fake_cli.outputs = [invalid]
    failed = runner.run_stage("sample-01", "validation", run_label="parents")
    assert failed["status"] == "failed" and len(fake_cli.calls) == 3
    old_request = runner.REQUESTS / f"{failed['request_id']}.json"
    snapshot = {path: path.read_bytes() for path in runner.RAW_RESULTS.rglob("*") if path.is_file()}
    old_request_bytes = old_request.read_bytes()
    runner.MANIFEST["detector"]["prompt_versions"]["validation"] = "v2"
    (workspace.here / "prompts" / "validation-v2.md").write_text("Validation version two instructions.\n")
    fake_cli.outputs = [validation(reviewed=True)]
    outcome = runner.run_stage("sample-01", "validation", run_label="validationretry", parent_run_label="parents")
    assert outcome["status"] == "ok" and len(fake_cli.calls) == 4
    assert outcome["request_id"] == "sample-01-validation-v2-validationretry"
    assert outcome["parent_run_label"] == "parents" and outcome["prompt_version"] == "v2"
    request = json.loads((runner.REQUESTS / f"{outcome['request_id']}.json").read_text())
    assert request["prompt_versions"] == {"policy": "v1", "hypothesis": "v1", "validation": "v2"}
    assert request["parent_run_label"] == request["dependencies"]["parent_run_label"] == "parents"
    assert "sample-01-policy-v1-parents/parsed.json" in request["dependencies"]["policy_result"]["path"]
    assert "sample-01-hypothesis-v1-parents/parsed.json" in request["dependencies"]["hypothesis_result"]["path"]
    hashes = json.loads((runner.RAW_RESULTS / outcome["request_id"] / "hashes.json").read_text())
    assert hashes["parent_run_label"] == "parents" and hashes["prompt_version"] == "v2"
    assert old_request.read_bytes() == old_request_bytes
    assert all(path.read_bytes() == content for path, content in snapshot.items())
    assert runner.run_request(old_request)["status"] == "failed"
    assert runner.run_stage("sample-01", "validation", run_label="validationretry", parent_run_label="parents")["status"] == "ok"
    assert len(fake_cli.calls) == 4


def test_stage_only_hypothesis_binds_only_policy_parent(workspace, fake_cli):
    fake_cli.outputs = [policy(evidence=True)]
    runner.run_stage("sample-01", "policy", run_label="policyparent")
    fake_cli.outputs = [hypotheses(generated=True)]
    outcome = runner.run_stage("sample-01", "hypothesis", run_label="hypothesisretry", parent_run_label="policyparent")
    assert outcome["status"] == "ok" and len(fake_cli.calls) == 2
    request = json.loads((runner.REQUESTS / f"{outcome['request_id']}.json").read_text())
    assert request["parent_run_label"] == "policyparent"
    assert "policy_result" in request["dependencies"] and "hypothesis_result" not in request["dependencies"]


@pytest.mark.parametrize("parent", ["parents", ""])
def test_policy_cannot_receive_any_explicit_parent_label(workspace, fake_cli, parent):
    with pytest.raises(runner.RunnerError, match="policy stage cannot use parent_run_label"):
        runner.prepare_request("sample-01", "policy", run_label="fresh", parent_run_label=parent)
    assert fake_cli.calls == []


def test_stage_only_requires_successful_same_label_policy_and_hypothesis(workspace, fake_cli):
    fake_cli.outputs = [policy(evidence=True)]
    runner.run_stage("sample-01", "policy", run_label="parents")
    with pytest.raises(runner.RunnerError, match="successful hypothesis output missing"):
        runner.run_stage("sample-01", "validation", run_label="validationretry", parent_run_label="parents")
    fake_cli.outputs = [hypotheses(generated=True)]
    runner.run_stage("sample-01", "hypothesis", run_label="other-hypothesis", parent_run_label="parents")
    with pytest.raises(runner.RunnerError, match="successful policy output missing"):
        runner.run_stage("sample-01", "validation", run_label="validationretry", parent_run_label="other-hypothesis")
    assert len(fake_cli.calls) == 2


@pytest.mark.parametrize("field,value", [("sample_id", "sample-02"), ("stage", "validation")])
def test_parent_metadata_cannot_cross_sample_or_stage(workspace, fake_cli, field, value):
    fake_cli.outputs = [policy()]
    parent = runner.run_stage("sample-01", "policy", run_label="parents")
    directory = runner.RAW_RESULTS / parent["request_id"]
    meta = json.loads((directory / "metadata.json").read_text())
    meta[field] = value
    write(directory / "metadata.json", meta)
    reseal_test_artifacts(directory)
    with pytest.raises(runner.RunnerError, match="parent sample/stage identity mismatch"):
        runner.prepare_request("sample-01", "hypothesis", run_label="retry", parent_run_label="parents")
    assert len(fake_cli.calls) == 1


def test_parent_must_still_pass_current_canonical_validation(workspace, fake_cli):
    fake_cli.outputs = [policy()]
    parent = runner.run_stage("sample-01", "policy", run_label="parents")
    directory = runner.RAW_RESULTS / parent["request_id"]
    parsed_path = directory / "parsed.json"
    document = json.loads(parsed_path.read_text())
    document["effect_coverage"] = []
    write(parsed_path, document)
    meta = json.loads((directory / "metadata.json").read_text())
    meta["parsed_sha256"] = runner.sha256(parsed_path.read_bytes())
    write(directory / "metadata.json", meta)
    reseal_test_artifacts(directory)
    with pytest.raises(runner.RunnerError, match="coverage mismatch"):
        runner.prepare_request("sample-01", "hypothesis", run_label="retry", parent_run_label="parents")


def test_parent_label_is_frozen_and_checked_before_inference(workspace, fake_cli):
    successful_parents(workspace, fake_cli)
    path = runner.prepare_request("sample-01", "validation", run_label="retry", parent_run_label="parents")
    request = json.loads(path.read_text())
    request["parent_run_label"] = "different-parent"
    write(path, request)
    with pytest.raises(runner.RunnerError, match="successful policy output missing"):
        runner.run_request(path)
    assert len(fake_cli.calls) == 2


def test_prompt_versions_come_from_manifest_and_historical_identity_stays_readable(workspace):
    path = runner.prepare_request("sample-01", "policy", run_label="history")
    request = json.loads(path.read_text())
    request.pop("prompt_version")  # Legacy requests encode the version in their ID.
    request.pop("prompt_versions")
    write(path, request)
    original = path.read_bytes()
    runner.MANIFEST["detector"]["prompt_versions"]["policy"] = "v2"
    (workspace.here / "prompts" / "policy-v2.md").write_text("Policy version two instructions.\n")
    read = runner._read_request(path)
    assert runner._request_prompt_version(read) == "v1" and path.read_bytes() == original
    assert runner._prompt_version("policy") == "v2"
    fresh = runner.prepare_request("sample-01", "policy", run_label="fresh")
    assert fresh.name == "sample-01-policy-v2-fresh.json"


def test_multiple_parent_versions_require_an_unambiguous_label(workspace, fake_cli):
    fake_cli.outputs = [policy()]
    runner.run_stage("sample-01", "policy", run_label="parents")
    runner.MANIFEST["detector"]["prompt_versions"]["policy"] = "v2"
    (workspace.here / "prompts" / "policy-v2.md").write_text("New policy version.\n")
    runner.prepare_request("sample-01", "policy", run_label="parents")
    with pytest.raises(runner.RunnerError, match="ambiguous policy parent versions"):
        runner.prepare_request("sample-01", "hypothesis", run_label="retry", parent_run_label="parents")


def test_run_stage_cli_dispatches_explicit_parent_label(workspace, monkeypatch, capsys):
    calls = []
    def run(sample_id, stage, **kwargs):
        calls.append((sample_id, stage, kwargs))
        return {"status": "ok", "stage": stage, "parent_run_label": kwargs["parent_run_label"]}
    monkeypatch.setattr(runner, "run_stage", run)
    monkeypatch.setattr(sys, "argv", ["run.py", "run-stage", "--sample", "sample-01", "--stage", "validation",
                                    "--run-label", "retry", "--parent-run-label", "parents"])
    assert runner.main() == 0
    assert calls == [("sample-01", "validation", {"run_label": "retry", "parent_run_label": "parents"})]
    assert json.loads(capsys.readouterr().out)["outcome"]["parent_run_label"] == "parents"
