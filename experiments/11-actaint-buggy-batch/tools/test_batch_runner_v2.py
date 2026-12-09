from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import ast
import sys

import pytest


TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
MODULE_PATH = TOOLS_DIR / "batch_runner_v2.py"
SPEC = importlib.util.spec_from_file_location("batch_runner_v2", MODULE_PATH)
batch_runner = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(batch_runner)


def _bundle(tmp_path: Path) -> Path:
    bundle = tmp_path / "bundle"
    source = bundle / "inputs/sample-0123456789abcdefabcd/src/contracts"
    source.mkdir(parents=True)
    code = b"pragma solidity ^0.8.0; contract C {}\n"
    (source / "Root.sol").write_bytes(code)
    mapping = {
        "schema_version": 1,
        "dataset_manifest_sha256": "a" * 64,
        "cases": [{
            "case_id": "private-case-07",
            "case_directory": "datasets/test_cases/private-case-07",
            "opaque_alias": "sample-0123456789abcdefabcd",
            "sources": [{
                "original_path": "datasets/test_cases/private-case-07/buggy/contracts/Root.sol",
                "relative_path": "contracts/Root.sol",
            }],
            "excluded_public_poc_sources": [],
        }],
    }
    provenance = bundle / "provenance"
    provenance.mkdir()
    (provenance / "source-map.json").write_text(json.dumps(mapping))
    return bundle


def _plan(tmp_path: Path) -> Path:
    bundle = _bundle(tmp_path)
    source = bundle / "inputs/sample-0123456789abcdefabcd/src/contracts/Root.sol"
    plan = {
        "schema_version": 1,
        "bundle_root": "bundle",
        "entries": [{
            "sample_id": "sample-0123456789abcdefabcd",
            "root_id": "root-abcdef0123456789abcd",
            "source_dir": "inputs/sample-0123456789abcdefabcd/src",
            "entrypoint": "contracts/Root.sol",
            "entrypoint_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "source_tree_sha256": batch_runner.tree_sha256(source.parents[1]),
            "compiler_version": "0.8.25",
            "compiler_sha256": "b" * 64,
            "remappings": ["lib/=vendor/lib/"],
        }],
    }
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan))
    return path


def test_runtime_manifest_contains_only_neutral_minimum():
    entry = {
        "sample_id": "sample-0123456789abcdefabcd",
        "root_id": "root-abcdef0123456789abcd",
        "entrypoint": "contracts/Root.sol",
        "entrypoint_sha256": "a" * 64,
        "source_tree_sha256": "c" * 64,
        "compiler_version": "0.8.25",
        "compiler_sha256": "b" * 64,
        "compiler_settings": None,
        "compiler_args": [],
        "remappings": [],
    }
    runtime = batch_runner.runtime_manifest(entry, "preflight", {"max_requests": 0})
    serialized = json.dumps(runtime)
    assert set(runtime) == {
        "schema_version", "mode", "sample_id", "root_id", "entrypoint",
        "entrypoint_sha256", "source_tree_sha256", "compiler_version", "compiler_sha256",
        "compiler_settings", "compiler_args", "remappings", "settings",
    }
    for forbidden in ("case_id", "datasets/", "buggy/", "fixed/", "finding_id", "original_path"):
        assert forbidden not in serialized


def test_load_plan_accepts_relative_neutral_sources_and_verifies_entrypoint_hash(tmp_path: Path):
    plan_path = _plan(tmp_path)
    _plan_doc, bundle, entries = batch_runner.load_plan(plan_path)
    assert bundle == tmp_path / "bundle"
    assert entries[0]["_entrypoint"].read_text().startswith("pragma solidity")


@pytest.mark.parametrize("value", ["/absolute/path", "../escape", "contracts/../Root.sol", "./Root.sol"])
def test_plan_rejects_absolute_and_traversal_paths(tmp_path: Path, value: str):
    plan_path = _plan(tmp_path)
    plan = json.loads(plan_path.read_text())
    plan["entries"][0]["entrypoint"] = value
    plan_path.write_text(json.dumps(plan))
    with pytest.raises(batch_runner.PlanError):
        batch_runner.load_plan(plan_path)


def test_plan_rejects_duplicate_roots_but_allows_multiple_roots_per_sample(tmp_path: Path):
    plan_path = _plan(tmp_path)
    plan = json.loads(plan_path.read_text())
    second = dict(plan["entries"][0])
    second["root_id"] = "root-0123456789abcdef0123"
    plan["entries"].append(second)
    batch_runner.load_plan(plan_path)
    plan["entries"][1]["root_id"] = plan["entries"][0]["root_id"]
    plan_path.write_text(json.dumps(plan))
    with pytest.raises(batch_runner.PlanError, match="Duplicate root_id"):
        batch_runner.load_plan(plan_path)


def test_payload_gate_rejects_dataset_paths_case_ids_and_finding_ids():
    forbidden = ["private-case-07", "H-123", "datasets/test_cases/private-case-07/buggy/Root.sol"]
    for text in (
        "read datasets/test_cases/x/buggy/A.sol",
        "case private-case-07",
        "finding H-123",
    ):
        with pytest.raises(batch_runner.PlanError):
            batch_runner.check_payload_privacy({"messages": [{"content": text}]}, forbidden)
    batch_runner.check_payload_privacy({"messages": [{"content": "neutral Solidity source"}]}, forbidden)


def test_payload_gate_rejection_stops_container_before_cli_dispatch(tmp_path: Path, monkeypatch):
    calls = []
    monkeypatch.setattr(batch_runner, "_stop_named_container", lambda name: calls.append(name))
    job = tmp_path / "0001.codex-job.json"
    job.write_text(json.dumps({"payload": {"prompt": "case private-case-07"}}))
    dispatched = []

    with pytest.raises(batch_runner.PrivacyGateError):
        batch_runner._gated_run_job(
            lambda *args: dispatched.append(args), job, {}, tmp_path, ["private-case-07"], "actaint-test"
        )

    assert calls == ["actaint-test"]
    assert dispatched == []
    calls_dir = tmp_path
    assert json.loads((calls_dir / "0001.privacy-gate-rejected.json").read_text())["status"] == "rejected_before_model_dispatch"
    assert json.loads((calls_dir / "0001.codex-reply.json").read_text())["error_type"] == "PrivacyGateRejected"


def test_budget_counts_failed_cli_tasks_but_not_rejected_requests(tmp_path: Path):
    calls = tmp_path / "calls"
    calls.mkdir()
    (calls / "0001.codex-job.json").write_text("{}")
    (calls / "0001.cli-meta.json").write_text(json.dumps({"status": "failed"}))
    (calls / "0002.codex-job.json").write_text("{}")
    (calls / "0002.privacy-gate-rejected.json").write_text("{}")
    assert batch_runner._count_model_request_jobs(tmp_path) == 2
    assert batch_runner._count_cli_tasks(tmp_path) == 1


def test_v2_task_budget_uses_actual_process_start_flag(tmp_path: Path):
    calls = tmp_path / "calls"
    calls.mkdir()
    (calls / "0001.cli-meta.json").write_text(json.dumps({"cli_process_started": True, "status": "failed"}))
    (calls / "0002.cli-meta.json").write_text(json.dumps({"cli_process_started": False, "status": "failed"}))
    (calls / "0003.cli-meta.json").write_text(json.dumps({"status": "legacy"}))
    (calls / "0004.cli-meta.json").write_text("not-json")
    assert batch_runner._count_cli_tasks(tmp_path) == 3


def test_resource_failure_before_any_cli_spawn_costs_zero_tasks(tmp_path: Path):
    calls = tmp_path / "calls"
    calls.mkdir()
    (calls / "0001.cli-meta.json").write_text(json.dumps({
        "cli_process_started": False,
        "error_category": "resource_unavailable",
    }))
    assert batch_runner._count_cli_tasks(tmp_path) == 0


def test_global_and_two_c_per_root_budget():
    assert batch_runner.task_cap(global_remaining=3, candidate_contracts=4, per_root_max=20) == 3
    assert batch_runner.task_cap(global_remaining=20, candidate_contracts=4, per_root_max=20) == 8
    assert batch_runner.task_cap(global_remaining=20, candidate_contracts=0, per_root_max=20) == 0


def test_scale_wall_timeout_is_opt_in_detect_only_and_recorded_in_runtime_manifest():
    assert batch_runner.root_wall_timeout("detect", False, 600, 54, 120) == 600
    assert batch_runner.root_wall_timeout("preflight", True, 600, 54, 120) == 600
    actual = batch_runner.root_wall_timeout("detect", True, 600, 54, 120)
    assert actual == 7080
    entry = {
        "sample_id": "sample-0123456789abcdefabcd",
        "root_id": "root-abcdef0123456789abcd",
        "entrypoint": "contracts/Root.sol",
        "entrypoint_sha256": "a" * 64,
        "source_tree_sha256": "c" * 64,
        "compiler_version": "0.8.25",
        "compiler_sha256": "b" * 64,
        "compiler_settings": None,
        "compiler_args": [],
        "remappings": [],
    }
    settings = batch_runner._runtime_settings("detect", "gpt-6-luna", 120, actual, 54)
    runtime = batch_runner.runtime_manifest(entry, "detect", settings)
    assert runtime["settings"]["wall_timeout_seconds"] == 7080


def test_source_bytes_must_match_recorded_hash(tmp_path: Path):
    plan_path = _plan(tmp_path)
    source = tmp_path / "bundle/inputs/sample-0123456789abcdefabcd/src/contracts/Root.sol"
    source.write_text("// changed after bundle creation\n")
    with pytest.raises(batch_runner.PlanError, match="entrypoint hash mismatch"):
        batch_runner.load_plan(plan_path)


def test_any_source_tree_change_is_rejected(tmp_path: Path):
    plan_path = _plan(tmp_path)
    extra = tmp_path / "bundle/inputs/sample-0123456789abcdefabcd/src/Other.sol"
    extra.write_text("pragma solidity ^0.8.0; contract Other {}")
    with pytest.raises(batch_runner.PlanError, match="source tree hash mismatch"):
        batch_runner.load_plan(plan_path)


def test_source_map_case_identifiers_remain_host_side(tmp_path: Path):
    bundle = _bundle(tmp_path)
    forbidden = batch_runner.extract_forbidden_ids(bundle)
    assert "private-case-07" in forbidden
    assert "datasets/test_cases/private-case-07/buggy/contracts/Root.sol" in forbidden
    assert "contracts/Root.sol" not in forbidden
    batch_runner.check_payload_privacy(
        {"messages": [{"content": "source: contracts/MainContractFlattened.sol"}]},
        forbidden,
    )


def test_source_map_can_live_elsewhere_under_plan_bundle_root(tmp_path: Path):
    bundle = _bundle(tmp_path)
    alternate = bundle / "prepared-map/source-map.json"
    alternate.parent.mkdir()
    alternate.write_bytes((bundle / "provenance/source-map.json").read_bytes())
    assert "private-case-07" in batch_runner.extract_forbidden_ids(bundle, "prepared-map/source-map.json")


@pytest.mark.parametrize(
    ("previous", "plan_digest", "mode", "message"),
    [
        ({"plan_sha256": "a" * 64, "mode": "preflight"}, "b" * 64, "preflight", "plan_sha256"),
        ({"plan_sha256": "a" * 64, "mode": "preflight"}, "a" * 64, "detect", "mode"),
    ],
)
def test_resume_rejects_different_plan_or_mode(previous, plan_digest, mode, message):
    with pytest.raises(batch_runner.PlanError, match=message):
        batch_runner.validate_resume(previous, plan_digest, mode)


def test_resume_accepts_identical_plan_and_mode():
    batch_runner.validate_resume({"plan_sha256": "a" * 64, "mode": "detect"}, "a" * 64, "detect")


def test_docker_uses_exp10_anonymous_config_and_named_container(tmp_path: Path):
    run = tmp_path / "run"
    run.mkdir()
    source = run / "input"
    source.mkdir()
    output = run / "output"
    output.mkdir()
    runner = run / "runner"
    runner.mkdir()
    entry = {
        "sample_id": "sample-0123456789abcdefabcd",
        "root_id": "root-abcdef0123456789abcd",
        "entrypoint": "contracts/Root.sol",
        "entrypoint_sha256": "a" * 64,
        "source_tree_sha256": "c" * 64,
        "compiler_version": "0.8.25",
        "compiler_sha256": "b" * 64,
        "compiler_settings": None,
        "compiler_args": [],
        "remappings": [],
    }
    command = batch_runner._docker_command(
        run, entry, output, runner, tmp_path, "preflight", {"max_requests": 0}, [], "actaint-11-pre-test"
    )
    assert command[0] == "docker"
    assert "--config" in command and "--host" in command
    assert "docker.sh" not in " ".join(command)
    assert command[command.index("--name") + 1] == "actaint-11-pre-test"


def test_timeout_stops_named_container_with_direct_docker(monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return None

    monkeypatch.setattr(batch_runner.subprocess, "run", fake_run)
    monkeypatch.setattr(batch_runner, "_docker_prefix", lambda: [
        "docker", "--config", str(batch_runner.ACTAINT / ".runtime/docker-config"),
        "--host", "unix:///var/run/docker.sock",
    ])
    batch_runner._stop_named_container("actaint-11-pre-test")
    command, kwargs = calls[0]
    assert command == [
        "docker", "--config", str(batch_runner.ACTAINT / ".runtime/docker-config"),
        "--host", "unix:///var/run/docker.sock",
        "stop", "--time", "5", "actaint-11-pre-test",
    ]
    assert kwargs["timeout"] == 20


def test_interface_only_inventory_is_a_valid_zero_eligible_root():
    assert batch_runner.enumeration_outcome(eligible_count=0, observed_count=0) == "matched_zero_eligible"


def test_eligible_contract_missing_from_graph_requires_review():
    assert batch_runner.enumeration_outcome(eligible_count=1, observed_count=0) == "review_count_mismatch"


def test_frozen_runner_copy_contains_observation_only_slither_probe(tmp_path: Path):
    runner = tmp_path / "runner"
    batch_runner._copy_frozen_runner(runner)
    copied = (runner / "run_in_container.py").read_text()
    ast.parse(copied)
    assert "filename_mismatch" in copied
    assert "all_implemented_functions_pure_or_view" in copied
    assert "upstream_entrypoint_eligible_count" in copied
    assert "build_cv_graph_observed_count" in copied
    assert "--optimize-runs" in copied
    provenance = json.loads((runner / "runner-provenance.json").read_text())
    assert len(provenance["adaptations"]) == 3


def test_text_declaration_counter_is_diagnostic_and_ignores_comments(tmp_path: Path):
    source = tmp_path / "Root.sol"
    source.write_text("// contract Commented {}\ncontract Actual {} /* interface Nope {} */\n")
    assert batch_runner.count_source_declarations(tmp_path) == 1


def test_compiler_settings_construct_only_allowlisted_solc_tokens():
    settings = {
        "optimizer": {"enabled": True, "runs": 200},
        "viaIR": True,
        "evmVersion": "cancun",
    }
    normalized = batch_runner.normalize_compiler_settings(settings)
    assert normalized == settings
    assert batch_runner.solc_args_for_settings(normalized) == [
        "--optimize", "--optimize-runs", "200", "--via-ir", "--evm-version", "cancun",
    ]


def test_compiler_settings_disabled_optimizer_preserves_settings_without_flags():
    settings = {"optimizer": {"enabled": False, "runs": 200}}
    assert batch_runner.solc_args_for_settings(settings) == []
    assert batch_runner.normalize_compiler_settings(settings) == settings


def test_compiler_settings_optimizer_runs_is_optional_and_not_inferred():
    settings = {"optimizer": {"enabled": True}}
    assert batch_runner.normalize_compiler_settings(settings) == settings
    assert batch_runner.solc_args_for_settings(settings) == ["--optimize"]


def test_v2_frozen_runner_uses_exp10_transport_v2(tmp_path: Path):
    source = TOOLS_DIR / "codex_transport_v2.py"
    if not source.is_file():
        pytest.skip("transport agent has not finished codex_transport_v2.py")
    runner = tmp_path / "runner"
    batch_runner._copy_frozen_runner(runner)
    provenance = json.loads((runner / "runner-provenance.json").read_text())
    assert provenance["upstream_sha256"]["codex_transport_v2.py"] == batch_runner.sha256(source)
    assert (runner / "codex_transport.py").read_bytes() == source.read_bytes()


def test_resource_guard_limits_and_successful_gate(monkeypatch):
    import resource_guard
    from resource_guard import ResourceGuard, _positive_limit

    monkeypatch.setattr(resource_guard.resource, "RLIM_INFINITY", -1)
    assert _positive_limit(1234) == 1234
    assert _positive_limit(-1) is None

    guard = ResourceGuard(reserve_processes=3, wait_seconds=0, poll_seconds=0.01)
    monkeypatch.setattr(guard, "snapshot", lambda: {
        "process_count": 10, "process_limit": 20, "headroom": 10,
        "sample_source": "test", "snapshot_error": None,
    })
    assert guard.wait_ready()["headroom"] == 10


def test_resource_guard_wait_is_bounded_and_reports_snapshot(monkeypatch):
    from resource_guard import ResourceGuard, ResourceUnavailable

    guard = ResourceGuard(reserve_processes=5, wait_seconds=0, poll_seconds=0.01)
    snapshot = {"process_count": 19, "process_limit": 20, "headroom": 1, "snapshot_error": None}
    monkeypatch.setattr(guard, "snapshot", lambda: snapshot)
    with pytest.raises(ResourceUnavailable) as raised:
        guard.wait_ready(context="docker_spawn")
    assert raised.value.stage == "docker_spawn"
    assert raised.value.reason == "headroom_below_reserve"
    assert raised.value.last_snapshot == snapshot


@pytest.mark.parametrize("stage", ["preflight_docker_run", "detect_docker_run"])
def test_resource_guard_stops_preflight_or_detection_before_any_docker_spawn(monkeypatch, stage):
    from resource_guard import ResourceGuard, ResourceUnavailable

    guard = ResourceGuard(reserve_processes=5, wait_seconds=0, poll_seconds=0.01)
    monkeypatch.setattr(guard, "snapshot", lambda: {
        "process_count": 19, "process_limit": 20, "headroom": 1,
        "sample_source": "test", "snapshot_error": None,
    })
    spawned = []
    with pytest.raises(ResourceUnavailable) as raised:
        guard.run_spawn(lambda: spawned.append(True), context=stage)
    assert raised.value.stage == stage
    assert spawned == []


def test_resource_guard_retries_only_pre_spawn_eagain(monkeypatch):
    import errno
    from resource_guard import ResourceGuard

    guard = ResourceGuard(reserve_processes=1, wait_seconds=0, poll_seconds=0.01)
    snapshots = iter([
        {"process_count": 10, "process_limit": None, "headroom": None, "snapshot_error": None},
        {"process_count": 10, "process_limit": None, "headroom": None, "snapshot_error": None},
    ])
    monkeypatch.setattr(guard, "snapshot", lambda: next(snapshots))
    attempts = []

    def operation():
        attempts.append(1)
        if len(attempts) == 1:
            raise OSError(errno.EAGAIN, "temporary resource exhaustion")
        return "started"

    assert guard.run_spawn(operation, "test_spawn", retries=1) == "started"
    assert len(attempts) == 2


def test_resource_guard_circuit_breaks_repeated_spawn_eagain(monkeypatch):
    import errno
    from resource_guard import ResourceGuard, ResourceUnavailable

    guard = ResourceGuard(reserve_processes=1, wait_seconds=0, poll_seconds=0.01, max_consecutive_spawn_errors=2)
    monkeypatch.setattr(guard, "snapshot", lambda: {
        "process_count": 10, "process_limit": None, "headroom": None, "snapshot_error": None,
    })
    with pytest.raises(ResourceUnavailable, match="consecutive_spawn_eagain"):
        guard.wait_ready("codex_cli_spawn", OSError(errno.EAGAIN, "again"))
        guard.wait_ready("codex_cli_spawn", OSError(errno.EAGAIN, "again"))


@pytest.mark.parametrize(
    "settings",
    [
        {"optimizer": {"enabled": "true", "runs": 200}},
        {"optimizer": {"enabled": True, "runs": "200"}},
        {"optimizer": {"enabled": True, "runs": 200}, "extra": "--allow-paths /"},
        {"viaIR": "true"},
        {"evmVersion": "cancun; rm -rf /"},
        {"evmVersion": "unknown-future-target"},
    ],
)
def test_compiler_settings_reject_wrong_types_unknown_keys_and_free_strings(settings):
    with pytest.raises(batch_runner.PlanError):
        batch_runner.normalize_compiler_settings(settings)


def test_plan_snapshot_records_normalized_compiler_settings_and_flags(tmp_path: Path):
    plan_path = _plan(tmp_path)
    plan = json.loads(plan_path.read_text())
    plan["entries"][0]["compiler_settings"] = {"optimizer": {"enabled": True, "runs": 1000}}
    plan_path.write_text(json.dumps(plan))
    _doc, _bundle_path, entries = batch_runner.load_plan(plan_path)
    assert entries[0]["compiler_settings"] == {"optimizer": {"enabled": True, "runs": 1000}}
    assert entries[0]["compiler_args"] == ["--optimize", "--optimize-runs", "1000"]

    plan["entries"][0]["compiler_settings"] = {"optimizer": {"enabled": True}}
    plan_path.write_text(json.dumps(plan))
    _doc, _bundle_path, entries = batch_runner.load_plan(plan_path)
    assert entries[0]["compiler_settings"] == {"optimizer": {"enabled": True}}
    assert entries[0]["compiler_args"] == ["--optimize"]

