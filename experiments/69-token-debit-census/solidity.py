"""Small dependency-free Solidity source structure reader.

This is a lexical reader for frozen-source census work, not a Solidity parser.
It deliberately reports syntax facts only and never infers security properties.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any


@dataclass(frozen=True)
class Token:
    value: str
    start: int
    end: int
    line: int


_TOKEN = re.compile(
    r"(?:0[xX][0-9a-fA-F]+)|(?:[A-Za-z_$][\w$]*)|"
    r"(?:\d+(?:\.\d+)?)|(?:=>|==|!=|<=|>=|&&|\|\||\+\+|--|"
    r"\+=|-=|\*=|/=|<<|>>|:=|\*\*|\.\.\.)|[^\s]"
)


def tokenize(source: str) -> list[Token]:
    """Tokenize code while excluding comments and string/hex-string contents."""
    out: list[Token] = []
    i = 0
    line = 1
    n = len(source)
    while i < n:
        c = source[i]
        if c.isspace():
            if c == "\n":
                line += 1
            i += 1
            continue
        if source.startswith("//", i):
            end = source.find("\n", i)
            i = n if end < 0 else end
            continue
        if source.startswith("/*", i):
            end = source.find("*/", i + 2)
            stop = n if end < 0 else end + 2
            line += source.count("\n", i, stop)
            i = stop
            continue
        # Solidity strings may have unicode/hex prefixes. Skip their contents.
        prefix_start = i
        if c in "uUxX" and i + 1 < n and source[i + 1] in "\"'":
            i += 1
            c = source[i]
        if c in "\"'":
            quote = c
            i += 1
            while i < n:
                if source[i] == "\\":
                    i += 2
                elif source[i] == quote:
                    i += 1
                    break
                else:
                    if source[i] == "\n":
                        line += 1
                    i += 1
            continue
        match = _TOKEN.match(source, i)
        if match is None:
            i += 1
            continue
        value = match.group(0)
        out.append(Token(value, prefix_start, match.end(), line))
        line += source.count("\n", i, match.end())
        i = match.end()
    return out


def _matching(tokens: list[Token], start: int, left: str, right: str) -> int | None:
    depth = 0
    for i in range(start, len(tokens)):
        if tokens[i].value == left:
            depth += 1
        elif tokens[i].value == right:
            depth -= 1
            if depth == 0:
                return i
    return None


def _segments(tokens: list[Token]) -> list[list[Token]]:
    result: list[list[Token]] = []
    current: list[Token] = []
    stack: list[str] = []
    pairs = {")": "(", "]": "[", "}": "{",
    }
    for token in tokens:
        value = token.value
        if value == "," and not stack:
            result.append(current)
            current = []
            continue
        current.append(token)
        if value in "([{":
            stack.append(value)
        elif value in ")]}" and stack and stack[-1] == pairs[value]:
            stack.pop()
    if current:
        result.append(current)
    return result


def _parameters(tokens: list[Token]) -> list[dict[str, Any]]:
    params = []
    for segment in _segments(tokens):
        if not segment:
            continue
        values = [t.value for t in segment]
        name = None
        for i in range(len(segment) - 1, -1, -1):
            if re.fullmatch(r"[A-Za-z_$][\w$]*", values[i]) and values[i] not in {
                "memory", "calldata", "storage", "indexed", "payable",
            }:
                # Last identifier is the name when a type precedes it.
                if i > 0 and values[i - 1] not in {".", "mapping", "function"}:
                    name = values[i]
                    break
        type_tokens = segment[:-1] if name else segment
        params.append({"name": name, "type": " ".join(t.value for t in type_tokens),
                       "line": segment[0].line})
    return params


def parse(source: str) -> dict[str, Any]:
    """Return contract-like declarations and function structure from source."""
    tokens = tokenize(source)
    old_default_public = bool(re.search(r"pragma\s+solidity\s+\^?0\.[0-4](?:\.|\s|;)", source))
    decls: list[dict[str, Any]] = []
    for i, token in enumerate(tokens):
        if token.value not in {"contract", "library", "interface"} or i + 1 >= len(tokens):
            continue
        name = tokens[i + 1].value
        brace = i + 2
        while brace < len(tokens) and tokens[brace].value not in {"{", ";"}:
            brace += 1
        if brace >= len(tokens) or tokens[brace].value != "{":
            continue
        end = _matching(tokens, brace, "{", "}")
        if end is None:
            continue
        header = tokens[i + 2:brace]
        bases = []
        if any(t.value == "is" for t in header):
            at = next(j for j, t in enumerate(header) if t.value == "is")
            bases = [" ".join(t.value for t in part).strip() for part in _segments(header[at + 1:])]
        decls.append({"kind": token.value, "name": name, "bases": bases,
                      "start_line": token.line, "end_line": tokens[end].line,
                      "_open": brace, "_close": end})

    for decl in decls:
        start, end = decl["_open"] + 1, decl["_close"]
        funcs = []
        declared_modifiers = {tokens[j + 1].value for j in range(start, end - 1)
                              if tokens[j].value == "modifier"}
        i = start
        while i < end:
            if tokens[i].value not in {"function", "constructor", "fallback", "receive", "modifier"}:
                i += 1
                continue
            kind = tokens[i].value
            name_i = i + 1
            if kind == "function" and name_i < end and tokens[name_i].value == "(":
                name = "fallback"
                open_paren = name_i
            elif kind in {"fallback", "receive", "constructor"}:
                name = kind
                open_paren = name_i if name_i < end and tokens[name_i].value == "(" else None
            else:
                name = tokens[name_i].value
                open_paren = name_i + 1 if name_i + 1 < end and tokens[name_i + 1].value == "(" else None
                if old_default_public and name == decl["name"]:
                    kind = "constructor"
                    name = "constructor"
            if open_paren is None or open_paren >= end or tokens[open_paren].value != "(":
                i += 1
                continue
            close_paren = _matching(tokens, open_paren, "(", ")")
            if close_paren is None or close_paren >= end:
                i += 1
                continue
            body_open = close_paren + 1
            while body_open < end and tokens[body_open].value not in {"{", ";"}:
                body_open += 1
            if body_open >= end:
                break
            body_close = _matching(tokens, body_open, "{", "}") if tokens[body_open].value == "{" else None
            has_body = body_close is not None
            stop = body_close if has_body else body_open
            header = tokens[close_paren + 1:body_open]
            vals = [t.value for t in header]
            visibility = next((v for v in ("external", "public", "internal", "private") if v in vals), None)
            if visibility is None:
                visibility = "public" if old_default_public else "internal"
            modifiers = []
            j = 0
            while j < len(header):
                if header[j].value == "returns" and j + 1 < len(header) and header[j + 1].value == "(":
                    break
                if re.fullmatch(r"[A-Za-z_$][\w$]*", header[j].value) and header[j].value not in {
                    "external", "public", "internal", "private", "view", "pure", "payable", "constant",
                    "virtual", "override", "returns", "memory", "calldata", "storage",
                }:
                    if header[j].value in declared_modifiers:
                        modifiers.append(header[j].value)
                j += 1
            body = tokens[body_open + 1:body_close] if has_body else []
            return_params = []
            if "returns" in vals:
                ret_at = vals.index("returns") + 1
                if ret_at < len(header) and header[ret_at].value == "(":
                    ret_end = _matching(header, ret_at, "(", ")")
                    if ret_end is not None:
                        return_params = _parameters(header[ret_at + 1:ret_end])
            funcs.append({"name": name, "kind": kind, "visibility": visibility,
                "readonly": any(v in vals for v in ("view", "pure", "constant")),
                "modifiers": modifiers, "parameters": _parameters(tokens[open_paren + 1:close_paren]),
                "returns": return_params,
                "has_body": has_body, "start_line": tokens[i].line, "end_line": tokens[stop].line,
                "start_offset": tokens[i].start, "end_offset": tokens[stop].end,
                "body_tokens": [t.value for t in body], "body_token_lines": [t.line for t in body],
                "body_token_count": len(body),
                "signature": f"{name}({','.join(p['type'] for p in _parameters(tokens[open_paren + 1:close_paren]))})"})
            i = (body_close + 1) if has_body else body_open + 1
        decl["functions"] = funcs
        # Top-level declarations are retained as lexical evidence. Function
        # and modifier bodies are skipped, so local declarations are excluded.
        state = []
        cursor = start
        while cursor < end:
            if tokens[cursor].value in {"function", "constructor", "fallback", "receive", "modifier"}:
                paren = cursor + 1
                while paren < end and tokens[paren].value not in {"(", ";", "{"}:
                    paren += 1
                if paren < end and tokens[paren].value == "(":
                    close = _matching(tokens, paren, "(", ")")
                    if close is not None:
                        body = close + 1
                        while body < end and tokens[body].value not in {"{", ";"}:
                            body += 1
                        if body < end and tokens[body].value == "{":
                            body_end = _matching(tokens, body, "{", "}")
                            cursor = body_end + 1 if body_end is not None else end
                            continue
                        cursor = body + 1
                        continue
            segment_start = cursor
            depth = 0
            while cursor < end:
                value = tokens[cursor].value
                if value == "{":
                    depth += 1
                elif value == "}":
                    depth -= 1
                if value == ";" and depth == 0:
                    break
                cursor += 1
            if cursor < end and tokens[cursor].value == ";":
                state.extend(t.value for t in tokens[segment_start:cursor + 1])
            cursor += 1
        decl["state_tokens"] = state
    for decl in decls:
        decl.pop("_open", None)
        decl.pop("_close", None)
    return {"contracts": decls, "token_count": len(tokens), "source_lines": source.count("\n") + (1 if source else 0)}
