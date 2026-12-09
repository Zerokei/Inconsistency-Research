"""Single isolated, tool-free source-only rule recovery run. Execute via uv run."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.prompts import RULE_RECOVERY_INSTRUCTIONS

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
    "all_proxy", "no_proxy", "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE",
    "CURL_CA_BUNDLE",
}


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def prepare():
    source_path = ROOT / "datasets/Code4rena/2023-10-ethena/source_code/StakedUSDe.sol"
    source = source_path.read_text()
    numbered = "\n".join(f"{n:04d} | {line}" for n, line in enumerate(source.splitlines(), 1))
    prompt = "BEGIN SOURCE source.sol\n" + numbered + "\nEND SOURCE\n"
    # Guard the generic instructions against accidental target hints. The source
    # itself is complete and unredacted, so naturally contains project identifiers.
    for hint in ["Ethena", "M-01", "StakedUSDe", "FULL_RESTRICTED", "_owner", "_withdraw", "freeze", "冻结"]:
        if hint.casefold() in RULE_RECOVERY_INSTRUCTIONS.casefold():
            raise ValueError(f"Target hint in generic instructions: {hint}")
    request = {
        "model": MODEL, "reasoning_effort": "medium", "sample_id": "source-001",
        "instructions": RULE_RECOVERY_INSTRUCTIONS, "prompt": prompt,
        "source_path": str(source_path.relative_to(ROOT)), "source_sha256": digest(source),
        "instructions_sha256": digest(RULE_RECOVERY_INSTRUCTIONS), "prompt_sha256": digest(prompt),
        "output_path": "experiments/05-source-rule-recovery/results/raw/source-001.txt",
        "model_visible_context": "instructions + numbered full source only; metadata fields are not sent",
        "original_comments_retained": True,
    }
    path = EXP / "requests/source-001.json"
    if path.exists() and json.loads(path.read_text()) != request:
        raise ValueError("Prepared request changed; preserve the old request and use a new experiment")
    save(path, request)
    source_copy = EXP / "inputs/source.sol"
    source_copy.parent.mkdir(parents=True, exist_ok=True)
    if source_copy.exists() and source_copy.read_text() != source:
        raise ValueError("Frozen source copy changed")
    source_copy.write_text(source)
    return request


def run(request, timeout):
    out = ROOT / request["output_path"]
    meta_path = out.with_suffix(".meta.json")
    if meta_path.exists():
        prior = json.loads(meta_path.read_text())
        if (prior.get("status") == "ok" and out.exists()
                and digest(out.read_text()) == prior.get("output_sha256")
                and prior.get("prompt_sha256") == request["prompt_sha256"]
                and prior.get("instructions_sha256") == request["instructions_sha256"]):
            print("SKIP: preserved successful output", flush=True)
            return prior
        raise ValueError("Prior attempt exists; preserve it. No automatic retries or replacement.")
    env = {k: v for k, v in os.environ.items() if k in SAFE_ENV}
    version = subprocess.run([CODEX, "--version"], env=env, capture_output=True, text=True)
    login = subprocess.run([CODEX, "login", "status"], env=env, capture_output=True, text=True)
    if version.returncode or login.returncode or "Logged in using ChatGPT" not in login.stdout + login.stderr:
        raise RuntimeError("Working subscription-backed CLI is required; no inference attempted")
    meta = {
        "status": "running", "sample_id": "source-001", "model": MODEL,
        "reasoning_effort": "medium", "backend": "codex exec", "auth": "ChatGPT",
        "cli_version": version.stdout.strip(), "cli_binary": CODEX,
        "prompt_sha256": request["prompt_sha256"],
        "instructions_sha256": request["instructions_sha256"],
        "source_sha256": request["source_sha256"],
        "started_at": datetime.now(timezone.utc).isoformat(),
        "fresh_session": True, "original_comments_retained": True,
        "disabled_features": DISABLED, "tool_events": [], "errors": [],
    }
    save(meta_path, meta)
    started = time.monotonic()
    print("START source-001; fresh context; tools disabled", flush=True)
    with tempfile.TemporaryDirectory(prefix="source-rule-recovery-") as temp:
        work = Path(temp)
        instructions = work / "instructions.txt"
        instructions.write_text(request["instructions"])
        final = work / "final.txt"
        cmd = [CODEX, "exec", "--strict-config", "--ignore-user-config", "--ignore-rules",
               "--skip-git-repo-check", "--ephemeral", "--sandbox", "read-only", "--json",
               "--color", "never", "--model", MODEL, "--cd", str(work),
               "--output-last-message", str(final)]
        settings = {
            "model_reasoning_effort": "medium", "forced_login_method": "chatgpt",
            "model_provider": "openai", "approval_policy": "never", "web_search": "disabled",
            "project_doc_max_bytes": 0, "skills.max_context_tokens": 1,
            "model_instructions_file": str(instructions), "developer_instructions": "",
            "mcp_servers": {}, "check_for_update_on_startup": False,
        }
        for key, value in settings.items():
            cmd += ["-c", key + "=" + ("{}" if value == {} else json.dumps(value))]
        for feature in DISABLED:
            cmd += ["--disable", feature]
        cmd += ["--enable", "skip_host_skill_discovery", "-"]
        meta["cli_arguments"] = [arg.replace(temp, "<isolated-temp-dir>") for arg in cmd[1:]]
        meta["working_directory_contents"] = ["instructions.txt"]
        save(meta_path, meta)
        try:
            with out.with_suffix(".events.jsonl").open("w") as events, out.with_suffix(".stderr.log").open("w") as stderr:
                result = subprocess.run(cmd, input=request["prompt"], env=env, cwd=work,
                                        stdout=events, stderr=stderr, text=True, timeout=timeout)
            meta["exit_code"] = result.returncode
            for line in out.with_suffix(".events.jsonl").read_text().splitlines():
                event = json.loads(line)
                if event.get("type") == "turn.completed":
                    meta["usage"] = event.get("usage", {})
                if event.get("type") in {"error", "turn.failed"}:
                    meta["errors"].append(event)
                item = event.get("item", {})
                if item.get("type") not in {None, "agent_message", "reasoning", "error"}:
                    meta["tool_events"].append(item)
            text = final.read_text() if final.exists() else ""
            if text:
                out.write_text(text)
                meta["output_sha256"] = digest(text)
                meta["output_chars"] = len(text)
            if result.returncode or meta["errors"] or meta["tool_events"] or not text or not meta.get("usage"):
                raise RuntimeError("Run failed or isolation/output validation failed; inspect preserved artifacts")
            meta["status"] = "ok"
        except Exception as error:
            meta["status"] = "failed"
            meta["errors"].append(str(error))
        meta["latency_seconds"] = round(time.monotonic() - started, 2)
        meta["completed_at"] = datetime.now(timezone.utc).isoformat()
        save(meta_path, meta)
    print(json.dumps({k: meta.get(k) for k in ["status", "cli_version", "latency_seconds", "usage", "errors", "tool_events"]},
                     ensure_ascii=False), flush=True)
    return meta


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--timeout", type=int, default=900)
    args = parser.parse_args()
    request = prepare()
    if args.prepare_only:
        print(json.dumps({k: request[k] for k in ["source_sha256", "instructions_sha256", "prompt_sha256"]}, indent=2))
    else:
        meta = run(request, args.timeout)
        sys.exit(0 if meta["status"] == "ok" else 1)
