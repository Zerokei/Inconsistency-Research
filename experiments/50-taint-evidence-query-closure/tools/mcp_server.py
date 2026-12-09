#!/usr/bin/env python3
"""Isolated, read-only authorization evidence MCP server for experiment 50."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Callable


MAX_RESULT_BYTES = 512 * 1024
MAX_CALLS = 40
MAX_SOURCE_WINDOW = 400
ANCHOR = re.compile(r"^S[1-9][0-9]*:L[1-9][0-9]*(?:-L[1-9][0-9]*)?$")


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


SELECTOR = {"type": "string", "minLength": 1, "description": "Exact frame ID/signature or a case-insensitive substring."}
SELECTORS = {"type": "array", "minItems": 1, "maxItems": 20, "items": SELECTOR}


TOOLS = [
    {
        "name": "list_sources",
        "description": "List every registered Solidity source in the isolated project.",
        "inputSchema": object_schema({}),
    },
    {
        "name": "read_source",
        "description": "Read an exact inclusive line window from one registered Solidity source.",
        "inputSchema": object_schema({
            "source": {"type": "string", "pattern": "^S[1-9][0-9]*$"},
            "start": {"type": "integer", "minimum": 1},
            "end": {"type": "integer", "minimum": 1},
        }, ["source", "start", "end"]),
    },
    {
        "name": "search_source",
        "description": "Literal search over registered Solidity source, with bounded context and explicit truncation.",
        "inputSchema": object_schema({
            "query": {"type": "string", "minLength": 1},
            "source": {"type": "string", "pattern": "^S[1-9][0-9]*$"},
            "context": {"type": "integer", "minimum": 0, "maximum": 20, "default": 2},
            "limit": {"type": "integer", "minimum": 0, "maximum": 1000, "default": 100},
            "case_sensitive": {"type": "boolean", "default": False},
        }, ["query"]),
    },
    {
        "name": "get_frame",
        "description": "Return complete source-derived facts for a frame selector. Ambiguous selectors return every candidate and never choose silently.",
        "inputSchema": object_schema({"selector": SELECTOR, "include_source": {"type": "boolean", "default": True}}, ["selector"]),
    },
    {
        "name": "expand_evidence",
        "description": "Expand caller/callee/modifier evidence around one or more frame selectors while preserving typed edge facts.",
        "inputSchema": object_schema({
            "selectors": SELECTORS,
            "direction": {"enum": ["forward", "reverse", "both"], "default": "both"},
            "depth": {"type": "integer", "minimum": 0, "maximum": 12, "default": 2},
            "include_candidates": {"type": "boolean", "default": True},
            "limit": {"type": "integer", "minimum": 0, "maximum": 1000, "default": 100},
        }, ["selectors"]),
    },
    {
        "name": "trace_authorization_path",
        "description": "Find bounded call paths and retain caller context, execution context, argument bindings and edge certainty.",
        "inputSchema": object_schema({
            "starts": SELECTORS,
            "goals": SELECTORS,
            "max_depth": {"type": "integer", "minimum": 1, "maximum": 20, "default": 12},
            "edge_policy": {"enum": ["resolved_only", "include_candidates"], "default": "include_candidates"},
            "limit": {"type": "integer", "minimum": 0, "maximum": 100, "default": 20},
        }, ["starts", "goals"]),
    },
    {
        "name": "inspect_state",
        "description": "Return a state declaration, full-project reader/writer frames and matching access records.",
        "inputSchema": object_schema({"selector": SELECTOR}, ["selector"]),
    },
    {
        "name": "compare_authorization_routes",
        "description": "Mechanically compare two frames' guards, effects, principal references, states and modifiers without assigning expected policy.",
        "inputSchema": object_schema({"left": SELECTOR, "right": SELECTOR}, ["left", "right"]),
    },
    {
        "name": "resolve_boundary",
        "description": "Resolve one CALL record to exact implementation candidates or an explicit dependency/deployment ceiling.",
        "inputSchema": object_schema({
            "frame": SELECTOR,
            "record_index": {"type": "integer", "minimum": 0},
        }, ["frame", "record_index"]),
    },
]


class ToolError(RuntimeError):
    pass


def collect_refs(value: Any) -> list[str]:
    refs: set[str] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "source_ref" and isinstance(child, str) and ANCHOR.fullmatch(child):
                refs.add(child)
            refs.update(collect_refs(child))
    elif isinstance(value, list):
        for child in value:
            refs.update(collect_refs(child))
    return sorted(refs)


class Server:
    def __init__(self, workspace: Path, audit_log: Path, result_dir: Path, query_tool: Path):
        self.workspace = workspace.resolve()
        self.audit_log = audit_log.resolve()
        self.result_dir = result_dir.resolve()
        self.query_tool = query_tool.resolve()
        self.ir = self.workspace / "ir/authorization-ir-v4.json"
        self.index = self.workspace / "ir/authorization-evidence-index-v1.json"
        self.sources_root = self.workspace / "sources"
        self.source_map = json.loads((self.workspace / "source-map.json").read_text(encoding="utf-8"))
        self.sources = {item["id"]: item for item in self.source_map["sources"]}
        self.call_index = 0
        for path in (self.ir, self.index, self.query_tool):
            if not path.is_file():
                raise ToolError(f"required evidence artifact missing: {path}")
        self._verify_sources()

    def _verify_sources(self) -> None:
        for source_id, item in self.sources.items():
            path = (self.sources_root / f"{source_id}.sol").resolve()
            path.relative_to(self.workspace)
            raw = path.read_bytes()
            if sha256(raw) != item["sha256"]:
                raise ToolError(f"source hash mismatch: {source_id}")
            if len(raw.decode("utf-8").splitlines()) != item["line_count"]:
                raise ToolError(f"source line count mismatch: {source_id}")

    def source_lines(self, source_id: str) -> list[str]:
        if source_id not in self.sources:
            raise ToolError(f"unknown source ID: {source_id}")
        path = (self.sources_root / f"{source_id}.sol").resolve()
        path.relative_to(self.workspace)
        return path.read_text(encoding="utf-8").splitlines()

    def list_sources(self, _: dict[str, Any]) -> Any:
        return {"status": "resolved", "evidence_ceiling": "source_confirmable", "sources": list(self.sources.values())}

    def read_source(self, arguments: dict[str, Any]) -> Any:
        source = arguments.get("source")
        start = arguments.get("start")
        end = arguments.get("end")
        if not isinstance(source, str) or not isinstance(start, int) or not isinstance(end, int):
            raise ToolError("source/start/end have invalid types")
        if start < 1 or end < start or end - start + 1 > MAX_SOURCE_WINDOW:
            raise ToolError(f"source window must contain 1..{MAX_SOURCE_WINDOW} inclusive lines")
        lines = self.source_lines(source)
        if start > len(lines):
            raise ToolError("start exceeds source length")
        end = min(end, len(lines))
        return {
            "status": "resolved",
            "evidence_ceiling": "source_confirmable",
            "source": source,
            "source_ref": f"{source}:L{start}-L{end}" if start != end else f"{source}:L{start}",
            "display_path": self.sources[source]["display_path"],
            "start": start,
            "end": end,
            "line_count": len(lines),
            "lines": [{"line": number, "text": lines[number - 1]} for number in range(start, end + 1)],
        }

    def search_source(self, arguments: dict[str, Any]) -> Any:
        query = arguments.get("query")
        if not isinstance(query, str) or not query:
            raise ToolError("query must be non-empty")
        requested = arguments.get("source")
        if requested is not None and requested not in self.sources:
            raise ToolError("unknown requested source")
        context = arguments.get("context", 2)
        limit = arguments.get("limit", 100)
        case_sensitive = arguments.get("case_sensitive", False)
        if not isinstance(context, int) or not 0 <= context <= 20:
            raise ToolError("context out of range")
        if not isinstance(limit, int) or not 0 <= limit <= 1000:
            raise ToolError("limit out of range")
        needle = query if case_sensitive else query.casefold()
        matches = []
        for source_id in ([requested] if requested else sorted(self.sources)):
            lines = self.source_lines(source_id)
            for number, line in enumerate(lines, 1):
                haystack = line if case_sensitive else line.casefold()
                if needle not in haystack:
                    continue
                start = max(1, number - context)
                end = min(len(lines), number + context)
                matches.append({
                    "source": source_id,
                    "source_ref": f"{source_id}:L{start}-L{end}" if start != end else f"{source_id}:L{start}",
                    "display_path": self.sources[source_id]["display_path"],
                    "line": number,
                    "text": line,
                    "context_start": start,
                    "context_end": end,
                    "context_lines": [{"line": current, "text": lines[current - 1]} for current in range(start, end + 1)],
                })
        selected = matches if limit == 0 else matches[:limit]
        return {
            "status": "resolved",
            "evidence_ceiling": "source_confirmable",
            "query": query,
            "matches": selected,
            "page": {"returned": len(selected), "total": len(matches), "truncated": bool(limit and len(matches) > limit)},
        }

    def query(self, tool: str, arguments: dict[str, Any]) -> Any:
        mapping = {
            "get_frame": "frame",
            "expand_evidence": "expand",
            "trace_authorization_path": "trace",
            "inspect_state": "state",
            "compare_authorization_routes": "compare",
            "resolve_boundary": "boundary",
        }
        if tool not in mapping:
            raise ToolError(f"unknown evidence query: {tool}")
        command = [
            sys.executable,
            str(self.query_tool),
            "--ir", str(self.ir),
            "--index", str(self.index),
            "--sources-root", str(self.sources_root),
            mapping[tool],
        ]
        if tool == "get_frame":
            command += ["--selector", str(arguments.get("selector", ""))]
            if arguments.get("include_source", True):
                command.append("--include-source")
        elif tool == "expand_evidence":
            for selector in arguments.get("selectors", []):
                command += ["--selector", str(selector)]
            command += ["--direction", str(arguments.get("direction", "both")), "--depth", str(arguments.get("depth", 2)), "--limit", str(arguments.get("limit", 100))]
            if arguments.get("include_candidates", True):
                command.append("--include-candidates")
        elif tool == "trace_authorization_path":
            for selector in arguments.get("starts", []):
                command += ["--start", str(selector)]
            for selector in arguments.get("goals", []):
                command += ["--goal", str(selector)]
            command += [
                "--max-depth", str(arguments.get("max_depth", 12)),
                "--edge-policy", str(arguments.get("edge_policy", "include_candidates")),
                "--limit", str(arguments.get("limit", 20)),
            ]
        elif tool == "inspect_state":
            command += ["--selector", str(arguments.get("selector", ""))]
        elif tool == "compare_authorization_routes":
            command += ["--left", str(arguments.get("left", "")), "--right", str(arguments.get("right", ""))]
        elif tool == "resolve_boundary":
            command += ["--frame", str(arguments.get("frame", "")), "--record-index", str(arguments.get("record_index", -1))]
        completed = subprocess.run(command, capture_output=True, text=True, timeout=120)
        if completed.returncode:
            raise ToolError(completed.stderr.strip() or f"query exited {completed.returncode}")
        return json.loads(completed.stdout)

    def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.call_index += 1
        query_id = f"Q{self.call_index:03d}"
        started = utc()
        is_error = False
        try:
            if self.call_index > MAX_CALLS:
                raise ToolError(f"tool-call ceiling exceeded ({MAX_CALLS})")
            handlers: dict[str, Callable[[dict[str, Any]], Any]] = {
                "list_sources": self.list_sources,
                "read_source": self.read_source,
                "search_source": self.search_source,
            }
            value = handlers[tool](arguments) if tool in handlers else self.query(tool, arguments)
            if not isinstance(value, dict):
                raise ToolError("tool returned non-object")
            value = {"query_id": query_id, **value}
            raw = compact(value).encode()
            if len(raw) > MAX_RESULT_BYTES:
                raise ToolError(f"result exceeds {MAX_RESULT_BYTES} bytes; narrow or paginate the query")
            text = raw.decode()
            status = value.get("status")
            ceiling = value.get("evidence_ceiling")
            refs = collect_refs(value)
        except Exception as exc:
            is_error = True
            value = {"query_id": query_id, "status": "error", "message": str(exc)}
            text = compact(value)
            raw = text.encode()
            status = "error"
            ceiling = None
            refs = []
        self.result_dir.mkdir(parents=True, exist_ok=True)
        result_path = self.result_dir / f"{query_id}.json"
        result_path.write_bytes(raw + b"\n")
        audit = {
            "query_id": query_id,
            "call_index": self.call_index,
            "started_at": started,
            "completed_at": utc(),
            "tool": tool,
            "arguments": arguments,
            "is_error": is_error,
            "status": status,
            "evidence_ceiling": ceiling,
            "source_refs": refs,
            "result_bytes": len(raw),
            "result_sha256": sha256(raw + b"\n"),
            "result_path": str(result_path),
        }
        self.audit_log.parent.mkdir(parents=True, exist_ok=True)
        with self.audit_log.open("a", encoding="utf-8") as handle:
            handle.write(compact(audit) + "\n")
        return {"content": [{"type": "text", "text": text}], "isError": is_error}


def respond(message_id: Any, *, result: Any = None, error: Any = None) -> None:
    message = {"jsonrpc": "2.0", "id": message_id}
    message["error" if error is not None else "result"] = error if error is not None else result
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
                    "serverInfo": {"name": "taint-evidence", "version": "1.0.0"},
                    "instructions": "Read-only source and authorization evidence queries over one isolated project.",
                })
            elif method in {"notifications/initialized", "notifications/cancelled"}:
                continue
            elif method == "ping":
                respond(message_id, result={})
            elif method == "tools/list":
                respond(message_id, result={"tools": TOOLS})
            elif method == "tools/call":
                respond(message_id, result=server.call(str(params.get("name", "")), params.get("arguments") or {}))
            else:
                respond(message_id, error={"code": -32601, "message": f"unknown method: {method}"})
        except Exception as exc:
            if message_id is not None:
                respond(message_id, error={"code": -32000, "message": str(exc)})
            else:
                sys.stderr.write(f"MCP server error: {exc}\n")
                sys.stderr.flush()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--audit-log", type=Path, required=True)
    parser.add_argument("--result-dir", type=Path, required=True)
    parser.add_argument("--query-tool", type=Path, required=True)
    args = parser.parse_args()
    return serve(Server(args.workspace, args.audit_log, args.result_dir, args.query_tool))


if __name__ == "__main__":
    raise SystemExit(main())

