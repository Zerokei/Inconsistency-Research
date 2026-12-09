#!/usr/bin/env python3
"""Experiment-50 MCP v1.1 with principal-binding evidence audit."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from typing import Any

import mcp_server as base


PRINCIPAL_TOOL = {
    "name": "audit_principal_bindings",
    "description": "Build a neutral cross-frame ledger of guard/effect principals and actual-to-formal role bindings. Mechanical differences are not vulnerability judgments.",
    "inputSchema": base.object_schema({
        "selectors": base.SELECTORS,
        "depth": {"type": "integer", "minimum": 0, "maximum": 12, "default": 4},
        "include_candidates": {"type": "boolean", "default": True},
        "limit": {"type": "integer", "minimum": 1, "maximum": 1000, "default": 500},
    }, ["selectors"]),
}
TOOLS = [*base.TOOLS, PRINCIPAL_TOOL]


class Server(base.Server):
    def query(self, tool: str, arguments: dict[str, Any]) -> Any:
        if tool != "audit_principal_bindings":
            return super().query(tool, arguments)
        command = [
            sys.executable,
            str(self.query_tool),
            "--ir", str(self.ir),
            "--index", str(self.index),
            "--sources-root", str(self.sources_root),
            "principal-bindings",
        ]
        for selector in arguments.get("selectors", []):
            command += ["--selector", str(selector)]
        command += ["--depth", str(arguments.get("depth", 4)), "--limit", str(arguments.get("limit", 500))]
        if arguments.get("include_candidates", True):
            command.append("--include-candidates")
        completed = subprocess.run(command, capture_output=True, text=True, timeout=120)
        if completed.returncode:
            raise base.ToolError(completed.stderr.strip() or f"query exited {completed.returncode}")
        return json.loads(completed.stdout)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=base.Path)
    parser.add_argument("--audit-log", required=True, type=base.Path)
    parser.add_argument("--result-dir", required=True, type=base.Path)
    parser.add_argument("--query-tool", required=True, type=base.Path)
    args = parser.parse_args()
    base.TOOLS = TOOLS
    return base.serve(Server(args.workspace, args.audit_log, args.result_dir, args.query_tool))


if __name__ == "__main__":
    raise SystemExit(main())
