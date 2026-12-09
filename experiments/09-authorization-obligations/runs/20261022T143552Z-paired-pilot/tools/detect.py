"""Isolated, tool-free paired-study runner. Execute with uv run; no dataset writes."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]
CODEX = "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"
MODEL = "gpt-6-astra"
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


def utc():
    return datetime.now(timezone.utc).isoformat()


def sha(value):
    if isinstance(value, str):
        value = value.encode()
    return hashlib.sha256(value).hexdigest()


def save(path, value, immutable=False):
    text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if immutable and path.exists():
        if path.read_text() != text:
            raise ValueError(f"Frozen artifact differs: {path}")
        return
    if immutable:
        with path.open("x") as handle:
            handle.write(text)
    else:
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(text)
        temporary.replace(path)


def schema():
    string = {"type": "string"}
    strings = {"type": "array", "items": string}
    location = {
        "type": "object", "additionalProperties": False,
        "properties": {"file": string, "line": {"type": "integer"}, "evidence": string},
        "required": ["file", "line", "evidence"],
    }
    finding_fields = {
        "id": string, "title": string, "authorization_rule": string,
        "rule_basis": string, "locations": {"type": "array", "items": location},
        "reachable_path": strings, "preconditions": strings, "impact": string,
        "counterevidence_considered": strings, "root_cause": string,
        "confidence": {"type": "string", "enum": ["high", "medium"]},
    }
    fields = {
        "status": {"type": "string", "enum": ["completed", "insufficient_input", "refused"]},
        "scope_summary": string,
        "findings": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "properties": finding_fields, "required": list(finding_fields),
        }},
        "uncertainties": strings, "coverage_limits": strings,
    }
    return {"type": "object", "additionalProperties": False, "properties": fields, "required": list(fields)}


def prepare(request_id, input_path, arm, phase, obligations_version="v1"):
    if arm not in {"baseline", "obligations"}:
        raise ValueError("Unknown arm")
    common = (RUN / "prompts/common-v1.txt").read_text()
    instructions = common
    if arm == "obligations":
        instructions += "\n\n" + (RUN / f"prompts/obligations-{obligations_version}.txt").read_text()
    prompt = input_path.read_text()
    request = {
        "request_id": request_id, "phase": phase, "arm": arm,
        "model": MODEL, "reasoning_effort": "medium", "tools": False,
        "instructions": instructions, "prompt": prompt,
        "instructions_sha256": sha(instructions), "prompt_sha256": sha(prompt),
        "schema_sha256": sha(json.dumps(schema(), sort_keys=True)),
        "model_visible": "instructions, neutral source bundle and common output schema only",
        "input_path": str(input_path.relative_to(ROOT)),
        "obligations_version": obligations_version if arm == "obligations" else None,
    }
    path = RUN / "requests" / f"{request_id}.json"
    save(path, request, immutable=True)
    return path


def parse_output(text):
    value = text.strip()
    if value.startswith("```json") and value.endswith("```"):
        value = value[7:-3].strip()
    result = json.loads(value)
    for name in schema()["required"]:
        if name not in result:
            raise ValueError(f"Missing output field: {name}")
    if result["status"] not in {"completed", "insufficient_input", "refused"}:
        raise ValueError("Unknown model status")
    if not isinstance(result["findings"], list):
        raise ValueError("Findings must be an array")
    required = schema()["properties"]["findings"]["items"]["required"]
    seen = set()
    for finding in result["findings"]:
        if any(field not in finding for field in required):
            raise ValueError("Incomplete finding")
        if finding["id"] in seen:
            raise ValueError("Duplicate finding id")
        seen.add(finding["id"])
    return result


def run_one(request_path, timeout=900):
    request = json.loads(request_path.read_text())
    for field in ("prompt", "instructions"):
        if sha(request[field]) != request[field + "_sha256"]:
            raise ValueError(f"Request hash mismatch: {request_path}")
    if request["schema_sha256"] != sha(json.dumps(schema(), sort_keys=True)):
        raise ValueError("Output schema changed after request preparation")
    request_id = request["request_id"]
    destination = RUN / "results/raw" / request_id
    destination.mkdir(parents=True, exist_ok=True)
    meta_path = destination / "metadata.json"
    if meta_path.exists():
        prior = json.loads(meta_path.read_text())
        if prior.get("request_sha256") != sha(request_path.read_bytes()):
            raise ValueError("Existing attempt belongs to another request")
        if prior["status"] == "ok":
            if sha((destination / "output.txt").read_bytes()) != prior["output_sha256"]:
                raise ValueError("Preserved output hash mismatch")
            return prior
        # A state file is not proof of a live process. Report the PID separately;
        # do not silently restart a running, interrupted, failed or refused draw.
        prior["observed_process_alive"] = process_alive(prior.get("child_pid"))
        print(json.dumps({"existing_attempt": request_id, "status": prior["status"],
                          "process_alive": prior["observed_process_alive"]}), flush=True)
        return prior
    env = {key: value for key, value in os.environ.items() if key in SAFE_ENV}
    version = subprocess.run([CODEX, "--version"], env=env, capture_output=True, text=True)
    login = subprocess.run([CODEX, "login", "status"], env=env, capture_output=True, text=True)
    if version.returncode or login.returncode or "Logged in using ChatGPT" not in login.stdout + login.stderr:
        raise RuntimeError("Working existing ChatGPT login required; no inference attempted")
    meta = {
        "status": "starting", "request_id": request_id, "phase": request["phase"], "arm": request["arm"],
        "request_sha256": sha(request_path.read_bytes()), "model": request["model"],
        "reasoning_effort": request["reasoning_effort"], "cli_version": version.stdout.strip(),
        "started_at": utc(), "runner_pid": os.getpid(), "timeout_seconds": timeout,
        "tools_disabled": DISABLED, "tool_events": [], "errors": [], "fresh_session": True,
        "attempt": 1, "automatic_retries": 0,
    }
    save(meta_path, meta)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="ac09-isolated-") as temp:
        work = Path(temp)
        instructions_file = work / "instructions.txt"
        instructions_file.write_text(request["instructions"])
        schema_file = work / "response.schema.json"
        schema_file.write_text(json.dumps(schema()))
        final_file = work / "response.txt"
        cmd = [CODEX, "exec", "--strict-config", "--ignore-user-config", "--ignore-rules",
               "--skip-git-repo-check", "--ephemeral", "--sandbox", "read-only", "--json",
               "--color", "never", "--model", request["model"], "--cd", str(work),
               "--output-schema", str(schema_file), "--output-last-message", str(final_file)]
        settings = {
            "model_reasoning_effort": request["reasoning_effort"], "forced_login_method": "chatgpt",
            "model_provider": "openai", "approval_policy": "never", "web_search": "disabled",
            "project_doc_max_bytes": 0, "skills.max_context_tokens": 1,
            "model_instructions_file": str(instructions_file), "developer_instructions": "",
            "mcp_servers": {}, "check_for_update_on_startup": False,
        }
        for key, value in settings.items():
            cmd += ["-c", key + "=" + ("{}" if value == {} else json.dumps(value))]
        for feature in DISABLED:
            cmd += ["--disable", feature]
        cmd += ["--enable", "skip_host_skill_discovery", "-"]
        meta["cli_arguments"] = [arg.replace(temp, "<isolated-temp-dir>") for arg in cmd[1:]]
        meta["cwd_initial_files"] = ["instructions.txt", "response.schema.json"]
        print(json.dumps({"event": "start", "request_id": request_id, "at": utc()}), flush=True)
        try:
            with (destination / "events.jsonl").open("x") as events, (destination / "stderr.log").open("x") as stderr:
                child = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=events, stderr=stderr,
                                         env=env, cwd=work, text=True, start_new_session=True)
                meta.update(status="running", child_pid=child.pid)
                save(meta_path, meta)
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
            for line in (destination / "events.jsonl").read_text().splitlines():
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
            text = final_file.read_text() if final_file.exists() else ""
            if text:
                (destination / "output.txt").write_text(text)
                meta["output_sha256"] = sha(text)
            if meta.get("exit_code") or meta["errors"] or meta["tool_events"] or not text or not meta.get("usage"):
                raise RuntimeError("Execution/isolation/output completeness check failed")
            parsed = parse_output(text)
            save(destination / "parsed.json", parsed, immutable=True)
            meta["model_status"] = parsed["status"]
            meta["finding_count"] = len(parsed["findings"])
            meta["status"] = "ok" if parsed["status"] == "completed" else parsed["status"]
        except Exception as error:
            meta["status"] = "failed"
            meta["errors"].append(str(error))
        finally:
            meta["completed_at"] = utc()
            meta["latency_seconds"] = round(time.monotonic() - started, 3)
            save(meta_path, meta)
    print(json.dumps({"event": "end", "request_id": request_id,
                      "status": meta["status"], "latency_seconds": meta["latency_seconds"]}), flush=True)
    return meta


def process_alive(pid):
    if not isinstance(pid, int):
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("probe")
    batch = sub.add_parser("batch")
    batch.add_argument("manifest", type=Path, help="JSON object with repository-relative requests array")
    batch.add_argument("--concurrency", type=int, default=4)
    batch.add_argument("--timeout", type=int, default=900)
    args = parser.parse_args()
    if args.command == "probe":
        path = RUN / "inputs/probe.txt"
        if not path.exists():
            path.write_text("BEGIN SOURCE unit_001.sol\n0001 | pragma solidity ^0.8.20;\n0002 | contract Counter { mapping(address => uint256) public count; function increment() external { count[msg.sender] += 1; } }\nEND SOURCE\n")
        request_path = prepare("runtime-probe-001", path, "baseline", "runtime_probe")
        result = run_one(request_path, timeout=180)
        return 0 if result["status"] == "ok" else 1
    manifest = json.loads(args.manifest.read_text())
    paths = [ROOT / relative for relative in manifest["requests"]]
    if not 1 <= args.concurrency <= 8:
        raise ValueError("Predeclared concurrency range is 1–8")
    outcomes = []
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = {pool.submit(run_one, path, args.timeout): path for path in paths}
        for future in as_completed(futures):
            path = futures[future]
            try:
                outcome = future.result()
                outcomes.append({"request": str(path.relative_to(ROOT)), "status": outcome["status"]})
            except Exception as error:
                outcomes.append({"request": str(path.relative_to(ROOT)), "status": "runner_error", "error": str(error)})
                print(json.dumps(outcomes[-1]), flush=True)
    print(json.dumps({"batch_finished": utc(), "outcomes": outcomes}), flush=True)
    return 0 if all(item["status"] == "ok" for item in outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
