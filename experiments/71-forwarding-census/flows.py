"""Source-only recovery of caller-selected selectors forwarded through CALL.

The output describes syntax and provenance only. It does not judge whether a
forwarding path is authorized, useful, reachable in a deployment, or harmful.
Analysis is bounded to declarations in one registered Solidity source unit.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import re
import sys
from pathlib import Path
from typing import Any, Iterable


HERE = Path(__file__).resolve().parent
_EXPERIMENT_69 = HERE.parent / "69-token-debit-census"
_EXPERIMENT_70 = HERE.parent / "70-delegated-payer-census"
if str(_EXPERIMENT_69) not in sys.path:
    sys.path.insert(0, str(_EXPERIMENT_69))
if str(_EXPERIMENT_70) not in sys.path:
    sys.path.insert(0, str(_EXPERIMENT_70))

from solidity import parse  # type: ignore[import-not-found]
from accounting import family  # type: ignore[import-not-found]


_IDENTIFIER = re.compile(r"[A-Za-z_$][\w$]*\Z")
_SKIP_CALLS = {
    "if", "for", "while", "do", "return", "emit", "require", "assert",
    "revert", "new", "delete", "keccak256", "sha256", "ecrecover",
    "blockhash", "addmod", "mulmod", "selfdestruct", "type", "address",
}
_PAIRS = {")": "(", "]": "[", "}": "{"}


@dataclass(frozen=True)
class Token:
    value: str
    start: int
    end: int
    line: int


@dataclass(frozen=True, order=True)
class Origin:
    index: int
    name: str
    path: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"index": self.index, "name": self.name, "path": self.path}


@dataclass(frozen=True)
class Payload:
    selector_origins: tuple[Origin, ...]
    data_origins: tuple[Origin, ...]
    encoding_forms: tuple[str, ...]


def _tokenize(source: str, start: int = 0, end: int | None = None) -> list[Token]:
    """Tokenize a source slice while preserving literal strings for ABI checks."""
    if end is None:
        end = len(source)
    result: list[Token] = []
    index = start
    line = source.count("\n", 0, start) + 1
    while index < end:
        char = source[index]
        if char.isspace():
            if char == "\n":
                line += 1
            index += 1
            continue
        if source.startswith("//", index):
            stop = source.find("\n", index, end)
            index = end if stop < 0 else stop
            continue
        if source.startswith("/*", index):
            stop = source.find("*/", index + 2, end)
            next_index = end if stop < 0 else stop + 2
            line += source.count("\n", index, next_index)
            index = next_index
            continue
        token_start = index
        if char in "uUxX" and index + 1 < end and source[index + 1] in "\"'":
            index += 1
            char = source[index]
        if char in "\"'":
            quote = char
            index += 1
            literal: list[str] = []
            while index < end:
                current = source[index]
                if current == "\\" and index + 1 < end:
                    literal.append(source[index + 1])
                    index += 2
                elif current == quote:
                    index += 1
                    break
                else:
                    literal.append(current)
                    if current == "\n":
                        line += 1
                    index += 1
            result.append(Token("STRING:" + "".join(literal), token_start, index, line))
            continue
        match = re.match(
            r"0[xX][0-9a-fA-F]+|[A-Za-z_$][\w$]*|\d+|"
            r"=>|==|!=|<=|>=|&&|\|\||\+\+|--|\+=|-=|\.\.\.|[^\s]",
            source[index:end],
        )
        if match is None:
            index += 1
            continue
        value = match.group(0)
        index += len(value)
        result.append(Token(value, token_start, index, line))
    return result


def _matching(tokens: list[Token], start: int, left: str, right: str) -> int | None:
    depth = 0
    for index in range(start, len(tokens)):
        if tokens[index].value == left:
            depth += 1
        elif tokens[index].value == right:
            depth -= 1
            if depth == 0:
                return index
    return None


def _split_args(tokens: list[Token], open_index: int) -> tuple[list[list[Token]], int] | None:
    close_index = _matching(tokens, open_index, "(", ")")
    if close_index is None:
        return None
    if close_index == open_index + 1:
        return [], close_index
    args: list[list[Token]] = []
    current: list[Token] = []
    stack: list[str] = []
    for token in tokens[open_index + 1:close_index]:
        if token.value == "," and not stack:
            args.append(current)
            current = []
            continue
        current.append(token)
        if token.value in "([{":
            stack.append(token.value)
        elif token.value in ")]}" and stack and stack[-1] == _PAIRS[token.value]:
            stack.pop()
    args.append(current)
    return args, close_index


def _body_tokens(source: str, fn: dict[str, Any]) -> list[Token]:
    tokens = _tokenize(source, int(fn["start_offset"]), int(fn["end_offset"]))
    for index, token in enumerate(tokens):
        if token.value != "function":
            continue
        open_params = next((i for i in range(index + 1, len(tokens)) if tokens[i].value == "("), None)
        if open_params is None:
            return []
        close_params = _matching(tokens, open_params, "(", ")")
        if close_params is None:
            return []
        body_open = next((i for i in range(close_params + 1, len(tokens)) if tokens[i].value in {"{", ";"}), None)
        if body_open is None or tokens[body_open].value != "{":
            return []
        body_close = _matching(tokens, body_open, "{", "}")
        return [] if body_close is None else tokens[body_open + 1:body_close]
    return []


def _arguments_after(tokens: list[Token], index: int) -> tuple[list[list[Token]], int] | None:
    next_index = index + 1
    if next_index < len(tokens) and tokens[next_index].value == "{":
        option_close = _matching(tokens, next_index, "{", "}")
        if option_close is None:
            return None
        next_index = option_close + 1
    elif next_index < len(tokens) and tokens[next_index].value == ".":
        # Solidity 0.4 style: target.call.value(value)(data).
        while next_index < len(tokens) and tokens[next_index].value != "(":
            next_index += 1
        if next_index < len(tokens):
            option_args = _split_args(tokens, next_index)
            if option_args is None:
                return None
            next_index = option_args[1] + 1
    if next_index >= len(tokens) or tokens[next_index].value != "(":
        return None
    return _split_args(tokens, next_index)


def _expression_origins(tokens: list[Token], env: dict[str, set[Origin]], aliases: dict[str, list[Token]], seen: tuple[str, ...] = ()) -> set[Origin]:
    if len(tokens) == 1 and tokens[0].value in aliases:
        if tokens[0].value in seen:
            return set()
        return _expression_origins(aliases[tokens[0].value], env, aliases, (*seen, tokens[0].value))
    result: set[Origin] = set()
    index = 0
    while index < len(tokens):
        if index + 2 < len(tokens) and tokens[index].value == "msg" and tokens[index + 1].value == "." and tokens[index + 2].value == "data":
            result.add(Origin(-1, "msg.data", ""))
            index += 3
            continue
        name = tokens[index].value
        if name not in env:
            index += 1
            continue
        path_parts: list[str] = []
        cursor = index + 1
        while cursor < len(tokens):
            if tokens[cursor].value == "." and cursor + 1 < len(tokens) and _IDENTIFIER.fullmatch(tokens[cursor + 1].value):
                path_parts.append(tokens[cursor + 1].value)
                cursor += 2
            elif tokens[cursor].value == "[":
                close = _matching(tokens, cursor, "[", "]")
                if close is None:
                    break
                path_parts.append("[*]")
                cursor = close + 1
            else:
                break
        suffix = ".".join(path_parts)
        for origin in env[name]:
            if suffix:
                base_path = origin.path
                result.add(Origin(origin.index, origin.name, ".".join(part for part in (base_path, suffix) if part)))
            else:
                result.add(origin)
        index = cursor
    return result


def _parameter_types(fn: dict[str, Any]) -> dict[str, str]:
    return {str(parameter["name"]): str(parameter.get("type", ""))
            for parameter in fn.get("parameters", []) if parameter.get("name")}


def _local_types(tokens: list[Token]) -> dict[str, str]:
    result: dict[str, str] = {}
    index = 0
    while index < len(tokens):
        if tokens[index].value != "=":
            index += 1
            continue
        start = index - 1
        while start >= 0 and tokens[start].value not in {";", "{", "}"}:
            start -= 1
        lhs = tokens[start + 1:index]
        names = [i for i, token in enumerate(lhs) if _IDENTIFIER.fullmatch(token.value)]
        if names:
            name_index = names[-1]
            name = lhs[name_index].value
            type_tokens = [token.value for token in lhs[:name_index]
                           if token.value not in {"memory", "calldata", "storage", "payable", "public", "private", "internal", "external", "constant", "immutable"}]
            if type_tokens:
                result[name] = " ".join(type_tokens)
        index += 1
    return result


def _state_types(declaration: dict[str, Any]) -> dict[str, str]:
    tokens = list(declaration.get("state_tokens", []))
    result: dict[str, str] = {}
    start = 0
    qualifiers = {"public", "private", "internal", "external", "constant", "immutable", "override", "payable"}
    for index, token in enumerate(tokens):
        if token != ";":
            continue
        segment = tokens[start:index]
        start = index + 1
        equal = segment.index("=") if "=" in segment else len(segment)
        declaration_tokens = segment[:equal]
        names = [i for i, value in enumerate(declaration_tokens) if _IDENTIFIER.fullmatch(value) and value not in qualifiers]
        if not names:
            continue
        name_index = names[-1]
        name = declaration_tokens[name_index]
        type_tokens = [value for value in declaration_tokens[:name_index] if value not in qualifiers]
        if type_tokens:
            result[name] = " ".join(type_tokens)
    return result


def _struct_members(source: str) -> dict[str, dict[str, str]]:
    """Recover simple `struct S { T member; }` member types lexically."""
    tokens = _tokenize(source)
    result: dict[str, dict[str, str]] = {}
    index = 0
    ignored = {"memory", "calldata", "storage", "payable", "public", "private", "internal", "external"}
    while index + 2 < len(tokens):
        if tokens[index].value != "struct" or not _IDENTIFIER.fullmatch(tokens[index + 1].value) or tokens[index + 2].value != "{":
            index += 1
            continue
        close = _matching(tokens, index + 2, "{", "}")
        if close is None:
            break
        members: dict[str, str] = {}
        for segment in _split_top_level_semicolons(tokens[index + 3:close]):
            names = [i for i, token in enumerate(segment) if _IDENTIFIER.fullmatch(token.value) and token.value not in ignored]
            if len(names) < 2:
                continue
            name_index = names[-1]
            member = segment[name_index].value
            type_name = " ".join(token.value for token in segment[:name_index] if token.value not in ignored)
            if type_name:
                members[member] = type_name
        result[tokens[index + 1].value] = members
        index = close + 1
    return result


def _split_top_level_semicolons(tokens: list[Token]) -> list[list[Token]]:
    parts: list[list[Token]] = []
    current: list[Token] = []
    stack: list[str] = []
    for token in tokens:
        if token.value == ";" and not stack:
            if current:
                parts.append(current)
            current = []
            continue
        current.append(token)
        if token.value in "([{":
            stack.append(token.value)
        elif token.value in ")]}":
            if stack and stack[-1] == _PAIRS[token.value]:
                stack.pop()
    if current:
        parts.append(current)
    return parts


def _is_address_type(type_name: str | None) -> bool:
    if type_name is None:
        return False
    return type_name.strip().split()[0] == "address"


def _is_payload_type(type_name: str) -> bool:
    return bool(re.match(r"^(?:bytes|string)(?:\s|\[|$)", type_name.strip()))


def _is_low_level_call(site: dict[str, Any], fn: dict[str, Any], declaration: dict[str, Any], declarations: dict[str, dict[str, Any]], lineage: list[str], body_tokens: list[Token], structs: dict[str, dict[str, str]]) -> bool:
    target = site["target_tokens"]
    if not target:
        return False
    if target[0].value in {"address", "payable"} and len(target) > 1 and target[1].value == "(":
        return True
    if len(target) == 1 and target[0].value == "this":
        return False
    if not _IDENTIFIER.fullmatch(target[0].value):
        return False
    name = target[0].value
    type_map = _parameter_types(fn)
    type_map.update(_local_types(body_tokens))
    for declaration_name in lineage:
        if declaration_name in declarations:
            type_map.update(_state_types(declarations[declaration_name]))
    value_type = type_map.get(name)
    cursor = 1
    while cursor + 1 < len(target):
        if target[cursor].value != ".":
            return False
        member_type = structs.get(_normalize_type(value_type or ""), {}).get(target[cursor + 1].value)
        if member_type is None:
            return False
        value_type = member_type
        cursor += 2
    return _is_address_type(value_type)


def _prepare_locals(tokens: list[Token], env: dict[str, set[Origin]]) -> tuple[dict[str, list[Token]], dict[str, set[Origin]]]:
    aliases: dict[str, list[Token]] = {}
    local_env = {name: set(origins) for name, origins in env.items()}
    index = 0
    while index < len(tokens):
        if tokens[index].value != "=":
            index += 1
            continue
        statement_start = index - 1
        while statement_start >= 0 and tokens[statement_start].value not in {";", "{", "}"}:
            statement_start -= 1
        lhs = tokens[statement_start + 1:index]
        rhs_end = index + 1
        depth: list[str] = []
        while rhs_end < len(tokens):
            value = tokens[rhs_end].value
            if value == ";" and not depth:
                break
            if value in "([{":
                depth.append(value)
            elif value in ")]}":
                if depth and depth[-1] == _PAIRS[value]:
                    depth.pop()
            rhs_end += 1
        rhs = tokens[index + 1:rhs_end]
        if not rhs:
            index = rhs_end + 1
            continue
        lhs_names = [token.value for token in lhs if _IDENTIFIER.fullmatch(token.value)]
        decode_call = next((i for i in range(len(rhs) - 2) if rhs[i].value == "abi" and rhs[i + 1].value == "." and rhs[i + 2].value == "decode"), None)
        if len(lhs_names) > 1 and decode_call is not None:
            lhs_open = next((i for i, token in enumerate(lhs) if token.value == "("), None)
            lhs_args = _split_args(lhs, lhs_open) if lhs_open is not None else None
            decoded_names = [next((token.value for token in reversed(group) if _IDENTIFIER.fullmatch(token.value)), "")
                             for group in lhs_args[0]] if lhs_args else lhs_names[-2:]
            decode_open = next((i for i in range(decode_call + 3, len(rhs)) if rhs[i].value == "("), None)
            if decode_open is not None:
                decode_args = _split_args(rhs, decode_open)
                if decode_args and decode_args[0]:
                    sources = _expression_origins(decode_args[0][0], local_env, aliases)
                    for decoded_index, name in enumerate(decoded_names):
                        if not name:
                            continue
                        local_env[name] = {Origin(item.index, item.name, ".".join(p for p in (item.path, f"decode[{decoded_index}]") if p)) for item in sources}
                        aliases.pop(name, None)
        elif lhs_names:
            name = lhs_names[-1]
            sources = _expression_origins(rhs, local_env, aliases)
            aliases[name] = rhs
            if sources:
                local_env[name] = sources
            else:
                local_env.pop(name, None)
        index = rhs_end + 1
    return aliases, local_env


def _source_rows(origins: Iterable[Origin]) -> list[dict[str, Any]]:
    return [origin.as_dict() for origin in sorted(set(origins))]


def _selector_sources(data_expr: list[Token], env: dict[str, set[Origin]], aliases: dict[str, list[Token]], payloads: dict[str, Payload] | None = None, seen: tuple[str, ...] = (), type_map: dict[str, str] | None = None, structs: dict[str, dict[str, str]] | None = None) -> tuple[set[Origin], set[Origin], list[str]]:
    payloads = payloads or {}
    if len(data_expr) == 1 and data_expr[0].value in aliases:
        name = data_expr[0].value
        if name in seen:
            return set(), set(), []
        return _selector_sources(aliases[name], env, aliases, payloads, (*seen, name), type_map, structs)
    if len(data_expr) == 1 and data_expr[0].value in payloads:
        payload = payloads[data_expr[0].value]
        return set(payload.selector_origins), set(payload.data_origins), list(payload.encoding_forms)
    if len(data_expr) >= 2 and data_expr[0].value == "abi" and data_expr[1].value == ".":
        method = data_expr[2].value if len(data_expr) > 2 else ""
        open_paren = next((i for i in range(3, len(data_expr)) if data_expr[i].value == "("), None)
        if open_paren is not None:
            parsed_args = _split_args(data_expr, open_paren)
            if parsed_args:
                args = parsed_args[0]
                if method == "encodeWithSelector" and args:
                    chosen = _expression_origins(args[0], env, aliases)
                    return chosen, _expression_origins(data_expr, env, aliases), ["abi_encode_selector"]
                if method == "encodeWithSignature" and args:
                    chosen = _expression_origins(args[0], env, aliases)
                    return chosen, _expression_origins(data_expr, env, aliases), ["abi_encode_signature"]
                if method in {"encodePacked", "encode"} and args:
                    first = args[0]
                    origins = _expression_origins(first, env, aliases)
                    if method == "encode":
                        # ABI head offsets for dynamic values are constant. A
                        # static first word can determine the leading selector.
                        if len(first) == 1 and first[0].value in env:
                            origins = set()
                        elif _is_payload_type(_type_for_expr(first, type_map, structs)):
                            origins = set()
                    elif first and first[0].value.startswith("STRING:"):
                        prefix_length = len(first[0].value.removeprefix("STRING:").encode("utf-8"))
                        if prefix_length >= 4:
                            origins = set()
                    elif first and first[0].value.startswith("0x"):
                        if len(first[0].value[2:]) >= 8:
                            origins = set()
                    if origins:
                        return origins, _expression_origins(data_expr, env, aliases), ["bytes4_concat" if method == "encodePacked" else "abi_encode"]
                    return set(), _expression_origins(data_expr, env, aliases), ["bytes4_concat" if method == "encodePacked" else "abi_encode"]
    # Raw dynamic bytes supplied by the caller are themselves calldata. A
    # bytes[] element is handled by the same member/index provenance logic.
    origins = _expression_origins(data_expr, env, aliases)
    return origins, origins, ["raw_bytes"] if origins else []


def _call_sites(tokens: list[Token]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for index, token in enumerate(tokens):
        if token.value not in {"call", "delegatecall", "staticcall"} or index == 0 or tokens[index - 1].value != ".":
            continue
        arguments = _arguments_after(tokens, index)
        if arguments is None:
            continue
        args, close_index = arguments
        target_start = index - 2
        if target_start < 0:
            continue
        if tokens[target_start].value == ")":
            depth = 0
            open_index = None
            for cursor in range(target_start, -1, -1):
                if tokens[cursor].value == ")":
                    depth += 1
                elif tokens[cursor].value == "(":
                    depth -= 1
                    if depth == 0:
                        open_index = cursor
                        break
            if open_index is not None and open_index > 0 and _IDENTIFIER.fullmatch(tokens[open_index - 1].value):
                target_start = open_index - 1
        while target_start >= 2 and tokens[target_start - 1].value == "." and _IDENTIFIER.fullmatch(tokens[target_start - 2].value):
            target_start -= 2
        target_tokens = tokens[target_start:index - 1]
        target_expr = "".join(token.value for token in target_tokens)
        result.append({
            "kind": token.value,
            "line": token.line,
            "start_offset": token.start,
            "end_offset": tokens[close_index].end,
            "target_expr": target_expr,
            "data_expr": args[0] if args else [],
            "data_text": "".join(item.value for item in args[0]) if args else "",
            "target_tokens": target_tokens,
        })
    return result


def _normalize_type(type_name: str) -> str:
    return " ".join(type_name.replace("payable", "").replace("memory", "").replace("calldata", "").replace("storage", "").split())


def _type_for_expr(expr: list[Token], type_map: dict[str, str] | None = None,
                   structs: dict[str, dict[str, str]] | None = None) -> str:
    if not expr:
        return ""
    type_map = type_map or {}
    structs = structs or {}
    # Follow a simple local/member expression; indices do not change element type here.
    name = expr[0].value
    value_type = type_map.get(name, "")
    cursor = 1
    while cursor < len(expr):
        if expr[cursor].value == "[":
            close = _matching(expr, cursor, "[", "]")
            if close is None:
                break
            value_type = re.sub(r"\[[^]]*\]$", "", value_type)
            cursor = close + 1
        elif expr[cursor].value == "." and cursor + 1 < len(expr):
            value_type = structs.get(_normalize_type(value_type), {}).get(expr[cursor + 1].value, "")
            cursor += 2
        else:
            break
    return value_type


def _using_for_directives(source: str, declarations: dict[str, dict[str, Any]]) -> dict[str, set[str]]:
    tokens = _tokenize(source)
    result: dict[str, set[str]] = {}
    index = 0
    while index + 3 < len(tokens):
        if tokens[index].value != "using" or not _IDENTIFIER.fullmatch(tokens[index + 1].value):
            index += 1
            continue
        library = tokens[index + 1].value
        if tokens[index + 2].value != "for" or library not in declarations or declarations[library].get("kind") != "library":
            index += 1
            continue
        end = next((cursor for cursor in range(index + 3, len(tokens)) if tokens[cursor].value == ";"), None)
        if end is None:
            break
        type_name = " ".join(token.value for token in tokens[index + 3:end])
        if type_name and type_name != "*":
            result.setdefault(_normalize_type(type_name), set()).add(library)
        index = end + 1
    return result


def _local_calls(tokens: list[Token], declarations: dict[str, dict[str, Any]], type_map: dict[str, str], using_for: dict[str, set[str]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for index, token in enumerate(tokens):
        if not _IDENTIFIER.fullmatch(token.value) or token.value in _SKIP_CALLS:
            continue
        if index + 1 >= len(tokens) or tokens[index + 1].value != "(":
            continue
        extension_receiver: list[Token] = []
        qualifier: str | None = None
        extension_libraries: list[str] = []
        if index and tokens[index - 1].value == ".":
            qualifier = tokens[index - 2].value if index >= 2 else ""
            if qualifier in declarations and declarations[qualifier].get("kind") == "library":
                parsed_qualifier = qualifier
            else:
                receiver_type = type_map.get(qualifier)
                matching_libraries = using_for.get(_normalize_type(receiver_type), set()) if receiver_type else set()
                if not matching_libraries or not _IDENTIFIER.fullmatch(qualifier):
                    continue
                extension_libraries = sorted(matching_libraries)
                extension_receiver = [tokens[index - 2]]
                parsed_qualifier = None
        else:
            parsed_qualifier = None
        if extension_libraries:
            parsed_args = _split_args(tokens, index + 1)
            if parsed_args is None:
                continue
            args, close_index = parsed_args
            for library_name in extension_libraries:
                result.append({"name": token.value, "qualifier": library_name,
                               "args": [[*extension_receiver], *args], "extension_receiver": True,
                               "line": token.line, "end_index": close_index})
            continue
        parsed_args = _split_args(tokens, index + 1)
        if parsed_args is None:
            continue
        args, close_index = parsed_args
        result.append({"name": token.value, "qualifier": parsed_qualifier,
                       "args": [*([[*extension_receiver]] if extension_receiver else []), *args],
                       "extension_receiver": bool(extension_receiver), "line": token.line, "end_index": close_index})
    return result


def analyze_source(source: str) -> list[dict[str, Any]]:
    """Return entry-to-CALL paths whose caller input can determine selector bytes.

    Each row represents one public/external mutable entry and one ordinary
    low-level CALL. Typed Solidity calls have compile-time selectors and are
    intentionally not included. `target_constraints` is empty because this
    syntax pass does not classify guards or authorization.
    """
    declarations = parse(source).get("contracts", [])
    by_name = {declaration["name"]: declaration for declaration in declarations}
    lineages = {name: [base["name"] for base in family(name, by_name)] for name in by_name}
    libraries = {name for name, declaration in by_name.items() if declaration.get("kind") == "library"}
    using_for = _using_for_directives(source, by_name)
    structs = _struct_members(source)
    functions: list[dict[str, Any]] = []
    function_ids: dict[tuple[str, str, int], list[int]] = {}
    for declaration in declarations:
        for fn in declaration.get("functions", []):
            if not fn.get("has_body"):
                continue
            body = _body_tokens(source, fn)
            type_map = _parameter_types(fn)
            type_map.update(_local_types(body))
            for lineage_name in lineages[declaration["name"]]:
                if lineage_name in by_name:
                    type_map.update(_state_types(by_name[lineage_name]))
            item = {"declaration": declaration["name"], "decl_kind": declaration.get("kind"),
                    "fn": fn, "tokens": body, "calls": _call_sites(body),
                    "type_map": type_map,
                    "local_calls": _local_calls(body, by_name, type_map, using_for)}
            index = len(functions)
            functions.append(item)
            function_ids.setdefault((declaration["name"], fn["name"], len(fn.get("parameters", []))), []).append(index)

    rows: list[dict[str, Any]] = []
    for entry_index, entry in enumerate(functions):
        entry_fn = entry["fn"]
        if (entry["decl_kind"] != "contract" or entry_fn["kind"] in {"constructor", "modifier"}
                or entry_fn["readonly"] or entry_fn["visibility"] not in {"public", "external"}):
            continue
        entry_params = entry_fn.get("parameters", [])
        initial_env: dict[str, set[Origin]] = {
            str(parameter.get("name")): {Origin(position, str(parameter.get("name")), "")}
            for position, parameter in enumerate(entry_params) if parameter.get("name")
        }
        initial_payloads: dict[str, Payload] = {}
        for parameter in entry_params:
            name = parameter.get("name")
            type_name = str(parameter.get("type", ""))
            if name and name in initial_env and _is_payload_type(type_name) and not re.match(r"^bytes\d+\b", type_name.strip()):
                origins = initial_env[str(name)]
                initial_payloads[str(name)] = Payload(tuple(origins), tuple(origins), ("raw_bytes",))
        queue = deque([(entry_index, initial_env, initial_payloads, [])])
        seen: set[tuple[Any, ...]] = set()
        while queue:
            function_index, env, payloads, path = queue.popleft()
            payload_state = tuple(sorted((name, payload.selector_origins, payload.data_origins, payload.encoding_forms)
                                         for name, payload in payloads.items()))
            state = (function_index, tuple(sorted((name, tuple(sorted(origins))) for name, origins in env.items())), payload_state)
            if state in seen or len(path) > 16:
                continue
            seen.add(state)
            current = functions[function_index]
            aliases, local_env = _prepare_locals(current["tokens"], env)
            for site in current["calls"]:
                if site["kind"] != "call" or not site["data_expr"]:
                    continue
                if not _is_low_level_call(site, current["fn"], by_name[current["declaration"]], by_name,
                                          lineages[current["declaration"]], current["tokens"], structs):
                    continue
                selector_origins, data_origins, encodings = _selector_sources(
                    site["data_expr"], local_env, aliases, payloads, type_map=current["type_map"], structs=structs
                )
                if not selector_origins:
                    continue
                call_path = [*path, {"declaration": current["declaration"], "function": current["fn"]["signature"], "line": site["line"]}]
                target_origins = _expression_origins(_tokenize(site["target_expr"]), local_env, aliases)
                rows.append({
                    "entry": {"declaration": entry["declaration"], "signature": entry_fn["signature"],
                              "start_line": entry_fn["start_line"], "end_line": entry_fn["end_line"],
                              "start_offset": entry_fn["start_offset"], "end_offset": entry_fn["end_offset"]},
                    "call": {"declaration": current["declaration"], "function": current["fn"]["signature"],
                             "line": site["line"], "start_offset": site["start_offset"], "end_offset": site["end_offset"],
                             "target_expr": site["target_expr"], "data_expr": site["data_text"]},
                    "selector": {"controlled": True,
                                 "source_parameters": _source_rows(selector_origins),
                                 "data_parameters": _source_rows(data_origins),
                                 "evidence_lines": sorted({entry_fn["start_line"], *[item["line"] for item in call_path]}),
                                 "encoding_forms": sorted(set(encodings))},
                    "target_sources": _source_rows(target_origins),
                    "target_constraints": [],
                    "call_path": call_path,
                })

            local_calls = current["local_calls"]
            for edge in local_calls:
                qualifier = edge["qualifier"]
                if qualifier in libraries:
                    candidate_declarations = [qualifier]
                elif qualifier is None:
                    candidate_declarations = lineages[current["declaration"]]
                else:
                    continue
                for declaration_name in candidate_declarations:
                    callee_indices = function_ids.get((declaration_name, edge["name"], len(edge["args"])), [])
                    for callee_index in callee_indices:
                        callee = functions[callee_index]
                        callee_fn = callee["fn"]
                        if callee_fn["kind"] != "function" or callee_fn["visibility"] == "private" and declaration_name != current["declaration"]:
                            continue
                        callee_env: dict[str, set[Origin]] = {}
                        callee_payloads: dict[str, Payload] = {}
                        for argument_index, parameter in enumerate(callee_fn.get("parameters", [])):
                            if argument_index >= len(edge["args"]) or not parameter.get("name"):
                                continue
                            origins = _expression_origins(edge["args"][argument_index], local_env, aliases)
                            if origins:
                                callee_env[str(parameter["name"])] = origins
                            parameter_type = str(parameter.get("type", ""))
                            if _is_payload_type(parameter_type) and not re.match(r"^bytes\d+\b", parameter_type.strip()):
                                selector_flow, data_flow, encoding_flow = _selector_sources(
                                    edge["args"][argument_index], local_env, aliases, payloads,
                                    type_map=current["type_map"], structs=structs
                                )
                                callee_payloads[str(parameter["name"])] = Payload(
                                    tuple(sorted(selector_flow)), tuple(sorted(data_flow)), tuple(sorted(set(encoding_flow)))
                                )
                        if not any(callee_env.values()):
                            continue
                        edge_path = [*path, {"declaration": current["declaration"], "function": current["fn"]["signature"], "line": edge["line"]}]
                        queue.append((callee_index, callee_env, callee_payloads, edge_path))

    unique: dict[tuple[Any, ...], dict[str, Any]] = {}
    for row in rows:
        source_key = tuple((source["index"], source["name"], source["path"])
                           for source in row["selector"]["source_parameters"])
        key = (row["entry"]["declaration"], row["entry"]["signature"], row["call"]["declaration"],
               row["call"]["function"], row["call"]["start_offset"], source_key)
        unique.setdefault(key, row)
    return sorted(unique.values(), key=lambda row: (row["entry"]["start_offset"], row["call"]["start_offset"], row["entry"]["signature"]))


__all__ = ["analyze_source"]
