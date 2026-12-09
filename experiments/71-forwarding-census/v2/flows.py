"""Experiment 71 v2. Use explicit, scoped local declarations when resolving call operands."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
import re
import sys
from typing import Any

# The archived experiment directories start with numbers. A qualified module
# name keeps the original lexical and path helpers separate from this reader.
ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))
v1 = import_module("experiments.71-forwarding-census.flows")


_NON_TYPE_HEADS = {"return", "delete", "emit", "revert", "throw", "new", "else", "do",
                   "if", "for", "while", "try", "catch", "break", "continue", "assembly",
                   "unchecked", "let", "function", "var"}


@dataclass(frozen=True)
class LocalBinding:
    name: str
    type_name: str
    visible_from: int
    visible_until: int


def _delimiter_pairs(tokens: list[v1.Token]) -> dict[int, int]:
    closes: dict[int, int] = {}
    stack: list[int] = []
    for index, token in enumerate(tokens):
        if token.value in {"(", "[", "{"}:
            stack.append(index)
        elif token.value in v1._PAIRS and stack and tokens[stack[-1]].value == v1._PAIRS[token.value]:
            closes[stack.pop()] = index
    return closes


def _statement_end(tokens: list[v1.Token], start: int, closes: dict[int, int]) -> int | None:
    """Find the terminating semicolon, skipping nested expressions and call options."""
    index = start
    while index < len(tokens):
        if tokens[index].value == ";":
            return index
        if tokens[index].value in v1._PAIRS:
            return None
        index = closes.get(index, index) + 1
    return None


def _declaration(tokens: list[v1.Token], start: int, closes: dict[int, int],
                 scope_end: int) -> LocalBinding | None:
    """Read one explicit named declaration. An initializer is optional."""
    head = tokens[start].value
    if not v1._IDENTIFIER.fullmatch(head) or head in _NON_TYPE_HEADS:
        return None
    index = start + 1
    while index + 1 < len(tokens) and tokens[index].value == "." and v1._IDENTIFIER.fullmatch(tokens[index + 1].value):
        index += 2
    if head == "address" and index < len(tokens) and tokens[index].value == "payable":
        index += 1
    while index < len(tokens) and tokens[index].value == "[" and index in closes:
        index = closes[index] + 1
    # Use the same token spacing as the parameter and using-for type tables.
    type_name = " ".join(t.value for t in tokens[start:index] if t.value != "payable")
    if index < len(tokens) and tokens[index].value in {"memory", "storage", "calldata"}:
        index += 1
    if index + 1 >= len(tokens) or not v1._IDENTIFIER.fullmatch(tokens[index].value):
        return None
    if tokens[index + 1].value not in {";", "="}:
        return None
    end = _statement_end(tokens, index + 1, closes)
    if end is None:
        return None
    return LocalBinding(tokens[index].value, type_name, tokens[end].end, scope_end)


class FunctionTypes:
    """Resolve a name at its use site, including lexical shadowing."""

    def __init__(self, outer: dict[str, str], tokens: list[v1.Token]) -> None:
        self.outer = outer
        self.locals: list[LocalBinding] = []
        if not tokens:
            return
        closes = _delimiter_pairs(tokens)
        scope_ends = [tokens[-1].end]
        index = 0
        while index < len(tokens):
            value = tokens[index].value
            if value == "assembly":
                opening = index + 1
                while opening < len(tokens) and tokens[opening].value != "{":
                    opening += 1
                index = closes.get(opening, len(tokens)) + 1
                continue
            if value == "{" and index in closes:
                scope_ends.append(tokens[closes[index]].start)
            elif value == "}" and len(scope_ends) > 1:
                scope_ends.pop()
            elif index == 0 or tokens[index - 1].value in {";", "{", "}"}:
                binding = _declaration(tokens, index, closes, scope_ends[-1])
                if binding:
                    self.locals.append(binding)
            elif index >= 2 and tokens[index - 2].value == "for" and tokens[index - 1].value == "(" and index - 1 in closes:
                body = closes[index - 1] + 1
                if body < len(tokens):
                    end = closes.get(body) if tokens[body].value == "{" else _statement_end(tokens, body, closes)
                    if end is not None:
                        binding = _declaration(tokens, index, closes, tokens[end].end)
                        if binding:
                            self.locals.append(binding)
            index += 1

    def at(self, offset: int) -> dict[str, str]:
        if not self.locals:
            return self.outer
        result = self.outer.copy()
        for binding in self.locals:
            if binding.visible_from <= offset < binding.visible_until:
                result[binding.name] = binding.type_name
        return result


def _is_low_level_call(site: dict[str, Any], type_map: dict[str, str],
                       structs: dict[str, dict[str, str]]) -> bool:
    target = site["target_tokens"]
    if not target:
        return False
    if target[0].value in {"address", "payable"} and len(target) > 1 and target[1].value == "(":
        return True
    if len(target) == 1 and target[0].value == "this":
        return False
    if not v1._IDENTIFIER.fullmatch(target[0].value):
        return False
    name = target[0].value
    value_type = type_map.get(name)
    cursor = 1
    while cursor + 1 < len(target):
        if target[cursor].value != ".":
            return False
        struct_name = " ".join(word for word in (value_type or "").split()
                               if word not in {"memory", "calldata", "storage"})
        member_type = structs.get(struct_name, {}).get(target[cursor + 1].value)
        if member_type is None:
            return False
        value_type = member_type
        cursor += 2
    return (value_type or "").split() in (["address"], ["address", "payable"])


def _local_calls(tokens: list[v1.Token], declarations: dict[str, dict[str, Any]], types: FunctionTypes, using_for: dict[str, set[str]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for index, token in enumerate(tokens):
        if not v1._IDENTIFIER.fullmatch(token.value) or token.value in v1._SKIP_CALLS:
            continue
        if index + 1 >= len(tokens) or tokens[index + 1].value != "(":
            continue
        extension_receiver: list[v1.Token] = []
        qualifier: str | None = None
        extension_libraries: list[str] = []
        if index and tokens[index - 1].value == ".":
            qualifier = tokens[index - 2].value if index >= 2 else ""
            if qualifier in declarations and declarations[qualifier].get("kind") == "library":
                parsed_qualifier = qualifier
            else:
                receiver_type = types.at(token.start).get(qualifier)
                matching_libraries = using_for.get(v1._normalize_type(receiver_type), set()) if receiver_type else set()
                if not matching_libraries or not v1._IDENTIFIER.fullmatch(qualifier):
                    continue
                extension_libraries = sorted(matching_libraries)
                extension_receiver = [tokens[index - 2]]
                parsed_qualifier = None
        else:
            parsed_qualifier = None
        if extension_libraries:
            parsed_args = v1._split_args(tokens, index + 1)
            if parsed_args is None:
                continue
            args, close_index = parsed_args
            for library_name in extension_libraries:
                result.append({"name": token.value, "qualifier": library_name,
                               "args": [[*extension_receiver], *args], "extension_receiver": True,
                               "line": token.line, "start_offset": token.start, "end_index": close_index})
            continue
        parsed_args = v1._split_args(tokens, index + 1)
        if parsed_args is None:
            continue
        args, close_index = parsed_args
        result.append({"name": token.value, "qualifier": parsed_qualifier,
                       "args": [*([[*extension_receiver]] if extension_receiver else []), *args],
                       "extension_receiver": bool(extension_receiver), "line": token.line,
                       "start_offset": token.start, "end_index": close_index})
    return result


def analyze_source(source: str) -> list[dict[str, Any]]:
    """Return entry-to-CALL paths whose caller input can determine selector bytes.

    Each row represents one public/external mutable entry and one ordinary
    low-level CALL. Typed Solidity calls have compile-time selectors and are
    intentionally not included. `target_constraints` is empty because this
    syntax pass does not classify guards or authorization.
    """
    declarations = v1.parse(source).get("contracts", [])
    by_name = {declaration["name"]: declaration for declaration in declarations}
    lineages = {name: [base["name"] for base in v1.family(name, by_name)] for name in by_name}
    libraries = {name for name, declaration in by_name.items() if declaration.get("kind") == "library"}
    using_for = v1._using_for_directives(source, by_name)
    structs = v1._struct_members(source)
    functions: list[dict[str, Any]] = []
    function_ids: dict[tuple[str, str, int], list[int]] = {}
    for declaration in declarations:
        for fn in declaration.get("functions", []):
            if not fn.get("has_body"):
                continue
            body = v1._body_tokens(source, fn)
            type_map = v1._parameter_types(fn)
            for lineage_name in lineages[declaration["name"]]:
                if lineage_name in by_name:
                    type_map.update(v1._state_types(by_name[lineage_name]))
            types = FunctionTypes(type_map, body)
            item = {"declaration": declaration["name"], "decl_kind": declaration.get("kind"),
                    "fn": fn, "tokens": body, "calls": v1._call_sites(body),
                    "types": types,
                    "local_calls": _local_calls(body, by_name, types, using_for)}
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
        initial_env: dict[str, set[v1.Origin]] = {
            str(parameter.get("name")): {v1.Origin(position, str(parameter.get("name")), "")}
            for position, parameter in enumerate(entry_params) if parameter.get("name")
        }
        initial_payloads: dict[str, v1.Payload] = {}
        for parameter in entry_params:
            name = parameter.get("name")
            type_name = str(parameter.get("type", ""))
            if name and name in initial_env and v1._is_payload_type(type_name) and not re.match(r"^bytes\d+\b", type_name.strip()):
                origins = initial_env[str(name)]
                initial_payloads[str(name)] = v1.Payload(tuple(origins), tuple(origins), ("raw_bytes",))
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
            aliases, local_env = v1._prepare_locals(current["tokens"], env)
            for site in current["calls"]:
                if site["kind"] != "call" or not site["data_expr"]:
                    continue
                type_map = current["types"].at(site["start_offset"])
                if not _is_low_level_call(site, type_map, structs):
                    continue
                selector_origins, data_origins, encodings = v1._selector_sources(
                    site["data_expr"], local_env, aliases, payloads, type_map=type_map, structs=structs
                )
                if not selector_origins:
                    continue
                call_path = [*path, {"declaration": current["declaration"], "function": current["fn"]["signature"], "line": site["line"]}]
                target_origins = v1._expression_origins(v1._tokenize(site["target_expr"]), local_env, aliases)
                rows.append({
                    "entry": {"declaration": entry["declaration"], "signature": entry_fn["signature"],
                              "start_line": entry_fn["start_line"], "end_line": entry_fn["end_line"],
                              "start_offset": entry_fn["start_offset"], "end_offset": entry_fn["end_offset"]},
                    "call": {"declaration": current["declaration"], "function": current["fn"]["signature"],
                             "line": site["line"], "start_offset": site["start_offset"], "end_offset": site["end_offset"],
                             "target_expr": site["target_expr"], "data_expr": site["data_text"]},
                    "selector": {"controlled": True,
                                 "source_parameters": v1._source_rows(selector_origins),
                                 "data_parameters": v1._source_rows(data_origins),
                                 "evidence_lines": sorted({entry_fn["start_line"], *[item["line"] for item in call_path]}),
                                 "encoding_forms": sorted(set(encodings))},
                    "target_sources": v1._source_rows(target_origins),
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
                        callee_env: dict[str, set[v1.Origin]] = {}
                        callee_payloads: dict[str, v1.Payload] = {}
                        for argument_index, parameter in enumerate(callee_fn.get("parameters", [])):
                            if argument_index >= len(edge["args"]) or not parameter.get("name"):
                                continue
                            origins = v1._expression_origins(edge["args"][argument_index], local_env, aliases)
                            if origins:
                                callee_env[str(parameter["name"])] = origins
                            parameter_type = str(parameter.get("type", ""))
                            if v1._is_payload_type(parameter_type) and not re.match(r"^bytes\d+\b", parameter_type.strip()):
                                selector_flow, data_flow, encoding_flow = v1._selector_sources(
                                    edge["args"][argument_index], local_env, aliases, payloads,
                                    type_map=current["types"].at(edge["start_offset"]), structs=structs
                                )
                                callee_payloads[str(parameter["name"])] = v1.Payload(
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
