#!/usr/bin/env python3
"""Launch Codex with the v1.1 read-only evidence tool set pre-approved."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys


REAL_CODEX = Path(
    "/Applications/ChatGPT.app/Contents/Resources/codex-cli/"
    "CodexCLI.app/Contents/MacOS/codex"
)
ALLOWED_TOOLS = [
    "audit_principal_bindings",
    "compare_authorization_routes",
    "expand_evidence",
    "get_frame",
    "inspect_state",
    "list_sources",
    "read_source",
    "resolve_boundary",
    "search_source",
    "trace_authorization_path",
]


def effective_args(args: list[str]) -> list[str]:
    if not args or args[0] != "exec":
        return args
    if not any("mcp_servers.evidence.command=" in item for item in args):
        return args
    if any("mcp_servers.evidence.default_tools_approval_mode=" in item for item in args):
        raise RuntimeError("evidence approval policy was already supplied")
    additions = [
        "-c", 'mcp_servers.evidence.default_tools_approval_mode="approve"',
        "-c", f"mcp_servers.evidence.enabled_tools={json.dumps(ALLOWED_TOOLS)}",
        "-c", "mcp_servers.evidence.required=true",
        "-c", "mcp_servers.evidence.omit_tools_from=[]",
    ]
    position = len(args) - 1 if args[-1] == "-" else len(args)
    return args[:position] + additions + args[position:]


def main() -> int:
    if not REAL_CODEX.is_file():
        raise RuntimeError("real Codex CLI is missing")
    os.execv(str(REAL_CODEX), [str(REAL_CODEX), *effective_args(sys.argv[1:])])
    return 127


if __name__ == "__main__":
    raise SystemExit(main())
