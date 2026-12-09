#!/usr/bin/env python3
"""Build authorization-program-ir-v2 from the frozen, focus-free fact stores.

The experiment-41 builder remains immutable. This module treats its JSON as a
deterministic syntax/fact substrate and adds control-flow, result-consumption,
principal-binding and relation indexes without reading finding descriptions.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import copy
import json
from pathlib import Path
import re
import sys
from typing import Any, Iterable

from common42 import EXP_DIR, REPO_ROOT, canonical_bytes, load_json, relative, sha256_file, write_bytes


V1_TOOLS = REPO_ROOT / "experiments/41-authorization-ir-comprehension/tools"
sys.path.insert(0, str(V1_TOOLS))
import build_inputs as v1  # noqa: E402


SELECTION = EXP_DIR / "config/selection-v2.json"
SOURCE_SNAPSHOT = EXP_DIR / "config/source-snapshot-v2.json"
DATASET = REPO_ROOT / "datasets/manifest.json"
PLAN_INDEX = REPO_ROOT / "experiments/20-automatic-candidate-generation/config/candidate-lane-plan-index-v3.json"
STORE_ROOTS = (
    REPO_ROOT / "experiments/22-shared-fact-store/results/validation-stores-v1",
    REPO_ROOT / "experiments/22-shared-fact-store/results/development-stores-v1",
    REPO_ROOT / "experiments/22-shared-fact-store/results/conditioned-stores-v1",
)
IR_ROOT = EXP_DIR / "results/ir-v2"
INPUT_ROOT = EXP_DIR / "inputs/ir-v2"
INDEX = EXP_DIR / "results/input-index-v2.json"


ANCHOR_RE = re.compile(r"^(S[1-9][0-9]*):L([1-9][0-9]*)(?:-L([1-9][0-9]*))?$")
IDENTIFIER_RE = re.compile(r"\b[A-Za-z_$][A-Za-z0-9_$]*\b")
ADDRESSISH_RE = re.compile(r"(^address(?:\b|\[)|\baddress\b)")


class SourceView:
    def __init__(self, label: str, item: dict[str, Any]):
        self.label = label
        self.path = REPO_ROOT / item["path"]
        self.sha256 = item["sha256"]
        self.text = self.path.read_text(encoding="utf-8")
        self.lines = self.text.splitlines()

    def anchor(self, line: int) -> str:
        return f"{self.label}:L{line}"

    def line(self, number: int) -> str:
        if number < 1 or number > len(self.lines):
            return ""
        return self.lines[number - 1]

    def region(self, start: int, end: int) -> str:
        return "\n".join(self.lines[max(0, start - 1): min(len(self.lines), end)])


def parse_anchor(value: str) -> tuple[str, int, int]:
    match = ANCHOR_RE.fullmatch(value)
    if not match:
        raise ValueError(f"invalid anchor: {value}")
    return match.group(1), int(match.group(2)), int(match.group(3) or match.group(2))


def compact(value: str, limit: int = 480) -> str:
    value = re.sub(r"\s+", " ", value).strip()
    return value if len(value) <= limit else value[: limit - 14].rstrip() + " …[truncated]"


def store_binding(case_id: str, plan_rows: dict[str, dict[str, Any]]) -> tuple[str, Path]:
    row = plan_rows[case_id]
    sample_id = row["sample_id"]
    matches = [root for root in STORE_ROOTS if (root / sample_id / "store/catalog.json").is_file()]
    if len(matches) != 1:
        raise RuntimeError(f"expected one fact store for {case_id}/{sample_id}, found {len(matches)}")
    return sample_id, matches[0]


def source_views(case: dict[str, Any]) -> dict[str, SourceView]:
    output: dict[str, SourceView] = {}
    for index, item in enumerate(case["source_files"], 1):
        if item.get("target_scope") is not None:
            raise RuntimeError(f"target_scope is outside experiment 42 scope: {item['path']}")
        if sha256_file(REPO_ROOT / item["path"]) != item["sha256"]:
            raise RuntimeError(f"registered source changed: {item['path']}")
        output[f"S{index}"] = SourceView(f"S{index}", item)
    return output


def branch_body(source: SourceView, start: int, frame_end: int) -> str:
    """Return a bounded lexical body for a branch starting at ``start``.

    This is intentionally a source-faithful lexical recovery, not an inferred
    policy rule. It is sufficient to distinguish an explicit revert/return in
    the selected branch from a condition that merely exists.
    """

    first = source.line(start)
    if "{" not in first:
        return compact(first)
    depth = first.count("{") - first.count("}")
    lines = [first]
    number = start + 1
    hard_end = min(frame_end, start + 80)
    while depth > 0 and number <= hard_end:
        line = source.line(number)
        lines.append(line)
        depth += line.count("{") - line.count("}")
        number += 1
    return compact("\n".join(lines), 1200)


def after_control_condition(value: str) -> str:
    start = value.find("(")
    if start < 0:
        return value.strip()
    depth = 0
    for index in range(start, len(value)):
        character = value[index]
        if character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
            if depth == 0:
                return value[index + 1:].strip()
    return ""


def branch_semantics(record: dict[str, Any], source: SourceView, frame_end: int) -> dict[str, Any]:
    kind = record["guard_kind"]
    context = record.get("source_context", "").lstrip()
    if kind in {"require", "assert"} or context.startswith(("require(", "require (", "assert(", "assert (")):
        return {
            "enforcement": "reverting_guard",
            "result_consumed": True,
            "on_true": "continue",
            "on_false": "revert",
            "continuation_condition": "condition_true",
        }
    if kind == "loop_condition":
        return {
            "enforcement": "loop_control",
            "result_consumed": True,
            "on_true": "loop_body",
            "on_false": "loop_exit",
            "continuation_condition": "loop_semantics",
        }

    label, start, _ = parse_anchor(record["source_ref"])
    if label != source.label:
        raise AssertionError((label, source.label))
    body = branch_body(source, start, frame_end)
    after_condition = after_control_condition(body)
    if re.match(r"^\{?\s*revert\b", after_condition):
        return {
            "enforcement": "reverting_guard",
            "result_consumed": True,
            "on_true": "revert",
            "on_false": "continue",
            "continuation_condition": "condition_false",
            "branch_body": body,
        }
    if re.match(r"^\{?\s*return\b", after_condition):
        return {
            "enforcement": "early_return_guard",
            "result_consumed": True,
            "on_true": "return",
            "on_false": "continue",
            "continuation_condition": "condition_false",
            "branch_body": body,
        }
    return {
        "enforcement": "branch_only",
        "result_consumed": True,
        "on_true": "branch_body",
        "on_false": "fallthrough",
        "continuation_condition": "control_flow_dependent",
        "branch_body": body,
    }


def standalone_predicate(statement: str) -> bool:
    value = statement.strip()
    if not value.endswith(";") or value.startswith(("if ", "if(", "while ", "for ", "require", "assert", "return", "emit", "revert")):
        return False
    return bool(re.search(r"(?:==|!=|<=|>=|<|>)", value))


def call_result_use(statement: str, call_kind: str) -> str:
    value = compact(statement, 1200)
    if call_kind == "modifier":
        return "modifier_application"
    if re.search(r"\b(?:require|assert)\s*\(", value):
        return "guard_condition"
    if re.search(r"\b(?:if|while)\s*\(", value):
        return "branch_condition"
    if re.match(r"^\s*return\b", value):
        return "returned"
    if re.search(r"(?:^|[^=!<>])=(?!=)", value):
        return "assigned"
    if value.rstrip().endswith(";"):
        return "discarded_if_any"
    return "unknown"


def signature_tail(value: str | None) -> str | None:
    if not value or "(" not in value:
        return None
    return value.split(".", 1)[-1]


def principal_parameters(frame: dict[str, Any]) -> list[dict[str, Any]]:
    output = []
    for item in frame.get("parameters", []):
        if ADDRESSISH_RE.search(item.get("type", "")):
            output.append({"name": item.get("name") or f"#{item['position']}", "type": item["type"], "position": item["position"]})
    return output


def referenced_principals(statement: str, principals: Iterable[str]) -> list[str]:
    tokens = set(IDENTIFIER_RE.findall(statement or ""))
    output = {name for name in principals if name in tokens}
    for special in ("msg.sender", "tx.origin", "block.chainid"):
        if special in statement:
            output.add(special)
    return sorted(output)


def modifier_continuations(frame: dict[str, Any], source: SourceView) -> list[dict[str, Any]]:
    if frame.get("function_kind") != "modifier":
        return []
    _, start, end = parse_anchor(frame["source_ref"])
    output = []
    for number in range(start, end + 1):
        line = source.line(number)
        if re.search(r"(?:^|[;{}])\s*_\s*;", line):
            output.append({"source_ref": source.anchor(number), "statement": compact(line)})
    return output


def enrich_ir(base: dict[str, Any], case: dict[str, Any], *, task_id: str, static_sample_id: str, store_root: Path) -> dict[str, Any]:
    ir = copy.deepcopy(base)
    ir["schema_version"] = "authorization-program-ir-v2"
    ir["task_id"] = task_id
    sources = source_views(case)
    frames_by_id = {frame["id"]: frame for frame in ir["frames"]}
    frames_by_signature: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for frame in ir["frames"]:
        tail = signature_tail(frame["name"])
        if tail:
            frames_by_signature[tail].append(frame)

    for frame in ir["frames"]:
        label, _, frame_end = parse_anchor(frame["source_ref"])
        source = sources[label]
        pparams = principal_parameters(frame)
        principal_names = [item["name"] for item in pparams]
        frame["principal_parameters"] = pparams
        frame["modifier_continuations"] = modifier_continuations(frame, source)

        extra: list[dict[str, Any]] = []
        for index, record in enumerate(frame["records"]):
            statement = record.get("statement") or record.get("source_context") or ""
            record["principal_refs"] = referenced_principals(statement, principal_names)
            if record["kind"] == "CHECK":
                record.update(branch_semantics(record, source, frame_end))
                record["check_id"] = f"{frame['id']}:check:{index}"
            elif record["kind"] == "BIND" and standalone_predicate(statement):
                extra.append({
                    "kind": "CHECK",
                    "check_id": f"{frame['id']}:standalone:{index}",
                    "guard_kind": "standalone_predicate",
                    "condition": statement.strip().removesuffix(";").strip(),
                    "enforcement": "none",
                    "result_consumed": False,
                    "on_true": "continue",
                    "on_false": "continue",
                    "continuation_condition": "always",
                    "controls": [],
                    "source_ref": record["source_ref"],
                    "source_context": statement,
                    "principal_refs": referenced_principals(statement, principal_names),
                })
            elif record["kind"] == "CALL":
                record["result_use"] = call_result_use(statement, record["call_kind"])
                tail = signature_tail(record.get("target"))
                candidates = frames_by_signature.get(tail or "", [])
                record["static_target_candidates"] = sorted({item["name"] for item in candidates})
                record["return_type_candidates"] = sorted({
                    value["type"]
                    for item in candidates
                    for value in item.get("returns", [])
                    if value.get("type")
                })
                if record["call_kind"] in {"external", "low_level", "transfer", "create"}:
                    record["execution_context"] = {
                        "callee_visible_caller": f"address({frame['contract']})",
                        "storage_context": "callee",
                    }
                    record["callee_visible_caller"] = f"address({frame['contract']})"
                elif record["call_kind"] == "delegate":
                    record["execution_context"] = {
                        "callee_visible_caller": "same_as_current_frame",
                        "storage_context": f"address({frame['contract']})",
                    }
                    record["callee_visible_caller"] = "same_as_current_frame"
                else:
                    record["execution_context"] = {
                        "callee_visible_caller": "same_as_current_frame",
                        "storage_context": "same_as_current_frame",
                    }
            elif record["kind"] == "EFFECT" and record.get("effect_kind") == "return_value":
                record["kind"] = "RETURN"
                record["returned_values"] = record.get("arguments", [])

        frame["records"].extend(extra)
        frame["records"].sort(key=lambda item: (
            parse_anchor(item["source_ref"])[1],
            {"READ": 0, "BIND": 1, "CHECK": 2, "CALL": 3, "WRITE": 4, "EFFECT": 5, "RETURN": 6, "UNRESOLVED": 7}[item["kind"]],
            item.get("check_id", ""),
            json.dumps(item, sort_keys=True),
        ))

        effective_checks = [record for record in frame["records"] if record["kind"] == "CHECK" and record["enforcement"] in {"reverting_guard", "early_return_guard"}]
        discarded_boolean_calls = [
            record for record in frame["records"]
            if record["kind"] == "CALL"
            and record.get("result_use") == "discarded_if_any"
            and "bool" in record.get("return_type_candidates", [])
        ]
        if frame["modifier_continuations"]:
            gate = "conditional" if effective_checks else "unconditional"
        else:
            gate = "not_a_modifier_body"
        frame["continuation_semantics"] = {
            "body_gate": gate,
            "effective_check_count": len(effective_checks),
            "discarded_boolean_authorization_candidate_count": len(discarded_boolean_calls),
        }

    for frame in ir["frames"]:
        applications = []
        for modifier in frame.get("modifiers", []):
            implementation = frames_by_id.get(modifier.get("function_ref"))
            applications.append({
                "name": modifier["name"],
                "function_ref": modifier.get("function_ref"),
                "arguments": modifier.get("argument_expressions", []),
                "implementation": implementation["name"] if implementation else None,
                "body_gate": implementation.get("continuation_semantics", {}).get("body_gate") if implementation else "unknown",
                "effective_check_count": implementation.get("continuation_semantics", {}).get("effective_check_count") if implementation else None,
            })
        frame["modifier_applications"] = applications

    external_entries = []
    modifier_consumers: dict[str, list[str]] = defaultdict(list)
    call_consumers: dict[str, list[str]] = defaultdict(list)
    state_writers: dict[str, list[str]] = defaultdict(list)
    for frame in ir["frames"]:
        if frame.get("external_entry"):
            external_entries.append({"frame_ref": frame["id"], "name": frame["name"], "source_ref": frame["source_ref"]})
        for item in frame.get("modifier_applications", []):
            if item.get("function_ref"):
                modifier_consumers[item["function_ref"]].append(frame["id"])
        for record in frame["records"]:
            if record["kind"] == "CALL" and record.get("target"):
                call_consumers[str(record["target"])].append(frame["id"])
            if record["kind"] == "WRITE" and record.get("target"):
                state_writers[str(record["target"])].append(frame["id"])

    ir["relations"] = {
        "external_entries": sorted(external_entries, key=lambda item: (item["source_ref"], item["name"])),
        "modifier_consumers": [
            {"modifier_ref": key, "consumer_frame_refs": sorted(set(value))}
            for key, value in sorted(modifier_consumers.items())
        ],
        "call_consumers": [
            {"target": key, "caller_frame_refs": sorted(set(value))}
            for key, value in sorted(call_consumers.items())
        ],
        "state_writers": [
            {"state": key, "writer_frame_refs": sorted(set(value))}
            for key, value in sorted(state_writers.items())
        ],
    }
    ir["provenance"] = {
        "base_schema": base["schema_version"],
        "base_builder": "experiments/41-authorization-ir-comprehension/tools/build_inputs.py",
        "static_sample_id": static_sample_id,
        "fact_store_root": relative(store_root),
        "input_policy": "registered buggy Solidity plus focus-free static facts; no GT/report/fixed input",
    }
    ir["metrics"] = {
        **ir["metrics"],
        "record_count": sum(len(frame["records"]) for frame in ir["frames"]),
        "check_count": sum(record["kind"] == "CHECK" for frame in ir["frames"] for record in frame["records"]),
        "effective_check_count": sum(
            record["kind"] == "CHECK" and record.get("enforcement") in {"reverting_guard", "early_return_guard"}
            for frame in ir["frames"] for record in frame["records"]
        ),
        "non_enforcing_check_count": sum(
            record["kind"] == "CHECK" and record.get("enforcement") == "none"
            for frame in ir["frames"] for record in frame["records"]
        ),
        "discarded_boolean_call_count": sum(
            record["kind"] == "CALL"
            and record.get("result_use") == "discarded_if_any"
            and "bool" in record.get("return_type_candidates", [])
            for frame in ir["frames"] for record in frame["records"]
        ),
        "modifier_continuation_count": sum(len(frame["modifier_continuations"]) for frame in ir["frames"]),
        "external_entry_count": len(external_entries),
    }
    return ir


def render_ir(ir: dict[str, Any]) -> str:
    output = [
        f"TASK {ir['task_id']}",
        "MATERIAL authorization-program-ir-v2",
        "LEGEND CHECK enforcement=reverting_guard identifies an explicit revert edge; enforcement=none means both predicate outcomes continue. CALL result=discarded_if_any preserves unused authorization returns. APPLIES body_gate reports whether a modifier actually gates its continuation. Source anchors are executable evidence; documentation is not.",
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
                f"body_gate={modifier['body_gate']} effective_checks={modifier['effective_check_count']}"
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
                returns = ",".join(record.get("return_type_candidates", [])) or "-"
                output.append(
                    f"    CALL[{record['call_kind']}] target={record.get('target')} via={record.get('destination') or '-'} "
                    f"args={bindings} result={record['result_use']} returns={returns} candidates={candidates} "
                    f"seen_caller={record['callee_visible_caller']} principals={principals}"
                )
            elif record["kind"] == "WRITE":
                values = ",".join(record.get("value_sources", [])) or "-"
                output.append(f"    WRITE[{record['effect_kind']}] {record.get('target') or '-'} <- {values} principals={principals}")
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


def selected_rows(selection: dict[str, Any]) -> list[dict[str, Any]]:
    output = []
    for split in ("development", "frozen_validation"):
        for index, item in enumerate(selection[split], 1):
            output.append({
                "case_id": item["case_id"],
                "split": split,
                "task_id": f"{'dev' if split == 'development' else 'val'}-{index:03d}",
            })
    return output


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--split", choices=("development", "frozen_validation", "all"), default="all")
    args = parser.parse_args()

    selection = load_json(SELECTION)
    dataset = load_json(DATASET)
    cases = {item["case_id"]: item for item in dataset["cases"]}
    plans = {item["case_id"]: item for item in load_json(PLAN_INDEX)["samples"]}
    rows = []
    for selected in selected_rows(selection):
        if args.split != "all" and selected["split"] != args.split:
            continue
        case = cases[selected["case_id"]]
        static_sample_id, store_root = store_binding(selected["case_id"], plans)
        v1.STORE_ROOT = store_root
        base, _, _ = v1.build_ir(
            {"project_id": selected["task_id"], "sample_id": static_sample_id},
            case,
        )
        ir = enrich_ir(
            base,
            case,
            task_id=selected["task_id"],
            static_sample_id=static_sample_id,
            store_root=store_root,
        )
        ir_path = IR_ROOT / f"{selected['case_id']}.json"
        text_path = INPUT_ROOT / f"{selected['task_id']}.txt"
        write_bytes(ir_path, canonical_bytes(ir), check=args.check)
        write_bytes(text_path, render_ir(ir).encode(), check=args.check)
        rows.append({
            **selected,
            "static_sample_id": static_sample_id,
            "fact_store_root": relative(store_root),
            "registered_sources": [{"path": item["path"], "sha256": item["sha256"]} for item in case["source_files"]],
            "ir_json": {"path": relative(ir_path), "sha256": sha256_file(ir_path), "bytes": ir_path.stat().st_size},
            "ir_text": {"path": relative(text_path), "sha256": sha256_file(text_path), "bytes": text_path.stat().st_size},
            "metrics": ir["metrics"],
        })

    if args.split == "all":
        index = {
            "schema_version": "authorization-ir-v2-input-index-v1",
            "dataset_manifest": {"path": relative(DATASET), "sha256": sha256_file(DATASET)},
            "selection": {"path": relative(SELECTION), "sha256": sha256_file(SELECTION)},
            "source_snapshot": {"path": relative(SOURCE_SNAPSHOT), "sha256": sha256_file(SOURCE_SNAPSHOT)},
            "projects": rows,
            "model_calls": 0,
        }
        write_bytes(INDEX, canonical_bytes(index), check=args.check)
    print(json.dumps({row["case_id"]: row["metrics"] for row in rows}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
