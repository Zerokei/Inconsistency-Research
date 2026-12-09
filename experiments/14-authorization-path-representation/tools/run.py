#!/usr/bin/env python3
"""Prepare and run isolated source-only recovery requests for experiment 14."""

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
import sys
import tempfile
import time
from typing import Any


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
MANIFEST = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
REQUESTS = HERE / "requests"
RESULTS = HERE / "results" / "raw"
PROMPT = ROOT / MANIFEST["recovery"]["prompt_path"]
SCHEMA_PATH = HERE / "evaluation" / "frozen" / "authorization-path-v1.schema.json"
WIRE_SCHEMA_PATH = ROOT / MANIFEST["interface"]["wire_schema_path"]
FREEZE = HERE / "evaluation" / "frozen" / "freeze-record.json"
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


def sha256(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RunnerError(f"invalid JSON artifact {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise RunnerError(f"expected JSON object: {path}")
    return value


def save_json(path: Path, value: Any, *, immutable: bool = False) -> None:
    data = json_bytes(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    if immutable:
        if path.exists():
            if path.read_bytes() != data:
                raise RunnerError(f"frozen artifact differs: {path}")
            return
        with path.open("xb") as handle:
            handle.write(data)
        return
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def relative(path: Path) -> str:
    return str(path.resolve().relative_to(ROOT.resolve()))


def wire_module():
    spec = importlib.util.spec_from_file_location("ac14_runner_wire", HERE / "tools" / "wire_schema.py")
    if spec is None or spec.loader is None:
        raise RunnerError("schema module unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules["ac14_runner_wire"] = module
    spec.loader.exec_module(module)
    return module


def protocol_check() -> None:
    recovery, budget = MANIFEST["recovery"], MANIFEST["budget"]
    if recovery.get("protocol") != "luna-high-v6" or MANIFEST["interface"].get("wire_version") != "authorization-path-recovery-wire-v3":
        raise RunnerError("active recovery/wire protocol identity mismatch")
    if recovery.get("model") != "gpt-6-luna" or recovery.get("reasoning_effort") != "high":
        raise RunnerError("active experiment protocol requires gpt-6-luna / high")
    if recovery.get("tools") is not False or recovery.get("automatic_semantic_retries") != 0:
        raise RunnerError("experiment requires tools off and zero semantic retries")
    if recovery.get("concurrency") != 1:
        raise RunnerError("experiment requires single concurrency")
    if (budget.get("max_cli_tasks") != 31 or budget.get("historical_sol_smoke_tasks") != 2
            or budget.get("historical_luna_max_smoke_tasks") != 1
            or budget.get("historical_luna_high_v3_smoke_tasks") != 2
            or budget.get("historical_luna_high_v4_smoke_tasks") != 2
            or budget.get("historical_luna_high_v5_smoke_tasks") != 2
            or budget.get("planned_smoke_tasks") != 2 or budget.get("planned_validation_tasks") != 18
            or budget.get("pre_turn_transport_retry_reserve") != 2):
        raise RunnerError("amended budget must remain 9 historical + 2 active Luna/high smoke + 18 validation + 2 transport reserve")
    if not PROMPT.is_file() or not SCHEMA_PATH.is_file() or not WIRE_SCHEMA_PATH.is_file():
        raise RunnerError("prompt, canonical schema, or compact wire schema missing")


def _sample_sets() -> tuple[set[str], set[str]]:
    recovery = MANIFEST["recovery"]
    return set(recovery["smoke_samples"]), set(recovery["validation_samples"])


def _request_id(stage: str, sample_id: str) -> str:
    return f"{stage}-{sample_id}-{MANIFEST['recovery']['prompt_version']}"


def _scope_sources(sample_id: str) -> tuple[dict[str, str], list[dict[str, Any]]]:
    scope = read_json(HERE / "inputs" / sample_id / "scope.json")
    texts = {}
    reviewed = []
    for item in scope["sources"]:
        path = ROOT / item["registered_path"]
        data = path.read_bytes()
        if sha256(data) != item["sha256"]:
            raise RunnerError(f"source drift: {item['registered_path']}")
        texts[item["display_name"]] = data.decode("utf-8")
        reviewed.append({
            "file": item["display_name"],
            "sha256": item["sha256"],
            "scope_role": "target_with_dependency_only_sections" if (item.get("target_scope") or {}).get("dependency_only_sections") else "audit_target",
        })
    return texts, reviewed


def prepare_request(stage: str, sample_id: str) -> Path:
    protocol_check()
    smoke, validation = _sample_sets()
    allowed = smoke if stage == "smoke" else validation if stage == "validation" else set()
    if sample_id not in allowed:
        raise RunnerError(f"sample is not in {stage} split: {sample_id}")
    bundle_path = HERE / "inputs" / sample_id / "bundle.txt"
    bundle = bundle_path.read_text(encoding="utf-8")
    callsite_path = HERE / "inputs" / sample_id / "callsite-index-v1.json"
    callsite_index = callsite_path.read_text(encoding="utf-8")
    model_prompt = (
        bundle
        + "\nBEGIN DETERMINISTIC NAME-RESOLVED CALL-SITE INDEX\n"
        + callsite_index
        + "END DETERMINISTIC NAME-RESOLVED CALL-SITE INDEX\n"
    )
    schema = read_json(WIRE_SCHEMA_PATH)
    request = {
        "schema_version": 2,
        "request_id": _request_id(stage, sample_id),
        "stage": stage,
        "sample_id": sample_id,
        "model": MANIFEST["recovery"]["model"],
        "reasoning_effort": MANIFEST["recovery"]["reasoning_effort"],
        "model_context_window": MANIFEST["recovery"]["model_context_window"],
        "prompt_version": MANIFEST["recovery"]["prompt_version"],
        "instructions_path": relative(PROMPT),
        "instructions_sha256": sha256(PROMPT.read_bytes()),
        "schema_path": relative(WIRE_SCHEMA_PATH),
        "schema_sha256": sha256(WIRE_SCHEMA_PATH.read_bytes()),
        "canonical_schema_path": relative(SCHEMA_PATH),
        "canonical_schema_sha256": sha256(SCHEMA_PATH.read_bytes()),
        "source_bundle_path": relative(bundle_path),
        "source_bundle_sha256": sha256(bundle),
        "source_bundle_chars": len(bundle),
        "callsite_index_path": relative(callsite_path),
        "callsite_index_sha256": sha256(callsite_index),
        "callsite_index_chars": len(callsite_index),
        "model_prompt_sha256": sha256(model_prompt),
        "tools": False,
        "automatic_semantic_retries": 0,
        "prompt": model_prompt,
        "response_schema": schema,
    }
    path = REQUESTS / f"{request['request_id']}.json"
    save_json(path, request, immutable=True)
    return path


def prepare_all() -> list[Path]:
    result = []
    for sample in MANIFEST["recovery"]["smoke_samples"]:
        result.append(prepare_request("smoke", sample))
    for sample in MANIFEST["recovery"]["validation_samples"]:
        result.append(prepare_request("validation", sample))
    return result


def _verify_request(path: Path) -> dict[str, Any]:
    request = read_json(path)
    expected = prepare_request(request["stage"], request["sample_id"])
    if expected.resolve() != path.resolve() or sha256(path.read_bytes()) != sha256(expected.read_bytes()):
        raise RunnerError("request identity differs from prepared artifact")
    if (request["instructions_sha256"] != sha256(PROMPT.read_bytes())
            or request["schema_sha256"] != sha256(WIRE_SCHEMA_PATH.read_bytes())
            or request["canonical_schema_sha256"] != sha256(SCHEMA_PATH.read_bytes())):
        raise RunnerError("prompt/schema changed after request preparation")
    bundle = ROOT / request["source_bundle_path"]
    callsite = ROOT / request["callsite_index_path"]
    expected_prompt = (
        bundle.read_text(encoding="utf-8")
        + "\nBEGIN DETERMINISTIC NAME-RESOLVED CALL-SITE INDEX\n"
        + callsite.read_text(encoding="utf-8")
        + "END DETERMINISTIC NAME-RESOLVED CALL-SITE INDEX\n"
    )
    if (request["source_bundle_sha256"] != sha256(bundle.read_bytes())
            or request["callsite_index_sha256"] != sha256(callsite.read_bytes())
            or request["model_prompt_sha256"] != sha256(expected_prompt)
            or request["prompt"] != expected_prompt):
        raise RunnerError("source bundle changed after request preparation")
    return request


def _verify_freeze() -> None:
    if not FREEZE.is_file():
        raise RunnerError("validation is locked until smoke review freezes prompt, schema, scoring and oracles")
    record = read_json(FREEZE)
    for relative_path, expected in record.get("artifact_sha256", {}).items():
        path = ROOT / relative_path
        if not path.is_file() or sha256(path.read_bytes()) != expected:
            raise RunnerError(f"frozen protocol artifact changed: {relative_path}")


def _attempt_dirs() -> list[Path]:
    return sorted(path.parent for path in RESULTS.glob("*/metadata.json"))


def _usage_valid(value: Any) -> bool:
    if not isinstance(value, dict) or not value:
        return False
    numbers = [item for item in value.values() if isinstance(item, (int, float)) and not isinstance(item, bool)]
    return bool(numbers) and all(item >= 0 for item in numbers)


def _budget_check() -> None:
    attempts = _attempt_dirs()
    if len(attempts) >= MANIFEST["budget"]["max_cli_tasks"]:
        raise RunnerError(f"{MANIFEST['budget']['max_cli_tasks']}-task CLI budget exhausted")
    if MANIFEST["budget"].get("stop_on_missing_usage"):
        for directory in attempts:
            meta = read_json(directory / "metadata.json")
            if (meta.get("turn_started") and not _usage_valid(meta.get("usage"))
                    and not (meta.get("status") == "user_interrupted" and (directory / "interruption.json").is_file())):
                raise RunnerError(f"prior started turn has unresolved usage: {meta.get('attempt_id')}")
            if meta.get("status") in {"starting", "running"}:
                raise RunnerError(f"prior attempt is unresolved: {meta.get('attempt_id')}")


def _decode(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    try:
        value = json.loads(stripped)
    except json.JSONDecodeError as exc:
        raise RunnerError(f"model output is not JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise RunnerError("model output must be a JSON object")
    return value


def _parse_events(path: Path, meta: dict[str, Any]) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            meta["errors"].append("malformed_event")
            continue
        kind = event.get("type", "") if isinstance(event, dict) else ""
        if kind in {"turn.started", "item.started", "item.completed", "turn.completed", "turn.failed"}:
            if kind == "turn.started":
                meta["turn_started"] = True
            if kind == "turn.completed":
                meta["turn_completed"] = True
                meta["usage"] = event.get("usage", {})
            if kind == "turn.failed":
                meta["errors"].append(event)
        if kind in {"error"}:
            meta["errors"].append(event)
        item = event.get("item", {}) if isinstance(event, dict) else {}
        if isinstance(item, dict) and item.get("type") not in {None, "agent_message", "reasoning", "error"}:
            meta["tool_events"].append(item)
        if any(token in str(kind).lower() for token in ("tool_call", "function_call", "command_execution", "mcp_call")):
            meta["tool_events"].append(event)


@contextmanager
def runner_lock():
    lock = HERE / "results" / ".runner.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RunnerError("another experiment-14 model task is running") from exc
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def run_request(request_path: Path, *, retry_index: int | None = None) -> dict[str, Any]:
    protocol_check()
    request = _verify_request(request_path)
    if request["stage"] == "validation":
        _verify_freeze()
    logical_id = request["request_id"]
    attempt_id = logical_id if retry_index is None else f"{logical_id}-transport-retry-{retry_index}"
    if retry_index is not None:
        if retry_index not in {1, 2}:
            raise RunnerError("transport retry index must be 1 or 2")
        original = RESULTS / logical_id / "metadata.json"
        if not original.is_file():
            raise RunnerError("transport retry requires an original attempt")
        prior = read_json(original)
        if prior.get("turn_started") is not False or prior.get("status") != "pre_turn_transport_failure":
            raise RunnerError("only a confirmed pre-turn transport failure may be retried")
        retry_count = sum(1 for path in _attempt_dirs() if "-transport-retry-" in path.name)
        if retry_count >= MANIFEST["budget"]["pre_turn_transport_retry_reserve"]:
            raise RunnerError("global transport retry reserve exhausted")
    destination = RESULTS / attempt_id
    if destination.exists() and any(destination.iterdir()):
        return read_json(destination / "metadata.json")
    _budget_check()
    if not CODEX.is_file():
        raise RunnerError(f"Codex CLI unavailable: {CODEX}")
    env = {key: value for key, value in os.environ.items() if key in SAFE_ENV}
    version = subprocess.run([str(CODEX), "--version"], env=env, capture_output=True, text=True)
    login = subprocess.run([str(CODEX), "login", "status"], env=env, capture_output=True, text=True)
    if version.returncode or login.returncode or "Logged in using ChatGPT" not in login.stdout + login.stderr:
        raise RunnerError("working ChatGPT subscription login required; inference not started")
    destination.mkdir(parents=True, exist_ok=False)
    meta = {
        "schema_version": 1,
        "attempt_id": attempt_id,
        "logical_request_id": logical_id,
        "request_path": relative(request_path),
        "request_sha256": sha256(request_path.read_bytes()),
        "sample_id": request["sample_id"],
        "stage": request["stage"],
        "model": request["model"],
        "reasoning_effort": request["reasoning_effort"],
        "prompt_version": request["prompt_version"],
        "retry_index": retry_index,
        "automatic_semantic_retries": 0,
        "tools_disabled": DISABLED,
        "tool_events": [],
        "errors": [],
        "usage": {},
        "turn_started": False,
        "turn_completed": False,
        "status": "starting",
        "started_at": utc(),
        "cli_version": version.stdout.strip(),
    }
    save_json(destination / "metadata.json", meta)
    started = time.monotonic()
    wire = wire_module()
    try:
        with tempfile.TemporaryDirectory(prefix="ac14-isolated-") as temp_name:
            work = Path(temp_name)
            instructions_file = work / "instructions.md"
            response_schema = work / "response.schema.json"
            final_file = work / "response.txt"
            instructions_file.write_bytes(PROMPT.read_bytes())
            response_schema.write_bytes(WIRE_SCHEMA_PATH.read_bytes())
            cmd = [
                str(CODEX), "exec", "--strict-config", "--ignore-user-config", "--ignore-rules",
                "--skip-git-repo-check", "--ephemeral", "--sandbox", "read-only", "--json",
                "--color", "never", "--model", request["model"], "--cd", str(work),
                "--output-schema", str(response_schema), "--output-last-message", str(final_file),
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
                "model_instructions_file": str(instructions_file),
                "developer_instructions": "",
                "mcp_servers": {},
                "check_for_update_on_startup": False,
            }
            for key, value in settings.items():
                cmd += ["-c", f"{key}=" + ("{}" if value == {} else json.dumps(value))]
            for feature in DISABLED:
                cmd += ["--disable", feature]
            cmd += ["--enable", "skip_host_skill_discovery", "-"]
            meta["cli_arguments"] = [part.replace(temp_name, "<isolated-temp-dir>") for part in cmd[1:]]
            meta["status"] = "running"
            save_json(destination / "metadata.json", meta)
            with (destination / "events.jsonl").open("x", encoding="utf-8") as events, (destination / "stderr.log").open("x", encoding="utf-8") as stderr:
                child = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=events, stderr=stderr, env=env, cwd=work, text=True, start_new_session=True)
                meta["child_pid"] = child.pid
                save_json(destination / "metadata.json", meta)
                try:
                    child.communicate(request["prompt"], timeout=MANIFEST["recovery"]["timeout_seconds"])
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGTERM)
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait()
                    meta["errors"].append("request_timeout")
                meta["exit_code"] = child.returncode
            _parse_events(destination / "events.jsonl", meta)
            output = final_file.read_text(encoding="utf-8") if final_file.exists() else ""
            (destination / "output.txt").write_text(output, encoding="utf-8")
            if meta.get("exit_code") or meta["errors"] or meta["tool_events"] or not output:
                raise RunnerError("execution, isolation, or output completeness check failed")
            wire_output = _decode(output)
            texts, expected_sources = _scope_sources(request["sample_id"])
            parsed = wire.normalize(wire_output, texts, expected_sources)
            save_json(destination / "wire.json", wire_output, immutable=True)
            meta["wire_sha256"] = sha256((destination / "wire.json").read_bytes())
            save_json(destination / "parsed.json", parsed, immutable=True)
            meta["parsed_sha256"] = sha256((destination / "parsed.json").read_bytes())
            meta["claim_count"] = len(parsed["claims"])
            meta["model_status"] = parsed["status"]
            meta["status"] = "ok" if parsed["status"] == "completed" else parsed["status"]
    except Exception as exc:
        meta["errors"].append(str(exc))
        meta["status"] = "unknown" if meta.get("turn_started") else "pre_turn_transport_failure"
    finally:
        for name in ("events.jsonl", "stderr.log", "output.txt"):
            path = destination / name
            if not path.exists():
                path.touch()
        meta["completed_at"] = utc()
        meta["latency_seconds"] = round(time.monotonic() - started, 3)
        save_json(destination / "usage.json", meta.get("usage", {}), immutable=True)
        artifacts = {path.name: sha256(path.read_bytes()) for path in sorted(destination.iterdir()) if path.is_file() and path.name not in {"metadata.json", "hashes.json"}}
        save_json(destination / "hashes.json", {
            "request_sha256": meta["request_sha256"],
            "instructions_sha256": request["instructions_sha256"],
            "schema_sha256": request["schema_sha256"],
            "canonical_schema_sha256": request["canonical_schema_sha256"],
            "source_bundle_sha256": request["source_bundle_sha256"],
            "callsite_index_sha256": request["callsite_index_sha256"],
            "model_prompt_sha256": request["model_prompt_sha256"],
            "artifacts": artifacts,
        }, immutable=True)
        save_json(destination / "metadata.json", meta)
    return meta


def status() -> dict[str, Any]:
    attempts = []
    for directory in _attempt_dirs():
        meta = read_json(directory / "metadata.json")
        attempts.append({key: meta.get(key) for key in ("attempt_id", "logical_request_id", "sample_id", "stage", "status", "claim_count", "turn_started", "turn_completed", "usage", "latency_seconds", "errors")})
    return {"task_count": len(attempts), "max_cli_tasks": MANIFEST["budget"]["max_cli_tasks"], "attempts": attempts}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare")
    run = sub.add_parser("run")
    run.add_argument("--stage", choices=("smoke", "validation"), required=True)
    run.add_argument("--sample", required=True)
    retry = sub.add_parser("retry-transport")
    retry.add_argument("--stage", choices=("smoke", "validation"), required=True)
    retry.add_argument("--sample", required=True)
    retry.add_argument("--index", type=int, choices=(1, 2), required=True)
    sub.add_parser("status")
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            paths = prepare_all()
            print(json.dumps({"prepared": [relative(path) for path in paths]}, ensure_ascii=False, indent=2))
            return 0
        if args.command == "status":
            print(json.dumps(status(), ensure_ascii=False, indent=2))
            return 0
        path = prepare_request(args.stage, args.sample)
        with runner_lock():
            meta = run_request(path, retry_index=args.index if args.command == "retry-transport" else None)
        print(json.dumps({key: meta.get(key) for key in ("attempt_id", "sample_id", "stage", "status", "claim_count", "usage", "errors")}, ensure_ascii=False, indent=2))
        return 0 if meta.get("status") in {"ok", "insufficient_input", "refused"} else 1
    except RunnerError as exc:
        print(json.dumps({"status": "stopped", "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
