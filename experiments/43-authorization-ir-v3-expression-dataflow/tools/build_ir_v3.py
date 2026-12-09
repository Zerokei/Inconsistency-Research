#!/usr/bin/env python3
"""Build authorization-program-ir-v3 without modifying frozen experiment 42.

v3 treats the experiment-42 IR as a deterministic substrate and adds four
general source-semantics layers discovered by the frozen v2 migration audit:

* source-expression recovery for lowered call arguments;
* l-value effects for storage accessors and state-rooted member/index writes;
* finite local function-value definition/use dispatch;
* explicit evidence ceilings for unresolved modifier implementations.

The production transformation reads registered buggy Solidity and neutral
static facts only. Selection labels and evaluation oracles are never rendered.
"""

from __future__ import annotations

import argparse
import copy
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
from typing import Any, Iterable

from common43 import EXP_DIR, REPO_ROOT, canonical_bytes, load_json, relative, sha256_file, write_bytes


V2_TOOLS = REPO_ROOT / "experiments/42-authorization-ir-v2-check-semantics/tools"
sys.path.insert(0, str(V2_TOOLS))
import build_ir_v2 as v2  # noqa: E402


DATASET = REPO_ROOT / "datasets/manifest.json"
PLAN_INDEX = REPO_ROOT / "experiments/20-automatic-candidate-generation/config/candidate-lane-plan-index-v3.json"
SELECTION = EXP_DIR / "config/development-v1.json"
SOURCE_SNAPSHOT = EXP_DIR / "config/development-source-snapshot-v1.json"
IR_ROOT = EXP_DIR / "results/ir-v3-development-v1"
INPUT_ROOT = EXP_DIR / "inputs/ir-v3-development-v1"
INDEX = EXP_DIR / "results/development-input-index-v1.json"


GENERATED_VALUE_RE = re.compile(r"^(?:REF|TMP|TUPLE|CONVERT|NEW)_?[0-9]+$")
IDENTIFIER_RE = re.compile(r"\b[A-Za-z_$][A-Za-z0-9_$]*\b")
CALLABLE_DECL_RE = re.compile(
    r"function\s*\((?P<parameters>[^)]*)\)\s*"
    r"(?:returns\s*\((?P<returns>[^)]*)\)\s*)?"
    r"(?P<variable>[A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(?P<rhs>[^;]+);",
    re.DOTALL,
)
STORAGE_ACCESSOR_RE = re.compile(
    r"(?P<accessor>(?:[A-Za-z_$][A-Za-z0-9_$]*\.)*get[A-Za-z0-9_$]*Slot)\s*\((?P<arguments>.*)\)\s*\.\s*(?P<member>[A-Za-z_$][A-Za-z0-9_$]*)$",
    re.DOTALL,
)


def compact(value: str, limit: int = 480) -> str:
    value = re.sub(r"\s+", " ", value).strip()
    return value if len(value) <= limit else value[: limit - 14].rstrip() + " …[truncated]"


def split_top_level(value: str, delimiter: str = ",") -> list[str]:
    """Split an expression while respecting nesting and quoted strings."""

    output: list[str] = []
    start = 0
    stack: list[str] = []
    quote: str | None = None
    escaped = False
    pairs = {")": "(", "]": "[", "}": "{"}
    for index, character in enumerate(value):
        if quote is not None:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
            continue
        if character in {"'", '"'}:
            quote = character
        elif character in "([{":
            stack.append(character)
        elif character in ")]}" and stack and stack[-1] == pairs[character]:
            stack.pop()
        elif character == delimiter and not stack:
            output.append(value[start:index].strip())
            start = index + 1
    output.append(value[start:].strip())
    return output


def matching_paren(value: str, opening: int) -> int | None:
    depth = 0
    quote: str | None = None
    escaped = False
    for index in range(opening, len(value)):
        character = value[index]
        if quote is not None:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
            continue
        if character in {"'", '"'}:
            quote = character
        elif character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
            if depth == 0:
                return index
    return None


def short_function_name(target: str | None) -> str | None:
    if not target:
        return None
    head = target.split("(", 1)[0]
    return head.rsplit(".", 1)[-1]


def source_call_arguments(statement: str, target: str | None, expected_count: int) -> list[str] | None:
    """Recover the source-level arguments of a statically identified call."""

    name = short_function_name(target)
    if not name:
        return None
    pattern = re.compile(rf"(?<![A-Za-z0-9_$]){re.escape(name)}\s*\(")
    candidates: list[tuple[int, list[str]]] = []
    for match in pattern.finditer(statement):
        opening = statement.find("(", match.start())
        closing = matching_paren(statement, opening)
        if closing is None:
            continue
        body = statement[opening + 1: closing]
        arguments = [] if not body.strip() else split_top_level(body)
        if len(arguments) == expected_count:
            candidates.append((match.start(), arguments))
    if len(candidates) != 1:
        return None
    return candidates[0][1]


def top_level_assignment(statement: str) -> tuple[str, str, str] | None:
    stack: list[str] = []
    quote: str | None = None
    escaped = False
    pairs = {")": "(", "]": "[", "}": "{"}
    for index, character in enumerate(statement):
        if quote is not None:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
            continue
        if character in {"'", '"'}:
            quote = character
            continue
        if character in "([{":
            stack.append(character)
            continue
        if character in ")]}" and stack and stack[-1] == pairs[character]:
            stack.pop()
            continue
        if character != "=" or stack:
            continue
        previous = statement[index - 1] if index else ""
        following = statement[index + 1] if index + 1 < len(statement) else ""
        if previous in "=!<>+-*/%&|^" or following in "=>":
            continue
        operator_start = index
        if previous in "+-*/%&|^":
            operator_start -= 1
        lhs = statement[:operator_start].strip()
        rhs = statement[index + 1:].strip().removesuffix(";").strip()
        operator = statement[operator_start:index + 1]
        return lhs, operator, rhs
    return None


def split_ternary(value: str) -> tuple[str, str, str] | None:
    stack: list[str] = []
    quote: str | None = None
    escaped = False
    question: int | None = None
    nested_questions = 0
    pairs = {")": "(", "]": "[", "}": "{"}
    for index, character in enumerate(value):
        if quote is not None:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
            continue
        if character in {"'", '"'}:
            quote = character
        elif character in "([{":
            stack.append(character)
        elif character in ")]}" and stack and stack[-1] == pairs[character]:
            stack.pop()
        elif not stack and character == "?":
            if question is None:
                question = index
            else:
                nested_questions += 1
        elif not stack and character == ":" and question is not None:
            if nested_questions:
                nested_questions -= 1
            else:
                return value[:question].strip(), value[question + 1:index].strip(), value[index + 1:].strip()
    return None


def frame_method(frame: dict[str, Any]) -> str:
    return frame["name"].split("(", 1)[0].rsplit(".", 1)[-1]


def callable_targets(
    expression: str,
    arity: int,
    current_frame: dict[str, Any],
    frames: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    expression = compact(expression)
    method = expression.rsplit(".", 1)[-1]
    candidates = [
        frame for frame in frames
        if frame.get("function_kind") == "function"
        and frame_method(frame) == method
        and len(frame.get("parameters", [])) == arity
    ]
    if expression.startswith("super."):
        candidates = [frame for frame in candidates if frame.get("contract") != current_frame.get("contract")]
    elif "." not in expression:
        same_contract = [frame for frame in candidates if frame.get("contract") == current_frame.get("contract")]
        if same_contract:
            candidates = same_contract
    else:
        qualifier = expression.rsplit(".", 1)[0]
        qualified = [frame for frame in candidates if frame.get("contract") == qualifier]
        if qualified:
            candidates = qualified
    return sorted(candidates, key=lambda item: (item["name"], item["source_ref"], item["id"]))


def source_line_for_offset(start_line: int, region: str, offset: int) -> int:
    return start_line + region[:offset].count("\n")


def recover_call_bindings(frame: dict[str, Any], frames_by_name: dict[str, list[dict[str, Any]]]) -> int:
    recovered = 0
    for record in frame["records"]:
        if record.get("kind") != "CALL" or not record.get("bindings"):
            continue
        statement = record.get("statement") or record.get("source_context") or ""
        arguments = source_call_arguments(statement, record.get("target"), len(record["bindings"]))
        if arguments is None:
            continue
        target_frames = frames_by_name.get(record.get("target") or "", [])
        target_parameters = target_frames[0].get("parameters", []) if len(target_frames) == 1 else []
        changed = False
        for binding, expression in zip(record["bindings"], arguments, strict=True):
            lowered = binding.get("actual")
            binding["source_expression"] = compact(expression, 1200)
            if lowered != binding["source_expression"] and (not lowered or GENERATED_VALUE_RE.fullmatch(str(lowered))):
                binding["lowered_actual"] = lowered
                binding["actual"] = binding["source_expression"]
                binding["binding_basis"] = "source_expression_recovery"
                changed = True
            position = binding.get("position")
            if isinstance(position, int) and position < len(target_parameters):
                formal_type = target_parameters[position].get("type")
                if formal_type:
                    binding["formal_type"] = formal_type
                    if "address" in formal_type:
                        binding["principal_expression"] = binding["source_expression"]
                        record.setdefault("principal_refs", [])
                        record["principal_refs"] = sorted(set(record["principal_refs"]) | {binding["source_expression"]})
        if changed:
            record["argument_recovery"] = "source_expression_exact"
            record["source_argument_expressions"] = [compact(value, 1200) for value in arguments]
            recovered += 1
    return recovered


def lvalue_effects(frame: dict[str, Any], state_names: set[str]) -> list[dict[str, Any]]:
    existing = {(record.get("source_ref"), compact(record.get("statement", ""))) for record in frame["records"] if record.get("kind") == "WRITE"}
    statements: dict[tuple[str, str], str] = {}
    for record in frame["records"]:
        statement = record.get("statement") or record.get("source_context") or ""
        if statement:
            statements[(record["source_ref"], compact(statement))] = statement
    output: list[dict[str, Any]] = []
    principal_names = [item["name"] for item in frame.get("parameters", [])]
    for (source_ref, normalized), statement in sorted(statements.items()):
        if (source_ref, normalized) in existing:
            continue
        assignment = top_level_assignment(statement)
        if assignment is None:
            continue
        lhs, operator, rhs = assignment
        lhs = compact(lhs, 1200)
        rhs = compact(rhs, 1200)
        root_match = re.match(r"(?:[A-Za-z_$][A-Za-z0-9_$]*\s+)*(?P<root>[A-Za-z_$][A-Za-z0-9_$]*)", lhs)
        root = root_match.group("root") if root_match else None
        accessor_match = STORAGE_ACCESSOR_RE.search(lhs)
        if accessor_match:
            effect_kind = "storage_accessor_write"
            storage_roots = split_top_level(accessor_match.group("arguments"))
        elif root in state_names and ("." in lhs or "[" in lhs):
            effect_kind = "state_lvalue_write"
            storage_roots = [root]
        else:
            continue
        identifiers = sorted(set(IDENTIFIER_RE.findall(rhs)))
        principals = sorted({name for name in principal_names if re.search(rf"\b{re.escape(name)}\b", rhs)})
        output.append({
            "kind": "WRITE",
            "effect_kind": effect_kind,
            "target": lhs,
            "operator": operator,
            "value_sources": [rhs],
            "value_identifiers": identifiers,
            "storage_roots": storage_roots,
            "source_ref": source_ref,
            "statement": compact(statement, 1200),
            "principal_refs": principals,
            "recovery_basis": "source_lvalue",
        })
    return output


def local_callable_dispatches(frame: dict[str, Any], source: v2.SourceView, frames: list[dict[str, Any]]) -> list[dict[str, Any]]:
    _, start, end = v2.parse_anchor(frame["source_ref"])
    region = source.region(start, end)
    output: list[dict[str, Any]] = []
    for declaration in CALLABLE_DECL_RE.finditer(region):
        variable = declaration.group("variable")
        parameter_types = [] if not declaration.group("parameters").strip() else split_top_level(declaration.group("parameters"))
        ternary = split_ternary(declaration.group("rhs"))
        if ternary is None:
            branches = [(None, "always", declaration.group("rhs").strip())]
        else:
            condition, when_true, when_false = ternary
            branches = [(condition, "true", when_true), (condition, "false", when_false)]

        invocation_re = re.compile(rf"(?<![A-Za-z0-9_$]){re.escape(variable)}\s*\(")
        for invocation in invocation_re.finditer(region, declaration.end()):
            opening = region.find("(", invocation.start())
            closing = matching_paren(region, opening)
            if closing is None:
                continue
            body = region[opening + 1: closing]
            arguments = [] if not body.strip() else split_top_level(body)
            if len(arguments) != len(parameter_types):
                continue
            line = source_line_for_offset(start, region, invocation.start())
            statement_line = compact(source.line(line), 1200)
            result_use = "returned" if re.search(rf"\breturn\s+{re.escape(variable)}\s*\(", statement_line) else "discarded_if_any"
            for condition, dispatch_when, target_expression in branches:
                target_frames = callable_targets(target_expression, len(arguments), frame, frames)
                unique_target = target_frames[0] if len(target_frames) == 1 else None
                parameters = unique_target.get("parameters", []) if unique_target else []
                bindings = []
                for position, actual in enumerate(arguments):
                    binding = {
                        "position": position,
                        "formal": parameters[position].get("name") if position < len(parameters) else None,
                        "actual": compact(actual, 1200),
                        "source_expression": compact(actual, 1200),
                        "binding_basis": "local_callable_invocation",
                    }
                    if position < len(parameters) and parameters[position].get("type"):
                        binding["formal_type"] = parameters[position]["type"]
                    bindings.append(binding)
                output.append({
                    "kind": "CALL",
                    "call_kind": "function_pointer",
                    "target": unique_target["name"] if unique_target else None,
                    "target_expression": compact(target_expression),
                    "target_in_scope": bool(target_frames),
                    "static_target_candidates": [item["name"] for item in target_frames],
                    "bindings": bindings,
                    "destination": None,
                    "caller_context": "preserved",
                    "execution_context": {"callee_visible_caller": "same_as_current_frame", "storage_context": "same_as_current_frame"},
                    "callee_visible_caller": "same_as_current_frame",
                    "result_use": result_use,
                    "return_type_candidates": sorted({value["type"] for item in target_frames for value in item.get("returns", []) if value.get("type")}),
                    "dispatch_condition": compact(condition) if condition else None,
                    "dispatch_when": dispatch_when,
                    "callable_variable": variable,
                    "callable_parameter_types": [compact(value) for value in parameter_types],
                    "source_ref": source.anchor(line),
                    "statement": statement_line,
                    "principal_refs": sorted({actual for binding in bindings if "address" in str(binding.get("formal_type", "")) for actual in [binding["actual"]]}),
                    "recovery_basis": "local_callable_definition_use",
                })
            break
    return output


def record_sort_key(item: dict[str, Any]) -> tuple[Any, ...]:
    kind_order = {"READ": 0, "BIND": 1, "CHECK": 2, "CALL": 3, "WRITE": 4, "EFFECT": 5, "RETURN": 6, "UNRESOLVED": 7}
    return (
        v2.parse_anchor(item["source_ref"])[1],
        kind_order[item["kind"]],
        item.get("check_id", ""),
        json.dumps(item, ensure_ascii=False, sort_keys=True),
    )


def enrich_v3(ir_v2: dict[str, Any], case: dict[str, Any], *, task_id: str) -> dict[str, Any]:
    ir = copy.deepcopy(ir_v2)
    ir["schema_version"] = "authorization-program-ir-v3"
    ir["task_id"] = task_id
    sources = v2.source_views(case)
    frames_by_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for frame in ir["frames"]:
        frames_by_name[frame["name"]].append(frame)
    state_names = {item["name"] for item in ir.get("states", [])}

    recovered_bindings = 0
    lvalue_writes = 0
    callable_edges = 0
    evidence_ceilings: list[dict[str, Any]] = []
    for frame in ir["frames"]:
        recovered_bindings += recover_call_bindings(frame, frames_by_name)
        label, _, _ = v2.parse_anchor(frame["source_ref"])
        writes = lvalue_effects(frame, state_names)
        dispatches = local_callable_dispatches(frame, sources[label], ir["frames"])
        frame["records"].extend(writes)
        frame["records"].extend(dispatches)
        frame["records"].sort(key=record_sort_key)
        lvalue_writes += len(writes)
        callable_edges += len(dispatches)

        for application in frame.get("modifier_applications", []):
            if application.get("implementation") is not None:
                application["evidence_ceiling"] = "source_confirmable"
                continue
            application["evidence_ceiling"] = "requires_dependency_source"
            application["missing_evidence"] = ["modifier_implementation"]
            ceiling = {
                "kind": "modifier_implementation",
                "consumer_frame_ref": frame["id"],
                "consumer": frame["name"],
                "modifier": application["name"],
                "source_ref": frame["source_ref"],
                "evidence_ceiling": "requires_dependency_source",
            }
            evidence_ceilings.append(ceiling)

    modifier_consumers: dict[str, list[str]] = defaultdict(list)
    call_consumers: dict[str, list[str]] = defaultdict(list)
    state_writers: dict[str, list[str]] = defaultdict(list)
    for frame in ir["frames"]:
        for item in frame.get("modifier_applications", []):
            if item.get("function_ref"):
                modifier_consumers[item["function_ref"]].append(frame["id"])
        for record in frame["records"]:
            if record["kind"] == "CALL" and record.get("target"):
                call_consumers[str(record["target"])].append(frame["id"])
            if record["kind"] == "WRITE" and record.get("target"):
                state_writers[str(record["target"])].append(frame["id"])
    ir["relations"]["modifier_consumers"] = [
        {"modifier_ref": key, "consumer_frame_refs": sorted(set(value))}
        for key, value in sorted(modifier_consumers.items())
    ]
    ir["relations"]["call_consumers"] = [
        {"target": key, "caller_frame_refs": sorted(set(value))}
        for key, value in sorted(call_consumers.items())
    ]
    ir["relations"]["state_writers"] = [
        {"state": key, "writer_frame_refs": sorted(set(value))}
        for key, value in sorted(state_writers.items())
    ]
    ir["relations"]["evidence_ceilings"] = sorted(
        evidence_ceilings,
        key=lambda item: (item["source_ref"], item["consumer"], item["modifier"]),
    )
    ir["provenance"]["v2_parent"] = {
        "schema": "authorization-program-ir-v2",
        "builder": "experiments/42-authorization-ir-v2-check-semantics/tools/build_ir_v2.py",
    }
    ir["provenance"]["input_policy"] = "registered buggy Solidity plus focus-free static facts; no GT/report/fixed input"
    ir["metrics"].update({
        "record_count": sum(len(frame["records"]) for frame in ir["frames"]),
        "source_expression_recovered_call_count": recovered_bindings,
        "source_lvalue_write_count": lvalue_writes,
        "local_callable_dispatch_count": callable_edges,
        "dependency_evidence_ceiling_count": len(evidence_ceilings),
    })
    return ir


def render_ir(ir: dict[str, Any]) -> str:
    output = [
        f"TASK {ir['task_id']}",
        "MATERIAL authorization-program-ir-v3",
        "LEGEND CHECK preserves guard polarity and continuation. CALL bindings prefer exact source expressions over lowered temporaries. WRITE includes state-rooted and storage-accessor l-values. CALL[function_pointer] records finite definition-use targets. APPLIES evidence_ceiling states whether the modifier implementation is present.",
        "",
    ]
    for source in ir["sources"]:
        output.append(f"SOURCE {source['id']} lines={source['line_count']} sha256={source['sha256']}")
    output.append("")
    for state in ir["states"]:
        output.append(f"STATE @{state['source_ref']} {state['name']}:{state['type']} decl={state['declaration']}")
    output.append("")
    for frame in ir["frames"]:
        parts = [f"FRAME @{frame['source_ref']}", frame["name"], f"kind={frame['function_kind']}", f"visibility={frame['visibility']}"]
        if frame["external_entry"]:
            parts.append("entry=true")
        output.append(" ".join(parts))
        if frame["principal_parameters"]:
            output.append("  PRINCIPALS " + ", ".join(f"{item['name']}:{item['type']}" for item in frame["principal_parameters"]))
        for modifier in frame["modifier_applications"]:
            output.append(
                f"  APPLIES {modifier['name']} implementation={modifier['implementation'] or 'unknown'} "
                f"body_gate={modifier['body_gate']} effective_checks={modifier['effective_check_count']} "
                f"evidence_ceiling={modifier.get('evidence_ceiling', 'unknown')}"
            )
        for continuation in frame["modifier_continuations"]:
            output.append(
                f"  CONTINUATION @{continuation['source_ref']} body_gate={frame['continuation_semantics']['body_gate']} "
                f"code={continuation['statement']}"
            )
        for record in frame["records"]:
            if record["kind"] in {"READ", "BIND"}:
                continue
            code = compact(record.get("statement") or record.get("source_context") or "", 240)
            prefix = f"  AT @{record['source_ref']}"
            if code:
                prefix += f" code={code}"
            output.append(prefix)
            principals = ",".join(record.get("principal_refs", [])) or "-"
            if record["kind"] == "CHECK":
                output.append(
                    f"    CHECK[{record['guard_kind']}] enforcement={record['enforcement']} consumed={str(record['result_consumed']).lower()} "
                    f"true->{record['on_true']} false->{record['on_false']} continuation={record['continuation_condition']} "
                    f"principals={principals} if={record['condition']}"
                )
            elif record["kind"] == "CALL":
                bindings = ",".join(
                    f"{item.get('formal') or '#' + str(item['position'])}<-{item.get('actual') or '?'}"
                    for item in record.get("bindings", [])
                ) or "-"
                candidates = ",".join(record.get("static_target_candidates", [])) or "-"
                dispatch = ""
                if record.get("call_kind") == "function_pointer":
                    dispatch = f" dispatch={record.get('dispatch_condition') or 'always'}:{record.get('dispatch_when')} lexical_target={record.get('target_expression')}"
                output.append(
                    f"    CALL[{record['call_kind']}] target={record.get('target')} via={record.get('destination') or '-'} "
                    f"args={bindings} result={record['result_use']} candidates={candidates} "
                    f"seen_caller={record['callee_visible_caller']} principals={principals}{dispatch}"
                )
            elif record["kind"] == "WRITE":
                values = ",".join(record.get("value_sources", [])) or "-"
                roots = ",".join(record.get("storage_roots", [])) or "-"
                output.append(f"    WRITE[{record['effect_kind']}] {record.get('target') or '-'} <- {values} roots={roots} principals={principals}")
            elif record["kind"] == "EFFECT":
                args = ",".join(record.get("arguments", [])) or "-"
                output.append(f"    EFFECT[{record['effect_kind']}] target={record.get('target') or '-'} args={args} principals={principals}")
            elif record["kind"] == "RETURN":
                values = ",".join(record.get("returned_values", [])) or "-"
                output.append(f"    RETURN values={values} principals={principals}")
            else:
                output.append(f"    UNRESOLVED[{record['unresolved_kind']}] needs={record['required_evidence']} reason={compact(record['reason'], 180)}")
        output.append("")
    return "\n".join(output)


def selected_rows(selection: dict[str, Any], split: str) -> list[dict[str, Any]]:
    rows = selection[split]
    prefix = "dev" if split == "development" else "val"
    return [{"case_id": item["case_id"], "task_id": f"{prefix}-{index:03d}", "split": split} for index, item in enumerate(rows, 1)]


def build(selection_path: Path, snapshot_path: Path, ir_root: Path, input_root: Path, index_path: Path, *, split: str, check: bool) -> dict[str, Any]:
    selection = load_json(selection_path)
    dataset = load_json(DATASET)
    cases = {item["case_id"]: item for item in dataset["cases"]}
    plans = {item["case_id"]: item for item in load_json(PLAN_INDEX)["samples"]}
    rows = []
    for selected in selected_rows(selection, split):
        case = cases[selected["case_id"]]
        static_sample_id, store_root = v2.store_binding(selected["case_id"], plans)
        v2.v1.STORE_ROOT = store_root
        base, _, _ = v2.v1.build_ir({"project_id": selected["task_id"], "sample_id": static_sample_id}, case)
        intermediate = v2.enrich_ir(base, case, task_id=selected["task_id"], static_sample_id=static_sample_id, store_root=store_root)
        ir = enrich_v3(intermediate, case, task_id=selected["task_id"])
        ir_path = ir_root / f"{selected['case_id']}.json"
        text_path = input_root / f"{selected['task_id']}.txt"
        write_bytes(ir_path, canonical_bytes(ir), check=check)
        write_bytes(text_path, render_ir(ir).encode(), check=check)
        rows.append({
            **selected,
            "static_sample_id": static_sample_id,
            "fact_store_root": relative(store_root),
            "registered_sources": [{"path": item["path"], "sha256": item["sha256"]} for item in case["source_files"]],
            "ir_json": {"path": relative(ir_path), "sha256": sha256_file(ir_path), "bytes": ir_path.stat().st_size},
            "ir_text": {"path": relative(text_path), "sha256": sha256_file(text_path), "bytes": text_path.stat().st_size},
            "metrics": ir["metrics"],
        })
    index = {
        "schema_version": "authorization-ir-v3-input-index-v1",
        "dataset_manifest": {"path": relative(DATASET), "sha256": sha256_file(DATASET)},
        "selection": {"path": relative(selection_path), "sha256": sha256_file(selection_path)},
        "source_snapshot": {"path": relative(snapshot_path), "sha256": sha256_file(snapshot_path)},
        "projects": rows,
        "model_calls": 0,
    }
    write_bytes(index_path, canonical_bytes(index), check=check)
    return index


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    index = build(SELECTION, SOURCE_SNAPSHOT, IR_ROOT, INPUT_ROOT, INDEX, split="development", check=args.check)
    print(json.dumps({item["case_id"]: item["metrics"] for item in index["projects"]}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
