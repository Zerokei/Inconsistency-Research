#!/usr/bin/env python3
"""Prepare and execute the two-stage experiment-12 detector.

Each model task is an isolated Codex CLI session with tools disabled. Requests,
raw events, outputs, usage and failures are immutable. There is no automatic
retry; a prompt revision must use a new version and request identity.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time
from typing import Any

from schema import detection_schema, policy_schema


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
MANIFEST = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
CODEX = Path("/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex")
REQUESTS = HERE / "requests"
RAW_RESULTS = HERE / "results" / "raw"
CANDIDATE_RESULTS = HERE / "results" / MANIFEST["input"]["candidate_version"]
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


def save_json(path: Path, value: Any, *, immutable: bool = False) -> None:
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    if immutable and path.exists():
        if path.read_bytes() != data:
            raise RunnerError(f"frozen artifact differs: {path}")
        return
    if immutable:
        path.write_bytes(data)
        return
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def validate(value: Any, schema: dict[str, Any], path: str = "$") -> None:
    expected = schema.get("type")
    if expected == "object":
        if not isinstance(value, dict):
            raise RunnerError(f"{path}: expected object")
        required = schema.get("required", [])
        missing = [key for key in required if key not in value]
        if missing:
            raise RunnerError(f"{path}: missing fields {missing}")
        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            extra = sorted(set(value) - set(properties))
            if extra:
                raise RunnerError(f"{path}: unexpected fields {extra}")
        for key, child in value.items():
            if key in properties:
                validate(child, properties[key], f"{path}.{key}")
    elif expected == "array":
        if not isinstance(value, list):
            raise RunnerError(f"{path}: expected array")
        for index, child in enumerate(value):
            validate(child, schema["items"], f"{path}[{index}]")
    elif expected == "string":
        if not isinstance(value, str):
            raise RunnerError(f"{path}: expected string")
    elif expected == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            raise RunnerError(f"{path}: expected integer")
        if "minimum" in schema and value < schema["minimum"]:
            raise RunnerError(f"{path}: integer below minimum")
    if "enum" in schema and value not in schema["enum"]:
        raise RunnerError(f"{path}: value not in enum")


def parse_output(text: str, schema: dict[str, Any]) -> dict[str, Any]:
    value = text.strip()
    if value.startswith("```json") and value.endswith("```"):
        value = value[7:-3].strip()
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as exc:
        raise RunnerError(f"invalid JSON output: {exc}") from exc
    validate(parsed, schema)
    return parsed


def _sample_ids() -> set[str]:
    return {group["sample_id"] for group in MANIFEST["groups"]}


def _bundle(sample_id: str) -> tuple[Path, str]:
    path = HERE / "inputs" / sample_id / "bundle.txt"
    if not path.is_file():
        raise RunnerError(f"prepared input missing for {sample_id}; run tools/prepare.py")
    return path, path.read_text(encoding="utf-8")


def _schema(stage: str) -> dict[str, Any]:
    return policy_schema() if stage == "policy" else detection_schema()


def _prompt_version(stage: str) -> str:
    return "v1" if stage == "policy" else "v10"


def _instructions(stage: str) -> tuple[Path, str]:
    path = HERE / "prompts" / f"{stage}-{_prompt_version(stage)}.md"
    return path, path.read_text(encoding="utf-8")


def _policy_result(sample_id: str, run_label: str = "") -> tuple[Path, dict[str, Any]]:
    suffix = f"-{run_label}" if run_label else ""
    request_id = f"{sample_id}-policy-v1{suffix}"
    path = RAW_RESULTS / request_id / "parsed.json"
    if not path.is_file():
        raise RunnerError(f"successful policy output missing for {sample_id}")
    parsed = json.loads(path.read_text(encoding="utf-8"))
    validate(parsed, policy_schema())
    if parsed["status"] != "completed":
        raise RunnerError(f"policy stage not completed for {sample_id}: {parsed['status']}")
    return path, parsed


def _candidate_result(sample_id: str, bundle_sha256: str) -> tuple[Path, dict[str, Any]]:
    path = CANDIDATE_RESULTS / f"{sample_id}.json"
    if not path.is_file():
        raise RunnerError(f"structural candidates missing for {sample_id}; run tools/candidates.py")
    parsed = json.loads(path.read_text(encoding="utf-8"))
    if parsed.get("sample_id") != sample_id:
        raise RunnerError(f"structural candidate sample mismatch for {sample_id}")
    if parsed.get("input_bundle_sha256") != bundle_sha256:
        raise RunnerError(f"structural candidates do not match the frozen bundle for {sample_id}")
    if parsed.get("candidate_count") != len(parsed.get("candidates", [])):
        raise RunnerError(f"structural candidate count mismatch for {sample_id}")
    return path, parsed


def _validate_candidate_coverage(request: dict[str, Any], parsed: dict[str, Any]) -> None:
    properties = request.get("schema", {}).get("properties", {})
    if request.get("stage") != "detect" or "candidate_reviews" not in properties:
        return
    relative = request.get("dependencies", {}).get("candidate_result_path")
    if not isinstance(relative, str):
        raise RunnerError("candidate dependency missing from structured-review request")
    candidate_path = (ROOT / relative).resolve()
    try:
        candidate_path.relative_to(CANDIDATE_RESULTS.resolve())
    except ValueError as exc:
        raise RunnerError("candidate dependency escaped source-derived candidate directory") from exc
    candidates = json.loads(candidate_path.read_text(encoding="utf-8"))
    expected = {item["candidate_id"] for item in candidates.get("candidates", [])}
    reviews = parsed.get("candidate_reviews", [])
    actual = [item.get("candidate_id") for item in reviews]
    if len(actual) != len(set(actual)) or set(actual) != expected:
        missing = sorted(expected - set(actual))
        extra = sorted(set(actual) - expected)
        raise RunnerError(f"candidate review coverage mismatch; missing={missing}, extra={extra}")
    finding_ids = {item["finding_id"] for item in parsed.get("findings", [])}
    for review in reviews:
        decision = review["decision"]
        finding_id = review["finding_id"]
        if decision == "supported_candidate" and finding_id not in finding_ids:
            raise RunnerError(f"supported candidate review lacks a valid finding: {review['candidate_id']}")
        if decision != "supported_candidate" and finding_id:
            raise RunnerError(f"non-supported candidate review must have empty finding_id: {review['candidate_id']}")


def prepare_request(sample_id: str, stage: str, *, run_label: str = "") -> Path:
    if sample_id not in _sample_ids():
        raise RunnerError(f"unknown neutral sample: {sample_id}")
    bundle_path, bundle = _bundle(sample_id)
    instructions_path, instructions = _instructions(stage)
    schema = _schema(stage)
    if stage == "policy":
        prompt = bundle
        dependencies: dict[str, Any] = {}
    else:
        policy_path, policy = _policy_result(sample_id, run_label)
        candidate_path, candidates = _candidate_result(sample_id, sha256(bundle.encode()))
        policy_text = json.dumps(policy, ensure_ascii=False, separators=(",", ":"))
        candidate_text = json.dumps(candidates, ensure_ascii=False, separators=(",", ":"))
        prompt = (
            bundle
            + "\nBEGIN STRUCTURAL RELATION CANDIDATES\n" + candidate_text
            + "\nEND STRUCTURAL RELATION CANDIDATES\n"
            + "BEGIN RECOVERED POLICY MODEL\n" + policy_text
            + "\nEND RECOVERED POLICY MODEL\n"
        )
        dependencies = {
            "policy_result_path": str(policy_path.relative_to(ROOT)),
            "policy_result_sha256": sha256(policy_path.read_bytes()),
            "candidate_result_path": str(candidate_path.relative_to(ROOT)),
            "candidate_result_sha256": sha256(candidate_path.read_bytes()),
        }
    version = _prompt_version(stage)
    if run_label and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", run_label):
        raise RunnerError("run label must be lowercase alphanumeric/hyphen")
    suffix = f"-{run_label}" if run_label else ""
    request_id = f"{sample_id}-{stage}-{version}{suffix}"
    model_visible = (
        "stage instructions, neutral source bundle, deterministic outline, registered scope; detect stage additionally sees policy-stage output"
        if stage == "policy"
        else "stage instructions, neutral source bundle, deterministic outline, registered scope; detect stage additionally sees source-derived structural candidates and policy-stage output"
    )
    request = {
        "request_id": request_id,
        "sample_id": sample_id,
        "stage": stage,
        "model": MANIFEST["detector"]["model"],
        "reasoning_effort": MANIFEST["detector"]["reasoning_effort"],
        "tools": False,
        "automatic_retries": 0,
        "instructions": instructions,
        "instructions_path": str(instructions_path.relative_to(ROOT)),
        "instructions_sha256": sha256(instructions),
        "prompt": prompt,
        "prompt_sha256": sha256(prompt),
        "source_bundle_path": str(bundle_path.relative_to(ROOT)),
        "source_bundle_sha256": sha256(bundle.encode()),
        "schema": schema,
        "schema_sha256": sha256(json.dumps(schema, sort_keys=True, separators=(",", ":"))),
        "dependencies": dependencies,
        "model_visible": model_visible,
    }
    if run_label:
        request["run_label"] = run_label
    path = REQUESTS / f"{request_id}.json"
    save_json(path, request, immutable=True)
    return path


def prepare_all_policy(run_label: str | None = None) -> list[Path]:
    label = MANIFEST["detector"].get("primary_run_label", "") if run_label is None else run_label
    return [prepare_request(sample_id, "policy", run_label=label) for sample_id in sorted(_sample_ids())]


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


def _task_count() -> int:
    return sum(1 for _ in RAW_RESULTS.glob("*/metadata.json"))


def _run_request_serialized(request_path: Path) -> dict[str, Any]:
    request = json.loads(request_path.read_text(encoding="utf-8"))
    if sha256(request["instructions"]) != request["instructions_sha256"]:
        raise RunnerError("request instructions hash mismatch")
    if sha256(request["prompt"]) != request["prompt_sha256"]:
        raise RunnerError("request prompt hash mismatch")
    schema = request["schema"]
    if sha256(json.dumps(schema, sort_keys=True, separators=(",", ":"))) != request["schema_sha256"]:
        raise RunnerError("request schema hash mismatch")
    destination = RAW_RESULTS / request["request_id"]
    destination.mkdir(parents=True, exist_ok=True)
    meta_path = destination / "metadata.json"
    if meta_path.exists():
        prior = json.loads(meta_path.read_text(encoding="utf-8"))
        if prior.get("request_sha256") != sha256(request_path.read_bytes()):
            raise RunnerError("existing attempt belongs to another frozen request")
        prior["observed_process_alive"] = process_alive(prior.get("child_pid"))
        return prior
    if _task_count() >= MANIFEST["budget"]["max_cli_tasks"]:
        raise RunnerError("experiment CLI task budget exhausted")
    if not CODEX.is_file():
        raise RunnerError(f"Codex CLI not found: {CODEX}")
    env = {key: value for key, value in os.environ.items() if key in SAFE_ENV}
    version = subprocess.run([str(CODEX), "--version"], env=env, capture_output=True, text=True)
    login = subprocess.run([str(CODEX), "login", "status"], env=env, capture_output=True, text=True)
    if version.returncode or login.returncode or "Logged in using ChatGPT" not in login.stdout + login.stderr:
        raise RunnerError("working ChatGPT subscription login required; inference not started")
    timeout = MANIFEST["detector"]["timeout_seconds"]
    meta: dict[str, Any] = {
        "status": "starting",
        "request_id": request["request_id"],
        "sample_id": request["sample_id"],
        "stage": request["stage"],
        "request_path": str(request_path.relative_to(ROOT)),
        "request_sha256": sha256(request_path.read_bytes()),
        "model": request["model"],
        "reasoning_effort": request["reasoning_effort"],
        "cli_version": version.stdout.strip(),
        "started_at": utc(),
        "runner_pid": os.getpid(),
        "timeout_seconds": timeout,
        "attempt": 1,
        "automatic_retries": 0,
        "tools_disabled": DISABLED,
        "tool_events": [],
        "errors": [],
    }
    save_json(meta_path, meta)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="ac12-isolated-") as temp_name:
        work = Path(temp_name)
        instructions_file = work / "instructions.md"
        instructions_file.write_text(request["instructions"], encoding="utf-8")
        schema_file = work / "response.schema.json"
        schema_file.write_text(json.dumps(schema), encoding="utf-8")
        final_file = work / "response.txt"
        cmd = [
            str(CODEX), "exec", "--strict-config", "--ignore-user-config", "--ignore-rules",
            "--skip-git-repo-check", "--ephemeral", "--sandbox", "read-only", "--json",
            "--color", "never", "--model", request["model"], "--cd", str(work),
            "--output-schema", str(schema_file), "--output-last-message", str(final_file),
        ]
        settings = {
            "model_reasoning_effort": request["reasoning_effort"],
            "forced_login_method": "chatgpt",
            "model_provider": "openai",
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
            encoded = "{}" if value == {} else json.dumps(value)
            cmd += ["-c", f"{key}={encoded}"]
        for feature in DISABLED:
            cmd += ["--disable", feature]
        cmd += ["--enable", "skip_host_skill_discovery", "-"]
        meta["cli_arguments"] = [part.replace(temp_name, "<isolated-temp-dir>") for part in cmd[1:]]
        try:
            with (destination / "events.jsonl").open("x", encoding="utf-8") as events, \
                    (destination / "stderr.log").open("x", encoding="utf-8") as stderr:
                child = subprocess.Popen(
                    cmd, stdin=subprocess.PIPE, stdout=events, stderr=stderr,
                    env=env, cwd=work, text=True, start_new_session=True,
                )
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
            for line in (destination / "events.jsonl").read_text(encoding="utf-8").splitlines():
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    meta["errors"].append("malformed_event")
                    continue
                if event.get("type") == "turn.completed":
                    meta["usage"] = event.get("usage", {})
                if event.get("type") in {"error", "turn.failed"}:
                    meta["errors"].append(event)
                item = event.get("item", {})
                if item.get("type") not in {None, "agent_message", "reasoning", "error"}:
                    meta["tool_events"].append(item)
            text = final_file.read_text(encoding="utf-8") if final_file.exists() else ""
            if text:
                (destination / "output.txt").write_text(text, encoding="utf-8")
                meta["output_sha256"] = sha256(text)
            if meta.get("exit_code") or meta["errors"] or meta["tool_events"] or not text:
                raise RunnerError("execution/isolation/output completeness check failed")
            if not meta.get("usage") and MANIFEST["budget"]["stop_on_missing_usage"]:
                raise RunnerError("usage missing; budget safety stop")
            parsed = parse_output(text, schema)
            _validate_candidate_coverage(request, parsed)
            save_json(destination / "parsed.json", parsed, immutable=True)
            meta["model_status"] = parsed["status"]
            meta["finding_count"] = len(parsed.get("findings", []))
            meta["status"] = "ok" if parsed["status"] == "completed" else parsed["status"]
        except Exception as exc:
            meta["status"] = "failed"
            meta["errors"].append(str(exc))
        finally:
            meta["completed_at"] = utc()
            meta["latency_seconds"] = round(time.monotonic() - started, 3)
            save_json(meta_path, meta)
    return meta


@contextmanager
def _exclusive_runner_slot():
    """Enforce the manifest's single-runner budget boundary across processes."""
    if MANIFEST["budget"].get("concurrency") != 1:
        raise RunnerError("runner only supports a manifest concurrency of one")
    lock_path = HERE / "results" / ".runner.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RunnerError("another experiment-12 model task is already running") from exc
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def run_request(request_path: Path) -> dict[str, Any]:
    """Run only a request matching the current primary detector configuration."""
    request = json.loads(request_path.read_text(encoding="utf-8"))
    detector = MANIFEST["detector"]
    if request.get("model") != detector.get("model"):
        raise RunnerError("request model differs from the current primary detector model")
    if request.get("reasoning_effort") != detector.get("reasoning_effort"):
        raise RunnerError("request reasoning effort differs from the current primary detector configuration")
    if request.get("tools") is not False or request.get("automatic_retries") != 0:
        raise RunnerError("request isolation settings differ from the experiment protocol")

    # A frozen terminal attempt is read-only and does not need the execution
    # lease. The serialized implementation repeats this check after acquiring
    # the lease, closing the race between two processes targeting one request.
    meta_path = RAW_RESULTS / request["request_id"] / "metadata.json"
    if meta_path.exists():
        prior = json.loads(meta_path.read_text(encoding="utf-8"))
        if prior.get("request_sha256") != sha256(request_path.read_bytes()):
            raise RunnerError("existing attempt belongs to another frozen request")
        prior["observed_process_alive"] = process_alive(prior.get("child_pid"))
        return prior

    with _exclusive_runner_slot():
        return _run_request_serialized(request_path)


def run_sample(sample_id: str, *, run_label: str | None = None) -> list[dict[str, Any]]:
    if run_label is None:
        run_label = MANIFEST["detector"].get("primary_run_label", "")
    outcomes = []
    policy_request = prepare_request(sample_id, "policy", run_label=run_label)
    policy = run_request(policy_request)
    outcomes.append(policy)
    if policy.get("status") != "ok":
        return outcomes
    detect_request = prepare_request(sample_id, "detect", run_label=run_label)
    outcomes.append(run_request(detect_request))
    return outcomes


def status() -> dict[str, Any]:
    attempts = []
    for path in sorted(RAW_RESULTS.glob("*/metadata.json")):
        meta = json.loads(path.read_text(encoding="utf-8"))
        attempts.append({key: meta.get(key) for key in (
            "request_id", "sample_id", "stage", "status", "finding_count", "usage", "latency_seconds"
        )})
    return {
        "attempts": attempts,
        "task_count": len(attempts),
        "max_cli_tasks": MANIFEST["budget"]["max_cli_tasks"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare")
    run_parser = sub.add_parser("run")
    run_parser.add_argument("--sample", required=True, choices=sorted(_sample_ids()))
    run_parser.add_argument("--run-label", default=None, help="new immutable execution identity; defaults to manifest primary_run_label")
    sub.add_parser("status")
    args = parser.parse_args()
    if args.command == "prepare":
        paths = prepare_all_policy()
        print(json.dumps({"prepared_policy_requests": [str(path.relative_to(ROOT)) for path in paths]}, ensure_ascii=False))
        return 0
    if args.command == "status":
        print(json.dumps(status(), ensure_ascii=False, indent=2))
        return 0
    outcomes = run_sample(args.sample, run_label=args.run_label)
    print(json.dumps({
        "sample_id": args.sample,
        "outcomes": [{key: item.get(key) for key in ("request_id", "stage", "status", "usage", "errors")}
                     for item in outcomes],
    }, ensure_ascii=False, indent=2))
    return 0 if len(outcomes) == 2 and all(item.get("status") == "ok" for item in outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())

