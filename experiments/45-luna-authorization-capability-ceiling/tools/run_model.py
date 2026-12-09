#!/usr/bin/env python3
"""Prepare and execute isolated Luna capability-ceiling tasks."""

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

from common45 import (
    EXP_DIR,
    REPO_ROOT,
    file_manifest,
    load_json,
    manifest_digest,
    parse_anchor,
    relative,
    repo_path,
    sha256_bytes,
    sha256_file,
    write_json,
)


DEFAULT_CONFIG = EXP_DIR / "config/smoke-run-v1.json"
LOCK = EXP_DIR / "results/.runner.lock"
CODEX = Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex")
MCP_SERVER = EXP_DIR / "tools/mcp_server.py"
QUERY_TOOL = EXP_DIR / "tools/query_ir.py"

DISABLED = [
    "shell_tool", "unified_exec", "apps", "plugins", "hooks", "multi_agent", "multi_agent_v2",
    "browser_use", "browser_use_external", "browser_use_full_cdp_access", "computer_use",
    "in_app_browser", "in_app_chat", "in_app_local_automation", "image_generation", "memories",
    "external_agent_memory_import", "shell_snapshot", "code_mode", "code_mode_host", "tool_suggest",
    "workspace_dependencies", "goals", "skill_search", "view_image", "sleep_tool", "remote_plugin",
]
SAFE_ENV = {
    "PATH", "HOME", "CODEX_HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "LANG", "LC_ALL",
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "all_proxy",
    "no_proxy", "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE",
}
SOURCE_TOOLS = {"list_sources", "search_source", "read_source"}
IR_TOOLS = {
    "ir_overview", "ir_entries", "ir_frames", "ir_frame", "ir_search", "ir_callers", "ir_callees",
    "ir_expand", "ir_trace", "ir_state", "ir_modifiers", "ir_compare",
}


class RunnerError(RuntimeError):
    pass


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def config_path(value: str | None) -> Path:
    if value is None:
        return DEFAULT_CONFIG
    path = repo_path(value)
    path.relative_to((EXP_DIR / "config").resolve())
    return path


def _validate_binding(binding: dict[str, Any]) -> None:
    path = repo_path(binding["path"])
    if sha256_file(path) != binding["sha256"]:
        raise RunnerError(f"frozen binding changed: {binding['path']}")


def config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    value = load_json(path)
    if value["status"] != "frozen_before_first_smoke_turn":
        raise RunnerError("run config is not frozen for smoke")
    if value["model"] != "gpt-6-luna" or value["reasoning_effort"] != "high":
        raise RunnerError("model must remain gpt-6-luna / high")
    if value["concurrency"] != 1 or value["automatic_semantic_retries"] != 0:
        raise RunnerError("isolation or retry policy changed")
    if value["planned_main_tasks"] != 9 or value["max_cli_tasks"] != 18:
        raise RunnerError("smoke task cardinality changed")
    for binding in value["bindings"].values():
        _validate_binding(binding)
    rows = value["execution_order"]
    if len(rows) != 9 or len({row["attempt_id"] for row in rows}) != 9:
        raise RunnerError("smoke order must contain nine unique attempts")
    coverage = {(row["case_id"], row["arm"]) for row in rows}
    expected = {(case_id, arm) for case_id in value["development_cases"] for arm in ("J", "S", "H")}
    if coverage != expected:
        raise RunnerError("smoke order does not cover the 3x3 matrix")
    if set(value["allowed_tools"]["J"]):
        raise RunnerError("judgment arm must have no tools")
    if set(value["allowed_tools"]["S"]) != SOURCE_TOOLS:
        raise RunnerError("source-only tool policy changed")
    if set(value["allowed_tools"]["H"]) != SOURCE_TOOLS | IR_TOOLS:
        raise RunnerError("hybrid tool policy changed")
    return value


def input_index(run_config: dict[str, Any]) -> dict[str, Any]:
    return load_json(repo_path(run_config["bindings"]["input_index"]["path"]))


def project_rows(index: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["project_id"]: row for row in index["projects"]}


def judgment_rows(index: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["task_id"]: row for row in index["judgment_tasks"]}


def project_root(row: dict[str, Any]) -> Path:
    return repo_path(row["prepared_ir"]["path"]).parents[1]


def project_view(row: dict[str, Any], arm: str) -> dict[str, Any]:
    if arm not in {"S", "H"}:
        raise RunnerError("project view only applies to S/H")
    root = project_root(row)
    paths = [Path("PROJECT.md"), Path("source-map.json")]
    paths.extend(sorted(path.relative_to(root) for path in (root / "sources").glob("*.sol")))
    if arm == "H":
        paths.append(Path("ir/authorization-ir-v4.json"))
    files = file_manifest(root, paths)
    return {
        "root": relative(root),
        "files": files,
        "file_count": len(files),
        "sha256": manifest_digest(files),
    }


def source_line_counts_for_project(row: dict[str, Any]) -> dict[str, int]:
    return {source["id"]: source["line_count"] for source in row["sources"]}


def build_payload(row: dict[str, Any], index: dict[str, Any]) -> bytes:
    arm = row["arm"]
    task_id = row["task_id"]
    if arm == "J":
        judgment = judgment_rows(index)[task_id]
        packet_path = repo_path(judgment["input"]["path"])
        if sha256_file(packet_path) != judgment["input"]["sha256"]:
            raise RunnerError("judgment packet changed")
        packet = packet_path.read_text(encoding="utf-8")
        return (
            f"TASK_ID: {task_id}\n\n"
            "Review the following neutral evidence packet. Selection does not imply a vulnerability.\n\n"
            "BEGIN EVIDENCE PACKET\n"
            f"{packet}"
            "END EVIDENCE PACKET\n"
        ).encode()
    project = project_rows(index)[task_id]
    inventory = (project_root(project) / "PROJECT.md").read_text(encoding="utf-8")
    ability = "read-only source navigation" if arm == "S" else "read-only source navigation and typed Authorization IR queries"
    return (
        f"TASK_ID: {task_id}\n\n"
        f"Audit the isolated project using {ability}. No target function or known finding is supplied.\n\n"
        "BEGIN PROJECT INVENTORY\n"
        f"{inventory}"
        "END PROJECT INVENTORY\n"
    ).encode()


def request_id(attempt_id: str, retry_suffix: str | None = None) -> str:
    value = f"smoke-v1-{attempt_id}"
    if retry_suffix:
        if not retry_suffix.replace("-", "").isalnum():
            raise RunnerError("retry suffix must be alphanumeric or hyphenated")
        value += f"-{retry_suffix}"
    return value


def result_root(run_config: dict[str, Any]) -> Path:
    return repo_path(run_config["results_root"])


def request_root(run_config: dict[str, Any]) -> Path:
    return repo_path(run_config["requests_root"])


def prepare_request(
    attempt_id: str,
    run_config_path: Path = DEFAULT_CONFIG,
    retry_suffix: str | None = None,
) -> Path:
    run_config = config(run_config_path)
    rows = {row["attempt_id"]: row for row in run_config["execution_order"]}
    row = rows.get(attempt_id)
    if row is None:
        raise RunnerError(f"attempt is not frozen: {attempt_id}")
    index = input_index(run_config)
    identity = request_id(attempt_id, retry_suffix)
    requests = request_root(run_config)
    payload_path = requests / "payloads" / f"{request_id(attempt_id)}.txt"
    payload = build_payload(row, index)
    if payload_path.exists() and payload_path.read_bytes() != payload:
        raise RunnerError("immutable payload differs")
    payload_path.parent.mkdir(parents=True, exist_ok=True)
    if not payload_path.exists():
        payload_path.write_bytes(payload)

    retry_of = None
    if retry_suffix:
        original_path = requests / f"{request_id(attempt_id)}.json"
        if not original_path.exists():
            raise RunnerError("transport retry requires an original request")
        original = load_json(original_path)
        metadata_path = result_root(run_config) / original["request_id"] / "metadata.json"
        if not metadata_path.exists():
            raise RunnerError("transport retry requires original metadata")
        metadata = load_json(metadata_path)
        if metadata.get("turn_started"):
            raise RunnerError("a started model turn cannot be retried")
        if retry_suffix != "preturn1":
            raise RunnerError("only one pre-turn retry is allowed")
        retry_of = original["request_id"]

    arm = row["arm"]
    task_id = row["task_id"]
    prompts = run_config["arm_prompts"][arm]
    request: dict[str, Any] = {
        "schema_version": "luna-authorization-capability-request-v1",
        "request_id": identity,
        "logical_attempt_id": attempt_id,
        "retry_of": retry_of,
        "phase": "smoke",
        "arm": arm,
        "case_id": row["case_id"],
        "task_id": task_id,
        "replication": row["replication"],
        "model": run_config["model"],
        "reasoning_effort": run_config["reasoning_effort"],
        "model_context_window": run_config["model_context_window"],
        "automatic_semantic_retries": 0,
        "payload": {
            "path": relative(payload_path),
            "sha256": sha256_bytes(payload),
            "bytes": len(payload),
        },
        "instructions": [
            run_config["bindings"]["common_prompt"],
            run_config["bindings"][prompts],
        ],
        "response_schema": run_config["bindings"]["output_schema"],
        "allowed_tools": run_config["allowed_tools"][arm],
        "run_config": {
            "path": relative(run_config_path),
            "sha256": sha256_file(run_config_path),
        },
    }
    if arm == "J":
        judgment = judgment_rows(index)[task_id]
        packet = repo_path(judgment["input"]["path"])
        request["judgment_packet"] = {
            "path": judgment["input"]["path"],
            "sha256": judgment["input"]["sha256"],
            "bytes": packet.stat().st_size,
        }
        value = load_json(packet)
        request["source_line_counts"] = {item["id"]: item["line_count"] for item in value["sources"]}
    else:
        project = project_rows(index)[task_id]
        request["project_view"] = project_view(project, arm)
        request["source_line_counts"] = source_line_counts_for_project(project)
    path = requests / f"{identity}.json"
    immutable = result_root(run_config).exists() and any(result_root(run_config).iterdir())
    write_json(path, request, immutable=immutable)
    return path


def prepare_all(run_config_path: Path = DEFAULT_CONFIG) -> list[Path]:
    run_config = config(run_config_path)
    return [prepare_request(row["attempt_id"], run_config_path) for row in run_config["execution_order"]]


def combined_instructions(request: dict[str, Any]) -> bytes:
    parts = []
    for binding in request["instructions"]:
        path = repo_path(binding["path"])
        if sha256_file(path) != binding["sha256"]:
            raise RunnerError(f"instruction changed: {binding['path']}")
        parts.append(path.read_text(encoding="utf-8").strip())
    return ("\n\n".join(parts) + "\n").encode()


def materialize_workspace(request: dict[str, Any], work: Path) -> list[dict[str, Any]]:
    instructions = work / "instructions.md"
    schema = work / "response.schema.json"
    instructions.write_bytes(combined_instructions(request))
    schema_binding = request["response_schema"]
    schema_source = repo_path(schema_binding["path"])
    if sha256_file(schema_source) != schema_binding["sha256"]:
        raise RunnerError("response schema changed")
    schema.write_bytes(schema_source.read_bytes())
    if request["arm"] in {"S", "H"}:
        view = request["project_view"]
        root = repo_path(view["root"])
        if manifest_digest(file_manifest(root, [Path(item["path"]) for item in view["files"]])) != view["sha256"]:
            raise RunnerError("project view changed")
        for item in view["files"]:
            source = root / item["path"]
            if sha256_file(source) != item["sha256"] or source.stat().st_size != item["bytes"]:
                raise RunnerError(f"project view file changed: {item['path']}")
            destination = work / item["path"]
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
    return file_manifest(work)


def validate_output(request: dict[str, Any], parsed: dict[str, Any]) -> None:
    if parsed.get("schema_version") != "luna-authorization-capability-output-v1":
        raise RunnerError("unexpected output schema")
    if parsed.get("task_id") != request["task_id"]:
        raise RunnerError("output task identity mismatch")
    verdict = parsed.get("verdict")
    findings = parsed.get("findings")
    if verdict not in {"vulnerability_supported", "no_vulnerability_supported", "insufficient_evidence"}:
        raise RunnerError("invalid verdict")
    if not isinstance(findings, list):
        raise RunnerError("findings must be an array")
    if (verdict == "vulnerability_supported") != bool(findings):
        raise RunnerError("verdict and finding cardinality disagree")
    if not isinstance(parsed.get("review_summary"), str) or not parsed["review_summary"].strip():
        raise RunnerError("review summary is empty")
    if not isinstance(parsed.get("unresolved_evidence"), list):
        raise RunnerError("unresolved evidence must be an array")
    line_counts = request["source_line_counts"]
    titles: set[str] = set()
    required_strings = (
        "title", "protected_object", "effect", "observed_authorization", "required_authorization",
        "violation", "benign_boundary",
    )
    required_lists = ("entrypoints", "call_path", "principals", "preconditions", "source_refs")
    for finding in findings:
        if not isinstance(finding, dict):
            raise RunnerError("finding is not an object")
        for field in required_strings:
            if not isinstance(finding.get(field), str) or not finding[field].strip():
                raise RunnerError(f"finding has empty {field}")
        if finding["title"] in titles:
            raise RunnerError("duplicate finding title")
        titles.add(finding["title"])
        for field in required_lists:
            if not isinstance(finding.get(field), list):
                raise RunnerError(f"finding has invalid {field}")
        if not finding["entrypoints"] or not finding["principals"] or not finding["source_refs"]:
            raise RunnerError("finding lacks entrypoint, principal, or source evidence")
        for ref in finding["source_refs"]:
            source_id, _, end = parse_anchor(ref)
            if source_id not in line_counts or end > line_counts[source_id]:
                raise RunnerError(f"citation outside registered input: {ref}")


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


def load_tool_audit(path: Path, allowed: set[str]) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    values = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        item = json.loads(line)
        if item.get("tool") not in allowed:
            raise RunnerError(f"tool outside arm policy: {item.get('tool')}")
        values.append(item)
    if [item["call_index"] for item in values] != list(range(1, len(values) + 1)):
        raise RunnerError("tool audit call sequence is not contiguous")
    return values


@contextmanager
def exclusive_slot():
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RunnerError("another experiment 45 model task is running") from exc
        yield


def toml(value: Any) -> str:
    return "{}" if value == {} else json.dumps(value, ensure_ascii=False)


def run_request(path: Path, run_config_path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    run_config = config(run_config_path)
    request = load_json(path)
    if request["run_config"]["path"] != relative(run_config_path) or request["run_config"]["sha256"] != sha256_file(run_config_path):
        raise RunnerError("request belongs to another run config")
    if request["phase"] != "smoke" or request["automatic_semantic_retries"] != 0:
        raise RunnerError("request phase or retry policy changed")
    destination = result_root(run_config) / request["request_id"]
    destination.mkdir(parents=True, exist_ok=True)
    metadata_path = destination / "metadata.json"
    request_hash = sha256_file(path)
    if metadata_path.exists():
        prior = load_json(metadata_path)
        if prior.get("request_sha256") != request_hash:
            raise RunnerError("existing attempt belongs to another request")
        return prior
    if sum(1 for _ in result_root(run_config).glob("*/metadata.json")) >= run_config["max_cli_tasks"]:
        raise RunnerError("CLI task bound exhausted")
    if not CODEX.is_file():
        raise RunnerError("Codex CLI not found")
    payload_path = repo_path(request["payload"]["path"])
    if sha256_file(payload_path) != request["payload"]["sha256"] or payload_path.stat().st_size != request["payload"]["bytes"]:
        raise RunnerError("request payload changed")

    env = {key: value for key, value in os.environ.items() if key in SAFE_ENV}
    version = subprocess.run([str(CODEX), "--version"], env=env, capture_output=True, text=True)
    login = subprocess.run([str(CODEX), "login", "status"], env=env, capture_output=True, text=True)
    if version.returncode or login.returncode or "Logged in using ChatGPT" not in login.stdout + login.stderr:
        raise RunnerError("working ChatGPT subscription login required")

    metadata: dict[str, Any] = {
        "schema_version": "luna-authorization-capability-attempt-v1",
        "status": "starting",
        "request_id": request["request_id"],
        "logical_attempt_id": request["logical_attempt_id"],
        "retry_of": request.get("retry_of"),
        "phase": request["phase"],
        "arm": request["arm"],
        "task_id": request["task_id"],
        "request_path": relative(path),
        "request_sha256": request_hash,
        "model": request["model"],
        "reasoning_effort": request["reasoning_effort"],
        "started_at": utc(),
        "timeout_seconds": run_config["timeout_seconds"],
        "automatic_semantic_retries": 0,
        "allowed_tools": request["allowed_tools"],
        "tools_disabled": DISABLED,
        "tool_events": [],
        "item_errors": [],
        "errors": [],
        "turn_started": False,
        "turn_completed": False,
        "cli_version": version.stdout.strip(),
    }
    write_json(metadata_path, metadata)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix=f"ac45-{request['arm'].lower()}-") as temp_name:
        work = Path(temp_name)
        try:
            visible = materialize_workspace(request, work)
            workspace_manifest = {
                "schema_version": "luna-authorization-capability-workspace-v1",
                "arm": request["arm"],
                "task_id": request["task_id"],
                "files": visible,
                "sha256": manifest_digest(visible),
            }
            write_json(destination / "workspace-manifest.json", workspace_manifest)
            final_file = work / "response.txt"
            audit_file = work / "tool-audit.jsonl"
            command = [
                str(CODEX), "exec", "--strict-config", "--ignore-user-config", "--ignore-rules",
                "--skip-git-repo-check", "--ephemeral", "--sandbox", "read-only", "--json", "--color", "never",
                "--model", request["model"], "--cd", str(work), "--output-schema", str(work / "response.schema.json"),
                "--output-last-message", str(final_file),
            ]
            settings: list[tuple[str, Any]] = [
                ("model_reasoning_effort", request["reasoning_effort"]),
                ("forced_login_method", "chatgpt"),
                ("model_provider", "openai"),
                ("model_context_window", request["model_context_window"]),
                ("approval_policy", "never"),
                ("web_search", "disabled"),
                ("project_doc_max_bytes", 0),
                ("skills.max_context_tokens", 1),
                ("model_instructions_file", str(work / "instructions.md")),
                ("developer_instructions", ""),
                ("check_for_update_on_startup", False),
            ]
            if request["arm"] == "J":
                settings.append(("mcp_servers", {}))
            else:
                mcp_args = [
                    str(MCP_SERVER), "--workspace", str(work), "--arm", request["arm"],
                    "--audit-log", str(audit_file), "--query-tool", str(QUERY_TOOL),
                ]
                settings.extend([
                    ("mcp_servers.authz.command", sys.executable),
                    ("mcp_servers.authz.args", mcp_args),
                    ("mcp_servers.authz.enabled", True),
                    ("mcp_servers.authz.startup_timeout_sec", run_config["mcp_startup_timeout_seconds"]),
                    ("mcp_servers.authz.tool_timeout_sec", run_config["mcp_tool_timeout_seconds"]),
                ])
            for key, value in settings:
                command.extend(["-c", f"{key}={toml(value)}"])
            for feature in DISABLED:
                command.extend(["--disable", feature])
            command.extend(["--enable", "skip_host_skill_discovery", "-"])
            metadata["cli_arguments"] = [item.replace(temp_name, "<isolated-temp-dir>") for item in command[1:]]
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
            audit_raw = audit_file.read_bytes() if audit_file.exists() else b""
            (destination / "tool-audit.jsonl").write_bytes(audit_raw)
            audits = load_tool_audit(destination / "tool-audit.jsonl", set(request["allowed_tools"]))
            metadata["tool_audit_count"] = len(audits)
            metadata["source_tool_calls"] = sum(item["tool"] in SOURCE_TOOLS for item in audits)
            metadata["ir_tool_calls"] = sum(item["tool"] in IR_TOOLS for item in audits)
            metadata["tool_error_count"] = sum(bool(item["is_error"]) for item in audits)
            if request["arm"] == "J" and (metadata["tool_events"] or audits):
                raise RunnerError("judgment arm used a tool")
            output = final_file.read_text(encoding="utf-8") if final_file.exists() else ""
            if output:
                (destination / "output.txt").write_text(output, encoding="utf-8")
                metadata["output_sha256"] = sha256_bytes(output.encode())
            if metadata.get("exit_code") or metadata["errors"] or not metadata["turn_started"] or not metadata["turn_completed"] or not output:
                raise RunnerError("execution, isolation, or output completeness failed")
            parsed = json.loads(output)
            validate_output(request, parsed)
            write_json(destination / "parsed.json", parsed)
            metadata["finding_count"] = len(parsed["findings"])
            metadata["model_verdict"] = parsed["verdict"]
            metadata["usage_missing"] = not bool(metadata.get("usage"))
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
    parser.add_argument("--config", dest="config_value")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare-all")
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--attempt-id", required=True)
    prepare.add_argument("--retry-suffix")
    run = sub.add_parser("run")
    run.add_argument("request")
    sub.add_parser("run-all")
    args = parser.parse_args()
    run_config_path = config_path(args.config_value)
    if args.command == "prepare-all":
        for path in prepare_all(run_config_path):
            print(relative(path))
        return 0
    if args.command == "prepare":
        print(relative(prepare_request(args.attempt_id, run_config_path, args.retry_suffix)))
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
            "arm": metadata["arm"],
            "status": metadata["status"],
            "verdict": metadata.get("model_verdict"),
            "findings": metadata.get("finding_count"),
            "source_tool_calls": metadata.get("source_tool_calls"),
            "ir_tool_calls": metadata.get("ir_tool_calls"),
            "usage": metadata.get("usage"),
            "errors": metadata["errors"],
        }, ensure_ascii=False))
        failures += metadata["status"] != "ok"
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

