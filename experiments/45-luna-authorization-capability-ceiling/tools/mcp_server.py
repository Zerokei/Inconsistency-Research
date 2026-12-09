#!/usr/bin/env python3
"""Minimal read-only MCP server for isolated experiment 45 workspaces.

The server exposes source navigation in arm S and source navigation plus typed
authorization IR queries in arm H.  It never accepts filesystem paths from the
client and never reads outside the prevalidated workspace.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Callable


MAX_RESULT_BYTES = 3_500_000


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def object_schema(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": required or [],
        "additionalProperties": False,
    }


INTEGER_LIMIT = {"type": "integer", "minimum": 0, "description": "0 requests all matches"}
SELECTOR = {"type": "string", "minLength": 1, "description": "Exact frame ID/name or case-insensitive function/contract substring"}


SOURCE_TOOLS = [
    {
        "name": "list_sources",
        "description": "List every registered Solidity source ID, display path, hash and line count in this isolated project.",
        "inputSchema": object_schema({}),
    },
    {
        "name": "search_source",
        "description": "Case-insensitive literal search over all registered Solidity lines, with bounded context. Set limit=0 for every match.",
        "inputSchema": object_schema({
            "query": {"type": "string", "minLength": 1},
            "source": {"type": "string", "pattern": "^S[1-9][0-9]*$"},
            "context": {"type": "integer", "minimum": 0, "maximum": 20, "default": 2},
            "limit": INTEGER_LIMIT,
            "case_sensitive": {"type": "boolean", "default": False},
        }, ["query"]),
    },
    {
        "name": "read_source",
        "description": "Read an exact inclusive line window from one registered Solidity source. Large files may be read in repeated windows.",
        "inputSchema": object_schema({
            "source": {"type": "string", "pattern": "^S[1-9][0-9]*$"},
            "start": {"type": "integer", "minimum": 1},
            "end": {"type": "integer", "minimum": 1},
        }, ["source", "start", "end"]),
    },
]


IR_TOOLS = [
    {"name": "ir_overview", "description": "Return project IR counts, sources and external-entry summaries.", "inputSchema": object_schema({"limit": INTEGER_LIMIT})},
    {"name": "ir_entries", "description": "Enumerate external entries, optionally filtering by text present in the frame.", "inputSchema": object_schema({"text": {"type": "string"}, "limit": INTEGER_LIMIT})},
    {"name": "ir_frames", "description": "List frame summaries, optionally resolving a selector.", "inputSchema": object_schema({"selector": SELECTOR, "limit": INTEGER_LIMIT})},
    {"name": "ir_frame", "description": "Return complete frame facts, including checks, calls, bindings, effects and modifiers.", "inputSchema": object_schema({"selector": SELECTOR, "limit": INTEGER_LIMIT}, ["selector"])},
    {"name": "ir_search", "description": "Search frame/record JSON facts for text and optionally restrict to one record kind.", "inputSchema": object_schema({"text": {"type": "string", "minLength": 1}, "kind": {"enum": ["READ", "BIND", "CHECK", "CALL", "WRITE", "EFFECT", "RETURN", "UNRESOLVED"]}, "limit": INTEGER_LIMIT}, ["text"])},
    {"name": "ir_callers", "description": "Return direct statically resolved callers of matching frames.", "inputSchema": object_schema({"selector": SELECTOR}, ["selector"])},
    {"name": "ir_callees", "description": "Return direct statically resolved callees of matching frames.", "inputSchema": object_schema({"selector": SELECTOR}, ["selector"])},
    {"name": "ir_expand", "description": "Expand an undirected caller/callee neighborhood around matching frames.", "inputSchema": object_schema({"selector": SELECTOR, "depth": {"type": "integer", "minimum": 0, "maximum": 20, "default": 2}, "limit": INTEGER_LIMIT}, ["selector"])},
    {"name": "ir_trace", "description": "Find statically resolved call paths between two frame selectors.", "inputSchema": object_schema({"start": SELECTOR, "end": SELECTOR, "max_depth": {"type": "integer", "minimum": 1, "maximum": 50, "default": 12}, "limit": INTEGER_LIMIT}, ["start", "end"])},
    {"name": "ir_state", "description": "Find states and read/write/bind/effect records containing the requested text.", "inputSchema": object_schema({"text": {"type": "string", "minLength": 1}, "limit": INTEGER_LIMIT}, ["text"])},
    {"name": "ir_modifiers", "description": "Find modifier applications, optionally filtering by modifier text.", "inputSchema": object_schema({"text": {"type": "string"}, "limit": INTEGER_LIMIT})},
    {"name": "ir_compare", "description": "Return two complete frame sets side by side for authorization comparison.", "inputSchema": object_schema({"left": SELECTOR, "right": SELECTOR}, ["left", "right"])},
]


class ToolError(RuntimeError):
    pass


class Server:
    def __init__(self, workspace: Path, arm: str, audit_log: Path, query_tool: Path):
        self.workspace = workspace.resolve()
        self.arm = arm
        self.audit_log = audit_log.resolve()
        self.query_tool = query_tool.resolve()
        self.source_map = self._load_source_map()
        self.sources = {item["id"]: item for item in self.source_map["sources"]}
        self.call_index = 0
        if arm == "H":
            for path in (self.workspace / "ir/authorization-ir-v4.json", self.query_tool):
                if not path.is_file():
                    raise ToolError(f"required hybrid artifact missing: {path}")

    def _load_source_map(self) -> dict[str, Any]:
        path = self.workspace / "source-map.json"
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict) or not isinstance(value.get("sources"), list):
            raise ToolError("invalid source-map.json")
        for item in value["sources"]:
            source_id = item.get("id")
            if not isinstance(source_id, str):
                raise ToolError("invalid source ID")
            source_path = (self.workspace / "sources" / f"{source_id}.sol").resolve()
            source_path.relative_to(self.workspace)
            raw = source_path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != item.get("sha256"):
                raise ToolError(f"source hash mismatch: {source_id}")
            if len(raw.decode("utf-8").splitlines()) != item.get("line_count"):
                raise ToolError(f"source line count mismatch: {source_id}")
        return value

    def tools(self) -> list[dict[str, Any]]:
        return SOURCE_TOOLS + (IR_TOOLS if self.arm == "H" else [])

    def source_lines(self, source_id: str) -> list[str]:
        if source_id not in self.sources:
            raise ToolError(f"unknown source ID: {source_id}")
        path = (self.workspace / "sources" / f"{source_id}.sol").resolve()
        path.relative_to(self.workspace)
        return path.read_text(encoding="utf-8").splitlines()

    def list_sources(self, _: dict[str, Any]) -> Any:
        return {"sources": self.source_map["sources"]}

    def read_source(self, arguments: dict[str, Any]) -> Any:
        source = str(arguments.get("source", ""))
        start = arguments.get("start")
        end = arguments.get("end")
        if not isinstance(start, int) or not isinstance(end, int) or start < 1 or end < start:
            raise ToolError("start/end must be positive inclusive lines with end >= start")
        lines = self.source_lines(source)
        if start > len(lines):
            raise ToolError(f"start exceeds source length {len(lines)}")
        end = min(end, len(lines))
        return {
            "source": source,
            "display_path": self.sources[source]["display_path"],
            "start": start,
            "end": end,
            "line_count": len(lines),
            "lines": [{"line": number, "text": lines[number - 1]} for number in range(start, end + 1)],
        }

    def search_source(self, arguments: dict[str, Any]) -> Any:
        query = arguments.get("query")
        if not isinstance(query, str) or not query:
            raise ToolError("query must be a non-empty string")
        requested_source = arguments.get("source")
        if requested_source is not None and requested_source not in self.sources:
            raise ToolError(f"unknown source ID: {requested_source}")
        context = arguments.get("context", 2)
        limit = arguments.get("limit", 100)
        case_sensitive = arguments.get("case_sensitive", False)
        if not isinstance(context, int) or not 0 <= context <= 20:
            raise ToolError("context must be between 0 and 20")
        if not isinstance(limit, int) or limit < 0:
            raise ToolError("limit must be zero or a positive integer")
        needle = query if case_sensitive else query.casefold()
        matches = []
        source_ids = [requested_source] if requested_source else sorted(self.sources)
        for source_id in source_ids:
            lines = self.source_lines(source_id)
            for number, line in enumerate(lines, 1):
                haystack = line if case_sensitive else line.casefold()
                if needle not in haystack:
                    continue
                start = max(1, number - context)
                end = min(len(lines), number + context)
                matches.append({
                    "source": source_id,
                    "display_path": self.sources[source_id]["display_path"],
                    "line": number,
                    "text": line,
                    "context_start": start,
                    "context_end": end,
                    "context_lines": [
                        {"line": current, "text": lines[current - 1]}
                        for current in range(start, end + 1)
                    ],
                })
        selected = matches if limit == 0 else matches[:limit]
        return {
            "query": query,
            "source": requested_source,
            "matches": selected,
            "page": {
                "returned": len(selected),
                "total": len(matches),
                "truncated": bool(limit and len(matches) > limit),
                "request_all_hint": "repeat with limit=0" if limit and len(matches) > limit else None,
            },
        }

    def ir_query(self, tool: str, arguments: dict[str, Any]) -> Any:
        if self.arm != "H":
            raise ToolError("IR tools are unavailable in source-only arm")
        command_map: dict[str, tuple[str, list[tuple[str, str, bool]]]] = {
            "ir_overview": ("overview", [("limit", "--limit", False)]),
            "ir_entries": ("entries", [("text", "--text", False), ("limit", "--limit", False)]),
            "ir_frames": ("frames", [("selector", "--selector", False), ("limit", "--limit", False)]),
            "ir_frame": ("frame", [("selector", "--selector", True), ("limit", "--limit", False)]),
            "ir_search": ("search", [("text", "--text", True), ("kind", "--kind", False), ("limit", "--limit", False)]),
            "ir_callers": ("callers", [("selector", "--selector", True)]),
            "ir_callees": ("callees", [("selector", "--selector", True)]),
            "ir_expand": ("expand", [("selector", "--selector", True), ("depth", "--depth", False), ("limit", "--limit", False)]),
            "ir_trace": ("trace", [("start", "--from", True), ("end", "--to", True), ("max_depth", "--max-depth", False), ("limit", "--limit", False)]),
            "ir_state": ("state", [("text", "--text", True), ("limit", "--limit", False)]),
            "ir_modifiers": ("modifiers", [("text", "--text", False), ("limit", "--limit", False)]),
            "ir_compare": ("compare", [("left", "--left", True), ("right", "--right", True)]),
        }
        if tool not in command_map:
            raise ToolError(f"unknown IR tool: {tool}")
        command_name, fields = command_map[tool]
        command = [
            sys.executable,
            str(self.query_tool),
            "--ir",
            str(self.workspace / "ir/authorization-ir-v4.json"),
            "--sources-root",
            str(self.workspace / "sources"),
            command_name,
        ]
        for field, option, required in fields:
            value = arguments.get(field)
            if value is None:
                if required:
                    raise ToolError(f"missing required argument: {field}")
                continue
            if isinstance(value, bool) or not isinstance(value, (str, int)):
                raise ToolError(f"invalid scalar argument: {field}")
            command.extend([option, str(value)])
        completed = subprocess.run(command, capture_output=True, text=True, timeout=120)
        if completed.returncode:
            raise ToolError(completed.stderr.strip() or f"IR query exited {completed.returncode}")
        return json.loads(completed.stdout)

    def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.call_index += 1
        started = utc()
        is_error = False
        try:
            handlers: dict[str, Callable[[dict[str, Any]], Any]] = {
                "list_sources": self.list_sources,
                "search_source": self.search_source,
                "read_source": self.read_source,
            }
            if tool in handlers:
                value = handlers[tool](arguments)
            elif tool.startswith("ir_"):
                value = self.ir_query(tool, arguments)
            else:
                raise ToolError(f"unknown tool: {tool}")
            text = compact(value)
            if len(text.encode()) > MAX_RESULT_BYTES:
                raise ToolError(
                    f"result exceeds operational MCP frame size {MAX_RESULT_BYTES}; narrow the window or use a finite limit"
                )
        except Exception as exc:
            is_error = True
            text = str(exc)
        raw = text.encode()
        audit = {
            "call_index": self.call_index,
            "started_at": started,
            "completed_at": utc(),
            "tool": tool,
            "arguments": arguments,
            "is_error": is_error,
            "result_bytes": len(raw),
            "result_sha256": sha256(raw),
        }
        self.audit_log.parent.mkdir(parents=True, exist_ok=True)
        with self.audit_log.open("a", encoding="utf-8") as handle:
            handle.write(compact(audit) + "\n")
        return {"content": [{"type": "text", "text": text}], "isError": is_error}


def respond(message_id: Any, *, result: Any = None, error: Any = None) -> None:
    message: dict[str, Any] = {"jsonrpc": "2.0", "id": message_id}
    if error is not None:
        message["error"] = error
    else:
        message["result"] = result
    sys.stdout.write(compact(message) + "\n")
    sys.stdout.flush()


def serve(server: Server) -> int:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
            method = message.get("method")
            message_id = message.get("id")
            params = message.get("params") or {}
            if method == "initialize":
                respond(message_id, result={
                    "protocolVersion": params.get("protocolVersion", "2025-06-18"),
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "authorization-evidence", "version": "1.0.0"},
                    "instructions": "Read-only source and authorization-fact queries over exactly one isolated project.",
                })
            elif method in {"notifications/initialized", "notifications/cancelled"}:
                continue
            elif method == "ping":
                respond(message_id, result={})
            elif method == "tools/list":
                respond(message_id, result={"tools": server.tools()})
            elif method == "tools/call":
                name = params.get("name")
                arguments = params.get("arguments") or {}
                if not isinstance(name, str) or not isinstance(arguments, dict):
                    respond(message_id, error={"code": -32602, "message": "invalid tools/call parameters"})
                else:
                    respond(message_id, result=server.call(name, arguments))
            elif message_id is not None:
                respond(message_id, error={"code": -32601, "message": f"method not found: {method}"})
        except Exception as exc:
            message_id = None
            try:
                message_id = json.loads(line).get("id")
            except Exception:
                pass
            if message_id is not None:
                respond(message_id, error={"code": -32603, "message": str(exc)})
            else:
                sys.stderr.write(f"MCP server error: {exc}\n")
                sys.stderr.flush()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--arm", choices=["S", "H"], required=True)
    parser.add_argument("--audit-log", type=Path, required=True)
    parser.add_argument("--query-tool", type=Path, required=True)
    args = parser.parse_args()
    return serve(Server(args.workspace, args.arm, args.audit_log, args.query_tool))


if __name__ == "__main__":
    raise SystemExit(main())

