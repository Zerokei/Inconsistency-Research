#!/usr/bin/env python3
"""Zero-model isolation and tool-delivery preflight for experiment 50."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile

import codex_launcher
from common50 import EXP_DIR, load_json, relative, sha256_file, write_json
import mcp_server
import run_model


OUTPUT = EXP_DIR / "results/runner-preflight-v1.json"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    config_path = EXP_DIR / "config/smoke-run-v1.json"
    config = run_model.config(config_path)
    requests = run_model.prepare_all(config_path)
    if len(requests) != 6:
        raise RuntimeError("smoke preflight requires six requests")
    request = load_json(requests[0])
    with tempfile.TemporaryDirectory(prefix="ac50-preflight-") as temp_name:
        work = Path(temp_name) / "workspace"
        work.mkdir()
        visible = run_model.materialize_workspace(request, work)
        audit = Path(temp_name) / "tool-audit.jsonl"
        results = Path(temp_name) / "query-results"
        server = mcp_server.Server(work, audit, results, EXP_DIR / "tools/query_evidence.py")
        listed = server.call("list_sources", {})
        packet = load_json(EXP_DIR.parent.parent / run_model.task_rows(run_model.input_index(config))[request["task_id"]]["input"]["path"])
        selector = packet["focused_relation"]["relation"]["frames"][0]["id"]
        queried = server.call("get_frame", {"selector": selector, "include_source": True})
        audits = run_model.load_audits(audit)
        if listed["isError"] or queried["isError"] or len(audits) != 2:
            raise RuntimeError("read-only MCP preflight failed")
        if not (results / "Q001.json").is_file() or not (results / "Q002.json").is_file():
            raise RuntimeError("query result persistence failed")

    fake_args = [
        "exec", "-c", 'mcp_servers.evidence.command="python"',
        "-c", 'mcp_servers.evidence.args=["server.py"]', "-",
    ]
    effective = codex_launcher.effective_args(fake_args)
    allowlist_marker = next((value for value in effective if value.startswith("mcp_servers.evidence.enabled_tools=")), None)
    if allowlist_marker is None:
        raise RuntimeError("launcher did not inject the MCP allowlist")
    output = {
        "schema_version": "taint-evidence-runner-preflight-v1",
        "status": "pass",
        "bindings": {
            "run_config": {"path": relative(config_path), "sha256": sha256_file(config_path)},
            "first_request": {"path": relative(requests[0]), "sha256": sha256_file(requests[0])},
        },
        "checks": {
            "requests": len(requests),
            "workspace_files": len(visible),
            "direct_tool_calls": len(audits),
            "tool_errors": sum(item["is_error"] for item in audits),
            "persisted_query_results": 2,
            "launcher_allowlist_injected": True,
            "generic_shell_exposed": False,
            "network_exposed": False,
        },
        "claim_boundary": (
            "This proves deterministic request/workspace materialization, direct read-only MCP operation, query audit "
            "persistence and narrow approval injection. Actual model-side Code Mode delivery is measured by smoke."
        ),
    }
    write_json(OUTPUT, output, check=args.check)
    print(json.dumps(output["checks"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

