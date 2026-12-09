#!/usr/bin/env python3
"""Prepare and run isolated gpt-6-luna/high Taint evidence tasks."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import Any

from common50 import (
    EXP_DIR,
    REPO_ROOT,
    canonical_bytes,
    load_json,
    parse_anchor,
    relative,
    repo_path,
    sha256_bytes,
    sha256_file,
    write_json,
)


DEFAULT_CONFIG = EXP_DIR / "config/smoke-run-v1.json"
LOCK = EXP_DIR / "results/.runner.lock"
LAUNCHER = EXP_DIR / "tools/codex_launcher.py"
MCP_SERVER = EXP_DIR / "tools/mcp_server.py"
QUERY_TOOL = EXP_DIR / "tools/query_evidence.py"

ALLOWED_TOOLS = {
    "list_sources", "read_source", "search_source", "get_frame", "expand_evidence",
    "trace_authorization_path", "inspect_state", "compare_authorization_routes", "resolve_boundary",
}
CODE_MODE_FEATURES = ["code_mode", "code_mode_host", "code_mode_only", "code_mode_only_strict_3p_tools"]
DISABLED = [
    "shell_tool", "unified_exec", "apps", "plugins", "hooks", "multi_agent", "multi_agent_v2",
    "browser_use", "browser_use_external", "browser_use_full_cdp_access", "computer_use",
    "in_app_browser", "in_app_chat", "in_app_local_automation", "image_generation", "memories",
    "external_agent_memory_import", "shell_snapshot", "tool_suggest", "workspace_dependencies", "goals",
    "skill_search", "view_image", "sleep_tool", "remote_plugin",
]
SAFE_ENV = {
    "PATH", "HOME", "CODEX_HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "LANG", "LC_ALL",
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "all_proxy",
    "no_proxy", "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE",
}


class RunnerError(RuntimeError):
    pass


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def toml(value: Any) -> str:
    return "{}" if value == {} else json.dumps(value, ensure_ascii=False)


def file_manifest(root: Path) -> list[dict[str, Any]]:
    values = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        values.append({
            "path": str(path.relative_to(root)),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
        })
    return values


def manifest_digest(values: list[dict[str, Any]]) -> str:
    return sha256_bytes(canonical_bytes(values))


def config_path(value: str | None) -> Path:
    if value is None:
        return DEFAULT_CONFIG
    path = repo_path(value)
    path.relative_to((EXP_DIR / "config").resolve())
    return path


def config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    value = load_json(path)
    if value.get("schema_version") != "taint-evidence-run-v1":
        raise RunnerError("unexpected run config schema")
    if value.get("status") != "frozen_before_first_model_turn":
        raise RunnerError("run config is not frozen")
    if value.get("model") != "gpt-6-luna" or value.get("reasoning_effort") != "high":
        raise RunnerError("model must remain gpt-6-luna / high")
    if value.get("concurrency") != 1 or value.get("automatic_semantic_retries") != 0:
        raise RunnerError("concurrency or retry policy changed")
    if set(value.get("allowed_tools", [])) != ALLOWED_TOOLS:
        raise RunnerError("tool allowlist changed")
    for binding in value["bindings"].values():
        path_value = repo_path(binding["path"])
        if sha256_file(path_value) != binding["sha256"]:
            raise RunnerError(f"frozen binding changed: {binding['path']}")
    rows = value["execution_order"]
    if len(rows) != value["planned_pipelines"] or len({row["pipeline_id"] for row in rows}) != len(rows):
        raise RunnerError("execution order cardinality changed")
    if sum(row["run_taint"] for row in rows) != value["planned_taint_tasks"]:
        raise RunnerError("Taint task cardinality changed")
    return value


def input_index(run_config: dict[str, Any]) -> dict[str, Any]:
    return load_json(repo_path(run_config["bindings"]["input_index"]["path"]))


def task_rows(index: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["task_id"]: row for row in index["tasks"]}


def request_root(run_config: dict[str, Any]) -> Path:
    return repo_path(run_config["requests_root"])


def result_root(run_config: dict[str, Any]) -> Path:
    return repo_path(run_config["results_root"])


def request_id(pipeline_id: str, retry_suffix: str | None = None) -> str:
    value = f"{pipeline_id}-taint"
    if retry_suffix:
        if retry_suffix != "preturn1":
            raise RunnerError("only preturn1 retry is allowed")
        value += "-preturn1"
    return value


def build_payload(row: dict[str, Any]) -> bytes:
    packet_path = repo_path(row["input"]["path"])
    if sha256_file(packet_path) != row["input"]["sha256"]:
        raise RunnerError("input packet changed")
    return (
        f"TASK_ID: {row['task_id']}\n\n"
        "Review this neutral authorization relation. Use the read-only evidence tools whenever a material fact "
        "is not already resolved by the baseline closure.\n\n"
        "BEGIN EVIDENCE TASK\n"
        f"{packet_path.read_text(encoding='utf-8')}"
        "END EVIDENCE TASK\n"
    ).encode()


def prepare_request(pipeline_id: str, run_config_path: Path = DEFAULT_CONFIG, retry_suffix: str | None = None) -> Path:
    run_config = config(run_config_path)
    execution = {row["pipeline_id"]: row for row in run_config["execution_order"]}
    if pipeline_id not in execution:
        raise RunnerError("pipeline is not frozen")
    execution_row = execution[pipeline_id]
    if not execution_row["run_taint"]:
        raise RunnerError("sink-filtered pipeline has no Taint request")
    row = task_rows(input_index(run_config))[execution_row["task_id"]]
    identity = request_id(pipeline_id, retry_suffix)
    requests = request_root(run_config)
    payload_path = requests / "payloads" / f"{request_id(pipeline_id)}.txt"
    payload = build_payload(row)
    if payload_path.exists() and payload_path.read_bytes() != payload:
        raise RunnerError("immutable payload differs")
    payload_path.parent.mkdir(parents=True, exist_ok=True)
    if not payload_path.exists():
        payload_path.write_bytes(payload)

    retry_of = None
    if retry_suffix:
        original_path = requests / f"{request_id(pipeline_id)}.json"
        if not original_path.is_file():
            raise RunnerError("transport retry requires original request")
        original = load_json(original_path)
        metadata_path = result_root(run_config) / original["request_id"] / "metadata.json"
        if not metadata_path.is_file():
            raise RunnerError("transport retry requires original metadata")
        metadata = load_json(metadata_path)
        if metadata.get("turn_started"):
            raise RunnerError("started model turns cannot be retried")
        retry_of = original["request_id"]

    request = {
        "schema_version": "taint-evidence-request-v1",
        "request_id": identity,
        "logical_attempt_id": pipeline_id,
        "retry_of": retry_of,
        "phase": run_config["phase"],
        "task_id": row["task_id"],
        "model": run_config["model"],
        "reasoning_effort": run_config["reasoning_effort"],
        "model_context_window": run_config["model_context_window"],
        "automatic_semantic_retries": 0,
        "payload": {"path": relative(payload_path), "sha256": sha256_bytes(payload), "bytes": len(payload)},
        "instructions": [run_config["bindings"]["common_prompt"], run_config["bindings"]["taint_prompt"]],
        "response_schema": run_config["bindings"]["output_schema"],
        "allowed_tools": sorted(ALLOWED_TOOLS),
        "project": row["project"],
        "source_line_counts": {item["id"]: item["line_count"] for item in row["project"]["sources"]},
        "run_config": {"path": relative(run_config_path), "sha256": sha256_file(run_config_path)},
    }
    path = requests / f"{identity}.json"
    immutable = result_root(run_config).exists() and any(result_root(run_config).iterdir())
    write_json(path, request, immutable=immutable)
    return path


def prepare_all(run_config_path: Path = DEFAULT_CONFIG) -> list[Path]:
    run_config = config(run_config_path)
    return [
        prepare_request(row["pipeline_id"], run_config_path)
        for row in run_config["execution_order"]
        if row["run_taint"]
    ]


def combined_instructions(request: dict[str, Any]) -> bytes:
    values = []
    for binding in request["instructions"]:
        path = repo_path(binding["path"])
        if sha256_file(path) != binding["sha256"]:
            raise RunnerError("instruction binding changed")
        values.append(path.read_text(encoding="utf-8").strip())
    return ("\n\n".join(values) + "\n").encode()


def materialize_workspace(request: dict[str, Any], work: Path) -> list[dict[str, Any]]:
    (work / "instructions.md").write_bytes(combined_instructions(request))
    schema = repo_path(request["response_schema"]["path"])
    if sha256_file(schema) != request["response_schema"]["sha256"]:
        raise RunnerError("output schema changed")
    (work / "response.schema.json").write_bytes(schema.read_bytes())
    project = request["project"]
    root = repo_path(project["root"])
    expected = [project["ir"], project["evidence_index"], project["source_map"]]
    expected.extend({
        "path": relative(root / "sources" / f"{item['id']}.sol"),
        "sha256": item["sha256"],
    } for item in project["sources"])
    for item in expected:
        source = repo_path(item["path"])
        if sha256_file(source) != item["sha256"]:
            raise RunnerError(f"project artifact changed: {item['path']}")
        destination = work / source.relative_to(root)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    return file_manifest(work)


def parse_events(path: Path, metadata: dict[str, Any]) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            metadata["errors"].append("malformed_event")
            continue
        kind = event.get("type")
        if kind == "turn.started":
            metadata["turn_started"] = True
        elif kind == "turn.completed":
            metadata["turn_completed"] = True
            metadata["usage"] = event.get("usage", {})
        elif kind in {"turn.failed", "error"}:
            metadata["errors"].append(event)
        item = event.get("item", {})
        if not isinstance(item, dict):
            continue
        if item.get("type") == "error":
            metadata["item_errors"].append(item)
        elif item.get("type") not in {None, "agent_message", "reasoning"}:
            metadata["tool_events"].append(item)


def load_audits(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    values = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    if [item["call_index"] for item in values] != list(range(1, len(values) + 1)):
        raise RunnerError("tool audit sequence is not contiguous")
    if any(item["tool"] not in ALLOWED_TOOLS for item in values):
        raise RunnerError("tool outside evidence allowlist")
    return values


def _intervals_from_packet(request: dict[str, Any]) -> dict[str, list[tuple[int, int]]]:
    packet = load_json(repo_path(task_rows(input_index(config(repo_path(request["run_config"]["path"]))))[request["task_id"]]["input"]["path"]))
    values: dict[str, list[tuple[int, int]]] = {}
    windows = packet["focused_relation"]["source_windows"] + packet["baseline_evidence_closure"]["source_windows"]
    for window in windows:
        values.setdefault(window["source_id"], []).append((window["start"], window["end"]))
    return values


def _ref_allowed(ref: str, line_counts: dict[str, int], intervals: dict[str, list[tuple[int, int]]]) -> bool:
    source_id, start, end = parse_anchor(ref)
    if source_id not in line_counts or end > line_counts[source_id]:
        return False
    return any(left <= start and right >= end for left, right in intervals.get(source_id, []))


def validate_output(request: dict[str, Any], parsed: dict[str, Any], audits: list[dict[str, Any]]) -> None:
    if parsed.get("schema_version") != "taint-evidence-output-v2" or parsed.get("task_id") != request["task_id"]:
        raise RunnerError("output schema or task identity mismatch")
    final = parsed.get("final_verdict")
    mechanism = parsed.get("mechanism_verdict")
    direction = parsed.get("direction")
    findings = parsed.get("findings")
    if final == "vulnerability_supported":
        if mechanism != "supported" or direction not in {"escape", "blocked"} or not findings:
            raise RunnerError("positive verdict lacks supported mechanism, direction, or finding")
    elif findings:
        raise RunnerError("non-positive verdict must not emit findings")
    if final == "no_vulnerability_supported" and (mechanism != "refuted" or direction != "none"):
        raise RunnerError("negative verdict must refute the mechanism with direction none")

    query_ids = {item["query_id"] for item in audits if not item["is_error"]}
    query_intervals: dict[str, list[tuple[int, int]]] = {}
    for audit in audits:
        if audit["is_error"]:
            continue
        for ref in audit.get("source_refs", []):
            source_id, start, end = parse_anchor(ref)
            query_intervals.setdefault(source_id, []).append((start, end))
    visible_intervals = _intervals_from_packet(request)
    for source_id, ranges in query_intervals.items():
        visible_intervals.setdefault(source_id, []).extend(ranges)

    obligations = parsed.get("evidence_obligations")
    if not isinstance(obligations, list):
        raise RunnerError("evidence obligations must be an array")
    unresolved_material = []
    obligation_ids: set[str] = set()
    for obligation in obligations:
        if obligation["obligation_id"] in obligation_ids:
            raise RunnerError("duplicate obligation id")
        obligation_ids.add(obligation["obligation_id"])
        if not set(obligation["query_ids"]).issubset(query_ids):
            raise RunnerError("obligation cites missing or failed query")
        if obligation["status"] in {"ambiguous", "unavailable"}:
            if obligation["evidence_ceiling"] == "source_confirmable":
                raise RunnerError("unresolved obligation has source-confirmable ceiling")
            if obligation["materiality"] == "material":
                unresolved_material.append(obligation)
        for ref in obligation["source_refs"]:
            if not _ref_allowed(ref, request["source_line_counts"], visible_intervals):
                raise RunnerError(f"obligation citation was not supplied: {ref}")
    if final == "insufficient_evidence":
        if not unresolved_material:
            raise RunnerError("insufficient verdict lacks material unresolved obligation")
        if any(not item["query_ids"] for item in unresolved_material):
            raise RunnerError("material unresolved obligation was not queried")
        if parsed["overall_evidence_ceiling"] == "source_confirmable":
            raise RunnerError("insufficient verdict has source-confirmable overall ceiling")

    packet = load_json(repo_path(task_rows(input_index(config(repo_path(request["run_config"]["path"]))))[request["task_id"]]["input"]["path"]))
    known_sinks = {item["sink_id"] for item in packet["frozen_sink_output"].get("sinks", [])}
    for finding in findings:
        if not set(finding["sink_ids"]).issubset(known_sinks):
            raise RunnerError("finding cites unknown Sink identity")
        refs = list(finding["source_refs"])
        refs.extend(item["source_ref"] for item in finding["call_path"])
        refs.extend(item["source_ref"] for item in finding["guards"])
        for ref in refs:
            if not _ref_allowed(ref, request["source_line_counts"], visible_intervals):
                raise RunnerError(f"finding citation was not supplied: {ref}")


@contextmanager
def exclusive_slot():
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RunnerError("another experiment-50 model task is running") from exc
        yield


def run_request(path: Path, run_config_path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    run_config = config(run_config_path)
    request = load_json(path)
    if request["run_config"] != {"path": relative(run_config_path), "sha256": sha256_file(run_config_path)}:
        raise RunnerError("request belongs to another run config")
    destination = result_root(run_config) / request["request_id"]
    destination.mkdir(parents=True, exist_ok=True)
    metadata_path = destination / "metadata.json"
    request_hash = sha256_file(path)
    if metadata_path.exists():
        prior = load_json(metadata_path)
        if prior.get("request_sha256") != request_hash:
            raise RunnerError("existing result belongs to another request")
        return prior
    if sum(1 for _ in result_root(run_config).glob("*/metadata.json")) >= run_config["max_cli_tasks"]:
        raise RunnerError("CLI task bound exhausted")

    env = {key: value for key, value in os.environ.items() if key in SAFE_ENV}
    launcher = [sys.executable, str(LAUNCHER)]
    version = subprocess.run([*launcher, "--version"], env=env, capture_output=True, text=True)
    login = subprocess.run([*launcher, "login", "status"], env=env, capture_output=True, text=True)
    if version.returncode or login.returncode or "Logged in using ChatGPT" not in login.stdout + login.stderr:
        raise RunnerError("working ChatGPT subscription login required")
    payload_path = repo_path(request["payload"]["path"])
    if sha256_file(payload_path) != request["payload"]["sha256"] or payload_path.stat().st_size != request["payload"]["bytes"]:
        raise RunnerError("payload changed")

    metadata = {
        "schema_version": "taint-evidence-attempt-v1",
        "status": "starting",
        "request_id": request["request_id"],
        "logical_attempt_id": request["logical_attempt_id"],
        "retry_of": request.get("retry_of"),
        "phase": request["phase"],
        "task_id": request["task_id"],
        "request_path": relative(path),
        "request_sha256": request_hash,
        "model": request["model"],
        "reasoning_effort": request["reasoning_effort"],
        "started_at": utc(),
        "timeout_seconds": run_config["timeout_seconds"],
        "automatic_semantic_retries": 0,
        "allowed_tools": sorted(ALLOWED_TOOLS),
        "tool_events": [],
        "item_errors": [],
        "errors": [],
        "turn_started": False,
        "turn_completed": False,
        "cli_version": version.stdout.strip(),
    }
    write_json(metadata_path, metadata)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="ac50-taint-") as temp_name:
        work = Path(temp_name)
        try:
            visible = materialize_workspace(request, work)
            write_json(destination / "workspace-manifest.json", {
                "schema_version": "taint-evidence-workspace-v1",
                "task_id": request["task_id"],
                "files": visible,
                "sha256": manifest_digest(visible),
            })
            final_file = work / "response.txt"
            audit_file = work / "tool-audit.jsonl"
            query_results = work / "query-results"
            command = [
                *launcher, "exec", "--strict-config", "--ignore-user-config", "--ignore-rules",
                "--skip-git-repo-check", "--ephemeral", "--sandbox", "read-only", "--json", "--color", "never",
                "--model", request["model"], "--cd", str(work), "--output-schema", str(work / "response.schema.json"),
                "--output-last-message", str(final_file),
            ]
            settings = [
                ("model_reasoning_effort", request["reasoning_effort"]),
                ("forced_login_method", "chatgpt"),
                ("model_provider", "openai"),
                ("model_context_window", request["model_context_window"]),
                ("approval_policy", "never"),
                ("web_search", "disabled"),
                ("project_doc_max_bytes", 0),
                ("model_instructions_file", str(work / "instructions.md")),
                ("developer_instructions", ""),
                ("check_for_update_on_startup", False),
                ("suppress_unstable_features_warning", True),
                ("mcp_servers.evidence.command", sys.executable),
                ("mcp_servers.evidence.args", [
                    str(MCP_SERVER), "--workspace", str(work), "--audit-log", str(audit_file),
                    "--result-dir", str(query_results), "--query-tool", str(QUERY_TOOL),
                ]),
                ("mcp_servers.evidence.enabled", True),
                ("mcp_servers.evidence.startup_timeout_sec", run_config["mcp_startup_timeout_seconds"]),
                ("mcp_servers.evidence.tool_timeout_sec", run_config["mcp_tool_timeout_seconds"]),
            ]
            for key, value in settings:
                command.extend(["-c", f"{key}={toml(value)}"])
            for feature in DISABLED:
                command.extend(["--disable", feature])
            for feature in ["skip_host_skill_discovery", "omit_skill_descriptions", *CODE_MODE_FEATURES]:
                command.extend(["--enable", feature])
            command.append("-")
            metadata["cli_arguments"] = [item.replace(temp_name, "<isolated-temp-dir>") for item in command[2:]]
            events_path = destination / "events.jsonl"
            stderr_path = destination / "stderr.log"
            with events_path.open("x", encoding="utf-8") as events, stderr_path.open("x", encoding="utf-8") as stderr:
                child = subprocess.Popen(
                    command,
                    stdin=subprocess.PIPE,
                    stdout=events,
                    stderr=stderr,
                    env=env,
                    cwd=work,
                    text=True,
                    start_new_session=True,
                )
                metadata.update(status="running", child_pid=child.pid)
                write_json(metadata_path, metadata)
                try:
                    child.communicate(payload_path.read_text(encoding="utf-8"), timeout=run_config["timeout_seconds"])
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGTERM)
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait()
                    metadata["errors"].append("request_timeout")
                metadata["exit_code"] = child.returncode
            parse_events(events_path, metadata)
            if audit_file.exists():
                shutil.copyfile(audit_file, destination / "tool-audit.jsonl")
            audits = load_audits(destination / "tool-audit.jsonl")
            if query_results.exists():
                shutil.copytree(query_results, destination / "query-results")
            metadata["tool_audit_count"] = len(audits)
            metadata["tool_error_count"] = sum(item["is_error"] for item in audits)
            metadata["tool_result_bytes"] = sum(item["result_bytes"] for item in audits)
            fatal_markers = ("Code Mode is unavailable", "code-mode host is disabled", "MCP server failed", "failed to start MCP")
            fatal = [str(item.get("message", "")) for item in metadata["item_errors"] if any(marker in str(item.get("message", "")) for marker in fatal_markers)]
            if fatal or metadata["tool_error_count"]:
                raise RunnerError("Code Mode or evidence tool interface failed")
            output = final_file.read_text(encoding="utf-8") if final_file.exists() else ""
            if output:
                (destination / "output.txt").write_text(output, encoding="utf-8")
                metadata["output_sha256"] = sha256_bytes(output.encode())
            if metadata.get("exit_code") or metadata["errors"] or not metadata["turn_started"] or not metadata["turn_completed"] or not output:
                raise RunnerError("execution, isolation, or output completeness failed")
            parsed = json.loads(output)
            validate_output(request, parsed, audits)
            write_json(destination / "parsed.json", parsed)
            metadata["finding_count"] = len(parsed["findings"])
            metadata["model_verdict"] = parsed["final_verdict"]
            metadata["mechanism_verdict"] = parsed["mechanism_verdict"]
            metadata["direction"] = parsed["direction"]
            metadata["evidence_ceiling"] = parsed["overall_evidence_ceiling"]
            metadata["status"] = "ok"
        except Exception as exc:
            metadata["status"] = "failed"
            metadata["errors"].append(str(exc))
        finally:
            metadata["completed_at"] = utc()
            metadata["latency_seconds"] = round(time.monotonic() - started, 3)
            write_json(metadata_path, metadata)
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare-all")
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--pipeline-id", required=True)
    prepare.add_argument("--retry-suffix")
    run = commands.add_parser("run")
    run.add_argument("request")
    commands.add_parser("run-all")
    args = parser.parse_args()
    run_config_path = config_path(args.config)
    if args.command == "prepare-all":
        for path in prepare_all(run_config_path):
            print(relative(path))
        return 0
    if args.command == "prepare":
        print(relative(prepare_request(args.pipeline_id, run_config_path, args.retry_suffix)))
        return 0
    if args.command == "run":
        with exclusive_slot():
            metadata = run_request(repo_path(args.request), run_config_path)
        print(json.dumps(metadata, ensure_ascii=False, indent=2))
        return 0 if metadata["status"] == "ok" else 1
    failures = 0
    for path in prepare_all(run_config_path):
        with exclusive_slot():
            metadata = run_request(path, run_config_path)
        print(json.dumps({
            "logical_attempt_id": metadata["logical_attempt_id"],
            "status": metadata["status"],
            "verdict": metadata.get("model_verdict"),
            "mechanism": metadata.get("mechanism_verdict"),
            "direction": metadata.get("direction"),
            "tool_calls": metadata.get("tool_audit_count"),
            "usage": metadata.get("usage"),
            "errors": metadata["errors"],
        }, ensure_ascii=False), flush=True)
        failures += metadata["status"] != "ok"
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

