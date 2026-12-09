"""Single isolated, tool-free graph authorization run. Execute via uv run."""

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
from src.prompts import GRAPH_AUTHORIZATION_INSTRUCTIONS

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
    graph_path = ROOT / "docs/analysis/2026-10-19-ethena-source-facts/semantic-graph.json"
    graph = graph_path.read_text()
    snapshot = EXP / "inputs/semantic-graph.json"
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    if snapshot.exists() and snapshot.read_text() != graph:
        raise ValueError("Frozen graph changed; use a new experiment")
    snapshot.write_text(graph)
    parsed = json.loads(graph)
    if parsed["stage"] != "source_semantic_graph":
        raise ValueError("Expected the existing source graph")
    split = graph.rfind("\n", 0, 700000) + 1
    part1, part2 = graph[:split], graph[split:]
    assert part1 + part2 == graph
    base_instructions = (GRAPH_AUTHORIZATION_INSTRUCTIONS
        + "\nThe project JSON is transported as two consecutive data parts. Concatenate part 1 and part 2 verbatim, without their wrapper labels, to obtain the one supplied JSON document. Neither part is a separate JSON document.\nBEGIN GRAPH DATA PART 1 OF 2\n"
        + part1 + "END GRAPH DATA PART 1 OF 2\n")
    prompt = ("BEGIN GRAPH DATA PART 2 OF 2\n" + part2
        + "END GRAPH DATA PART 2 OF 2\nAnalyze the complete concatenated graph using the instructions above.\n")
    assert len(base_instructions) < 1048576 and len(prompt) < 1048576
    for hint in ["Ethena", "M-01", "StakedUSDe", "FULL_RESTRICTED", "_owner", "_withdraw", "freeze", "冻结"]:
        if hint.casefold() in GRAPH_AUTHORIZATION_INSTRUCTIONS.casefold():
            raise ValueError(f"Target hint in generic instructions: {hint}")
    request = {
        "model": MODEL, "reasoning_effort": "medium", "sample_id": "graph-002",
        "instructions": GRAPH_AUTHORIZATION_INSTRUCTIONS, "base_instructions": base_instructions, "prompt": prompt,
        "base_instructions_sha256": digest(base_instructions), "split_offset": split,
        "transport": "Exact original JSON split across base instructions and user text; no content/whitespace removed",
        "graph_path": str(graph_path.relative_to(ROOT)), "graph_sha256": digest(graph),
        "instructions_sha256": digest(GRAPH_AUTHORIZATION_INSTRUCTIONS), "prompt_sha256": digest(prompt),
        "output_path": "experiments/06-graph-authorization/results/raw/graph-002.txt",
        "model_visible_context": "generic instructions + exact graph in two data parts across roles; request metadata, failed-attempt details and evaluation criteria are not sent",
        "original_comments_and_embedded_source_retained": True,
        "payload_transformation": "Lossless two-part framing; concatenated data parts equal original bytes",
        "model_context_window": 872000,
        "model_auto_compact_token_limit": 820000,
    }
    path = EXP / "requests/graph-002.json"
    if path.exists() and json.loads(path.read_text()) != request:
        raise ValueError("Prepared request changed; preserve it and use a new experiment")
    save(path, request)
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
        "status": "running", "sample_id": "graph-002", "model": MODEL,
        "reasoning_effort": "medium", "backend": "codex exec", "auth": "ChatGPT",
        "cli_version": version.stdout.strip(), "cli_binary": CODEX,
        "prompt_sha256": request["prompt_sha256"],
        "instructions_sha256": request["instructions_sha256"],
        "base_instructions_sha256": request["base_instructions_sha256"], "split_offset": request["split_offset"],
        "graph_sha256": request["graph_sha256"],
        "started_at": datetime.now(timezone.utc).isoformat(),
        "transport": request["transport"], "fresh_session": True, "original_comments_and_embedded_source_retained": True,
        "model_context_window": 872000, "model_auto_compact_token_limit": 820000,
        "disabled_features": DISABLED, "tool_events": [], "errors": [], "setup_diagnostics": [], "compaction_events": [],
    }
    save(meta_path, meta)
    started = time.monotonic()
    print("START graph-002; fresh context; tools disabled", flush=True)
    with tempfile.TemporaryDirectory(prefix="graph-authorization-") as temp:
        work = Path(temp)
        instructions = work / "instructions.txt"
        instructions.write_text(request["base_instructions"])
        final = work / "final.txt"
        cmd = [CODEX, "exec", "--strict-config", "--ignore-user-config", "--ignore-rules",
               "--skip-git-repo-check", "--ephemeral", "--sandbox", "read-only", "--json",
               "--color", "never", "--model", MODEL, "--cd", str(work),
               "--output-last-message", str(final)]
        settings = {
            "model_reasoning_effort": "medium", "forced_login_method": "chatgpt",
            "model_context_window": 872000, "model_auto_compact_token_limit": 820000,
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
                if "compact" in str(event.get("type", "")).lower() or "compact" in str(item.get("type", "")).lower():
                    meta["compaction_events"].append(event)
                if item.get("type") == "error":
                    message = item.get("message", "")
                    meta["setup_diagnostics"].append(message)
                    if not message.startswith((
                        "Under-development features enabled: skip_host_skill_discovery.",
                        "Code Mode is unavailable because code-mode host is disabled.",
                        "Exceeded skills context budget. All skill descriptions were removed",
                    )):
                        meta["errors"].append(item)
                if item.get("type") not in {None, "agent_message", "reasoning", "error"}:
                    meta["tool_events"].append(item)
            text = final.read_text() if final.exists() else ""
            if text:
                out.write_text(text)
                meta["output_sha256"] = digest(text)
                meta["output_chars"] = len(text)
            if result.returncode or meta["errors"] or meta["tool_events"] or meta["compaction_events"] or not text or not meta.get("usage"):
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
    parser.add_argument("--timeout", type=int, default=1200)
    args = parser.parse_args()
    request = prepare()
    if args.prepare_only:
        print(json.dumps({k: request[k] for k in ["graph_sha256", "instructions_sha256", "prompt_sha256"]}, indent=2))
    else:
        meta = run(request, args.timeout)
        sys.exit(0 if meta["status"] == "ok" else 1)
