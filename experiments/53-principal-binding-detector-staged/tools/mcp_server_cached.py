#!/usr/bin/env python3
"""Experiment-53 evidence MCP with deterministic duplicate-query suppression."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any


EXP50_TOOLS = Path(__file__).resolve().parents[2] / "50-taint-evidence-query-closure/tools"
sys.path.insert(0, str(EXP50_TOOLS))
import mcp_server as base  # noqa: E402
import mcp_server_v1_1 as previous  # noqa: E402


class Server(previous.Server):
    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self.completed_queries: dict[str, str] = {}

    def query(self, tool: str, arguments: dict[str, Any]) -> Any:
        key = json.dumps([tool, arguments], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        if key in self.completed_queries:
            return {
                "status": "resolved",
                "evidence_ceiling": "source_confirmable",
                "duplicate_of": self.completed_queries[key],
                "note": "This exact read-only query already completed in the current turn. Reuse the cited prior result instead of requesting the same evidence again.",
            }
        value = super().query(tool, arguments)
        self.completed_queries[key] = f"Q{self.call_index:03d}"
        return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--audit-log", required=True, type=Path)
    parser.add_argument("--result-dir", required=True, type=Path)
    parser.add_argument("--query-tool", required=True, type=Path)
    args = parser.parse_args()
    base.TOOLS = previous.TOOLS
    return base.serve(Server(args.workspace, args.audit_log, args.result_dir, args.query_tool))


if __name__ == "__main__":
    raise SystemExit(main())
