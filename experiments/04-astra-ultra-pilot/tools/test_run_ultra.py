"""Offline checks of Ultra delegation, external-tool isolation, and run identity."""
import copy
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def runner(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("astra_ultra_runner_test", Path(__file__).with_name("run_codex.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    root = tmp_path / "repository"
    monkeypatch.setattr(module, "ROOT", root)
    monkeypatch.setattr(module, "EXP", root / "experiments/04-astra-ultra-pilot")
    monkeypatch.setattr(module, "PARENT", root / "experiments/02-astra-medium-pilot")

    def forbidden(*args, **kwargs):
        pytest.fail("Offline tests must not execute subprocesses or call a model")

    monkeypatch.setattr(module.subprocess, "run", forbidden)
    return module


@pytest.fixture
def detector(runner):
    audit_id = "Code4rena/test-audit"
    source = runner.ROOT / "datasets" / audit_id / "source_code/A.sol"
    source.parent.mkdir(parents=True)
    source.write_text("pragma solidity ^0.8.0; contract A { function mint() public {} }\n")
    prompt = runner.build_project_input(source.parents[1])
    runner.save_json(runner.EXP / "sample.json", {"audits": [{
        "audit_id": audit_id, "source_bundle_sha256": runner.digest(prompt),
        "private_ground_truth_marker": "DO_NOT_SEND_PRIVATE_METRICS",
    }]})
    parent_request = {"audit_id": audit_id, "prompt": prompt, "instructions": runner.DETECTION_PROMPT}
    runner.save_json(runner.PARENT / "requests/detection/Code4rena__test-audit.json", parent_request)
    original = runner.PARENT / "results/raw" / audit_id / "gpt-6-astra-medium.txt"
    original.parent.mkdir(parents=True)
    original.write_text("Original Medium audit report.")
    runner.save_json(original.with_suffix(".meta.json"), {
        "status": "ok", "model_id": runner.MODEL, "reasoning_effort": "medium",
        "prompt_sha256": runner.digest(prompt),
        "instructions_sha256": runner.digest(runner.DETECTION_PROMPT),
        "output_sha256": runner.digest(original.read_text()),
    })
    return {**parent_request, "model": runner.MODEL, "reasoning_effort": "ultra", "delegation_enabled": True,
            "output_path": str(runner.EXP / "results/raw" / audit_id / "gpt-6-astra-ultra.txt")}


def evaluator_request(runner, detector):
    return {"audit_id": detector["audit_id"], "prompt": "Judge these anonymous reports against supplied GT.",
            "instructions": "Evaluate reports. Return only JSON.", "model": runner.MODEL,
            "reasoning_effort": "medium", "delegation_enabled": False, "output_schema": {"type": "object"},
            "output_path": str(runner.EXP / "responses/eval/Code4rena__test-audit.json")}


@pytest.mark.parametrize("stage, effort", [("detection", "ultra"), ("evaluation", "medium")])
def test_cli_effort_matches_metadata_and_uses_isolated_context(runner, detector, monkeypatch, stage, effort):
    request = detector if stage == "detection" else evaluator_request(runner, detector)
    request["private_metadata"] = {"do_not_send": "DO_NOT_SEND_PRIVATE_METRICS"}
    calls = []
    monkeypatch.setenv("OPENAI_API_KEY", "must-not-be-forwarded")
    monkeypatch.setenv("OPENROUTER_API_KEY", "must-not-be-forwarded")

    def fake_run(command, **kwargs):
        calls.append(command)
        assert "OPENAI_API_KEY" not in kwargs["env"]
        assert "OPENROUTER_API_KEY" not in kwargs["env"]
        if command[1:] == ["login", "status"]:
            return SimpleNamespace(returncode=0, stdout="Logged in using ChatGPT", stderr="")
        if command[1:] == ["--version"]:
            return SimpleNamespace(returncode=0, stdout="codex-cli offline-fixture", stderr="")
        assert command[1] == "exec"
        assert command[command.index("--model") + 1] == "gpt-6-astra"
        assert command[command.index("--sandbox") + 1] == "read-only"
        assert "--ephemeral" in command and "--ignore-user-config" in command
        configs = {command[i + 1].split("=", 1)[0]: command[i + 1].split("=", 1)[1]
                   for i, value in enumerate(command[:-1]) if value == "-c"}
        assert json.loads(configs["model_reasoning_effort"]) == effort
        assert json.loads(configs["web_search"]) == "disabled"
        assert json.loads(configs["project_doc_max_bytes"]) == 0
        assert json.loads(configs["developer_instructions"]) == ""
        assert kwargs["input"] == request["prompt"]
        assert "DO_NOT_SEND_PRIVATE_METRICS" not in kwargs["input"]
        assert Path(command[command.index("--cd") + 1]) == kwargs["cwd"]
        assert not Path(kwargs["cwd"]).is_relative_to(runner.ROOT)
        instructions = Path(json.loads(configs["model_instructions_file"]))
        assert instructions.read_text() == request["instructions"]
        disabled = {command[i + 1] for i, value in enumerate(command[:-1]) if value == "--disable"}
        enabled = {command[i + 1] for i, value in enumerate(command[:-1]) if value == "--enable"}
        if stage == "detection":
            assert disabled == set(runner.DISABLED_FEATURES) - {"multi_agent"}
            assert enabled == {"multi_agent"}
            assert json.loads(configs["agents.max_concurrent_threads_per_session"]) == 3
        else:
            assert disabled == set(runner.DISABLED_FEATURES)
            assert "multi_agent" not in enabled
            assert "agents.max_concurrent_threads_per_session" not in configs
        if stage == "evaluation":
            schema_path = Path(command[command.index("--output-schema") + 1])
            assert json.loads(schema_path.read_text()) == request["output_schema"]
            final = '{"reviewed": true}'
        else:
            assert "--output-schema" not in command
            final = "Offline fixture audit report."
        Path(command[command.index("--output-last-message") + 1]).write_text(final)
        kwargs["stdout"].write(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 5}}) + "\n")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    result = runner.run_request(request, codex_bin="/offline-fixture/codex")
    assert len(calls) == 3
    assert result["status"] == "ok"
    assert result["reasoning_effort"] == effort
    assert result["delegation_enabled"] is (stage == "detection")
    assert result["model_label"] == f"gpt-6-astra-{effort}"
    assert f'model_reasoning_effort="{effort}"' in result["cli_arguments"]
    saved = json.loads(Path(request["output_path"]).with_suffix(".meta.json").read_text())
    assert saved == result
    assert saved["prompt_sha256"] == runner.digest(request["prompt"])


def test_cache_cannot_cross_reasoning_efforts(runner, detector):
    output = Path(detector["output_path"])
    output.parent.mkdir(parents=True)
    output.write_text("Existing report with the wrong effort.")
    prior = {"status": "ok", "model_id": runner.MODEL, "reasoning_effort": "medium",
             "delegation_enabled": True,
             "prompt_sha256": runner.digest(detector["prompt"]),
             "instructions_sha256": runner.digest(detector["instructions"]),
             "schema_sha256": runner.digest(json.dumps(None, sort_keys=True)),
             "output_sha256": runner.digest(output.read_text())}
    runner.save_json(output.with_suffix(".meta.json"), prior)
    before = {p.name: p.read_bytes() for p in output.parent.iterdir()}
    with pytest.raises(RuntimeError, match="Existing incomplete or different run"):
        runner.run_request(detector)
    assert {p.name: p.read_bytes() for p in output.parent.iterdir()} == before


@pytest.mark.parametrize("stage", ["detection", "evaluation"])
def test_cross_experiment_output_is_rejected_before_execution(runner, detector, stage):
    request = copy.deepcopy(detector) if stage == "detection" else evaluator_request(runner, detector)
    request["output_path"] = str(runner.PARENT / "results/raw/should-not-be-written/gpt-6-astra-ultra.txt")
    with pytest.raises(ValueError, match="experiment 04"):
        runner.run_request(request)
    assert not Path(request["output_path"]).exists()


@pytest.mark.parametrize("stage", ["detection", "evaluation"])
def test_stage_cannot_silently_select_wrong_effort(runner, detector, stage):
    request = copy.deepcopy(detector) if stage == "detection" else evaluator_request(runner, detector)
    request["reasoning_effort"] = "medium" if stage == "detection" else "ultra"
    with pytest.raises(ValueError):
        runner.run_request(request)


def test_missing_evaluator_instructions_do_not_fall_back_to_detection(runner, detector):
    request = evaluator_request(runner, detector)
    del request["instructions"]
    with pytest.raises(ValueError, match="explicit instructions"):
        runner.run_request(request)


@pytest.mark.parametrize("stage,declared", [
    ("detection", False), ("detection", None),
    ("evaluation", True), ("evaluation", None),
])
def test_request_requires_explicit_stage_matching_delegation(runner, detector, stage, declared):
    request = copy.deepcopy(detector) if stage == "detection" else evaluator_request(runner, detector)
    if declared is None:
        request.pop("delegation_enabled", None)
    else:
        request["delegation_enabled"] = declared
    with pytest.raises(ValueError, match="delegation"):
        runner.run_request(request)
    assert not Path(request["output_path"]).exists()


@pytest.mark.parametrize("corruption", ["changed_prompt", "sample_hash", "parent_report", "failed_parent", "unselected_audit"])
def test_detector_rejects_changed_input_or_ineligible_parent(runner, detector, corruption):
    request = copy.deepcopy(detector)
    original = runner.PARENT / "results/raw" / detector["audit_id"] / "gpt-6-astra-medium.txt"
    if corruption == "changed_prompt":
        request["prompt"] += "\nHistorical GT must never be added here."
    elif corruption == "sample_hash":
        sample = json.loads((runner.EXP / "sample.json").read_text())
        sample["audits"][0]["source_bundle_sha256"] = "0" * 64
        runner.save_json(runner.EXP / "sample.json", sample)
    elif corruption == "parent_report":
        original.write_text("Changed after the cohort was frozen.")
    elif corruption == "failed_parent":
        meta = json.loads(original.with_suffix(".meta.json").read_text())
        meta["status"] = "failed"
        runner.save_json(original.with_suffix(".meta.json"), meta)
    elif corruption == "unselected_audit":
        runner.save_json(runner.EXP / "sample.json", {"audits": []})
    with pytest.raises(ValueError):
        runner.run_request(request)


def test_safeguard_failure_is_preserved_without_retry_or_archive(runner, detector, capsys):
    output = Path(detector["output_path"])
    output.parent.mkdir(parents=True)
    prior = {"audit_id": detector["audit_id"], "status": "failed", "reasoning_effort": "ultra",
             "errors": [{"type": "turn.failed", "error": {
                 "message": "This content was flagged for possible cybersecurity risk."}}]}
    artifacts = {output.with_suffix(".meta.json"): json.dumps(prior).encode(),
                 output.with_suffix(".events.jsonl"): b'{"type":"turn.failed"}\n',
                 output.with_suffix(".stderr.log"): b"original diagnostic\n"}
    for path, content in artifacts.items():
        path.write_bytes(content)
    assert runner.run_request(detector) == prior
    assert "SKIP BLOCKED" in capsys.readouterr().out
    assert set(output.parent.iterdir()) == set(artifacts)
    assert all(path.read_bytes() == content for path, content in artifacts.items())
    assert not output.exists()


@pytest.mark.parametrize("cached_delegation", [False, None])
def test_cache_requires_explicit_matching_delegation_identity(runner, detector, cached_delegation):
    output = Path(detector["output_path"])
    output.parent.mkdir(parents=True)
    output.write_text("Existing Ultra report.")
    prior = {"status": "ok", "model_id": runner.MODEL, "reasoning_effort": "ultra",
             "prompt_sha256": runner.digest(detector["prompt"]),
             "instructions_sha256": runner.digest(detector["instructions"]),
             "schema_sha256": runner.digest(json.dumps(None, sort_keys=True)),
             "output_sha256": runner.digest(output.read_text())}
    if cached_delegation is not None:
        prior["delegation_enabled"] = cached_delegation
    runner.save_json(output.with_suffix(".meta.json"), prior)
    before = {p.name: p.read_bytes() for p in output.parent.iterdir()}
    with pytest.raises(RuntimeError, match="Existing incomplete or different run"):
        runner.run_request(detector)
    assert {p.name: p.read_bytes() for p in output.parent.iterdir()} == before
    prior["delegation_enabled"] = True
    runner.save_json(output.with_suffix(".meta.json"), prior)
    assert runner.run_request(detector) == prior


@pytest.mark.parametrize("stage,event_type,accepted", [
    ("detection", "collab_tool_call", True),
    ("detection", "collab_agent_tool_call", True),
    ("evaluation", "collab_tool_call", False),
    ("evaluation", "collab_agent_tool_call", False),
    ("detection", "command_execution", False),
    ("detection", "web_search", False),
    ("detection", "unrecognized_tool_call", False),
])
def test_collaboration_is_separate_from_forbidden_tools_and_preserves_candidates(
        runner, detector, monkeypatch, stage, event_type, accepted):
    request = detector if stage == "detection" else evaluator_request(runner, detector)
    final = "Completed fixture audit report." if stage == "detection" else '{"reviewed":true}'
    item = {"type": event_type, "id": "offline-tool-event", "status": "completed"}

    def fake_run(command, **kwargs):
        if command[1:] == ["login", "status"]:
            return SimpleNamespace(returncode=0, stdout="Logged in using ChatGPT", stderr="")
        if command[1:] == ["--version"]:
            return SimpleNamespace(returncode=0, stdout="codex-cli offline-fixture", stderr="")
        assert command[1] == "exec"
        Path(command[command.index("--output-last-message") + 1]).write_text(final)
        events = [{"type": "item.completed", "item": item},
                  {"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 5}}]
        kwargs["stdout"].write("\n".join(json.dumps(e) for e in events) + "\n")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    result = runner.run_request(request, codex_bin="/offline-fixture/codex")
    output = Path(request["output_path"])
    candidate = output.with_suffix(".candidate.txt")
    assert result["candidate_output_sha256"] == runner.digest(final)
    if accepted:
        assert result["status"] == "ok"
        assert result["collaboration_events"] == [item]
        assert result["tool_events"] == []
        assert output.read_text() == final
        assert not candidate.exists()
    else:
        assert result["status"] == "failed"
        assert result["collaboration_events"] == []
        assert result["tool_events"] == [item]
        assert any("Unexpected tool activity" in str(e) for e in result["errors"])
        assert not output.exists()
        assert candidate.read_text() == final
    assert json.loads(output.with_suffix(".meta.json").read_text()) == result
