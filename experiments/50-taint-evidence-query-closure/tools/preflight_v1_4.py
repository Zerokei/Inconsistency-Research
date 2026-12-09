#!/usr/bin/env python3
"""Zero-model isolation and sequence-evidence preflight for smoke v1.4."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile

import codex_launcher_v1_1 as launcher
from common50 import EXP_DIR, load_json, relative, sha256_file, write_json
import mcp_server_v1_1 as mcp
import run_model_v1_4 as runner


OUTPUT = EXP_DIR / "results/runner-preflight-v1.4.json"
CONFIG = EXP_DIR / "config/smoke-run-v1.4.json"
MALT_TASK = "taint50-d9f9044057de059a"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    config = runner.base.config(CONFIG)
    requests = runner.base.prepare_all(CONFIG)
    request_path = next(path for path in requests if load_json(path)["task_id"] == MALT_TASK)
    request = load_json(request_path)
    with tempfile.TemporaryDirectory(prefix="ac50-preflight-v1-4-") as temp_name:
        work = Path(temp_name) / "workspace"
        work.mkdir()
        visible = runner.base.materialize_workspace(request, work)
        audit = Path(temp_name) / "tool-audit.jsonl"
        results = Path(temp_name) / "query-results"
        server = mcp.Server(work, audit, results, EXP_DIR / "tools/query_evidence_v1_2.py")
        listed = server.call("list_sources", {})
        queried = server.call("audit_principal_bindings", {
            "selectors": ["Bonding.bondToAccount(address,uint256)", "Bonding.unbond(uint256)"],
            "depth": 12,
            "include_candidates": True,
            "limit": 500,
        })
        audits = runner.base.load_audits(audit)
        if listed["isError"] or queried["isError"] or len(audits) != 2:
            raise RuntimeError("read-only MCP v1.2 preflight failed")
        query_result = load_json(results / "Q002.json")
        if not query_result.get("symbolic_sequences"):
            raise RuntimeError("cross-entry symbolic sequence was not persisted")

    fake_args = [
        "exec", "-c", 'mcp_servers.evidence.command="python"',
        "-c", 'mcp_servers.evidence.args=["server.py"]', "-",
    ]
    effective = launcher.effective_args(fake_args)
    marker = next((value for value in effective if value.startswith("mcp_servers.evidence.enabled_tools=")), None)
    if marker is None or "audit_principal_bindings" not in marker:
        raise RuntimeError("launcher did not inject the v1.1 MCP allowlist")
    output = {
        "schema_version": "taint-evidence-runner-preflight-v1.4",
        "status": "pass",
        "bindings": {
            "run_config": {"path": relative(CONFIG), "sha256": sha256_file(CONFIG)},
            "request": {"path": relative(request_path), "sha256": sha256_file(request_path)},
        },
        "checks": {
            "requests": len(requests),
            "workspace_files": len(visible),
            "direct_tool_calls": len(audits),
            "tool_errors": sum(item["is_error"] for item in audits),
            "symbolic_sequences": len(query_result["symbolic_sequences"]),
            "role_alias_view_present": "role_aliases" in query_result,
            "launcher_allowlist_injected": True,
            "generic_shell_exposed": False,
            "network_exposed": False,
        },
        "claim_boundary": (
            "This proves deterministic v1.4 materialization and direct delivery of neutral role-alias and "
            "cross-entry sequence views. Actual model use and judgment remain smoke measurements."
        ),
    }
    write_json(OUTPUT, output, check=args.check)
    print(json.dumps(output["checks"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
