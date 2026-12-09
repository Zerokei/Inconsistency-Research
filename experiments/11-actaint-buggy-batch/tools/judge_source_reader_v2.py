"""Read-only, allowlisted Solidity source MCP server for Judge screening."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import threading
from pathlib import Path, PurePosixPath
from typing import Any


SCHEMA_VERSION = 1
SERVER_NAME = "actaint-case-sources"
SERVER_VERSION = "2.0.0"
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
MAX_ALLOWED_LINES_PER_READ = 300
MAX_SEARCH_RESULTS = 50


class ReaderError(ValueError):
    def __init__(self, error_code: str, message: str):
        super().__init__(message)
        self.error_code = error_code


def sha256_text(text: str) -> str:
    try:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()
    except UnicodeEncodeError as exc:
        raise ReaderError("invalid_catalog", "Source text is not valid UTF-8 Unicode") from exc


def _canonical_source_path(value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise ReaderError("invalid_path", "Source path must be a non-empty relative .sol path")
    if "\\" in value or ":" in value:
        raise ReaderError("invalid_path", "Source path must use canonical POSIX separators")
    path = PurePosixPath(value)
    if path.is_absolute() or path.as_posix() != value or any(part in {"", ".", ".."} for part in path.parts):
        raise ReaderError("invalid_path", "Source path must be canonical and cannot traverse directories")
    if any(part.casefold() in {"buggy", "fixed", "description", "datasets"} for part in path.parts):
        raise ReaderError("invalid_path", "Source path contains a prohibited dataset or label directory")
    if path.suffix != ".sol":
        raise ReaderError("invalid_path", "Only allowlisted .sol source paths are readable")
    return value


def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class FrozenSourceReader:
    """Serve only text embedded in a frozen catalog; never opens source paths."""

    def __init__(
        self,
        catalog_path: Path | str,
        audit_path: Path | str,
        *,
        max_tool_calls: int = 128,
        max_returned_chars: int = 1_000_000,
        max_lines_per_read: int = 300,
    ) -> None:
        if type(max_tool_calls) is not int or max_tool_calls < 1:
            raise ValueError("max_tool_calls must be a positive integer")
        if type(max_returned_chars) is not int or max_returned_chars < 1:
            raise ValueError("max_returned_chars must be a positive integer")
        if (type(max_lines_per_read) is not int or not 1 <= max_lines_per_read <= MAX_ALLOWED_LINES_PER_READ):
            raise ValueError(f"max_lines_per_read must be in 1..{MAX_ALLOWED_LINES_PER_READ}")

        catalog = Path(catalog_path)
        if catalog.is_symlink() or not catalog.is_file():
            raise ValueError("Catalog must be an existing regular non-symlink file")
        try:
            catalog_doc = json.loads(catalog.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError("Catalog is not valid UTF-8 JSON") from exc
        self.sources = self._load_catalog(catalog_doc)

        self.max_tool_calls = max_tool_calls
        self.max_returned_chars = max_returned_chars
        self.max_lines_per_read = max_lines_per_read
        self.tool_calls_used = 0
        self.returned_chars_used = 0
        self.audit_path = Path(audit_path)
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        if self.audit_path.is_symlink():
            raise ValueError("Audit path cannot be a symlink")
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        try:
            fd = os.open(self.audit_path, flags, 0o600)
        except FileExistsError as exc:
            raise ValueError("Audit path must be new; refusing to overwrite") from exc
        self._audit_stream = os.fdopen(fd, "w", encoding="utf-8")
        self._lock = threading.Lock()

    @staticmethod
    def _load_catalog(doc: Any) -> dict[str, dict[str, Any]]:
        if not isinstance(doc, dict) or set(doc) != {"schema_version", "sources"}:
            raise ValueError("Catalog must contain only schema_version and sources")
        if doc.get("schema_version") != SCHEMA_VERSION or type(doc.get("schema_version")) is not int:
            raise ValueError(f"Catalog schema_version must be {SCHEMA_VERSION}")
        rows = doc.get("sources")
        if not isinstance(rows, list):
            raise ValueError("Catalog sources must be a list")
        sources: dict[str, dict[str, Any]] = {}
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"path", "sha256", "text"}:
                raise ValueError("Each catalog source must contain only path, sha256, and text")
            try:
                path = _canonical_source_path(row.get("path"))
            except ReaderError as exc:
                raise ValueError(f"Invalid catalog source path: {exc}") from exc
            if path in sources:
                raise ValueError(f"Duplicate catalog source path: {path}")
            digest = row.get("sha256")
            text = row.get("text")
            if not isinstance(digest, str) or SHA256_RE.fullmatch(digest) is None:
                raise ValueError(f"Invalid SHA-256 for catalog source: {path}")
            if not isinstance(text, str):
                raise ValueError(f"Catalog source text must be a string: {path}")
            actual = sha256_text(text)
            if actual != digest:
                raise ValueError(f"Source hash mismatch in catalog: {path}")
            # Keep only in-memory text, original digest, and canonical neutral path.
            sources[path] = {"text": text, "sha256": digest, "lines": text.splitlines(keepends=True)}
        return sources

    def close(self) -> None:
        if not self._audit_stream.closed:
            self._audit_stream.flush()
            self._audit_stream.close()

    def _write_audit(self, record: dict[str, Any]) -> None:
        line = _json_text(record)
        with self._lock:
            self._audit_stream.write(line + "\n")
            self._audit_stream.flush()

    def _base_audit(self, tool: str, request_id: Any) -> dict[str, Any]:
        return {"sequence": self.tool_calls_used, "request_id": request_id, "tool": tool}

    def _source(self, raw_path: Any) -> tuple[str, dict[str, Any]]:
        path = _canonical_source_path(raw_path)
        source = self.sources.get(path)
        if source is None:
            raise ReaderError("source_not_found", "Path is not present in the frozen source allowlist")
        return path, source

    def _list_files(self) -> dict[str, Any]:
        files = [
            {"path": path, "sha256": item["sha256"], "line_count": len(item["lines"])}
            for path, item in sorted(self.sources.items())
        ]
        return {"ok": True, "files": files}

    def _search_code(self, arguments: dict[str, Any]) -> dict[str, Any]:
        if set(arguments) - {"query", "literal", "path", "max_results"}:
            raise ReaderError("invalid_params", "search_code received an unsupported argument")
        query = arguments.get("query")
        if not isinstance(query, str) or not query:
            raise ReaderError("invalid_params", "query must be a non-empty literal string")
        literal = arguments.get("literal", True)
        if literal is not True:
            raise ReaderError("invalid_params", "Only literal code search is supported")
        requested_max_results = arguments.get("max_results", 20)
        if type(requested_max_results) is not int or requested_max_results < 1:
            raise ReaderError("invalid_params", "max_results must be a positive integer")
        effective_max_results = min(requested_max_results, MAX_SEARCH_RESULTS)
        requested_path = arguments.get("path")
        if requested_path is None:
            paths = sorted(self.sources)
        else:
            path, _ = self._source(requested_path)
            paths = [path]
        matches: list[dict[str, Any]] = []
        total_matches = 0
        for path in paths:
            for line_number, line in enumerate(self.sources[path]["lines"], start=1):
                if query in line:
                    total_matches += 1
                    if len(matches) < effective_max_results:
                        matches.append({"path": path, "line_number": line_number, "text": line})
        return {
            "ok": True,
            "query_mode": "literal",
            "requested_max_results": requested_max_results,
            "effective_max_results": effective_max_results,
            "max_results_limit": MAX_SEARCH_RESULTS,
            "max_results_capped": requested_max_results != effective_max_results,
            "total_matches": total_matches,
            "returned_matches": len(matches),
            "truncated": total_matches > len(matches),
            "matches": matches,
        }

    def _read_lines(self, arguments: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        if set(arguments) - {"path", "start_line", "end_line"}:
            raise ReaderError("invalid_params", "read_lines received an unsupported argument")
        path, source = self._source(arguments.get("path"))
        start = arguments.get("start_line")
        end = arguments.get("end_line")
        if type(start) is not int or type(end) is not int or start < 1 or end < start:
            raise ReaderError("invalid_line_range", "start_line/end_line must be valid 1-based inclusive integers")
        if end - start + 1 > self.max_lines_per_read:
            raise ReaderError("line_limit_exceeded", f"A read may return at most {self.max_lines_per_read} lines")
        lines = source["lines"]
        if end > len(lines):
            raise ReaderError("invalid_line_range", "Requested end_line exceeds the source line count")
        selected = lines[start - 1:end]
        exact_text = "".join(selected)
        returned_hash = sha256_text(exact_text)
        result = {
            "ok": True,
            "path": path,
            "start_line": start,
            "end_line": end,
            "source_sha256": source["sha256"],
            "returned_text_sha256": returned_hash,
            "lines": [
                {"line_number": start + offset, "text": line}
                for offset, line in enumerate(selected)
            ],
        }
        audit = {
            "path": path,
            "start_line": start,
            "end_line": end,
            "source_sha256": source["sha256"],
            "returned_text_sha256": returned_hash,
        }
        return result, audit

    def call_tool(self, name: Any, arguments: Any, *, request_id: Any = None) -> dict[str, Any]:
        """Execute one MCP tool call and return its JSON result object."""
        tool = name if isinstance(name, str) else "<invalid>"
        with self._lock:
            self.tool_calls_used += 1
            sequence = self.tool_calls_used
        record: dict[str, Any] = {"sequence": sequence, "request_id": request_id, "tool": tool}
        # Preserve the exact input for audit. The normalized cap is recorded separately.
        if isinstance(arguments, dict):
            record["arguments"] = arguments
        try:
            if sequence > self.max_tool_calls:
                raise ReaderError("tool_budget_exhausted", "Maximum tool-call budget has been exhausted")
            if not isinstance(name, str) or not name:
                raise ReaderError("invalid_params", "Tool name must be a non-empty string")
            if not isinstance(arguments, dict):
                raise ReaderError("invalid_params", "Tool arguments must be an object")
            read_audit: dict[str, Any] | None = None
            if name == "list_files":
                if arguments:
                    raise ReaderError("invalid_params", "list_files accepts no arguments")
                result = self._list_files()
            elif name == "search_code":
                result = self._search_code(arguments)
                record["search_result_limit"] = {
                    "requested": result["requested_max_results"],
                    "effective": result["effective_max_results"],
                    "limit": result["max_results_limit"],
                    "capped": result["max_results_capped"],
                }
            elif name == "read_lines":
                result, read_audit = self._read_lines(arguments)
            else:
                raise ReaderError("unknown_tool", "Tool is not available")

            returned_chars = len(_json_text(result))
            if self.returned_chars_used + returned_chars > self.max_returned_chars:
                raise ReaderError(
                    "returned_chars_budget_exhausted",
                    "Tool result exceeds the remaining returned-character budget; no content was returned",
                )
            self.returned_chars_used += returned_chars
            record.update({"ok": True, "returned_chars": returned_chars})
            if read_audit is not None:
                record.update(read_audit)
            self._write_audit(record)
            return result
        except ReaderError as exc:
            record.update({"ok": False, "returned_chars": 0, "error_code": exc.error_code})
            if isinstance(arguments, dict) and isinstance(arguments.get("path"), str):
                # Keep only an already-canonical relative .sol path in the audit.
                try:
                    record["path"] = _canonical_source_path(arguments["path"])
                except ReaderError:
                    pass
            self._write_audit(record)
            return {"ok": False, "error_code": exc.error_code, "message": str(exc)}


TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_files",
        "title": "List frozen Solidity source files",
        "description": "List only source paths in the frozen .sol allowlist, with source hashes and line counts.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "search_code",
        "title": "Search frozen source text",
        "description": "Literal, line-based search in the frozen source allowlist. max_results must be a positive integer; requests above 50 are explicitly capped to 50 and the requested/effective limit is returned. Search results are navigation hints; use read_lines for source evidence.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1},
                "literal": {"type": "boolean", "default": True},
                "path": {"type": "string", "description": "Optional exact allowlisted .sol path"},
                "max_results": {"type": "integer", "minimum": 1, "default": 20},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "read_lines",
        "title": "Read source lines",
        "description": "Read an exact inclusive 1-based line range from one frozen .sol source; maximum range is controlled by server limits.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Exact allowlisted .sol path"},
                "start_line": {"type": "integer", "minimum": 1},
                "end_line": {"type": "integer", "minimum": 1},
            },
            "required": ["path", "start_line", "end_line"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    },
]


def _rpc_error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _dispatch_rpc(request: Any, reader: FrozenSourceReader) -> dict[str, Any] | None:
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
        return _rpc_error(request.get("id") if isinstance(request, dict) else None, -32600, "Invalid JSON-RPC request")
    method = request.get("method")
    request_id = request.get("id")
    params = request.get("params", {})
    is_notification = "id" not in request
    if method == "notifications/initialized":
        return None
    if method == "initialize":
        protocol = params.get("protocolVersion", "2024-11-05") if isinstance(params, dict) else "2024-11-05"
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "protocolVersion": protocol,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                "instructions": "Read-only access to the frozen, in-memory Solidity source allowlist only. Search is navigation; read_lines responses are the citable source evidence. search_code max_results requests above 50 are capped to 50 and report requested/effective limits.",
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": request_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        if not isinstance(params, dict):
            name, arguments = None, None
        else:
            name = params.get("name")
            arguments = params.get("arguments", {})
        result = reader.call_tool(name, arguments, request_id=request_id)
        is_error = result.get("ok") is False
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "content": [{"type": "text", "text": _json_text(result)}],
                "isError": is_error,
            },
        }
    if is_notification:
        return None
    return _rpc_error(request_id, -32601, "Method not found")


def serve_stdio(reader: FrozenSourceReader, stdin: Any = None, stdout: Any = None) -> None:
    source = stdin or sys.stdin
    sink = stdout or sys.stdout
    for raw_line in source:
        line = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else raw_line
        if not line.strip():
            continue
        try:
            request = json.loads(line)
            response = _dispatch_rpc(request, reader)
        except (UnicodeError, json.JSONDecodeError):
            response = _rpc_error(None, -32700, "Parse error")
        if response is not None:
            sink.write(_json_text(response) + "\n")
            sink.flush()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--max-tool-calls", type=int, default=128)
    parser.add_argument("--max-returned-chars", type=int, default=1_000_000)
    parser.add_argument("--max-lines-per-read", type=int, default=300)
    args = parser.parse_args(argv)
    reader: FrozenSourceReader | None = None
    try:
        reader = FrozenSourceReader(
            args.catalog,
            args.audit,
            max_tool_calls=args.max_tool_calls,
            max_returned_chars=args.max_returned_chars,
            max_lines_per_read=args.max_lines_per_read,
        )
        serve_stdio(reader)
        return 0
    except (ValueError, OSError) as exc:
        print(f"judge_source_reader_v2: {exc}", file=sys.stderr)
        return 2
    finally:
        if reader is not None:
            reader.close()


if __name__ == "__main__":
    raise SystemExit(main())
