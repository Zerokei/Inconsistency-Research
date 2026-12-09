#!/usr/bin/env python3
"""Build full-source and deterministic authorization-IR inputs for experiment 41."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
from typing import Any, Iterable

from common41 import EXP_DIR, REPO_ROOT, canonical_bytes, load_json, record_order, relative, sha256_file, source_key


SELECTION = EXP_DIR / "config/selection-v1.json"
DATASET = REPO_ROOT / "datasets/manifest.json"
STORE_ROOT = REPO_ROOT / "experiments/22-shared-fact-store/results/validation-stores-v1"
INPUT_ROOT = EXP_DIR / "inputs"
IR_ROOT = EXP_DIR / "results/ir-v1"
INDEX = EXP_DIR / "results/input-index-v1.json"


def records(store: Path, kind: str) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for path in sorted((store / kind).glob("*.json")):
        output.extend(load_json(path)["records"])
    return output


def function_records(store: Path) -> dict[str, dict[str, Any]]:
    output: dict[str, dict[str, Any]] = {}
    for path in sorted((store / "functions").glob("*.json")):
        shard = load_json(path)["records"]
        for function in shard["functions"]:
            bundle = {key: value for key, value in shard.items()}
            bundle["function"] = function
            output[function["id"]] = bundle
    return output


def collapse(value: str, limit: int = 420) -> str:
    text = re.sub(r"\s+", " ", value).strip()
    return text if len(text) <= limit else text[: limit - 14].rstrip() + " …[truncated]"


class Source:
    def __init__(self, label: str, source_id: str, path: Path):
        self.label = label
        self.source_id = source_id
        self.path = path
        self.raw = path.read_bytes()
        self.text = self.raw.decode("utf-8")
        self.lines = self.text.splitlines()

    def anchor(self, ref: dict[str, Any]) -> str:
        start = int(ref["line_start"])
        end = int(ref["line_end"])
        return f"{self.label}:L{start}" if start == end else f"{self.label}:L{start}-L{end}"

    def snippet(self, ref: dict[str, Any]) -> str:
        return collapse(self.raw[int(ref["start"]): int(ref["start"]) + int(ref["length"])].decode("utf-8"))

    def line_context(self, ref: dict[str, Any], after: int = 0) -> str:
        start = max(1, int(ref["line_start"]))
        end = min(len(self.lines), int(ref["line_end"]) + after)
        return collapse("\n".join(self.lines[start - 1:end]))

    def leading_doc(self, ref: dict[str, Any]) -> dict[str, Any] | None:
        line = int(ref["line_start"]) - 1
        if line < 1:
            return None
        gathered: list[tuple[int, str]] = []
        while line >= 1:
            text = self.lines[line - 1]
            stripped = text.strip()
            if not stripped and not gathered:
                line -= 1
                continue
            if stripped.startswith("///") or stripped.startswith("//!"):
                gathered.append((line, stripped))
                line -= 1
                continue
            if stripped.endswith("*/"):
                gathered.append((line, stripped))
                line -= 1
                while line >= 1:
                    item = self.lines[line - 1].strip()
                    gathered.append((line, item))
                    line -= 1
                    if item.startswith("/**") or item.startswith("/*!"):
                        break
                break
            break
        if not gathered:
            return None
        gathered.reverse()
        text = collapse(" ".join(item for _, item in gathered), 320)
        return {"text": text, "source_ref": f"{self.label}:L{gathered[0][0]}-L{gathered[-1][0]}"}


def pretty_variable(ref: str | None, variables: dict[str, dict[str, Any]]) -> str:
    if not ref:
        return "unknown"
    value = variables.get(ref)
    if not value:
        return ref
    return value.get("expression") or value.get("name") or ref


def named_variables(refs: Iterable[str], variables: dict[str, dict[str, Any]]) -> list[str]:
    return sorted({pretty_variable(ref, variables) for ref in refs})


def guard_enforcement(guard: dict[str, Any]) -> str:
    if guard["kind"] == "require":
        return "revert_if_false"
    if guard["kind"] == "loop_condition":
        return "loop_condition"
    return "inspect_source_control_flow"


def is_standalone_predicate(statement: str) -> bool:
    value = statement.strip()
    if not value.endswith(";") or value.startswith(("if ", "if(", "while ", "for ", "require", "assert", "return", "emit", "revert")):
        return False
    return bool(re.search(r"(?:==|!=|<=|>=|<|>)", value))


def model_bind_kind(statement: str) -> str | None:
    if is_standalone_predicate(statement):
        return "NONBLOCKING_EXPR"
    if re.search(r"\brevert\b", statement):
        return "REVERT"
    return None


def build_ir(project: dict[str, Any], case: dict[str, Any]) -> tuple[dict[str, Any], str, str]:
    store = STORE_ROOT / project["sample_id"] / "store"
    catalog = load_json(store / "catalog.json")
    catalog_sources = {item["path"]: item for item in catalog["sources"]}
    source_objects: dict[str, Source] = {}
    source_rows: list[dict[str, Any]] = []
    for number, item in enumerate(case["source_files"], 1):
        if item.get("target_scope") is not None:
            raise ValueError(f"target_scope must be null for experiment 41: {item['path']}")
        match = catalog_sources.get(item["path"])
        if not match or match["sha256"] != item["sha256"]:
            raise ValueError(f"fact store source binding differs: {item['path']}")
        path = REPO_ROOT / item["path"]
        if sha256_file(path) != item["sha256"]:
            raise ValueError(f"registered source changed: {item['path']}")
        source = Source(f"S{number}", match["id"], path)
        source_objects[match["id"]] = source
        source_rows.append({"id": source.label, "source_id": match["id"], "sha256": item["sha256"], "line_count": len(source.lines)})

    variables = {item["id"]: item for item in records(store, "variables")}
    bundles = function_records(store)
    all_functions = {item["id"]: item for item in catalog["function_index"]}
    state_relations = {item["variable_ref"]: item for item in records(store, "state-relations")}

    states: list[dict[str, Any]] = []
    for variable in variables.values():
        ref = variable.get("source_ref")
        if variable.get("origin") != "state" or not ref or ref["source_id"] not in source_objects:
            continue
        source = source_objects[ref["source_id"]]
        relation = state_relations.get(variable["id"], {})
        states.append({
            "id": variable["id"],
            "name": variable.get("name") or variable.get("expression") or variable["id"],
            "type": variable.get("type", "unknown"),
            "source_ref": source.anchor(ref),
            "declaration": source.snippet(ref),
            "documentation": source.leading_doc(ref),
            "reader_function_refs": sorted(relation.get("reader_function_refs", [])),
            "writer_function_refs": sorted(relation.get("writer_function_refs", [])),
        })
    states.sort(key=lambda item: (source_key(variables[item["id"]].get("source_ref")), item["id"]))

    in_scope_functions = {
        identifier for identifier, function in all_functions.items()
        if function.get("implemented") and function.get("source_ref", {}).get("source_id") in source_objects
        and ".slitherConstructor" not in function.get("canonical_name", "")
    }
    frames: list[dict[str, Any]] = []
    for identifier in sorted(in_scope_functions, key=lambda item: (source_key(all_functions[item]["source_ref"]), item)):
        bundle = bundles[identifier]
        function = bundle["function"]
        source = source_objects[function["source_ref"]["source_id"]]
        guards = {item["id"]: item for item in bundle["guards"]}
        calls = {item["id"]: item for item in bundle["call_edges"]}
        effects = {item["id"]: item for item in bundle["effects"]}
        data_edges = bundle["data_edges"]
        occupied = {source_key(item.get("source_ref")) for item in [*guards.values(), *calls.values(), *effects.values()]}
        controls: dict[str, list[str]] = defaultdict(list)
        for edge in data_edges:
            if edge["kind"] in {"guard_dominates_call", "guard_dominates_effect"}:
                for guard_ref in edge["source_refs"]:
                    controls[guard_ref].append(edge["target_ref"])
        records_out: list[dict[str, Any]] = []

        for variable_ref in function.get("state_read_refs", []):
            use_refs = {
                source_key(edge["source_ref"]): edge["source_ref"] for edge in data_edges
                if variable_ref in edge.get("source_refs", []) and edge.get("source_ref")
            }
            for ref in use_refs.values():
                records_out.append({"kind": "READ", "state": pretty_variable(variable_ref, variables), "source_ref": source.anchor(ref), "statement": source.line_context(ref)})

        for effect in effects.values():
            ref = effect["source_ref"]
            kind = "WRITE" if effect["kind"] == "state_write" else "EFFECT"
            records_out.append({
                "kind": kind,
                "effect_kind": effect["kind"],
                "target": effect.get("target_expression"),
                "value_sources": named_variables(effect.get("variable_refs", []), variables),
                "arguments": effect.get("argument_expressions", []),
                "source_ref": source.anchor(ref),
                "statement": source.line_context(ref),
            })

        for guard in guards.values():
            ref = guard["source_ref"]
            records_out.append({
                "kind": "CHECK",
                "guard_kind": guard["kind"],
                "condition": guard["expression"],
                "enforcement": guard_enforcement(guard),
                "controls": sorted(set(controls.get(guard["id"], []))),
                "source_ref": source.anchor(ref),
                "source_context": source.line_context(ref),
            })

        for call in calls.values():
            ref = call["source_ref"]
            target = all_functions.get(call.get("target_function_ref"))
            if call["caller_context"] == "preserved":
                callee_caller = "same_as_current_frame"
            elif call["caller_context"] == "changes_to_calling_contract":
                callee_caller = f"address({function['contract']})"
            else:
                callee_caller = "unknown"
            records_out.append({
                "kind": "CALL",
                "call_kind": call["kind"],
                "destination": call.get("destination_expression"),
                "target": target["canonical_name"] if target else call.get("target_signature"),
                "target_in_scope": bool(target and target["id"] in in_scope_functions),
                "caller_context": call["caller_context"],
                "callee_visible_caller": callee_caller,
                "bindings": [
                    {"position": item["position"], "actual": item.get("actual_expression"), "formal": item.get("formal_name")}
                    for item in call.get("argument_bindings", [])
                ],
                "source_ref": source.anchor(ref),
                "statement": source.line_context(ref),
            })

        grouped_bindings: dict[tuple[str, int, int], list[dict[str, Any]]] = defaultdict(list)
        for edge in data_edges:
            if edge["kind"] == "value_definition" and source_key(edge.get("source_ref")) not in occupied:
                grouped_bindings[source_key(edge["source_ref"])].append(edge)
        for group in grouped_bindings.values():
            ref = group[0]["source_ref"]
            records_out.append({
                "kind": "BIND",
                "targets": named_variables([item["target_ref"] for item in group], variables),
                "sources": named_variables([ref for item in group for ref in item.get("source_refs", [])], variables),
                "source_ref": source.anchor(ref),
                "statement": source.line_context(ref),
            })

        for unresolved in bundle["unresolved"]:
            ref = unresolved["source_ref"]
            records_out.append({
                "kind": "UNRESOLVED",
                "unresolved_kind": unresolved["kind"],
                "reason": unresolved["reason"],
                "required_evidence": unresolved["required_evidence"],
                "source_ref": source.anchor(ref),
                "statement": source.line_context(ref),
            })

        records_out.sort(key=lambda item: (
            int(re.search(r":L(\d+)", item["source_ref"]).group(1)),
            {"READ": 0, "BIND": 1, "CHECK": 2, "CALL": 3, "WRITE": 4, "EFFECT": 5, "UNRESOLVED": 6}[item["kind"]],
            json.dumps(item, sort_keys=True),
        ))
        frames.append({
            "id": identifier,
            "name": function["canonical_name"],
            "contract": function["contract"],
            "function_kind": function["function_kind"],
            "visibility": function["visibility"],
            "external_entry": function["external_entry"],
            "caller": pretty_variable(function.get("caller_principal_ref"), variables),
            "source_ref": source.anchor(function["source_ref"]),
            "documentation": source.leading_doc(function["source_ref"]),
            "parameters": [{"name": item["name"], "type": item["type"], "position": item["position"]} for item in function["parameters"]],
            "returns": [{"name": item["name"], "type": item["type"], "position": item["position"]} for item in function["returns"]],
            "modifiers": function["modifiers"],
            "state_reads": named_variables(function.get("state_read_refs", []), variables),
            "state_writes": named_variables(function.get("state_write_refs", []), variables),
            "records": records_out,
        })

    ir = {
        "schema_version": "authorization-program-ir-v1",
        "task_id": project["project_id"],
        "sources": source_rows,
        "states": states,
        "frames": frames,
        "metrics": {
            "state_count": len(states),
            "frame_count": len(frames),
            "record_count": sum(len(frame["records"]) for frame in frames),
            "unresolved_count": sum(record["kind"] == "UNRESOLVED" for frame in frames for record in frame["records"]),
        },
    }
    source_text = render_source(project["project_id"], source_rows, source_objects)
    ir_text = render_ir(ir)
    return ir, source_text, ir_text


def render_source(task_id: str, source_rows: list[dict[str, Any]], sources: dict[str, Source]) -> str:
    output = [f"TASK {task_id}", "MATERIAL line-numbered Solidity source", ""]
    for row in source_rows:
        source = sources[row["source_id"]]
        output.append(f"SOURCE {source.label} lines={len(source.lines)} sha256={row['sha256']}")
        output.extend(f"[{source.label}:L{number}] {line}" for number, line in enumerate(source.lines, 1))
        output.append("")
    return "\n".join(output)


def render_ir(ir: dict[str, Any]) -> str:
    output = [
        f"TASK {ir['task_id']}",
        "MATERIAL authorization-program-ir-v1",
        "LEGEND: Each AT block prints a source region once, followed by static facts for that region. CHECK stop=revert is proven blocking; stop=inspect means the condition alone does not prove blocking. CALL seen_caller is the caller observed by the callee. DOC is documentation, not executable proof.",
        "",
    ]
    for source in ir["sources"]:
        output.append(f"SOURCE {source['id']} lines={source['line_count']} sha256={source['sha256']}")
    output.append("")
    for state in ir["states"]:
        if state["documentation"]:
            output.append(f"DOC @{state['documentation']['source_ref']} {state['documentation']['text']}")
        output.append(f"STATE @{state['source_ref']} {state['name']}:{state['type']} decl={state['declaration']}")
    output.append("")
    for frame in ir["frames"]:
        header = [f"FRAME @{frame['source_ref']}", frame["name"]]
        if frame["function_kind"] != "function":
            header.append(f"kind={frame['function_kind']}")
        header.append(f"visibility={frame['visibility']}")
        if frame["external_entry"]:
            header.append("entry=true")
        if frame["caller"] != "msg.sender":
            header.append(f"caller={frame['caller']}")
        output.append(" ".join(header))
        if frame["documentation"]:
            output.append(f"  DOC @{frame['documentation']['source_ref']} {frame['documentation']['text']}")
        if frame["parameters"]:
            output.append("  PARAMS " + ", ".join(f"{item['name'] or '#'+str(item['position'])}:{item['type']}" for item in frame["parameters"]))
        if frame["returns"]:
            output.append("  RETURNS " + ", ".join(f"{item['name'] or '#'+str(item['position'])}:{item['type']}" for item in frame["returns"]))
        for item in frame["modifiers"]:
            arguments = ",".join(item.get("argument_expressions", []))
            name = item["name"] if item["name"].endswith(")") else f"{item['name']}({arguments})"
            output.append(f"  APPLIES {name} implementation={item.get('function_ref') or 'unknown'}")
        if frame["state_reads"]:
            output.append("  STATE_READS " + ", ".join(frame["state_reads"]))
        if frame["state_writes"]:
            output.append("  STATE_WRITES " + ", ".join(frame["state_writes"]))

        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in frame["records"]:
            grouped[item["source_ref"]].append(item)
        for source_ref, items in grouped.items():
            rendered: list[str] = []
            for item in items:
                if item["kind"] == "READ":
                    continue
                if item["kind"] == "BIND":
                    bind_kind = model_bind_kind(item["statement"])
                    if bind_kind:
                        rendered.append(f"{bind_kind} {item['statement']}")
                elif item["kind"] == "CHECK":
                    stop = {
                        "revert_if_false": "revert",
                        "loop_condition": "loop",
                        "inspect_source_control_flow": "inspect",
                    }[item["enforcement"]]
                    rendered.append(f"CHECK[{item['guard_kind']}] stop={stop} if={item['condition']}")
                elif item["kind"] == "CALL":
                    bindings = ",".join(
                        f"{binding.get('formal') or '#' + str(binding['position'])}<-{binding.get('actual') or '?'}"
                        for binding in item["bindings"]
                    ) or "-"
                    parts = [f"CALL[{item['call_kind']}]", str(item["target"]), f"args={bindings}"]
                    if item.get("destination"):
                        parts.append(f"via={item['destination']}")
                    caller = item["callee_visible_caller"]
                    if caller != "same_as_current_frame":
                        parts.append(f"seen_caller={caller}")
                    if not item["target_in_scope"]:
                        parts.append("resolution=?")
                    rendered.append(" ".join(parts))
                elif item["kind"] in {"WRITE", "EFFECT"}:
                    if item["effect_kind"] == "return_value":
                        continue
                    call_kinds = {record.get("call_kind") for record in items if record["kind"] == "CALL"}
                    if item["effect_kind"] in {"external_call", "low_level_call", "delegate_call"} and call_kinds & {"external", "low_level", "delegate"}:
                        continue
                    sources = ",".join(item["value_sources"]) or "-"
                    arguments = ",".join(item["arguments"]) or "-"
                    rendered.append(f"{item['kind']}[{item['effect_kind']}] {item['target'] or '-'} <- {sources}; args={arguments}")
                else:
                    rendered.append(f"UNRESOLVED[{item['unresolved_kind']}] needs={item['required_evidence']} reason={collapse(item['reason'], 150)}")
            if not rendered:
                continue

            code_candidates: list[str] = []
            for item in items:
                statement = item.get("statement") or item.get("source_context") or ""
                if item["kind"] == "BIND" and model_bind_kind(statement):
                    code_candidates.append(statement)
                elif item["kind"] == "CHECK" and item["enforcement"] == "inspect_source_control_flow":
                    code_candidates.append(item.get("source_context") or statement)
                elif item["kind"] == "CALL" and (
                    item["call_kind"] in {"external", "low_level", "delegate", "create", "transfer"}
                    or any(re.search(r"\b(?:TMP|REF)_", binding.get("actual") or "") for binding in item["bindings"])
                ):
                    code_candidates.append(statement)
                elif item["kind"] in {"WRITE", "EFFECT"} and any(re.search(r"\b(?:TMP|REF)_", value) for value in item.get("value_sources", [])):
                    code_candidates.append(statement)
            code = min((value for value in code_candidates if value), key=len, default="")
            suffix = f" code={code}" if code else ""
            output.append(f"  AT @{source_ref}{suffix}")
            output.extend(f"    {value}" for value in rendered)
        output.append("")
    return "\n".join(output)


def write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if (EXP_DIR / "results/raw").exists() and any((EXP_DIR / "results/raw").iterdir()):
        raise RuntimeError("model results exist; refusing to rebuild frozen inputs")
    selection = load_json(SELECTION)
    dataset = load_json(DATASET)
    cases = {item["case_id"]: item for item in dataset["cases"]}
    rows = []
    for project in selection["projects"]:
        case = cases[project["case_id"]]
        ir, source_text, ir_text = build_ir(project, case)
        source_path = INPUT_ROOT / "source-v1" / f"{project['project_id']}.txt"
        ir_input_path = INPUT_ROOT / "ir-v1" / f"{project['project_id']}.txt"
        ir_json_path = IR_ROOT / f"{project['project_id']}.json"
        payloads = [(source_path, source_text.encode()), (ir_input_path, ir_text.encode()), (ir_json_path, canonical_bytes(ir))]
        if args.check:
            for path, payload in payloads:
                if not path.is_file() or path.read_bytes() != payload:
                    raise RuntimeError(f"generated artifact differs: {relative(path)}")
        else:
            for path, payload in payloads:
                write(path, payload)
        rows.append({
            "project_id": project["project_id"],
            "sample_id": project["sample_id"],
            "case_id": project["case_id"],
            "registered_sources": [{"path": item["path"], "sha256": item["sha256"]} for item in case["source_files"]],
            "source_input": {"path": relative(source_path), "sha256": sha256_file(source_path), "bytes": source_path.stat().st_size},
            "ir_input": {"path": relative(ir_input_path), "sha256": sha256_file(ir_input_path), "bytes": ir_input_path.stat().st_size},
            "ir_json": {"path": relative(ir_json_path), "sha256": sha256_file(ir_json_path), "bytes": ir_json_path.stat().st_size},
            "ir_metrics": ir["metrics"],
        })
    index = {
        "schema_version": "authorization-ir-input-index-v1",
        "dataset_manifest": {"path": relative(DATASET), "sha256": sha256_file(DATASET)},
        "selection": {"path": relative(SELECTION), "sha256": sha256_file(SELECTION)},
        "projects": rows,
        "model_calls": 0,
    }
    if args.check:
        if not INDEX.is_file() or INDEX.read_bytes() != canonical_bytes(index):
            raise RuntimeError(f"generated artifact differs: {relative(INDEX)}")
    else:
        write(INDEX, canonical_bytes(index))
    print(json.dumps({row["project_id"]: row["ir_metrics"] for row in rows}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
