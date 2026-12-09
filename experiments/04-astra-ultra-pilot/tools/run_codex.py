"""Ultra detector with delegation / tool-free Medium judge; versioned from experiment 03.

Run with uv run. This is an experiment adapter around the official noninteractive
CLI, not an OpenAI API client. Every invocation uses an empty temporary working
directory, the original baseline instructions, and disabled external tools.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[3]
EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.detection.input_builder import build_project_input
from src.prompts import DETECTION_PROMPT
from src.artifacts import read_json, resolve_path, write_json

MODEL = "gpt-6-astra"
LABEL = "gpt-6-astra-ultra"
PARENT = ROOT / "experiments/02-astra-medium-pilot"
DISABLED_FEATURES = [
    "shell_tool", "unified_exec", "apps", "plugins", "hooks", "multi_agent",
    "browser_use", "browser_use_external", "computer_use", "in_app_browser",
    "image_generation", "memories", "shell_snapshot", "code_mode",
    "code_mode_host", "tool_suggest", "workspace_dependencies", "goals",
]
SAFE_ENV = {
    "PATH", "HOME", "CODEX_HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "LANG", "LC_ALL",
    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
    "http_proxy", "https_proxy", "all_proxy", "no_proxy",
    "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE",
}


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def save_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def validate_request(request: dict) -> None:
    """Keep cached reports immutable and enforce the predeclared paired cohort."""
    effort = request["reasoning_effort"]
    out = resolve_path(request["output_path"], ROOT)
    if request.get("delegation_enabled") is not (effort == "ultra"):
        raise ValueError("Request must explicitly declare its effort-dependent delegation permission")
    if request.get("model") != MODEL or not request.get("instructions"):
        raise ValueError("Astra model and explicit instructions are required")
    if request.get("output_schema"):
        if effort != "medium" or not out.is_relative_to((EXP / "responses/eval").resolve()):
            raise ValueError("Evaluator must use Medium and an experiment 04 response path")
        return
    if (effort != "ultra" or out.name != f"{LABEL}.txt"
            or not out.is_relative_to((EXP / "results/raw").resolve())):
        raise ValueError("Detector must use Ultra and an experiment 04 raw output path")
    aid = request["audit_id"]
    sample = json.loads((EXP / "sample.json").read_text())
    selected = {a["audit_id"]: a for a in sample["audits"]}
    if aid not in selected:
        raise ValueError("Detector audit is outside the frozen successful Medium cohort")
    parent = json.loads((PARENT / "requests/detection" / (aid.replace("/", "__") + ".json")).read_text())
    original = PARENT / "results/raw" / aid / "gpt-6-astra-medium.txt"
    meta = json.loads(original.with_suffix(".meta.json").read_text())
    if (meta.get("status") != "ok" or meta["output_sha256"] != digest(original.read_text())
            or request["prompt"] != parent["prompt"]
            or request["instructions"] != parent["instructions"]
            or digest(request["prompt"]) != selected[aid]["source_bundle_sha256"]
            or digest(request["prompt"]) != meta["prompt_sha256"]
            or digest(request["instructions"]) != meta["instructions_sha256"]):
        raise ValueError("Detector input or original Medium output integrity mismatch")


def run_request(request: dict, timeout: int = 900, codex_bin: str | None = None) -> dict:
    validate_request(request)
    effort = request["reasoning_effort"]
    if effort not in {"medium", "ultra"} or request.get("model") != MODEL:
        raise ValueError("This comparison requires Astra with explicit medium/ultra effort")
    delegation = effort == "ultra"
    disabled = [f for f in DISABLED_FEATURES if not (delegation and f == "multi_agent")]
    out = resolve_path(request["output_path"], ROOT)
    meta_path = out.with_suffix(".meta.json")
    prompt = request["prompt"]
    instructions = request.get("instructions", DETECTION_PROMPT)
    identity = {
        "model_id": MODEL, "reasoning_effort": effort, "delegation_enabled": delegation,
        "prompt_sha256": digest(prompt), "instructions_sha256": digest(instructions),
        "schema_sha256": digest(json.dumps(request.get("output_schema"), sort_keys=True)),
    }
    prior = json.loads(meta_path.read_text()) if meta_path.exists() else None
    if (prior and prior.get("status") == "failed"
            and "flagged for possible cybersecurity risk" in
            json.dumps(prior.get("errors", []), ensure_ascii=False).lower()):
        # A normal resume must preserve terminal platform refusals, not retry them.
        print(f"SKIP BLOCKED {request['audit_id']}", flush=True)
        return prior
    if out.exists() and prior is not None:
        if (prior.get("status") == "ok"
                and prior.get("output_sha256") == digest(out.read_text())
                and all(prior.get(k) == v for k, v in identity.items())):
            print(f"SKIP {request['audit_id']}", flush=True)
            return prior
        raise RuntimeError(f"Existing incomplete or different run: {out}; archive before retrying")
    out.parent.mkdir(parents=True, exist_ok=True)
    # Preserve failed invocations even when they never produced a report.
    if meta_path.exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        for previous in (meta_path, out.with_suffix(".events.jsonl"), out.with_suffix(".stderr.log"), out.with_suffix(".candidate.txt")):
            if previous.exists():
                previous.rename(previous.with_name(previous.name + ".failed-" + stamp))
    env = {k: v for k, v in os.environ.items() if k in SAFE_ENV}
    codex = codex_bin or os.environ.get("CODEX_BIN") or shutil.which("codex")
    if not codex:
        raise RuntimeError("codex CLI not installed")
    login = subprocess.run([codex, "login", "status"], env=env, capture_output=True, text=True)
    if login.returncode or "Logged in using ChatGPT" not in login.stdout + login.stderr:
        raise RuntimeError("ChatGPT subscription login required; API auth is not allowed")
    version = subprocess.run([codex, "--version"], env=env, capture_output=True, text=True).stdout.strip()
    meta = {**identity, "audit_id": request["audit_id"], "model_label": f"{MODEL}-{effort}",
            "backend": "codex exec", "auth": "chatgpt", "cli_version": version,
            "codex_binary": codex,
            "started_at": datetime.now(timezone.utc).isoformat(), "input_chars": len(prompt),
            "status": "running", "disabled_features": disabled,
            "network_tools": "disabled", "fresh_session": True,
            "project_doc_max_bytes": 0, "tool_events": [], "collaboration_events": [],
            "errors": [], "warnings": []}
    save_json(meta_path, meta)
    print(f"START {request['audit_id']} ({len(prompt):,} chars)", flush=True)
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="astra-pilot-") as td:
        tmp = Path(td)
        instruction_path = tmp / "instructions.txt"
        instruction_path.write_text(instructions)
        final = tmp / "final.txt"
        cmd = [codex, "exec", "--strict-config", "--ignore-user-config", "--skip-git-repo-check",
               "--ephemeral", "--sandbox", "read-only", "--json", "--color", "never",
               "--model", MODEL, "--cd", str(tmp), "--output-last-message", str(final)]
        settings = {
            "model_reasoning_effort": effort, "forced_login_method": "chatgpt",
            "model_provider": "openai", "approval_policy": "never",
            "web_search": "disabled",
            "project_doc_max_bytes": 0, "skills.max_context_tokens": 1,
            "model_instructions_file": str(instruction_path),
            "developer_instructions": "",
            "check_for_update_on_startup": False,
        }
        if delegation:
            settings["agents.max_concurrent_threads_per_session"] = 3
        # Per-skill disables complement plugin disabling. No skill instructions
        # or parent repository instructions should enter the detection context.
        skill_paths = []
        for directory in (Path.home() / ".codex/skills", Path.home() / ".agents/skills"):
            if directory.exists():
                skill_paths.extend(str(p.parent) for p in directory.rglob("SKILL.md"))
        if skill_paths:
            settings["skills.config"] = None
        for k, v in settings.items():
            if k == "skills.config":
                value = "[" + ",".join("{path=" + json.dumps(p) + ",enabled=false}" for p in sorted(set(skill_paths))) + "]"
            else:
                value = json.dumps(v)
            cmd.extend(["-c", k + "=" + value])
        for feature in disabled:
            cmd.extend(["--disable", feature])
        if delegation:
            cmd.extend(["--enable", "multi_agent"])
        if request.get("output_schema"):
            schema_path = tmp / "schema.json"
            save_json(schema_path, request["output_schema"])
            cmd.extend(["--output-schema", str(schema_path)])
        cmd.append("-")
        meta["cli_arguments"] = [v.replace(td, "<isolated-temp-dir>") for v in cmd[1:]]
        try:
            events_path = out.with_suffix(".events.jsonl")
            stderr_path = out.with_suffix(".stderr.log")
            with events_path.open("w") as event_file, stderr_path.open("w") as error_file:
                result = subprocess.run(cmd, input=prompt, cwd=tmp, env=env,
                                        stdout=event_file, stderr=error_file,
                                        text=True, timeout=timeout)
            events = events_path.read_text()
            stderr = stderr_path.read_text()
            meta["exit_code"] = result.returncode
            for line in events.splitlines():
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if event.get("type") == "turn.completed":
                    meta["usage"] = event.get("usage", {})
                if event.get("type") in ("error", "turn.failed"):
                    meta["errors"].append(event)
                if event.get("type") == "turn.failed":
                    meta["terminal_failure"] = True
                item = event.get("item", {})
                if item.get("type") == "error":
                    meta["warnings"].append(item.get("message", ""))
                elif delegation and item.get("type") in {"collab_tool_call", "collab_agent_tool_call"}:
                    meta["collaboration_events"].append(item)
                elif item.get("type") not in (None, "agent_message", "reasoning"):
                    meta["tool_events"].append(item)
            text = final.read_text() if final.exists() else ""
            if text.strip():
                # Preserve completed content even if an unfamiliar event fails validation.
                # This permits offline auditing without an extra inference request.
                candidate = out.with_suffix(".candidate.txt")
                candidate.write_text(text)
                meta["candidate_output_sha256"] = digest(text)
            if result.returncode:
                raise RuntimeError(f"Codex exit {result.returncode}: {stderr[-1500:]}")
            if meta.get("terminal_failure"):
                raise RuntimeError("Codex emitted turn.failed")
            if not text.strip():
                raise RuntimeError("No final response")
            if meta["tool_events"]:
                raise RuntimeError("Unexpected tool activity invalidates the external-tool-free experiment")
            if not meta.get("usage"):
                raise RuntimeError("No turn.completed usage event")
            if request.get("output_schema"):
                json.loads(text)
            out.write_text(text)
            candidate.unlink(missing_ok=True)
            meta["output_chars"] = len(text)
            meta["output_sha256"] = digest(text)
            meta["status"] = "ok"
        except Exception as exc:
            meta["status"] = "failed"
            meta["errors"].append(str(exc))
        meta["latency_seconds"] = round(time.monotonic() - start, 2)
        meta["completed_at"] = datetime.now(timezone.utc).isoformat()
        save_json(meta_path, meta)
    print(f"{meta['status'].upper()} {request['audit_id']} {meta['latency_seconds']}s {meta.get('usage', {})}", flush=True)
    return meta


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sample", type=Path, default=EXP / "sample.json")
    p.add_argument("--request-json", type=Path, nargs="+")
    p.add_argument("--audit", action="append")
    p.add_argument("--limit", type=int)
    p.add_argument("--concurrency", type=int, default=2)
    p.add_argument("--timeout", type=int, default=900)
    p.add_argument("--codex-bin")
    p.add_argument("--prepare-only", action="store_true")
    args = p.parse_args()
    if args.request_json:
        requests = [read_json(x, ROOT) for x in args.request_json]
    else:
        data = json.loads(args.sample.read_text())
        audits = data if isinstance(data, list) else data["audits"]
        requests = []
        for a in audits:
            aid = a["audit_id"]
            if args.audit and aid not in args.audit:
                continue
            prompt = build_project_input(ROOT / "datasets" / aid)
            expected_hash = a.get("source_bundle_sha256", a.get("input_sha256"))
            if expected_hash and digest(prompt) != expected_hash:
                raise RuntimeError(f"Source input hash mismatch: {aid}")
            parent_path = PARENT / "requests/detection" / (aid.replace("/", "__") + ".json")
            parent = json.loads(parent_path.read_text())
            medium_output = PARENT / "results/raw" / aid / "gpt-6-astra-medium.txt"
            medium_meta = json.loads(medium_output.with_suffix(".meta.json").read_text())
            if medium_meta.get("status") != "ok":
                raise RuntimeError(f"Only successful parent reports may enter this comparison: {aid}")
            if (parent["prompt"] != prompt or parent["instructions"] != DETECTION_PROMPT
                    or medium_meta["prompt_sha256"] != digest(prompt)
                    or medium_meta["instructions_sha256"] != digest(DETECTION_PROMPT)
                    or medium_meta["output_sha256"] != digest(medium_output.read_text())):
                raise RuntimeError(f"Parent input/output integrity mismatch: {aid}")
            req = {"audit_id": aid, "prompt": prompt, "instructions": DETECTION_PROMPT,
                   "model": MODEL, "reasoning_effort": "ultra", "delegation_enabled": True,
                   "output_path": str(EXP / "results/raw" / aid / f"{LABEL}.txt")}
            request_path = EXP / "requests/detection" / (aid.replace("/", "__") + ".json")
            write_json(request_path, req, ROOT, immutable=True)
            requests.append(req)
    if args.limit:
        requests = requests[:args.limit]
    if args.prepare_only:
        print(f"Prepared {len(requests)} requests")
        return
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        results = list(pool.map(lambda req: run_request(req, args.timeout, args.codex_bin), requests))
    print(json.dumps({"ok": sum(r["status"] == "ok" for r in results), "total": len(results)}))
    if any(r["status"] != "ok" for r in results):
        sys.exit(1)


if __name__ == "__main__":
    main()
