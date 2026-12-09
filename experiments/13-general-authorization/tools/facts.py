#!/usr/bin/env python3
"""Extract source-grounded, template-neutral Solidity facts from neutral bundles.

The extractor is deliberately lexical. It records syntax and direct lexical
relations; it does not label vulnerabilities or infer protocol intent.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any, Iterable


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
INPUTS = HERE / "inputs"
INDEX_PATH = INPUTS / "index.json"


class FactExtractionError(ValueError):
    pass


@dataclass(frozen=True)
class Token:
    value: str
    start: int
    end: int
    kind: str = "code"


MULTI = ("<<=", ">>=", "**=", "...", "==>", "=>", "==", "!=", "<=", ">=", "&&", "||",
         "++", "--", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<", ">>",
         "**", "->")
IDENT_RE = re.compile(r"[A-Za-z_$][\w$]*")
CONTEXT_PATTERNS = {
    "msg.sender": ("msg", ".", "sender"),
    "tx.origin": ("tx", ".", "origin"),
    "msg.value": ("msg", ".", "value"),
    "block.chainid": ("block", ".", "chainid"),
}
ASSIGNMENTS = {"=", "+=", "-=", "*=", "/=", "%=", "|=", "&=", "^=", "<<=", ">>="}
VISIBILITIES = {"public", "external", "internal", "private"}
DECLARATION_KINDS = {"contract", "library", "interface"}
FUNCTION_KINDS = {"function", "constructor", "receive", "fallback", "modifier"}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stable_id(kind: str, source_hash: str, start: int, end: int, discriminator: str = "") -> str:
    material = f"{kind}\0{source_hash}\0{start}\0{end}\0{discriminator}".encode()
    return f"{kind}-{hashlib.sha256(material).hexdigest()[:16]}"


def source_id_for(file: str, source_hash: str) -> str:
    return f"source-{hashlib.sha256((file + chr(0) + source_hash).encode()).hexdigest()[:16]}"


def lex(source: str) -> list[Token]:
    """Tokenize code while retaining quoted strings as opaque tokens."""
    result: list[Token] = []
    i = 0
    while i < len(source):
        c = source[i]
        if c.isspace():
            i += 1
            continue
        if source.startswith("//", i):
            end = source.find("\n", i + 2)
            i = len(source) if end < 0 else end
            continue
        if source.startswith("/*", i):
            end = source.find("*/", i + 2)
            if end < 0:
                raise FactExtractionError(f"unterminated block comment at offset {i}")
            i = end + 2
            continue
        if c in {'"', "'"}:
            start, quote = i, c
            i += 1
            while i < len(source):
                if source[i] == "\\":
                    i += 2
                    continue
                if source[i] == quote:
                    i += 1
                    break
                i += 1
            else:
                raise FactExtractionError(f"unterminated string at offset {start}")
            result.append(Token(source[start:i], start, i, "string"))
            continue
        ident = IDENT_RE.match(source, i)
        if ident:
            result.append(Token(ident.group(), i, ident.end()))
            i = ident.end()
            continue
        number = re.match(r"(?:0[xX][0-9a-fA-F]+|[0-9]+(?:\.[0-9]+)?)", source[i:])
        if number:
            result.append(Token(number.group(), i, i + len(number.group()), "number"))
            i += len(number.group())
            continue
        op = next((candidate for candidate in MULTI if source.startswith(candidate, i)), None)
        if op:
            result.append(Token(op, i, i + len(op)))
            i += len(op)
            continue
        result.append(Token(c, i, i + 1))
        i += 1
    return result


def line_no(source: str, offset: int) -> int:
    return source.count("\n", 0, max(0, offset)) + 1


def pairs(tokens: list[Token], open_value: str, close_value: str) -> dict[int, int]:
    stack: list[int] = []
    result: dict[int, int] = {}
    for i, token in enumerate(tokens):
        if token.kind != "code":
            continue
        if token.value == open_value:
            stack.append(i)
        elif token.value == close_value:
            if not stack:
                continue
            start = stack.pop()
            result[start] = i
    return result


def split_top_level(tokens: list[Token], start: int, end: int, delimiter: str = ",") -> list[tuple[int, int]]:
    parens, brackets, braces = pairs(tokens, "(", ")"), pairs(tokens, "[", "]"), pairs(tokens, "{", "}")
    close_to_open = {v: k for mapping in (parens, brackets, braces) for k, v in mapping.items()}
    parts: list[tuple[int, int]] = []
    segment = start
    i = start
    while i < end:
        if i in {k for mapping in (parens, brackets, braces) for k in mapping}:
            i = next(mapping[i] for mapping in (parens, brackets, braces) if i in mapping) + 1
            continue
        if i in close_to_open:
            i += 1
            continue
        if tokens[i].value == delimiter:
            parts.append((segment, i))
            segment = i + 1
        i += 1
    if segment < end:
        parts.append((segment, end))
    return parts


def _text(source: str, tokens: list[Token], start: int, end: int) -> str:
    if start >= end:
        return ""
    return source[tokens[start].start:tokens[end - 1].end].strip()


def _ref(source: str, file: str, source_hash: str, start: int, end: int) -> dict[str, Any]:
    a, requested_end = max(0, start), min(len(source), max(start, end))
    b = min(requested_end, a + 700)
    excerpt = source[a:b]
    return {
        "source_id": source_id_for(file, source_hash),
        "file": file,
        "start_line": line_no(source, a),
        "end_line": line_no(source, max(a, b - 1)),
        "start_offset": a,
        "end_offset": b,
        "source_sha256": source_hash,
        "quote": excerpt,
    }


def _source_scope(group: dict[str, Any], file: str) -> dict[str, Any] | None:
    for source in group.get("sources", []):
        if source.get("display_name") == file:
            return source.get("target_scope")
    return None


def _dependency_spans(scope: dict[str, Any] | None) -> list[tuple[int, int, dict[str, Any]]]:
    if not scope:
        return []
    return [(item["start_line"], item["end_line"], item)
            for item in scope.get("dependency_only_sections", [])]


def _scope_role(start_line: int, spans: list[tuple[int, int, dict[str, Any]]]) -> tuple[str, str | None]:
    for first, last, item in spans:
        if first <= start_line <= last:
            return "dependency_only", item.get("original_path")
    return ("audit_target_with_dependency_only_sections" if spans else "audit_target", None)


def _parse_bundle(bundle: str, expected_sample: str, expected_hash: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    actual = sha256(bundle.encode())
    if actual != expected_hash:
        raise FactExtractionError(f"bundle hash mismatch for {expected_sample}")
    prefix = "BEGIN NEUTRAL SMART-CONTRACT SAMPLE\n"
    marker_end = "\nEND SAMPLE METADATA\n"
    if not bundle.startswith(prefix):
        raise FactExtractionError("neutral bundle prefix is malformed")
    metadata_start = len(prefix)
    metadata_end = bundle.find(marker_end, metadata_start)
    if metadata_end < 0:
        raise FactExtractionError("neutral bundle metadata terminator is missing")
    metadata = json.loads(bundle[metadata_start:metadata_end])
    if metadata.get("sample_id") != expected_sample:
        raise FactExtractionError("bundle sample identity mismatch")
    body = bundle[metadata_end + len(marker_end):]
    marker = re.compile(r"\n?BEGIN SOLIDITY SOURCE (.+?) SHA256 ([0-9a-f]{64})\n")
    matches = list(marker.finditer(body))
    if not matches:
        raise FactExtractionError("neutral bundle contains no Solidity sources")
    sources = []
    for index, match in enumerate(matches):
        body_start = match.end()
        body_end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        text = body[body_start:body_end]
        ending = "\nEND SOLIDITY SOURCE\n"
        if text.endswith(ending):
            text = text[:-len(ending)]
        digest = sha256(text.encode())
        if digest != match.group(2):
            raise FactExtractionError(f"source hash mismatch in {match.group(1)}")
        sources.append({"file": match.group(1), "source": text, "sha256": digest})
    return metadata, sources


def _declarations(tokens: list[Token]) -> tuple[list[dict[str, Any]], dict[int, int]]:
    brace_pairs = pairs(tokens, "{", "}")
    declarations = []
    for i, token in enumerate(tokens[:-2]):
        if token.value not in DECLARATION_KINDS or tokens[i + 1].kind != "code":
            continue
        name = tokens[i + 1].value
        opening = next((j for j in range(i + 2, len(tokens)) if tokens[j].value == "{"), None)
        semicolon = next((j for j in range(i + 2, len(tokens)) if tokens[j].value == ";"), None)
        if opening is None or (semicolon is not None and semicolon < opening):
            continue
        closing = brace_pairs.get(opening)
        if closing is None:
            continue
        declarations.append({"kind": token.value, "name": name, "start": i,
                             "open": opening, "close": closing})
    return declarations, brace_pairs


def _function_declarations(tokens: list[Token], braces: dict[int, int], source: str,
                           declarations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    parens = pairs(tokens, "(", ")")
    functions = []
    for i, token in enumerate(tokens):
        if token.value not in FUNCTION_KINDS:
            continue
        owner = _owner(i, declarations)
        if owner is None:
            continue
        # Function-type values can contain the keyword `function`; actual
        # declarations begin at a contract-member statement boundary.
        previous = tokens[i - 1].value if i else None
        if previous not in {None, ";", "}", "{"}:
            continue
        depth = 0
        for prior in range(owner["open"] + 1, i):
            if tokens[prior].value == "{": depth += 1
            elif tokens[prior].value == "}": depth = max(0, depth - 1)
        if depth != 0:
            continue
        if token.value == "function":
            name = tokens[i + 1].value if i + 1 < len(tokens) and tokens[i + 1].value != "(" else "fallback"
            open_paren = i + 2 if name != "fallback" else i + 1
        elif token.value == "modifier":
            name = tokens[i + 1].value if i + 1 < len(tokens) else "modifier"
            open_paren = i + 2
        else:
            name = token.value
            open_paren = i + 1
        if open_paren >= len(tokens) or tokens[open_paren].value != "(" or open_paren not in parens:
            continue
        close_paren = parens[open_paren]
        body_open = None
        terminator = None
        depth = 0
        for j in range(close_paren + 1, len(tokens)):
            value = tokens[j].value
            if value in {"(", "["}:
                depth += 1
            elif value in {")", "]"}:
                depth = max(0, depth - 1)
            elif depth == 0 and value in {"{", ";"}:
                body_open = j if value == "{" else None
                terminator = j
                break
        if terminator is None:
            continue
        body_close = braces.get(body_open) if body_open is not None else None
        end_token = body_close if body_close is not None else terminator
        header_start = i
        header_end = body_open if body_open is not None else terminator
        visibility = next((tokens[k].value for k in range(close_paren + 1, header_end)
                           if tokens[k].value in VISIBILITIES), "default")
        params = []
        for position, (a, b) in enumerate(split_top_level(tokens, open_paren + 1, close_paren)):
            identifiers = [tokens[k].value for k in range(a, b)
                           if tokens[k].kind == "code" and IDENT_RE.fullmatch(tokens[k].value)
                           and tokens[k].value not in {"memory", "calldata", "storage", "payable", "indexed"}]
            pname = identifiers[-1] if len(identifiers) > 1 else None
            params.append({"position": position, "name": pname,
                           "text": _text(source, tokens, a, b),
                           "token_start": a, "token_end": b})
        functions.append({
            "kind": token.value, "name": name, "token_start": i, "header_start": header_start,
            "header_end": header_end, "open_paren": open_paren, "close_paren": close_paren,
            "body_open": body_open, "body_close": body_close, "end_token": end_token,
            "visibility": visibility, "parameters": params,
            "header_text": _text(source, tokens, header_start, header_end),
            "body_text": _text(source, tokens, body_open + 1, body_close) if body_open is not None and body_close is not None else "",
        })
    return functions


def _owner(token_index: int, declarations: list[dict[str, Any]]) -> dict[str, Any] | None:
    eligible = [item for item in declarations if item["open"] < token_index < item["close"]]
    return min(eligible, key=lambda item: item["close"] - item["open"]) if eligible else None


def _state_variables(tokens: list[Token], source: str, declarations: list[dict[str, Any]],
                     functions: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = {}
    fn_ranges = [(item["token_start"], item["end_token"]) for item in functions]
    for contract in declarations:
        i = contract["open"] + 1
        while i < contract["close"]:
            if any(a <= i <= b for a, b in fn_ranges):
                i = next((b + 1 for a, b in fn_ranges if a <= i <= b), i + 1)
                continue
            if tokens[i].value in FUNCTION_KINDS or tokens[i].value in DECLARATION_KINDS:
                i += 1
                continue
            # A top-level semicolon-terminated declaration is a state variable
            # unless it is an event, error, using directive, or type declaration.
            if tokens[i].value in {"event", "error", "using", "struct", "enum", "type"}:
                if tokens[i].value in {"struct", "enum"}:
                    opening = next((j for j in range(i + 1, contract["close"]) if tokens[j].value == "{"), None)
                    if opening is not None and opening in pairs(tokens, "{", "}"):
                        i = pairs(tokens, "{", "}")[opening] + 1
                        continue
                j = i
                depth = 0
                while j < contract["close"]:
                    if tokens[j].value in {"(", "[", "{"}: depth += 1
                    elif tokens[j].value in {")", "]", "}"}: depth = max(0, depth - 1)
                    if tokens[j].value == ";" and depth == 0:
                        break
                    j += 1
                i = j + 1
                continue
            start = i
            paren_depth = bracket_depth = brace_depth = 0
            j = i
            while j < contract["close"]:
                value = tokens[j].value
                if value == "(": paren_depth += 1
                elif value == ")": paren_depth = max(0, paren_depth - 1)
                elif value == "[": bracket_depth += 1
                elif value == "]": bracket_depth = max(0, bracket_depth - 1)
                elif value == "{": brace_depth += 1
                elif value == "}": brace_depth = max(0, brace_depth - 1)
                if value == ";" and not (paren_depth or bracket_depth or brace_depth):
                    break
                if value == "{" and not (paren_depth or bracket_depth) and brace_depth == 1:
                    # Skip struct/enum bodies; mappings and initializers are
                    # still scanned until their semicolon.
                    if tokens[start].value in {"struct", "enum"}:
                        break
                j += 1
            if j >= contract["close"] or tokens[j].value != ";":
                i += 1
                continue
            segment = tokens[start:j]
            names = [t for t in segment if t.kind == "code" and IDENT_RE.fullmatch(t.value)]
            excluded = {"public", "external", "internal", "private", "constant", "immutable",
                        "override", "virtual", "payable", "memory", "calldata", "storage"}
            plausible = [t for t in names if t.value not in excluded]
            if len(plausible) >= 2:
                name = plausible[-1].value
                result.setdefault(name, []).append({"name": name, "contract": contract["name"],
                    "start": segment[0].start, "end": tokens[j].end,
                    "declared_type": source[segment[0].start:tokens[j].end].strip()})
            i = j + 1
    return result


def _top_call_ranges(tokens: list[Token], start: int, end: int) -> dict[int, int]:
    return pairs(tokens[start:end], "(", ")")


def extract_source_facts(source: str, file: str, source_hash: str,
                         target_scope: dict[str, Any] | None = None) -> dict[str, Any]:
    tokens = lex(source)
    declarations, braces = _declarations(tokens)
    functions = _function_declarations(tokens, braces, source, declarations)
    state_vars = _state_variables(tokens, source, declarations, functions)
    spans = _dependency_spans(target_scope)
    diagnostics: list[dict[str, Any]] = []
    lines = source.splitlines(keepends=True)
    for first, last, section in spans:
        section_hash = sha256("".join(lines[first - 1:last]).encode()) if 1 <= first <= last <= len(lines) else None
        if section_hash != section.get("sha256"):
            diagnostics.append({"kind": "scope_hash_mismatch", "section": section.get("original_path"),
                                "expected": section.get("sha256"), "actual": section_hash})

    contracts_out = []
    for declaration in declarations:
        start, end = tokens[declaration["start"]].start, tokens[declaration["close"]].end
        line = line_no(source, start)
        role, original_path = _scope_role(line, spans)
        contracts_out.append({"id": stable_id("contract", source_hash, start, end, declaration["name"]),
                              "name": declaration["name"], "kind": declaration["kind"],
                              "scope_role": role, "dependency_origin": original_path,
                              "source_ref": _ref(source, file, source_hash, start, end)})
    contract_ids = {item["name"]: item["id"] for item in contracts_out}
    state_out = []
    for name, variants in state_vars.items():
        for var in variants:
            role, origin = _scope_role(line_no(source, var["start"]), spans)
            state_out.append({"id": stable_id("state", source_hash, var["start"], var["end"], name),
                              "name": name, "contract_id": contract_ids.get(var["contract"]),
                              "declaration": var["declared_type"],
                              "scope_role": role, "dependency_origin": origin,
                              "source_ref": _ref(source, file, source_hash, var["start"], var["end"])})

    operation_facts = []
    parameter_facts = []
    guard_facts = []
    effect_facts = []
    read_facts = []
    call_facts = []
    context_facts = []
    relation_facts = []
    modifier_names = {item["name"] for item in functions if item["kind"] == "modifier"}

    for function in functions:
        start_tok, end_tok = function["token_start"], function["end_token"]
        start_offset, end_offset = tokens[start_tok].start, tokens[end_tok].end
        operation_id = stable_id("operation", source_hash, start_offset, end_offset,
                                 f"{function['kind']}:{function['name']}")
        owner_contract = _owner(start_tok, declarations)
        role, origin = _scope_role(line_no(source, start_offset), spans)
        in_body = function["body_open"] is not None and function["body_close"] is not None
        body_start = function["body_open"] + 1 if in_body else function["close_paren"] + 1
        body_end = function["body_close"] if in_body else function["close_paren"]
        local_tokens = tokens[body_start:body_end]
        local_start_offset = tokens[body_start].start if local_tokens else tokens[function["close_paren"]].end
        local_end_offset = tokens[body_end - 1].end if local_tokens else local_start_offset
        op_guards, op_effects, op_calls, op_contexts = [], [], [], []

        def statement_end(local_index: int) -> int:
            depth = 0
            for k in range(local_index, len(local_tokens)):
                if local_tokens[k].value in {"(", "[", "{"}: depth += 1
                elif local_tokens[k].value in {")", "]", "}"}: depth = max(0, depth - 1)
                if local_tokens[k].value == ";" and depth == 0:
                    return local_tokens[k].end
            return local_tokens[-1].end if local_tokens else local_start_offset

        for position, param in enumerate(function["parameters"]):
            param_start = tokens[param["token_start"]].start if param["token_start"] < param["token_end"] else start_offset
            param_end = tokens[param["token_end"] - 1].end if param["token_start"] < param["token_end"] else param_start
            p_id = stable_id("parameter", source_hash, start_offset, end_offset,
                             f"{function['name']}:{position}:{param['name'] or ''}")
            parameter_facts.append({"id": p_id, "operation_id": operation_id,
                                    "position": position, "name": param["name"],
                                    "declaration": param["text"],
                                    "source_ref": _ref(source, file, source_hash, param_start, param_end)})

        # Modifier applications are recorded as header facts without interpreting names.
        header_names = [tokens[k] for k in range(function["close_paren"] + 1, function["header_end"])]
        for modifier in sorted(modifier_names):
            match = next((t for t in header_names if t.value == modifier), None)
            if match:
                fact_id = stable_id("guard", source_hash, match.start, match.end, modifier)
                guard_facts.append({"id": fact_id, "operation_id": operation_id,
                                    "kind": "modifier_application", "expression": modifier,
                                    "source_ref": _ref(source, file, source_hash, match.start, match.end),
                                    "certainty": "observed"})
                op_guards.append(fact_id)

        # Predicate facts: require/assert and if conditions. Expressions are
        # preserved as source text; the extractor does not call them auth checks.
        i = body_start
        while i < body_end:
            value = tokens[i].value
            if value in {"require", "assert", "if"} and i + 1 < body_end and tokens[i + 1].value == "(":
                paren_map = pairs(tokens[i + 1:body_end], "(", ")")
                relative_close = paren_map.get(0)
                if relative_close is not None:
                    close = i + 1 + relative_close
                    expr_start = tokens[i + 2].start if i + 2 < close else tokens[i + 1].end
                    expr_end = tokens[close - 1].end if close > i + 2 else expr_start
                    fact_id = stable_id("guard", source_hash, tokens[i].start, tokens[close].end, value)
                    guard_facts.append({"id": fact_id, "operation_id": operation_id,
                                        "kind": value, "expression": source[expr_start:expr_end].strip(),
                                        "source_ref": _ref(source, file, source_hash, tokens[i].start, tokens[close].end),
                                        "certainty": "observed"})
                    op_guards.append(fact_id)
            i += 1

        # Find state-style writes and generic assignments, with lexical target/value.
        state_names = {name for name, items in state_vars.items()
                       if any(item["contract"] == (owner_contract or {}).get("name") for item in items)}
        for i, token in enumerate(local_tokens):
            if token.value == "delete" and i + 1 < len(local_tokens):
                target = local_tokens[i + 1].value
                target_is_state = target in state_names
                end = statement_end(i)
                fact_id = stable_id("effect", source_hash, local_tokens[i].start, local_tokens[i + 1].end,
                                    f"delete:{target}")
                effect_facts.append({"id": fact_id, "operation_id": operation_id, "kind": "delete",
                                     "target": _text(source, tokens, body_start + i + 1, body_start + i + 2),
                                     "target_is_state": target_is_state,
                                     "source_ref": _ref(source, file, source_hash, local_tokens[i].start, end),
                                     "certainty": "lexical"})
                op_effects.append(fact_id)
            if token.value == "selfdestruct":
                end = statement_end(i)
                fact_id = stable_id("effect", source_hash, token.start, end, "selfdestruct")
                effect_facts.append({"id": fact_id, "operation_id": operation_id, "kind": "selfdestruct",
                                     "source_ref": _ref(source, file, source_hash, token.start, end),
                                     "certainty": "lexical"})
                op_effects.append(fact_id)
            if token.kind == "code" and IDENT_RE.fullmatch(token.value) and i + 1 < len(local_tokens):
                if local_tokens[i + 1].value in ASSIGNMENTS | {"++", "--"}:
                    end = statement_end(i)
                    target = token.value
                    target_is_state = target in state_names
                    fact_id = stable_id("effect", source_hash, token.start, end,
                                        f"write:{target}:{local_tokens[i + 1].value}")
                    effect_facts.append({"id": fact_id, "operation_id": operation_id,
                                         "kind": "state_write" if target_is_state else "assignment",
                                         "target": target, "operator": local_tokens[i + 1].value,
                                         "target_is_state": target_is_state,
                                         "source_ref": _ref(source, file, source_hash, token.start, end),
                                         "certainty": "lexical"})
                    op_effects.append(fact_id)
                elif local_tokens[i + 1].value in {"[", "."}:
                    # Track indexed/field targets when the terminal access is written.
                    j = i + 1
                    while j + 1 < len(local_tokens) and local_tokens[j].value in {"[", "."}:
                        if local_tokens[j].value == "[":
                            index_pairs = pairs(local_tokens[j:], "[", "]")
                            close = index_pairs.get(0)
                            if close is None: break
                            j += close + 1
                        else:
                            if j + 1 >= len(local_tokens): break
                            j += 2
                    if j < len(local_tokens) and local_tokens[j].value in ASSIGNMENTS | {"++", "--"}:
                        end = statement_end(i)
                        fact_id = stable_id("effect", source_hash, token.start, end,
                                            f"access-write:{token.value}:{local_tokens[j].value}")
                        effect_facts.append({"id": fact_id, "operation_id": operation_id,
                                             "kind": "state_write" if token.value in state_names else "assignment",
                                             "target": source[token.start:local_tokens[j - 1].end],
                                             "target_is_state": token.value in state_names,
                                             "operator": local_tokens[j].value,
                                             "source_ref": _ref(source, file, source_hash, token.start, end),
                                             "certainty": "lexical"})
                        op_effects.append(fact_id)

        # Calls and generic effects. Parenthesis pairing handles nested args.
        local_pairs = pairs(local_tokens, "(", ")")
        local_braces = pairs(local_tokens, "{", "}")
        for i, token in enumerate(local_tokens):
            if token.value == "emit" and i + 1 < len(local_tokens):
                event_name = local_tokens[i + 1].value
                end = statement_end(i)
                fact_id = stable_id("effect", source_hash, token.start, end, f"emit:{event_name}")
                effect_facts.append({"id": fact_id, "operation_id": operation_id, "kind": "emit",
                                     "name": event_name, "source_ref": _ref(source, file, source_hash, token.start, end),
                                     "certainty": "lexical"})
                op_effects.append(fact_id)
            if token.value == "new" and i + 1 < len(local_tokens):
                end = statement_end(i)
                fact_id = stable_id("effect", source_hash, token.start, end, f"new:{local_tokens[i + 1].value}")
                effect_facts.append({"id": fact_id, "operation_id": operation_id, "kind": "creation",
                                     "expression": source[token.start:end],
                                     "source_ref": _ref(source, file, source_hash, token.start, end), "certainty": "lexical"})
                op_effects.append(fact_id)
            if token.value == "create2":
                fact_id = stable_id("effect", source_hash, token.start, token.end, "create2")
                effect_facts.append({"id": fact_id, "operation_id": operation_id, "kind": "creation_opcode",
                                     "source_ref": _ref(source, file, source_hash, token.start, token.end), "certainty": "lexical"})
                op_effects.append(fact_id)
            if token.kind != "code" or i == 0 or local_tokens[i - 1].value != ".":
                continue
            open_call = i + 1
            if open_call < len(local_tokens) and local_tokens[open_call].value == "{":
                close_options = local_braces.get(open_call)
                if close_options is None:
                    continue
                open_call = close_options + 1
            if open_call >= len(local_tokens) or local_tokens[open_call].value != "(" or open_call not in local_pairs:
                continue
            close = local_pairs[open_call]
            arg_ranges = split_top_level(local_tokens, open_call + 1, close)
            args = [_text(source, local_tokens, a, b) for a, b in arg_ranges]
            target_start = i - 2
            if target_start >= 0 and local_tokens[target_start].value == ")":
                depth = 0
                j = target_start
                while j >= 0:
                    if local_tokens[j].value == ")": depth += 1
                    elif local_tokens[j].value == "(":
                        depth -= 1
                        if depth == 0:
                            target_start = j - 1
                            break
                    j -= 1
            target = source[local_tokens[target_start].start:local_tokens[i - 2].end] if target_start >= 0 else None
            method = token.value
            call_kind = method if method in {"call", "delegatecall", "staticcall", "send", "transfer"} else "member_call"
            call_start = local_tokens[target_start].start if target_start >= 0 else token.start
            call_id = stable_id("call", source_hash, call_start,
                                local_tokens[close].end, f"{target}.{method}")
            call_facts.append({"id": call_id, "operation_id": operation_id, "target_expression": target,
                               "callee": method, "kind": call_kind, "arguments": args,
                               "source_ref": _ref(source, file, source_hash, call_start,
                                                   local_tokens[close].end), "certainty": "lexical"})
            op_calls.append(call_id)

        # Standard identity/context expressions and direct lexical flows.
        for label, sequence in CONTEXT_PATTERNS.items():
            for i in range(0, len(local_tokens) - len(sequence) + 1):
                if tuple(t.value for t in local_tokens[i:i + len(sequence)]) != sequence:
                    continue
                end = local_tokens[i + len(sequence) - 1].end
                fact_id = stable_id("context", source_hash, local_tokens[i].start, end, label)
                context_facts.append({"id": fact_id, "operation_id": operation_id, "expression": label,
                                      "source_ref": _ref(source, file, source_hash, local_tokens[i].start, end),
                                      "certainty": "observed"})
                op_contexts.append(fact_id)

        # Read facts are lexical occurrences of declared state names in bodies.
        op_reads = []
        for i, token in enumerate(local_tokens):
            if token.value not in state_names:
                continue
            if i + 1 < len(local_tokens) and local_tokens[i + 1].value in ASSIGNMENTS | {"++", "--"}:
                continue
            fact_id = stable_id("read", source_hash, token.start, token.end, token.value)
            read_facts.append({"id": fact_id, "operation_id": operation_id, "kind": "state_read",
                               "target": token.value, "source_ref": _ref(source, file, source_hash, token.start, token.end),
                               "certainty": "lexical"})
            op_reads.append(fact_id)

        # Parameters that lexically occur in a guard, call, or effect receive
        # explicit direct-flow edges. No semantic aliasing is inferred.
        for param in parameter_facts:
            if param["operation_id"] != operation_id or not param["name"]:
                continue
            pname = param["name"]
            for fact in guard_facts:
                if fact["operation_id"] == operation_id and re.search(rf"\b{re.escape(pname)}\b", fact.get("expression", "")):
                    relation_facts.append({"id": stable_id("flow", source_hash, start_offset, end_offset,
                                                             f"{param['id']}:{fact['id']}"),
                                           "type": "parameter_occurs_in_guard", "from": param["id"], "to": fact["id"],
                                           "certainty": "lexical"})
            for fact in call_facts:
                if fact["operation_id"] == operation_id and any(re.search(rf"\b{re.escape(pname)}\b", arg) for arg in fact["arguments"]):
                    relation_facts.append({"id": stable_id("flow", source_hash, start_offset, end_offset,
                                                             f"{param['id']}:{fact['id']}"),
                                           "type": "parameter_occurs_in_call", "from": param["id"], "to": fact["id"],
                                           "certainty": "lexical"})
            for fact in effect_facts:
                if fact["operation_id"] == operation_id and re.search(rf"\b{re.escape(pname)}\b", fact["source_ref"]["quote"]):
                    relation_facts.append({"id": stable_id("flow", source_hash, start_offset, end_offset,
                                                             f"{param['id']}:{fact['id']}"),
                                           "type": "parameter_occurs_in_effect", "from": param["id"], "to": fact["id"],
                                           "certainty": "lexical"})
        for context in context_facts:
            if context["operation_id"] != operation_id:
                continue
            expression = context["expression"]
            for section in (guard_facts, call_facts, effect_facts):
                for fact in section:
                    if fact["operation_id"] == operation_id and expression in fact["source_ref"]["quote"]:
                        relation_facts.append({"id": stable_id("flow", source_hash, start_offset, end_offset,
                                                                 f"{context['id']}:{fact['id']}"),
                                               "type": "identity_context_occurs_in_fact",
                                               "from": context["id"], "to": fact["id"],
                                               "certainty": "lexical"})

        externally_reachable = (function["kind"] in {"constructor", "receive", "fallback"}
                                or function["visibility"] in {"public", "external"})
        if function["visibility"] == "default" and function["kind"] == "function":
            diagnostics.append({"kind": "default_visibility_unresolved", "operation": function["name"],
                                "source_ref": _ref(source, file, source_hash, start_offset, end_offset)})
        operation_facts.append({
            "id": operation_id, "contract_id": contract_ids.get((owner_contract or {}).get("name")),
            "name": function["name"], "kind": function["kind"], "visibility": function["visibility"],
            "externally_reachable": externally_reachable,
            "reachability_basis": "lifecycle_entry" if function["kind"] in {"constructor", "receive", "fallback"}
                else "visibility" if function["visibility"] != "default" else "unresolved_default_visibility",
            "body_present": in_body,
            "in_scope_target": role != "dependency_only",
            "auditable_target": role != "dependency_only" and in_body and externally_reachable,
            "parameters": [p for p in parameter_facts if p["operation_id"] == operation_id],
            "modifiers": [g for g in op_guards if next((x for x in guard_facts if x["id"] == g), {}).get("kind") == "modifier_application"],
            "guards": op_guards, "effects": op_effects, "calls": op_calls, "reads": op_reads,
            "contexts": op_contexts, "scope_role": role, "dependency_origin": origin,
            "source_ref": _ref(source, file, source_hash, start_offset, end_offset),
        })

    return {
        "source_id": source_id_for(file, source_hash),
        "file": file, "source_sha256": source_hash,
        "contracts": contracts_out, "state_variables": state_out,
        "operations": operation_facts, "parameters": parameter_facts, "guards": guard_facts,
        "effects": effect_facts, "state_reads": read_facts, "calls": call_facts,
        "identity_contexts": context_facts, "relations": relation_facts,
        "diagnostics": diagnostics,
    }


def facts_for_sample(sample_id: str, *, index_path: Path = INDEX_PATH) -> dict[str, Any]:
    index = json.loads(index_path.read_text(encoding="utf-8"))
    group = next((item for item in index.get("groups", []) if item.get("sample_id") == sample_id), None)
    if group is None:
        raise FactExtractionError(f"unknown sample_id: {sample_id}")
    bundle_path = (ROOT / group["bundle_path"]).resolve()
    try:
        bundle_path.relative_to((ROOT / "experiments").resolve())
    except ValueError as exc:
        raise FactExtractionError("bundle path escapes experiments") from exc
    bundle = bundle_path.read_text(encoding="utf-8")
    metadata, sources = _parse_bundle(bundle, sample_id, group["bundle_sha256"])
    source_facts = []
    for item in sources:
        registered = next((source for source in group.get("sources", [])
                           if source.get("display_name") == item["file"]), None)
        if registered is None or registered.get("sha256") != item["sha256"]:
            raise FactExtractionError(f"source not registered by digest: {item['file']}")
        source_facts.append(extract_source_facts(item["source"], item["file"], item["sha256"],
                                                 registered.get("target_scope")))
    operations = []
    effects = []
    parser_facts = []
    source_inventory = []
    diagnostics = []
    scopes_by_display = {item.get("display_name"): item.get("target_scope")
                         for item in group.get("sources", [])}
    for source in source_facts:
        source_id = source["source_id"]
        target_operation_ids = set()
        source_inventory.append({"source_id": source_id, "file": source["file"],
                                 "source_sha256": source["source_sha256"]})
        diagnostics.extend({"source_id": source_id, **item} for item in source["diagnostics"])
        for operation in source["operations"]:
            if operation["auditable_target"]:
                target_operation_ids.add(operation["id"])
                record = {key: value for key, value in operation.items() if key != "id"}
                operations.append({"operation_id": operation["id"], **record, "source_id": source_id,
                                   "coverage_eligible": operation["externally_reachable"] and operation["body_present"]})
        for effect in source["effects"]:
            effect_scope, _ = _scope_role(effect["source_ref"]["start_line"],
                                          _dependency_spans(scopes_by_display.get(source["file"])))
            if effect["operation_id"] in target_operation_ids and effect_scope != "dependency_only" and (
                    effect["kind"] in {"state_write", "creation", "creation_opcode", "selfdestruct"} or
                    effect["kind"] == "delete" and effect.get("target_is_state")):
                record = {key: value for key, value in effect.items() if key != "id"}
                effects.append({"effect_id": effect["id"], **record, "source_id": source_id,
                                "security_relevance": "syntactic_candidate"})
        # Member calls are retained as call effects with unresolved target
        # semantics, so downstream stages can assess their impact.
        for call in source["calls"]:
            if call["operation_id"] not in target_operation_ids:
                continue
            call_effect_id = stable_id("effect", source["source_sha256"],
                                       call["source_ref"]["start_offset"], call["source_ref"]["end_offset"],
                                       f"call:{call['id']}")
            effects.append({"effect_id": call_effect_id, "operation_id": call["operation_id"],
                            "kind": "call", "call_id": call["id"], "target_expression": call["target_expression"],
                            "callee": call["callee"], "source_id": source_id,
                            "source_ref": call["source_ref"], "certainty": "lexical",
                            "security_relevance": "unclassified_call"})
        for section, kind in (("contracts", "contract"), ("state_variables", "state_variable"),
                              ("operations", "operation_context"), ("parameters", "parameter"),
                              ("guards", "guard"), ("effects", "effect"), ("calls", "call"),
                              ("identity_contexts", "identity_context"), ("relations", "relation"),
                              ("state_reads", "state_read")):
            for item in source[section]:
                record = {key: value for key, value in item.items() if key != "id"}
                parser_facts.append({"fact_id": item["id"], "fact_type": kind, **record, "source_id": source_id})
    return {"schema_version": "authorization-facts-v1", "sample_id": sample_id,
            "input_bundle_sha256": group["bundle_sha256"], "source_count": len(source_facts),
            "sources": source_inventory, "operations": operations, "effects": effects,
            "parser_facts": parser_facts, "source_details": source_facts,
            "diagnostics": diagnostics}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, default=INDEX_PATH)
    parser.add_argument("--sample", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = facts_for_sample(args.sample, index_path=args.index)
    encoded = (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        raise FactExtractionError(f"refusing to overwrite existing output: {args.output}")
    args.output.write_bytes(encoded)
    print(json.dumps({"sample_id": args.sample, "source_count": result["source_count"],
                      "output": str(args.output)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
