#!/usr/bin/env python3
"""Build neutral, relation-complete J packets without model calls."""

from __future__ import annotations

import argparse
from collections import deque
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any, Iterable

from common46 import EXP_DIR, REPO_ROOT, canonical_bytes, load_json, parse_anchor, relative, sha256_bytes, sha256_file, write_json


PARENT_DIR = REPO_ROOT / "experiments/45-luna-authorization-capability-ceiling"
PARENT_BUILDER = PARENT_DIR / "tools/prepare_inputs.py"
SELECTION = EXP_DIR / "config/selection-v1.json"
DATASET_MANIFEST = REPO_ROOT / "datasets/manifest.json"
INPUT_ROOT = EXP_DIR / "inputs/judgment-v1"
INPUT_INDEX = EXP_DIR / "results/input-index-v1.json"
SOURCE_SNAPSHOT = EXP_DIR / "results/source-snapshot-v1.json"
EVIDENCE_AUDIT = EXP_DIR / "results/evidence-audit-v1.json"
OPAQUE_MAP = EXP_DIR / "config/opaque-map-v1.json"
ORACLE = EXP_DIR / "evaluation/oracle-v1.json"


def load_parent() -> Any:
    spec = importlib.util.spec_from_file_location("experiment45_prepare_inputs", PARENT_BUILDER)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load frozen experiment 45 input builder")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


P45 = load_parent()


def task_id(kind: str, identity: str) -> str:
    digest = hashlib.sha256(f"experiment46-j-v1|{kind}|{identity}".encode()).hexdigest()[:16]
    return f"judgment46-{digest}"


def emit(path: Path, value: Any, check: bool) -> None:
    payload = canonical_bytes(value)
    if check:
        if not path.exists() or path.read_bytes() != payload:
            raise RuntimeError(f"generated artifact differs: {relative(path)}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def match_sources(ir: dict[str, Any], case: dict[str, Any]) -> list[dict[str, Any]]:
    return P45.match_sources(ir, P45.actual_sources(case))


def ir_path_for(case_id: str, finding_cases: set[str]) -> Path:
    root = P45.V4_FRESH if case_id in finding_cases else P45.V4_REGRESSION
    path = root / f"{case_id}.json"
    if not path.is_file():
        raise RuntimeError(f"missing frozen IR: {relative(path)}")
    return path


def call_graph(ir: dict[str, Any]) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    frames = {frame["id"]: frame for frame in ir["frames"]}
    by_name: dict[str, list[str]] = {}
    for frame in ir["frames"]:
        by_name.setdefault(frame["name"], []).append(frame["id"])
    outgoing: dict[str, list[dict[str, Any]]] = {frame_id: [] for frame_id in frames}
    incoming: dict[str, list[dict[str, Any]]] = {frame_id: [] for frame_id in frames}
    seen: set[tuple[str, str, str, str]] = set()

    for caller in ir["frames"]:
        applied_modifier_names = {
            application.get("name")
            for application in caller.get("modifier_applications", [])
            if application.get("name")
        }
        for record in caller.get("records", []):
            if record.get("kind") != "CALL":
                continue
            target_name = record.get("target")
            if isinstance(target_name, str) and (
                target_name in applied_modifier_names
                or target_name.rsplit(".", 1)[-1] in applied_modifier_names
            ):
                # The IR also emits an exact modifier_application with a
                # function_ref.  Prefer that edge over broad source-compatible
                # candidates such as every onlyOwner implementation.
                continue
            names = list(record.get("static_target_candidates", []))
            if isinstance(record.get("target"), str):
                names.append(record["target"])
            for name in dict.fromkeys(names):
                for callee_id in by_name.get(name, []):
                    if callee_id == caller["id"]:
                        continue
                    key = (caller["id"], callee_id, record.get("source_ref", ""), "call")
                    if key in seen:
                        continue
                    seen.add(key)
                    edge = {
                        "edge_kind": "call",
                        "caller_id": caller["id"],
                        "callee_id": callee_id,
                        "source_ref": record.get("source_ref"),
                        "call_kind": record.get("call_kind"),
                        "target": record.get("target"),
                        "caller_context": record.get("caller_context"),
                        "callee_visible_caller": record.get("callee_visible_caller"),
                        "bindings": copy.deepcopy(record.get("bindings", [])),
                    }
                    outgoing[caller["id"]].append(edge)
                    incoming[callee_id].append(edge)

        for application in caller.get("modifier_applications", []):
            callee_id = application.get("function_ref")
            if callee_id not in frames or callee_id == caller["id"]:
                continue
            key = (caller["id"], callee_id, application.get("source_ref", caller["source_ref"]), "modifier")
            if key in seen:
                continue
            seen.add(key)
            edge = {
                "edge_kind": "modifier_application",
                "caller_id": caller["id"],
                "callee_id": callee_id,
                "source_ref": application.get("source_ref", caller["source_ref"]),
                "call_kind": "modifier",
                "target": application.get("name"),
                "caller_context": "preserved",
                "callee_visible_caller": "same_as_current_frame",
                "bindings": copy.deepcopy(application.get("arguments", [])),
            }
            outgoing[caller["id"]].append(edge)
            incoming[callee_id].append(edge)

    for mapping in (outgoing, incoming):
        for edges in mapping.values():
            edges.sort(key=lambda edge: (
                edge.get("source_ref") or "", edge["edge_kind"], edge["caller_id"], edge["callee_id"]
            ))
    return outgoing, incoming


def shortest_path(
    start: str,
    target: str,
    graph: dict[str, list[dict[str, Any]]],
    *,
    reverse: bool = False,
    max_depth: int = 6,
) -> list[dict[str, Any]] | None:
    queue: deque[tuple[str, list[dict[str, Any]]]] = deque([(start, [])])
    visited = {start}
    while queue:
        node, path = queue.popleft()
        if len(path) >= max_depth:
            continue
        for edge in graph.get(node, []):
            next_node = edge["caller_id"] if reverse else edge["callee_id"]
            next_path = path + [edge]
            if next_node == target:
                return next_path
            if next_node not in visited:
                visited.add(next_node)
                queue.append((next_node, next_path))
    return None


def nearest_external_paths(
    frame_id: str,
    frames: dict[str, dict[str, Any]],
    incoming: dict[str, list[dict[str, Any]]],
    max_depth: int = 6,
) -> list[list[dict[str, Any]]]:
    if frames[frame_id].get("external_entry"):
        return []
    queue: deque[tuple[str, list[dict[str, Any]]]] = deque([(frame_id, [])])
    seen_depth = {frame_id: 0}
    found: list[list[dict[str, Any]]] = []
    found_depth: int | None = None
    while queue:
        node, reverse_path = queue.popleft()
        depth = len(reverse_path)
        if depth >= max_depth or (found_depth is not None and depth >= found_depth):
            continue
        for edge in incoming.get(node, []):
            caller = edge["caller_id"]
            next_reverse = reverse_path + [edge]
            next_depth = len(next_reverse)
            if frames[caller].get("external_entry") and frames[caller].get("function_kind") != "constructor":
                found_depth = next_depth if found_depth is None else found_depth
                if next_depth == found_depth:
                    found.append(list(reversed(next_reverse)))
                continue
            if next_depth < seen_depth.get(caller, max_depth + 1):
                seen_depth[caller] = next_depth
                queue.append((caller, next_reverse))
    unique: dict[tuple[tuple[str, str, str], ...], list[dict[str, Any]]] = {}
    for path in found:
        key = tuple((edge["caller_id"], edge["callee_id"], edge["edge_kind"]) for edge in path)
        unique[key] = path
    return [unique[key] for key in sorted(unique)]


def add_path(selected: set[str], edges: Iterable[dict[str, Any]]) -> None:
    for edge in edges:
        selected.add(edge["caller_id"])
        selected.add(edge["callee_id"])


def add_forward_support(
    selected: set[str],
    roots: set[str],
    frames: dict[str, dict[str, Any]],
    outgoing: dict[str, list[dict[str, Any]]],
    max_depth: int,
) -> None:
    queue: deque[tuple[str, int]] = deque((frame_id, 0) for frame_id in sorted(roots))
    visited = set(roots)
    while queue:
        frame_id, depth = queue.popleft()
        if depth >= max_depth:
            continue
        for edge in outgoing.get(frame_id, []):
            callee_id = edge["callee_id"]
            if edge["edge_kind"] == "modifier_application":
                include = True
            else:
                # Static candidates for external interface calls can name many
                # source-compatible implementations.  They are useful when
                # connecting two Oracle seeds, but are not a sound reason to
                # expand every same-contract helper as generic support.
                include = edge.get("call_kind") == "internal"
            if not include:
                continue
            selected.add(callee_id)
            if callee_id not in visited:
                visited.add(callee_id)
                queue.append((callee_id, depth + 1))


def selected_states(ir: dict[str, Any], selected: set[str]) -> list[dict[str, Any]]:
    frames = {frame["id"]: frame for frame in ir["frames"]}
    names: set[str] = set()
    for frame_id in selected:
        names.update(frames[frame_id].get("state_reads", []))
        names.update(frames[frame_id].get("state_writes", []))
    values = []
    for state in ir["states"]:
        if (
            state.get("name") in names
            or selected.intersection(state.get("reader_function_refs", []))
            or selected.intersection(state.get("writer_function_refs", []))
        ):
            values.append(copy.deepcopy(state))
    values.sort(key=lambda state: (state.get("source_ref", ""), state.get("name", ""), state.get("id", "")))
    return values


def merged_windows(values: list[dict[str, Any]]) -> dict[str, list[tuple[int, int]]]:
    raw: dict[str, list[tuple[int, int]]] = {}
    for value in values:
        source_id, start, end = parse_anchor(value["source_ref"])
        raw.setdefault(source_id, []).append((max(1, start - 1), end + 1))
    result: dict[str, list[tuple[int, int]]] = {}
    for source_id, ranges in raw.items():
        merged: list[list[int]] = []
        for start, end in sorted(ranges):
            if merged and start <= merged[-1][1] + 2:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        result[source_id] = [(start, end) for start, end in merged]
    return result


def frame_ids_for_requirements(ir: dict[str, Any], requirements: list[dict[str, Any]]) -> set[str]:
    result: set[str] = set()
    for requirement in requirements:
        if requirement["type"] == "state":
            continue
        for frame in P45.requirement_frames(ir, requirement):
            result.add(frame["id"])
    return result


def build_packet(
    opaque_id: str,
    ir: dict[str, Any],
    sources: list[dict[str, Any]],
    requirements: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    missing = [requirement["id"] for requirement in requirements if not P45.requirement_holds(ir, requirement)]
    if missing:
        raise RuntimeError(f"frozen IR no longer satisfies Oracle: {missing}")
    frames = {frame["id"]: frame for frame in ir["frames"]}
    outgoing, incoming = call_graph(ir)
    seeds = frame_ids_for_requirements(ir, requirements)
    if not seeds:
        raise RuntimeError("packet has no requirement frame seed")
    selected = set(seeds)
    connecting_paths: list[list[dict[str, Any]]] = []
    seed_values = sorted(seeds)
    for index, first in enumerate(seed_values):
        for second in seed_values[index + 1:]:
            paths = [
                shortest_path(first, second, outgoing),
                shortest_path(second, first, outgoing),
            ]
            paths = [path for path in paths if path]
            if paths:
                path = min(paths, key=lambda value: (len(value), json.dumps(value, sort_keys=True)))
                connecting_paths.append(path)
                add_path(selected, path)

    paired_modifier_seeds = {
        seed_id
        for seed_id in seeds
        if frames[seed_id].get("function_kind") == "modifier"
        and any(
            edge["edge_kind"] == "modifier_application" and edge["caller_id"] in seeds
            for edge in incoming.get(seed_id, [])
        )
    }
    external_seed_ids = {frame_id for frame_id in seeds if frames[frame_id].get("external_entry")}
    entry_paths: list[list[dict[str, Any]]] = []
    for frame_id in sorted(seeds):
        # A comparator/application seed already supplies the concrete external
        # boundary for this modifier.  Traversing every other use of a common
        # onlyOwner/auth modifier would turn focused judgment back into a
        # project-wide discovery task.
        if frame_id in paired_modifier_seeds:
            continue
        reachable_from_seed_entry = not frames[frame_id].get("external_entry") and any(
            shortest_path(external_id, frame_id, outgoing) is not None
            for external_id in external_seed_ids
        )
        effectful_seed = bool(frames[frame_id].get("state_writes")) or any(
            record.get("kind") in {"WRITE", "EFFECT"}
            for record in frames[frame_id].get("records", [])
        )
        if reachable_from_seed_entry and not effectful_seed:
            # The seed-to-seed connecting path already supplies a concrete
            # public boundary.  Do not import every unrelated use of a shared
            # guard/helper (for example every onlyOwner application).
            continue
        if external_seed_ids and not reachable_from_seed_entry and not effectful_seed:
            # A non-effectful comparator guard is complete in itself.  Its
            # many application sites are not part of the vulnerable path.
            continue
        for path in nearest_external_paths(frame_id, frames, incoming):
            if path and path[0]["caller_id"] in external_seed_ids:
                continue
            entry_paths.append(path)
            add_path(selected, path)

    add_forward_support(selected, seeds, frames, outgoing, 2)
    external_roots = {frame_id for frame_id in selected if frames[frame_id].get("external_entry")}
    add_forward_support(selected, external_roots, frames, outgoing, 1)

    # Include modifier implementations for all currently selected frames.
    changed = True
    while changed:
        changed = False
        for frame_id in list(selected):
            for application in frames[frame_id].get("modifier_applications", []):
                modifier_id = application.get("function_ref")
                if modifier_id in frames and modifier_id not in selected:
                    selected.add(modifier_id)
                    changed = True

    # If the relation seed is itself a modifier, include its externally reachable applications.
    for seed_id in sorted(seeds):
        if frames[seed_id].get("function_kind") != "modifier":
            continue
        if seed_id in paired_modifier_seeds:
            continue
        for edge in incoming.get(seed_id, []):
            if edge["edge_kind"] != "modifier_application":
                continue
            selected.add(edge["caller_id"])
            for path in nearest_external_paths(edge["caller_id"], frames, incoming):
                entry_paths.append(path)
                add_path(selected, path)

    state_values = selected_states(ir, selected)
    frame_values = [copy.deepcopy(frames[frame_id]) for frame_id in selected]
    frame_values.sort(key=lambda frame: (frame["source_ref"], frame["name"], frame["id"]))
    edges = [
        copy.deepcopy(edge)
        for caller_id in selected
        for edge in outgoing.get(caller_id, [])
        if edge["callee_id"] in selected
    ]
    edges.sort(key=lambda edge: (
        edge.get("source_ref") or "", edge["edge_kind"], edge["caller_id"], edge["callee_id"]
    ))
    source_by_id = {source["source_id"]: source for source in sources}
    ranges = merged_windows(frame_values + state_values)
    windows = [
        P45.source_window(source_by_id[source_id], start, end)
        for source_id, source_ranges in sorted(ranges.items())
        for start, end in source_ranges
    ]
    packet = {
        "schema_version": "authorization-judgment-packet-v3",
        "task_id": opaque_id,
        "task": "Determine whether the supplied relation supports an authorization vulnerability, a legitimate authorization boundary, or remains insufficient.",
        "sources": [
            {
                "id": source["source_id"],
                "display_path": P45.display_path(source["registry_path"]),
                "sha256": source["sha256"],
                "line_count": source["line_count"],
            }
            for source in sources
        ],
        "relation": {
            "frames": frame_values,
            "call_edges": edges,
            "states": state_values,
        },
        "source_windows": windows,
        "evidence_note": "All content is source-derived. The focused selection does not imply that a vulnerability exists. No finding name, expected authorization policy, report, fixed code, classification, or evaluator conclusion is supplied.",
    }

    covered_ranges: dict[str, list[tuple[int, int]]] = {}
    for window in windows:
        covered_ranges.setdefault(window["source_id"], []).append((window["start"], window["end"]))
    uncovered = []
    for frame in frame_values:
        source_id, start, end = parse_anchor(frame["source_ref"])
        if not any(left <= start and right >= end for left, right in covered_ranges.get(source_id, [])):
            uncovered.append(frame["id"])
    leaked_claims = [
        requirement["id"]
        for requirement in requirements
        if requirement.get("claim") and requirement["claim"] in json.dumps(packet, ensure_ascii=False)
    ]
    audit = {
        "required_frame_ids": sorted(seeds),
        "selected_frame_ids": sorted(selected),
        "required_frames_covered": seeds <= selected,
        "requirements_satisfied": len(requirements),
        "connecting_path_count": len(connecting_paths),
        "external_entry_path_count": len(entry_paths),
        "external_entry_frame_count": sum(bool(frames[frame_id].get("external_entry")) for frame_id in selected),
        "call_edge_count": len(edges),
        "state_count": len(state_values),
        "source_window_count": len(windows),
        "uncovered_frame_source_windows": uncovered,
        "oracle_claim_leaks": leaked_claims,
        "pass": seeds <= selected and not uncovered and not leaked_claims,
    }
    return packet, audit


def case_description(case: dict[str, Any]) -> dict[str, Any]:
    path = REPO_ROOT / case["directory"] / "description/case.json"
    value = load_json(path)
    judge = value.get("evaluation_reference", {}).get("judge", [])
    return {
        "path": relative(path),
        "sha256": sha256_file(path),
        "title": value.get("title", ""),
        "target_description": judge[0].get("description", "") if judge else "",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    selection = load_json(SELECTION)
    parent = selection["parent"]
    if sha256_file(REPO_ROOT / parent["path"]) != parent["sha256"]:
        raise RuntimeError("parent selection changed")
    manifest = load_json(DATASET_MANIFEST)
    if manifest.get("registry_version") != 203:
        raise RuntimeError("experiment 46 is bound to dataset registry v203")
    cases = P45.case_map(manifest)
    finding_cases = set(selection["findings"])
    missing_cases = sorted(finding_cases - set(cases))
    if missing_cases:
        raise RuntimeError(f"finding cases missing from test dataset: {missing_cases}")

    finding_oracle = {item["case_id"]: item for item in P45.compose_fresh_oracle()}
    if set(finding_oracle) != finding_cases:
        raise RuntimeError("finding selection differs from frozen composed Oracle")
    control_oracle = {
        item.get("control_id", item.get("id")): item
        for item in P45.compose_control_oracle()
    }
    if set(control_oracle) != set(selection["legal_controls"]):
        raise RuntimeError("control selection differs from frozen composed Oracle")

    rows: list[dict[str, Any]] = []
    audits: list[dict[str, Any]] = []
    targets: list[dict[str, Any]] = []
    opaque_map: dict[str, str] = {}
    source_cases: set[str] = set()

    work: list[tuple[str, str, str, dict[str, Any]]] = []
    for case_id in selection["findings"]:
        work.append(("finding", case_id, case_id, finding_oracle[case_id]))
    for control_id in selection["legal_controls"]:
        item = control_oracle[control_id]
        work.append(("legal_control", control_id, item["case_id"], item))

    for kind, identity, case_id, oracle_item in work:
        if case_id not in cases:
            raise RuntimeError(f"control case missing from test dataset: {case_id}")
        opaque_id = task_id(kind, identity)
        opaque_map[f"{kind}:{identity}"] = opaque_id
        ir_path = ir_path_for(case_id, finding_cases)
        ir = load_json(ir_path)
        sources = match_sources(ir, cases[case_id])
        packet, audit = build_packet(opaque_id, ir, sources, oracle_item["requirements"])
        output = INPUT_ROOT / f"{opaque_id}.json"
        emit(output, packet, args.check)
        row = {
            "task_id": opaque_id,
            "task_kind": kind,
            "case_id": case_id,
            "control_id": identity if kind == "legal_control" else None,
            "input": {
                "path": relative(output),
                "sha256": sha256_file(output) if args.check else sha256_bytes(canonical_bytes(packet)),
                "bytes": len(canonical_bytes(packet)),
            },
            "ir": {"path": relative(ir_path), "sha256": sha256_file(ir_path)},
        }
        rows.append(row)
        audits.append({"task_id": opaque_id, "task_kind": kind, "case_id": case_id, **audit})
        description = case_description(cases[case_id]) if kind == "finding" else None
        targets.append({
            "task_id": opaque_id,
            "task_kind": kind,
            "case_id": case_id,
            "control_id": identity if kind == "legal_control" else None,
            "expected_verdict": "vulnerability_supported" if kind == "finding" else "no_vulnerability_supported",
            "requirements": copy.deepcopy(oracle_item["requirements"]),
            "target_title": description["title"] if description else "legitimate relation control",
            "target_description": description["target_description"] if description else "The selected relation is a source-confirmable authorization boundary and is not a project-level clean label.",
            "evaluation_source": description,
        })
        source_cases.add(case_id)

    if len(rows) != 24 or len({row["task_id"] for row in rows}) != 24:
        raise RuntimeError("J-only cohort must contain 24 unique tasks")
    failed = [item["task_id"] for item in audits if not item["pass"]]
    if failed:
        raise RuntimeError(f"evidence audit failed: {failed}")

    source_snapshot = {
        "schema_version": "j-only-source-snapshot-v1",
        "dataset_manifest": {
            "path": relative(DATASET_MANIFEST),
            "registry_version": manifest["registry_version"],
            "sha256": sha256_file(DATASET_MANIFEST),
        },
        "cases": [
            {
                "case_id": case_id,
                "source_files": [
                    {
                        "path": source["registry_path"],
                        "sha256": source["sha256"],
                        "line_count": source["line_count"],
                        "target_scope": source["target_scope"],
                    }
                    for source in P45.actual_sources(cases[case_id])
                ],
            }
            for case_id in sorted(source_cases)
        ],
    }
    emit(SOURCE_SNAPSHOT, source_snapshot, args.check)
    evidence_audit = {
        "schema_version": "j-only-evidence-audit-v1",
        "model_calls": 0,
        "tasks": audits,
        "summary": {
            "tasks": len(audits),
            "findings": sum(item["task_kind"] == "finding" for item in audits),
            "legal_controls": sum(item["task_kind"] == "legal_control" for item in audits),
            "passed": sum(item["pass"] for item in audits),
            "required_frames": sum(len(item["required_frame_ids"]) for item in audits),
            "selected_frames": sum(len(item["selected_frame_ids"]) for item in audits),
            "external_entry_paths": sum(item["external_entry_path_count"] for item in audits),
            "source_windows": sum(item["source_window_count"] for item in audits),
        },
        "claim_boundary": "This zero-model audit proves deterministic requirement, frame, path and source-window coverage. It does not prove that the frozen Oracle itself encodes every semantic premise needed for a human or model judgment.",
    }
    emit(EVIDENCE_AUDIT, evidence_audit, args.check)
    oracle = {
        "schema_version": "j-only-evaluation-oracle-v1",
        "model_visible": False,
        "selection": {"path": relative(SELECTION), "sha256": sha256_file(SELECTION)},
        "targets": targets,
    }
    emit(ORACLE, oracle, args.check)
    map_value = {
        "schema_version": "j-only-opaque-map-v1",
        "model_visible": False,
        "tasks": opaque_map,
    }
    emit(OPAQUE_MAP, map_value, args.check)
    index = {
        "schema_version": "j-only-input-index-v1",
        "model_calls": 0,
        "selection": {"path": relative(SELECTION), "sha256": sha256_file(SELECTION)},
        "source_snapshot": {
            "path": relative(SOURCE_SNAPSHOT),
            "sha256": sha256_file(SOURCE_SNAPSHOT) if args.check else sha256_bytes(canonical_bytes(source_snapshot)),
        },
        "evidence_audit": {
            "path": relative(EVIDENCE_AUDIT),
            "sha256": sha256_file(EVIDENCE_AUDIT) if args.check else sha256_bytes(canonical_bytes(evidence_audit)),
        },
        "tasks": rows,
        "summary": {
            "tasks": len(rows),
            "findings": sum(row["task_kind"] == "finding" for row in rows),
            "legal_controls": sum(row["task_kind"] == "legal_control" for row in rows),
            "input_bytes": sum(row["input"]["bytes"] for row in rows),
        },
    }
    emit(INPUT_INDEX, index, args.check)
    print(json.dumps({**index["summary"], **evidence_audit["summary"]}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

