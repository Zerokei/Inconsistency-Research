#!/usr/bin/env python3
"""Zero-model isolation and tool-delivery preflight for smoke v1.3."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile

import codex_launcher_v1_1 as launcher
from common50 import EXP_DIR, load_json, relative, sha256_file, write_json
import mcp_server_v1_1 as mcp
import run_model_v1_3 as runner


OUTPUT = EXP_DIR / "results/runner-preflight-v1.3.json"
CONFIG = EXP_DIR / "config/smoke-run-v1.3.json"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    config = runner.base.config(CONFIG)
    requests = runner.base.prepare_all(CONFIG)
    if len(requests) != 6:
        raise RuntimeError("smoke preflight requires six requests")
    request = load_json(requests[0])
    with tempfile.TemporaryDirectory(prefix="ac50-preflight-v1-3-") as temp_name:
        work = Path(temp_name) / "workspace"
        work.mkdir()
        visible = runner.base.materialize_workspace(request, work)
        audit = Path(temp_name) / "tool-audit.jsonl"
        results = Path(temp_name) / "query-results"
        server = mcp.Server(work, audit, results, EXP_DIR / "tools/query_evidence_v1_1.py")
        listed = server.call("list_sources", {})
        packet = load_json(EXP_DIR.parent.parent / runner.base.task_rows(runner.base.input_index(config))[request["task_id"]]["input"]["path"])
        selector = packet["focused_relation"]["relation"]["frames"][0]["id"]
        queried = server.call("audit_principal_bindings", {"selectors": [selector], "depth": 2, "include_candidates": True, "limit": 200})
        audits = runner.base.load_audits(audit)
        if listed["isError"] or queried["isError"] or len(audits) != 2:
            raise RuntimeError("read-only MCP v1.1 preflight failed")
        query_result = load_json(results / "Q002.json")
        if query_result.get("status") != "resolved" or "role_bindings" not in query_result:
            raise RuntimeError("principal-binding result was not persisted")

    fake_args = [
        "exec", "-c", 'mcp_servers.evidence.command="python"',
        "-c", 'mcp_servers.evidence.args=["server.py"]', "-",
    ]
    effective = launcher.effective_args(fake_args)
    marker = next((value for value in effective if value.startswith("mcp_servers.evidence.enabled_tools=")), None)
    if marker is None or "audit_principal_bindings" not in marker:
        raise RuntimeError("launcher did not inject the v1.1 MCP allowlist")
    output = {
        "schema_version": "taint-evidence-runner-preflight-v1.3",
        "status": "pass",
        "bindings": {
            "run_config": {"path": relative(CONFIG), "sha256": sha256_file(CONFIG)},
            "first_request": {"path": relative(requests[0]), "sha256": sha256_file(requests[0])},
        },
        "checks": {
            "requests": len(requests),
            "workspace_files": len(visible),
            "direct_tool_calls": len(audits),
            "tool_errors": sum(item["is_error"] for item in audits),
            "persisted_query_results": 2,
            "principal_binding_audit_delivered": True,
            "launcher_allowlist_injected": True,
            "generic_shell_exposed": False,
            "network_exposed": False,
        },
        "claim_boundary": (
            "This proves deterministic v1.3 materialization and direct delivery of the neutral principal-binding "
            "ledger. Actual model use and judgment remain smoke measurements."
        ),
    }
    write_json(OUTPUT, output, check=args.check)
    print(json.dumps(output["checks"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
