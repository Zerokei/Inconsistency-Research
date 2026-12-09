"""Host-side Codex subscription transport; the harness remains an experimental factor."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time


DISABLED_FEATURES = (
    "shell_tool", "apps", "plugins", "multi_agent", "browser_use", "computer_use",
    "image_generation", "view_image", "hooks", "skill_search", "sleep_tool",
    "code_mode_host", "unbounded_connection_retries", "memories", "tool_suggest",
    "in_app_browser", "workspace_dependencies", "goals",
)


def write_json(path: Path, value: object) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def command(model: str, effort: str, workspace: Path, system: Path, final: Path, schema: Path | None = None) -> list[str]:
    args = [
        "codex", "exec", "--ignore-user-config", "--strict-config", "--ephemeral",
        "--skip-git-repo-check", "--sandbox", "read-only", "--model", model,
        "--cd", str(workspace), "--json", "--output-last-message", str(final),
    ]
    if schema is not None:
        args += ["--output-schema", str(schema)]
    for feature in DISABLED_FEATURES:
        args += ["--disable", feature]
    for setting in (
        "project_doc_max_bytes=0", "skills.include_instructions=false",
        "skills.bundled.enabled=false", 'web_search="disabled"',
        "check_for_update_on_startup=false", f'model_reasoning_effort="{effort}"',
        "model_instructions_file=" + json.dumps(str(system)),
    ):
        args += ["-c", setting]
    return args + ["-"]


def run_job(job: Path, settings: dict, runtime: Path) -> None:
    """Execute exactly one CLI task and atomically reply to the waiting container."""
    request = json.loads(job.read_text())
    number = request["number"]
    assert 1 <= number <= settings["max_requests"]
    prefix = job.parent / f"{number:04d}"
    reply_path = prefix.with_suffix(".codex-reply.json")
    messages = request["payload"]["messages"]
    assert [m["role"] for m in messages] == ["system", "user", "assistant"]
    # Preserve each content string, but explicitly record that CLI accepts one
    # user input: the original assistant formatting message is appended to it.
    prompt = messages[1]["content"] + "\n\n" + messages[2]["content"]
    prefix.with_suffix(".cli-prompt.txt").write_text(prompt)
    prefix.with_suffix(".cli-system.txt").write_text(messages[0]["content"])
    final = prefix.with_suffix(".cli-final.txt").resolve()
    events_path = prefix.with_suffix(".cli-events.jsonl")
    stderr_path = prefix.with_suffix(".cli-stderr.txt")
    started = time.monotonic()
    meta = {
        "backend": "codex_cli_subscription", "requested_model": settings["model"],
        "reasoning_effort": settings["reasoning_effort"], "number": number,
        "budget_unit": "CLI tasks; internal HTTP attempts are not observable",
        "role_mapping": "system replaces built-in instructions; user and assistant content joined as CLI input",
        "temperature_and_top_p_applied": False,
        "disabled_features": list(DISABLED_FEATURES),
        "model_identity_independently_verified": False,
    }
    try:
        schema_object = request.get("output_schema")
        if not isinstance(schema_object, dict):
            raise ValueError("Judge v6 request requires an output_schema object")
        schema_bytes = (json.dumps(schema_object, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        schema_sha256 = hashlib.sha256(schema_bytes).hexdigest()
        meta["output_schema_sha256"] = schema_sha256
        runtime.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="isolated-", dir=runtime) as directory:
            workspace = Path(directory)
            system = workspace / "system.txt"
            system.write_text(messages[0]["content"])
            schema = workspace / "output-schema.json"
            schema.write_bytes(schema_bytes)
            args = command(settings["model"], settings["reasoning_effort"], workspace, system, final, schema)
            meta["argv"] = args
            environment = os.environ.copy()
            for key in ("OPENAI_API_KEY", "CODEX_API_KEY", "ACTAINT_API_KEY"):
                environment.pop(key, None)
            with events_path.open("w") as stdout, stderr_path.open("w") as stderr:
                completed = subprocess.run(
                    args, input=prompt, text=True, env=environment, stdout=stdout,
                    stderr=stderr, timeout=settings["request_timeout_seconds"],
                )
            meta["exit_code"] = completed.returncode
        if completed.returncode:
            raise RuntimeError("Codex CLI task failed; see saved stderr and events")
        events = [json.loads(line) for line in events_path.read_text().splitlines() if line.strip()]
        finished = [e for e in events if e.get("type") == "turn.completed"]
        item_types = sorted({e.get("item", {}).get("type") for e in events if e.get("item", {}).get("type")})
        meta["event_item_types"] = item_types
        # CLI 0.165 emits a capability notice before the turn when the code
        # execution host is intentionally disabled. Preserve that exact notice
        # without treating it as a tool execution or a failed model response.
        effective_items = []
        notices = []
        turn_started = False
        for event in events:
            if event.get("type") == "turn.started":
                turn_started = True
            item = event.get("item", {})
            if not turn_started and item.get("type") == "error" and item.get("message", "").startswith("Code Mode is unavailable because code-mode host is disabled."):
                notices.append(item["message"])
            elif item.get("type"):
                effective_items.append(item["type"])
        meta["startup_notices"] = notices
        meta["effective_event_item_types"] = sorted(set(effective_items))
        meta["completed_turns"] = len(finished)
        if any(t not in {"agent_message", "reasoning"} for t in effective_items):
            raise RuntimeError("Unexpected tool activity in isolated text-inference task")
        if len(finished) != 1 or any(e.get("type") in {"turn.failed", "error"} for e in events):
            raise RuntimeError("CLI did not complete exactly one turn")
        content = final.read_text()
        if not content.strip():
            raise RuntimeError("CLI returned an empty final response")
        usage = finished[0].get("usage")
        if not usage:
            raise RuntimeError("CLI usage was unavailable")
        meta["usage"] = usage
        meta["status"] = "completed"
        write_json(reply_path, {"ok": True, "content": content, "usage": usage, "model": settings["model"], "output_schema_sha256": schema_sha256})
    except Exception as error:
        meta["status"] = "failed"
        meta["error_type"] = type(error).__name__
        meta["error"] = str(error)
        write_json(reply_path, {"ok": False, "error_type": type(error).__name__})
    finally:
        meta["seconds"] = round(time.monotonic() - started, 3)
        write_json(prefix.with_suffix(".cli-meta.json"), meta)


def supervise(command_args: list[str], environment: dict, stdout, stderr, output: Path, settings: dict, runtime: Path, stop_container) -> int:
    handled = set()
    deadline = time.monotonic() + settings["wall_timeout_seconds"]
    with subprocess.Popen(command_args, env=environment, stdout=stdout, stderr=stderr) as process:
        while process.poll() is None:
            if time.monotonic() > deadline:
                stop_container()
                process.wait(timeout=20)
                raise subprocess.TimeoutExpired(command_args, settings["wall_timeout_seconds"])
            for job in sorted((output / "calls").glob("*.codex-job.json")):
                if job in handled:
                    continue
                handled.add(job)
                if len(handled) > settings["max_requests"]:
                    stop_container()
                    raise RuntimeError("CLI task budget exceeded")
                run_job(job, settings, runtime)
            time.sleep(0.1)
        return process.returncode
