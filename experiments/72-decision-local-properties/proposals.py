"""Build bounded, neutral source-property choices from one Solidity function."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
FLOWS = HERE.parent / "71-forwarding-census"
if str(FLOWS) not in sys.path:
    sys.path.insert(0, str(FLOWS))

from flows import (  # type: ignore[import-not-found]
    _arguments_after,
    _body_tokens,
    _call_sites,
    _matching,
    _split_args,
    _struct_members,
    _tokenize,
    parse,
)


_IDENTIFIER = re.compile(r"[A-Za-z_$][\w$]*\Z")
_UNKNOWN = "证据不足"
_MAX_LINES = 72


def _text(tokens: list[Any]) -> str:
    return "".join(token.value for token in tokens).strip()


def _statements(tokens: list[Any]) -> list[tuple[list[Any], list[Any], int]]:
    """Return simple lhs/rhs assignments and their one-based source line."""
    rows = []
    for index, token in enumerate(tokens):
        if token.value != "=":
            continue
        start = index - 1
        stack: list[str] = []
        while start >= 0:
            value = tokens[start].value
            if not stack and value in {";", "{", "}"}:
                break
            if value in ")]}":
                stack.append(value)
            elif value in "([{":
                closing = {"(": ")", "[": "]", "{": "}"}[value]
                if stack and stack[-1] == closing:
                    stack.pop()
            start -= 1
        end = index + 1
        stack = []
        while end < len(tokens):
            value = tokens[end].value
            if value == ";" and not stack:
                break
            if value in "([{":
                stack.append(value)
            elif value in ")]}":
                if stack and stack[-1] == {")": "(", "]": "[", "}": "{"}[value]:
                    stack.pop()
            end += 1
        if end < len(tokens):
            rows.append((tokens[start + 1:index], tokens[index + 1:end], token.line))
    return rows


def _declared_bytes(tokens: list[Any]) -> set[str]:
    names: set[str] = set()
    for index, token in enumerate(tokens[:-2]):
        if token.value != "bytes":
            continue
        cursor = index + 1
        while cursor < len(tokens) and tokens[cursor].value in {"memory", "calldata", "storage"}:
            cursor += 1
        if cursor < len(tokens) and _IDENTIFIER.fullmatch(tokens[cursor].value):
            names.add(tokens[cursor].value)
    return names


def _body_braces(tokens: list[Any], index: int) -> tuple[int, int] | None:
    if index >= len(tokens) or tokens[index].value != "{":
        return None
    end = _matching(tokens, index, "{", "}")
    return (index + 1, end) if end is not None else None


def _conditional_lines(tokens: list[Any]) -> set[int]:
    guarded: set[int] = set()
    for index, token in enumerate(tokens):
        if token.value not in {"if", "for", "while"} or index + 1 >= len(tokens) or tokens[index + 1].value != "(":
            continue
        condition_end = _matching(tokens, index + 1, "(", ")")
        if condition_end is None:
            continue
        then = _body_braces(tokens, condition_end + 1)
        if then is None:
            cursor = condition_end + 1
            while cursor < len(tokens) and tokens[cursor].value not in {";", "}"}:
                guarded.add(tokens[cursor].line)
                cursor += 1
            if cursor < len(tokens):
                guarded.add(tokens[cursor].line)
            continue
        start, end = then
        guarded.update(item.line for item in tokens[start:end])
        if end + 1 < len(tokens) and tokens[end + 1].value == "else":
            otherwise = _body_braces(tokens, end + 2)
            if otherwise:
                start, end = otherwise
                guarded.update(item.line for item in tokens[start:end])
    return guarded


def _branch_assignments(tokens: list[Any], declared: set[str]) -> list[dict[str, Any]]:
    branches = []
    for index, token in enumerate(tokens):
        if token.value != "if" or index + 1 >= len(tokens) or tokens[index + 1].value != "(":
            continue
        condition_end = _matching(tokens, index + 1, "(", ")")
        if condition_end is None:
            continue
        then = _body_braces(tokens, condition_end + 1)
        if then is None:
            continue
        then_start, then_end = then
        if then_end + 1 >= len(tokens) or tokens[then_end + 1].value != "else":
            continue
        otherwise = _body_braces(tokens, then_end + 2)
        if otherwise is None:
            continue
        else_start, else_end = otherwise
        condition = _text(tokens[index + 2:condition_end])
        for label, start, end in (
            (f"if ({condition})", then_start, then_end),
            (f"else ({condition})", else_start, else_end),
        ):
            found = []
            for position in range(start, end):
                if tokens[position].value != "=" or position + 1 >= end:
                    continue
                lhs = tokens[position - 1].value if position else ""
                if lhs not in declared:
                    continue
                rhs_end = position + 1
                depth: list[str] = []
                while rhs_end < end:
                    value = tokens[rhs_end].value
                    if value == ";" and not depth:
                        break
                    if value in "([{":
                        depth.append(value)
                    elif value in ")]}":
                        if depth:
                            depth.pop()
                    rhs_end += 1
                rhs = tokens[position + 1:rhs_end]
                if rhs:
                    found.append((lhs, rhs, tokens[position].line))
            if len(found) == 1:
                branches.append({
                    "label": label,
                    "condition_line": token.line,
                    "end_line": tokens[else_end].line,
                    "assignment": found[0],
                })
    return branches


def _selector_description(
    expression: list[Any],
    parameters: dict[str, str],
) -> tuple[str, int] | None:
    """Describe only syntactic prefixes whose leading four bytes are explicit."""
    if len(expression) == 1:
        name = expression[0].value
        type_name = parameters.get(name, "")
        if re.match(r"^bytes(?:\s|$)", type_name) or re.match(r"^string(?:\s|$)", type_name):
            return f"入口参数 {name} 的原始前缀", expression[0].line
        if re.match(r"^bytes4(?:\s|$)", type_name):
            return f"入口参数 {name} 的 bytes4 值", expression[0].line
        return None
    if len(expression) < 4 or expression[0].value != "abi" or expression[1].value != ".":
        return None
    method = expression[2].value
    if method not in {"encodePacked", "encodeWithSelector", "encodeWithSignature"}:
        return None
    opening = next((i for i, token in enumerate(expression) if token.value == "("), None)
    parsed = _split_args(expression, opening) if opening is not None else None
    if not parsed or not parsed[0]:
        return None
    first = parsed[0][0]
    first_text = _text(first)
    if method == "encodeWithSignature":
        if first and first[0].value.startswith("STRING:"):
            return "固定函数签名编码出的选择器", first[0].line
        if len(first) == 1 and first[0].value in parameters:
            return f"入口参数 {first_text} 编码出的函数选择器", first[0].line
        return None
    if len(first) == 1 and first[0].value in parameters:
        parameter_type = parameters[first[0].value]
        if method == "encodePacked" and len(parsed[0]) == 1 and re.match(r"^bytes(?:\s|$)", parameter_type):
            return f"encodePacked 首字段入口参数 {first_text} 的原始前缀", first[0].line
        if method == "encodePacked" and re.match(r"^bytes4(?:\s|$)", parameter_type):
            return f"encodePacked 首字段入口参数 {first_text} 的 bytes4 值", first[0].line
        if method == "encodeWithSelector" and re.match(r"^bytes4(?:\s|$)", parameter_type):
            return f"encodeWithSelector 的选择器参数 {first_text}", first[0].line
    if len(first) >= 3 and first[-2].value == "." and first[-1].value == "selector":
        return f"固定选择器 {_text(first)}", first[0].line
    if first and (first[0].value.startswith("0x") or first[0].value.startswith("STRING:")):
        return f"固定首字段 {_text(first)}", first[0].line
    if first and first[0].value == "bytes4" and len(first) > 3:
        return f"encodePacked 首字段表达式 {_text(first)}", first[0].line
    return None


def _function(source: str, function_start: int, function_end: int) -> dict[str, Any] | None:
    parsed = parse(source)
    matches = [
        fn
        for declaration in parsed.get("contracts", [])
        for fn in declaration.get("functions", [])
        if fn.get("has_body")
        and fn.get("start_line", 0) <= function_start
        and fn.get("end_line", 0) >= function_end
    ]
    if len(matches) != 1:
        return None
    fn = matches[0]
    if fn["start_line"] > function_start or fn["end_line"] < function_end:
        return None
    return fn


def _clip(
    source_lines: list[str],
    fn: dict[str, Any],
    anchor_lines: list[int],
    observed_line: int,
    additional_lines: list[int] | None = None,
) -> tuple[list[str], int, dict[int, int]] | None:
    first = int(fn["start_line"])
    last = int(fn["end_line"])
    if not first <= observed_line <= last:
        return None
    low = min([first, observed_line, *anchor_lines])
    high = max([observed_line, *anchor_lines, *(additional_lines or [])])
    if high - low + 1 > _MAX_LINES:
        return None
    snippet = source_lines[low - 1:high]
    relative = {line: line - low + 1 for line in range(low, high + 1)}
    return snippet, low, relative


def _binding_rows(
    source: str,
    source_lines: list[str],
    fn: dict[str, Any],
    body: list[Any],
    observed_line: int,
) -> list[dict[str, Any]]:
    """Recover direct tuple, constructor-slot, and expression-return bindings."""
    structs = _struct_members(source)
    statements = [row for row in _statements(body) if row[2] < observed_line]
    tuple_items: dict[str, tuple[int, int]] = {}
    assignments: dict[str, list[tuple[list[Any], int]]] = {}
    struct_values: dict[str, tuple[str, list[list[Any]], int]] = {}
    conditional_lines = _conditional_lines(body)
    conditional_writes: set[str] = set()

    for lhs, rhs, line in statements:
        open_index = next((i for i, token in enumerate(lhs) if token.value == "("), None)
        decoded = next((i for i in range(len(rhs) - 2)
                        if [token.value for token in rhs[i:i + 3]] == ["abi", ".", "decode"]), None)
        if open_index is not None and decoded is not None:
            lhs_args = _split_args(lhs, open_index)
            decode_open = next((i for i in range(decoded + 3, len(rhs)) if rhs[i].value == "("), None)
            decode_args = _split_args(rhs, decode_open) if decode_open is not None else None
            if lhs_args and decode_args and decode_args[0]:
                names = [
                    next(token.value for token in reversed(part) if _IDENTIFIER.fullmatch(token.value))
                    for part in lhs_args[0]
                    if any(_IDENTIFIER.fullmatch(token.value) for token in part)
                ]
                for slot, name in enumerate(names):
                    tuple_items[name] = (slot, line)
        identifiers = [token.value for token in lhs if _IDENTIFIER.fullmatch(token.value)]
        if identifiers and rhs:
            local_name = identifiers[-1]
            assignments.setdefault(local_name, []).append((rhs, line))
            if line in conditional_lines:
                conditional_writes.add(local_name)
            struct_name = next((name for name in structs if rhs[0].value == name), None)
            if struct_name and len(rhs) > 1 and rhs[1].value == "(":
                parsed = _split_args(rhs, 1)
                if parsed:
                    struct_values[local_name] = (struct_name, parsed[0], line)

    def expression_source(expr: list[Any], fallback_line: int) -> tuple[str, list[int]] | None:
        text = _text(expr)
        if len(expr) == 1 and expr[0].value in tuple_items:
            slot, line = tuple_items[expr[0].value]
            return f"abi.decode 第 {slot + 1} 项（{expr[0].value}）", [line]
        if any(token.value == "(" for token in expr):
            return f"{text} 的返回值", [expr[0].line]
        return None

    parameter_lines = {
        str(parameter["name"]): int(parameter.get("line", fn["start_line"]))
        for parameter in fn.get("parameters", []) if parameter.get("name")
    }
    rows: list[dict[str, Any]] = []
    helper_calls = []
    for index, token in enumerate(body):
        if token.line != observed_line or not _IDENTIFIER.fullmatch(token.value):
            continue
        if token.value in {"if", "for", "while", "require", "assert", "return", "call", "delegatecall", "staticcall"}:
            continue
        if index and body[index - 1].value == ".":
            continue
        nesting = sum(1 if t.value == "(" else -1 if t.value == ")" else 0 for t in body[:index])
        if index + 1 < len(body) and body[index + 1].value == "(":
            parsed = _split_args(body, index + 1)
            if parsed:
                helper_calls.append((nesting, token.value, parsed[0], token.line))
    minimum_nesting = min((row[0] for row in helper_calls), default=None)
    helper_calls = [row[1:] for row in helper_calls if row[0] == minimum_nesting]

    for name, args, call_line in helper_calls:
        if len(args) > 8:
            continue
        for arg_index, argument in enumerate(args):
            if argument and argument[0].value in structs and len(argument) > 1 and argument[1].value == "(":
                constructor = argument[0].value
                parsed = _split_args(argument, 1)
                if not parsed:
                    continue
                slots = parsed[0]
                if len(slots) > 8:
                    continue
                for slot_index, slot in enumerate(slots):
                    direct = expression_source(slot, call_line)
                    if direct is None:
                        continue
                    alternatives = []
                    for other_index, other in enumerate(slots):
                        if other_index == slot_index:
                            continue
                        alternative = expression_source(other, call_line)
                        if alternative:
                            alternatives.append((alternative[0], alternative[1]))
                    rows.extend(_make_binding_question(
                        source_lines, fn, observed_line, call_line,
                        f"{constructor} 构造器第 {slot_index + 1} 槽",
                        direct[0], direct[1],
                        alternatives,
                        f"调用表达式 {name} 第 {arg_index + 1} 个实参的构造器槽",
                        f"调用 {name} 第 {arg_index + 1} 个实参",
                        max(token.line for token in args[arg_index]),
                    ))
            else:
                direct = expression_source(argument, call_line)
                if direct is None or not direct[1]:
                    continue
                alternatives = []
                for other_index, other in enumerate(args):
                    if other_index == arg_index:
                        continue
                    alternative = expression_source(other, call_line)
                    if alternative:
                        alternatives.append((alternative[0], alternative[1]))
                rows.extend(_make_binding_question(
                    source_lines, fn, observed_line, call_line,
                    f"调用表达式 {name} 第 {arg_index + 1} 个实参",
                    direct[0], direct[1],
                    alternatives,
                    f"调用表达式 {name} 的第 {arg_index + 1} 个实参",
                    f"调用 {name} 第 {arg_index + 1} 个实参",
                    max(token.line for token in argument),
                ))

    calls = [site for site in _call_sites(body) if site["line"] == observed_line and site["kind"] == "call"]
    for site in calls:
        target = _tokenize(site["target_expr"])
        if not target:
            continue
        local_name = target[0].value
        prior = assignments.get(local_name, [])
        if len(prior) != 1:
            continue
        rhs, assignment_line = prior[0]
        if local_name in conditional_writes:
            continue
        if local_name in struct_values:
            struct_name, slots, construct_line = struct_values[local_name]
            field_names = list(structs.get(struct_name, {}))
            member = target[2].value if len(target) >= 3 and target[1].value == "." else None
            if member not in field_names:
                continue
            slot_index = field_names.index(member)
            if slot_index >= len(slots):
                continue
            source_expr = slots[slot_index]
            direct = expression_source(source_expr, construct_line)
            if direct is None:
                continue
            alternatives = [
                (f"构造器第 {i + 1} 槽 {_text(value)}", [construct_line])
                for i, value in enumerate(slots) if i != slot_index
            ]
            subject = f"普通 CALL 的目标字段 {local_name}.{member}"
            evidence_lines = [construct_line, *direct[1]]
        else:
            direct = expression_source(rhs, assignment_line)
            if direct is None:
                continue
            alternatives = [
                (f"参数表达式 {_text(arg)}", [assignment_line])
                for arg in _call_arguments(rhs)
            ]
            subject = f"普通 CALL 的目标变量 {local_name}"
            evidence_lines = [assignment_line, *direct[1]]
        rows.extend(_make_binding_question(
            source_lines, fn, observed_line, site["line"],
            subject, direct[0], evidence_lines, alternatives,
            f"普通 CALL 目标值 {local_name}", f"CALL 位于第 {site['line']} 行",
            source.count("\n", 0, site["end_offset"]) + 1,
        ))
    return rows


def _call_arguments(expr: list[Any]) -> list[list[Any]]:
    opening = next((i for i, token in enumerate(expr) if token.value == "("), None)
    parsed = _split_args(expr, opening) if opening is not None else None
    return parsed[0] if parsed else []


def _make_binding_question(
    source_lines: list[str],
    fn: dict[str, Any],
    observed_line: int,
    anchor_line: int,
    subject: str,
    correct: str,
    correct_lines: list[int],
    alternatives: list[Any],
    property_text: str,
    branch: str,
    call_end_line: int | None = None,
) -> list[dict[str, Any]]:
    alternatives_text = []
    alternative_anchors: dict[str, list[int]] = {}
    for value in alternatives:
        if isinstance(value, tuple) and len(value) == 2:
            text, evidence = value
        else:
            text, evidence = str(value), []
        if text and text != correct and text not in alternatives_text:
            alternatives_text.append(text)
            alternative_anchors[text] = list(evidence)
    choices = sorted(set([correct, *alternatives_text, _UNKNOWN]))
    if len(choices) < 3 or _UNKNOWN not in choices:
        return []
    crop = _clip(
        source_lines, fn, list(dict.fromkeys([*correct_lines, observed_line, anchor_line])),
        observed_line, [call_end_line] if call_end_line is not None else [],
    )
    if crop is None:
        return []
    snippet, start_line, relative = crop
    anchors = {correct: sorted({relative[line] for line in correct_lines if line in relative})}
    anchors.setdefault(_UNKNOWN, [])
    for choice in choices:
        if choice == correct or choice == _UNKNOWN:
            continue
        anchors[choice] = sorted({
            relative[line] for line in alternative_anchors.get(choice, [])
            if line in relative
        })
    rel_observed = relative[observed_line]
    return [{
        "family": "binding",
        "source": snippet,
        "start_line": start_line,
        "question": f"在源码 L{rel_observed} 处，{subject} 的直接值来源是哪一个？",
        "choices": choices,
        "anchors": anchors,
        "property": property_text,
        "branch": branch,
    }]


def _prefix_proposals(
    source: str,
    fn: dict[str, Any],
    body: list[Any],
    observed_line: int,
) -> list[dict[str, Any]]:
    source_lines = source.splitlines()
    calls = [site for site in _call_sites(body) if site["line"] == observed_line and site["kind"] == "call"]
    if len(calls) != 1 or len(calls[0]["data_expr"]) != 1:
        return []
    data_name = calls[0]["data_expr"][0].value
    declared = _declared_bytes(body)
    if data_name not in declared:
        return []
    parameters = {
        str(parameter["name"]): str(parameter.get("type", ""))
        for parameter in fn.get("parameters", []) if parameter.get("name")
    }
    branches = _branch_assignments(body, declared)
    assignments = [
        row for row in branches
        if row["assignment"][0] == data_name and row["assignment"][2] < observed_line
    ]
    if len(assignments) != 2 or len({row["label"] for row in assignments}) != 2:
        return []
    if_end = max(row["end_line"] for row in assignments)
    branch_assignment_lines = {row["assignment"][2] for row in assignments}
    for index, token in enumerate(body):
        if token.value != "=" or token.line <= if_end or token.line >= observed_line:
            continue
        lhs_start = index - 1
        while lhs_start >= 0 and body[lhs_start].value not in {";", "{", "}"}:
            lhs_start -= 1
        lhs_names = [part.value for part in body[lhs_start + 1:index] if _IDENTIFIER.fullmatch(part.value)]
        if lhs_names and lhs_names[-1] == data_name and token.line not in branch_assignment_lines:
            return []
    branch_data = []
    for branch in assignments:
        _, rhs, assignment_line = branch["assignment"]
        branch_data.append((branch, assignment_line, _selector_description(rhs, parameters)))

    output = []
    for branch_index, (branch, assignment_line, description) in enumerate(branch_data):
        sibling = branch_data[1 - branch_index]
        sibling_description = sibling[2]
        correct = description[0] if description else _UNKNOWN
        distractor = sibling_description[0] if sibling_description else _UNKNOWN
        choices = sorted(set([correct, distractor, _UNKNOWN]))
        if len(choices) < 3:
            continue
        evidence = [branch["condition_line"], assignment_line, observed_line]
        call_end_line = source.count("\n", 0, calls[0]["end_offset"]) + 1
        crop = _clip(source_lines, fn, evidence, observed_line, [call_end_line])
        if crop is None:
            continue
        snippet, start_line, relative = crop
        anchors = {correct: [relative[description[1]]] if description else []}
        anchors.setdefault(_UNKNOWN, [])
        if distractor not in anchors:
            anchors[distractor] = []
        property_text = "普通 CALL 数据的前缀来源"
        output.append({
            "family": "prefix",
            "source": snippet,
            "start_line": start_line,
            "question": (
                f"假设数据至少四字节。在分支 {branch['label']} 下，源码 L{relative[observed_line]} 的普通 CALL "
                f"数据 {data_name} 的前缀直接来自哪里？"
            ),
            "choices": choices,
            "anchors": anchors,
            "property": property_text,
            "branch": branch["label"],
        })
    return output


def propose(
    source: str,
    function_start: int,
    function_end: int,
    observed_line: int,
    family: str,
) -> list[dict]:
    """Build neutral property questions from a single bounded function.

    The emitted source contains only a contiguous slice from that function.
    Unsupported expression shapes return no proposal.
    """
    if family not in {"prefix", "binding"}:
        return []
    fn = _function(source, function_start, function_end)
    if fn is None or not (fn["start_line"] <= observed_line <= fn["end_line"]):
        return []
    body = _body_tokens(source, fn)
    if family == "prefix":
        return _prefix_proposals(source, fn, body, observed_line)
    return _binding_rows(source, source.splitlines(), fn, body, observed_line)


__all__ = ["propose"]
