#!/usr/bin/env python3
"""Build a deterministic, semantics-free index of name-resolved member calls."""

from __future__ import annotations

from typing import Any
import re


INDEX_VERSION = "name-resolved-callsite-index-v1"
MEMBER_CALL = re.compile(
    r"\b(?P<receiver>[A-Za-z_$][\w$]*)\s*\.\s*"
    r"(?P<method>[A-Za-z_$][\w$]*)\s*(?:\{|\()"
)


def _mask_noncode(source: str) -> str:
    """Mask comments and string contents while preserving line structure."""
    chars = list(source)
    index = 0
    state = "code"
    quote = ""
    while index < len(chars):
        current = chars[index]
        following = chars[index + 1] if index + 1 < len(chars) else ""
        if state == "code":
            if current == "/" and following == "/":
                chars[index] = chars[index + 1] = " "
                state = "line"
                index += 2
                continue
            if current == "/" and following == "*":
                chars[index] = chars[index + 1] = " "
                state = "block"
                index += 2
                continue
            if current in {'"', "'"}:
                quote = current
                chars[index] = " "
                state = "string"
                index += 1
                continue
        elif state == "line":
            if current == "\n":
                state = "code"
            else:
                chars[index] = " "
        elif state == "block":
            if current == "*" and following == "/":
                chars[index] = chars[index + 1] = " "
                state = "code"
                index += 2
                continue
            if current != "\n":
                chars[index] = " "
        else:
            if current == "\\":
                chars[index] = " "
                if index + 1 < len(chars) and chars[index + 1] != "\n":
                    chars[index + 1] = " "
                index += 2
                continue
            if current == quote:
                chars[index] = " "
                state = "code"
            elif current != "\n":
                chars[index] = " "
        index += 1
    return "".join(chars)


def _owner(callables: list[dict[str, Any]], line: int) -> dict[str, Any] | None:
    candidates = [
        item for item in callables
        if item["start_line"] <= line <= item["end_line"]
    ]
    if not candidates:
        return None
    return min(candidates, key=lambda item: (item["end_line"] - item["start_line"], item["start_line"]))


def build_index(source_texts: dict[str, str], outlines: list[dict[str, Any]]) -> dict[str, Any]:
    """Return deterministic rows without inferring types, intent, or authorization."""
    outline_by_file = {item["file"]: item for item in outlines}
    definitions: dict[str, list[dict[str, Any]]] = {}
    for outline in outlines:
        for item in outline["callables"]:
            if item["kind"] != "function" or item["visibility"] not in {"public", "external"}:
                continue
            definitions.setdefault(item["name"], []).append({
                "file": outline["file"],
                "contract": item["contract"],
                "function": item["name"],
                "visibility": item["visibility"],
                "header_tail": item["header_tail"],
                "start_line": item["start_line"],
                "end_line": item["end_line"],
            })
    for values in definitions.values():
        values.sort(key=lambda item: (
            item["file"], item["start_line"], item["contract"] or "", item["function"]
        ))

    rows: list[dict[str, Any]] = []
    for file_name in sorted(source_texts):
        source = source_texts[file_name]
        masked_lines = _mask_noncode(source).splitlines()
        original_lines = source.splitlines()
        callables = outline_by_file[file_name]["callables"]
        for line_number, masked_line in enumerate(masked_lines, 1):
            for match in MEMBER_CALL.finditer(masked_line):
                possible = definitions.get(match.group("method"), [])
                if not possible:
                    continue
                owner = _owner(callables, line_number)
                rows.append({
                    "caller": {
                        "file": file_name,
                        "contract": owner["contract"] if owner else None,
                        "function": owner["name"] if owner else None,
                        "line": line_number,
                    },
                    "receiver_token": match.group("receiver"),
                    "method": match.group("method"),
                    "source_line": original_lines[line_number - 1].strip(),
                    "possible_callees_by_name_only": possible,
                })
    rows.sort(key=lambda item: (
        item["caller"]["file"], item["caller"]["line"],
        item["receiver_token"], item["method"]
    ))
    return {
        "index_version": INDEX_VERSION,
        "derivation": (
            "Lexical receiver.method call sites joined to in-sample public/external "
            "function declarations by method name only; rows do not assert type, reachability, "
            "authorization, equivalence, or vulnerability. Solidity source is authoritative."
        ),
        "row_count": len(rows),
        "rows": rows,
    }
