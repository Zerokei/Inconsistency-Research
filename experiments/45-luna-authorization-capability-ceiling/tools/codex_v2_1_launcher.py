#!/usr/bin/env python3
"""Launch Codex with the experiment 45 local MCP server pre-approved.

The injection applies only when the runner already configured the `authz` stdio
server.  That server exposes only arm-specific, read-only tools and accepts no
filesystem paths.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys


REAL_CODEX = Path(
    "/Applications/ChatGPT.app/Contents/Resources/codex-cli/"
    "CodexCLI.app/Contents/MacOS/codex"
)
SOURCE_TOOLS = {"list_sources", "read_source", "search_source"}
IR_TOOLS = {
    "ir_overview", "ir_entries", "ir_frames", "ir_frame", "ir_search",
    "ir_callers", "ir_callees", "ir_expand", "ir_trace", "ir_state",
    "ir_modifiers", "ir_compare",
}


def enabled_tools(args: list[str]) -> list[str]:
    """Derive the narrow approval allowlist from the frozen MCP arm."""
    prefix = "mcp_servers.authz.args="
    raw = next((item[len(prefix):] for item in args if item.startswith(prefix)), None)
    if raw is None:
        raise RuntimeError("authz MCP args are missing")
    values = json.loads(raw)
    if not isinstance(values, list) or "--arm" not in values:
        raise RuntimeError("authz MCP arm is missing")
    position = values.index("--arm")
    if position + 1 >= len(values) or values[position + 1] not in {"S", "H"}:
        raise RuntimeError("authz MCP arm is invalid")
    arm = values[position + 1]
    return sorted(SOURCE_TOOLS | (IR_TOOLS if arm == "H" else set()))


def effective_args(args: list[str]) -> list[str]:
    if not args or args[0] != "exec":
        return args
    if not any("mcp_servers.authz.command=" in item for item in args):
        return args
    if any("mcp_servers.authz.default_tools_approval_mode=" in item for item in args):
        raise RuntimeError("authz approval policy was already supplied")
    allowlist = enabled_tools(args)
    additions = [
        "-c", 'mcp_servers.authz.default_tools_approval_mode="approve"',
        "-c", f"mcp_servers.authz.enabled_tools={json.dumps(allowlist)}",
        "-c", "mcp_servers.authz.required=true",
        "-c", "mcp_servers.authz.omit_tools_from=[]",
    ]
    position = len(args) - 1 if args[-1] == "-" else len(args)
    return args[:position] + additions + args[position:]


def main() -> int:
    if not REAL_CODEX.is_file():
        raise RuntimeError("real Codex CLI is missing")
    args = effective_args(sys.argv[1:])
    os.execv(str(REAL_CODEX), [str(REAL_CODEX), *args])
    return 127


if __name__ == "__main__":
    raise SystemExit(main())
