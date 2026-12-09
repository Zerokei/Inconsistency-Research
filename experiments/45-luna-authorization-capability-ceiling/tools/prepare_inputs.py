#!/usr/bin/env python3
"""Prepare opaque, label-free inputs for experiment 45 without model calls."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = Path(__file__).resolve().parents[1]
SELECTION = EXP_DIR / "config/selection-v1.json"
DATASET_MANIFEST = REPO_ROOT / "datasets/manifest.json"

V4_FRESH = REPO_ROOT / "experiments/44-authorization-ir-v4-storage-alias-guards/results/ir-v4-fresh-validation-v2"
V4_REGRESSION = REPO_ROOT / "experiments/44-authorization-ir-v4-storage-alias-guards/results/ir-v4-regression-v1"
FRESH_ORACLE_V1 = REPO_ROOT / "experiments/44-authorization-ir-v4-storage-alias-guards/evaluation/fresh-validation-oracle-v1.json"
FRESH_ORACLE_V2 = REPO_ROOT / "experiments/44-authorization-ir-v4-storage-alias-guards/evaluation/fresh-validation-oracle-v2.json"
CONTROL_ORACLE = REPO_ROOT / "experiments/44-authorization-ir-v4-storage-alias-guards/evaluation/oracle-v1.json"

PROJECT_ROOT = EXP_DIR / "inputs/projects-v1"
JUDGMENT_ROOT = EXP_DIR / "inputs/judgment-v1"
OPAQUE_MAP = EXP_DIR / "config/opaque-map-v1.json"
INPUT_INDEX = EXP_DIR / "results/input-index-v1.json"
SOURCE_SNAPSHOT = EXP_DIR / "results/source-snapshot-v1.json"


def canonical(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected object: {path}")
    return value


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def relative(path: Path) -> str:
    return str(path.resolve().relative_to(REPO_ROOT.resolve()))


def emit(path: Path, content: bytes, check: bool) -> None:
    if check:
        if not path.exists() or path.read_bytes() != content:
            raise RuntimeError(f"generated artifact differs: {relative(path)}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def opaque(kind: str, identity: str) -> str:
    digest = hashlib.sha256(f"experiment45-v1|{kind}|{identity}".encode()).hexdigest()[:16]
    prefix = "project45" if kind == "project" else "judgment45"
    return f"{prefix}-{digest}"


def case_map(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    values = {
        item["case_id"]: item
        for item in manifest["cases"]
        if str(item.get("directory", "")).startswith("datasets/test_cases/")
    }
    return values


def actual_sources(case: dict[str, Any]) -> list[dict[str, Any]]:
    result = []
    for item in case.get("source_files", []):
        path = REPO_ROOT / item["path"]
        content = path.read_bytes()
        digest = sha256_bytes(content)
        if digest != item["sha256"]:
            raise RuntimeError(f"source hash changed: {item['path']}")
        result.append({
            "path": path,
            "registry_path": item["path"],
            "sha256": digest,
            "line_count": item["line_count"],
            "target_scope": item.get("target_scope"),
        })
    if not result:
        raise RuntimeError(f"case has no registered source: {case['case_id']}")
    return result


def match_sources(ir: dict[str, Any], sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    available: dict[str, list[dict[str, Any]]] = {}
    for source in sources:
        available.setdefault(source["sha256"], []).append(source)
    matched = []
    for item in ir["sources"]:
        options = available.get(item["sha256"], [])
        if not options:
            raise RuntimeError(f"IR source not registered: {item['sha256']}")
        source = options.pop(0)
        if source["line_count"] != item["line_count"]:
            raise RuntimeError("IR and registry source line counts differ")
        matched.append({**source, "source_id": item["id"], "ir_source_id": item["source_id"]})
    if len(matched) != len(sources):
        missing = sorted(source["registry_path"] for source in sources if source not in matched)
        raise RuntimeError(f"IR omits registered source files: {missing}")
    return matched


def display_path(registry_path: str) -> str:
    marker = "/buggy/"
    if marker not in registry_path:
        return Path(registry_path).name
    return registry_path.split(marker, 1)[1]


def sanitize_ir(ir: dict[str, Any]) -> dict[str, Any]:
    value = copy.deepcopy(ir)
    value["provenance"] = {
        "input_policy": "registered buggy Solidity transformed deterministically; no labels, reports or vulnerability conclusions"
    }
    return value


def compose_fresh_oracle() -> list[dict[str, Any]]:
    parent = load(FRESH_ORACLE_V1)
    delta = load(FRESH_ORACLE_V2)
    if sha256_file(FRESH_ORACLE_V1) != delta["parent"]["sha256"]:
        raise RuntimeError("fresh Oracle parent hash changed")
    findings = copy.deepcopy(parent["findings"])
    remove = delta["replacement"]["remove"]
    positions = [index for index, item in enumerate(findings) if item["case_id"] == remove]
    if len(positions) != 1:
        raise RuntimeError("fresh Oracle replacement is not unique")
    findings[positions[0]] = copy.deepcopy(delta["replacement"]["add"])
    return findings


def compose_control_oracle() -> list[dict[str, Any]]:
    metadata = load(CONTROL_ORACLE)
    parent_item = metadata["validation_parent"]
    parent_path = REPO_ROOT / parent_item["path"]
    if sha256_file(parent_path) != parent_item["sha256"]:
        raise RuntimeError("control Oracle parent hash changed")
    controls = copy.deepcopy(load(parent_path)["legal_controls"])
    requirements = {
        requirement["id"]: requirement
        for item in controls
        for requirement in item["requirements"]
    }
    for correction in metadata["corrections"]:
        requirement = requirements.get(correction["requirement_id"])
        if requirement is None:
            continue
        container, field = correction["field"].split(".", 1)
        if requirement[container][field] != correction["old"]:
            raise RuntimeError("control Oracle correction old value differs")
        requirement[container][field] = correction["new"]
    return controls


def compose_regression_oracle() -> list[dict[str, Any]]:
    metadata = load(CONTROL_ORACLE)
    parents = []
    for key in ("development_parent", "validation_parent"):
        item = metadata[key]
        path = REPO_ROOT / item["path"]
        if sha256_file(path) != item["sha256"]:
            raise RuntimeError(f"regression Oracle parent changed: {item['path']}")
        parents.append(load(path))
    development, validation = parents
    findings = copy.deepcopy(development["cases"] + validation["findings"])
    requirements = {
        requirement["id"]: requirement
        for item in findings
        for requirement in item["requirements"]
    }
    for correction in metadata["corrections"]:
        requirement = requirements.get(correction["requirement_id"])
        if requirement is None:
            continue
        container, field = correction["field"].split(".", 1)
        if requirement[container][field] != correction["old"]:
            raise RuntimeError("regression Oracle correction old value differs")
        requirement[container][field] = correction["new"]
    return findings


def match_value(actual: Any, key: str, expected: Any) -> bool:
    if key.endswith("_contains"):
        if isinstance(actual, str):
            expected_text = str(expected)
            return expected_text in actual or "".join(expected_text.split()) in "".join(actual.split())
        if isinstance(actual, list):
            return expected in actual
        return False
    if key.endswith("_all"):
        return isinstance(actual, list) and set(expected) <= set(actual)
    if key.endswith("_any"):
        return isinstance(actual, list) and bool(set(expected) & set(actual))
    if key.endswith("_prefix"):
        return isinstance(actual, str) and actual.startswith(str(expected))
    return actual == expected


def matches(value: dict[str, Any], matcher: dict[str, Any]) -> bool:
    for key, expected in matcher.items():
        field = key
        for suffix in ("_contains", "_all", "_any", "_prefix"):
            if field.endswith(suffix):
                field = field.removesuffix(suffix)
                break
        if not match_value(value.get(field), key, expected):
            return False
    return True


def requirement_frames(ir: dict[str, Any], requirement: dict[str, Any]) -> list[dict[str, Any]]:
    frame_match = requirement.get("frame_match")
    if frame_match is None and "frame" in requirement:
        frame_match = {"name": requirement["frame"]}
    if frame_match is None:
        frame_match = {}
    frames = [frame for frame in ir["frames"] if matches(frame, frame_match)]
    if not frames:
        raise RuntimeError("Oracle requirement has no matching frame in prepared IR")
    return frames


def requirement_holds(ir: dict[str, Any], requirement: dict[str, Any]) -> bool:
    kind = requirement["type"]
    if kind == "state":
        return any(matches(state, requirement["match"]) for state in ir["states"])
    if kind in {"global_record", "global_absence_record"}:
        values = [
            record
            for frame in ir["frames"]
            if not requirement.get("frame_contract") or frame["contract"] == requirement["frame_contract"]
            for record in frame["records"]
            if matches(record, requirement["match"])
        ]
        return bool(values) if kind == "global_record" else not values
    frames = requirement_frames(ir, requirement)
    if kind == "frame":
        return bool(frames)
    if kind in {"record", "absence_record"}:
        values = [record for frame in frames for record in frame["records"] if matches(record, requirement["match"])]
        return bool(values) if kind == "record" else not values
    if kind == "binding":
        return any(
            matches(binding, requirement["binding"])
            for frame in frames
            for record in frame["records"]
            if matches(record, requirement["call"])
            for binding in record.get("bindings", [])
        )
    if kind in {"modifier", "absence_modifier"}:
        values = [
            modifier
            for frame in frames
            for modifier in frame["modifier_applications"]
            if matches(modifier, requirement["match"])
        ]
        return bool(values) if kind == "modifier" else not values
    raise ValueError(f"unsupported requirement type: {kind}")


SOURCE_REF = re.compile(r"^(S[1-9][0-9]*):L([1-9][0-9]*)(?:-L([1-9][0-9]*))?$")


def parse_ref(value: str) -> tuple[str, int, int]:
    match = SOURCE_REF.fullmatch(value)
    if not match:
        raise ValueError(f"invalid source ref: {value}")
    start = int(match.group(2))
    return match.group(1), start, int(match.group(3) or start)


def source_window(source: dict[str, Any], start: int, end: int) -> dict[str, Any]:
    lines = source["path"].read_text(encoding="utf-8").splitlines()
    start = max(1, start)
    end = min(len(lines), end)
    return {
        "source_id": source["source_id"],
        "display_path": display_path(source["registry_path"]),
        "start": start,
        "end": end,
        "lines": [
            {"line": number, "text": lines[number - 1]}
            for number in range(start, end + 1)
        ],
    }


def build_judgment_packet(
    task_id: str,
    ir: dict[str, Any],
    sources: list[dict[str, Any]],
    requirements: list[dict[str, Any]],
) -> dict[str, Any]:
    incomplete = [
        requirement["id"]
        for requirement in requirements
        if not requirement_holds(ir, requirement)
    ]
    if incomplete:
        raise RuntimeError(f"judgment source does not satisfy frozen requirements: {incomplete}")
    frames_by_id: dict[str, dict[str, Any]] = {}
    state_matches: list[dict[str, Any]] = []
    for requirement in requirements:
        kind = requirement["type"]
        if kind == "state":
            state_matches.extend(state for state in ir["states"] if matches(state, requirement["match"]))
            continue
        for frame in requirement_frames(ir, requirement):
            frames_by_id[frame["id"]] = frame
    if not frames_by_id and not state_matches:
        raise RuntimeError("judgment packet would be empty")

    source_by_id = {source["source_id"]: source for source in sources}
    ranges: dict[str, tuple[int, int]] = {}
    for frame in frames_by_id.values():
        source_id, start, end = parse_ref(frame["source_ref"])
        previous = ranges.get(source_id)
        ranges[source_id] = (start, end) if previous is None else (min(previous[0], start), max(previous[1], end))
    for state in state_matches:
        source_id, start, end = parse_ref(state["source_ref"])
        start, end = max(1, start - 3), end + 3
        previous = ranges.get(source_id)
        ranges[source_id] = (start, end) if previous is None else (min(previous[0], start), max(previous[1], end))

    return {
        "schema_version": "authorization-judgment-packet-v1",
        "task_id": task_id,
        "task": "Determine whether the supplied relation supports an authorization vulnerability, a legitimate authorization boundary, or remains insufficient.",
        "sources": [
            {
                "id": source["source_id"],
                "display_path": display_path(source["registry_path"]),
                "sha256": source["sha256"],
                "line_count": source["line_count"],
            }
            for source in sources
        ],
        "frames": sorted(frames_by_id.values(), key=lambda frame: (frame["source_ref"], frame["name"], frame["id"])),
        "states": sorted(state_matches, key=lambda state: (state.get("source_ref", ""), json.dumps(state, sort_keys=True))),
        "source_windows": [
            source_window(source_by_id[source_id], start, end)
            for source_id, (start, end) in sorted(ranges.items())
        ],
        "evidence_note": "Frames are source-derived facts. Selection does not imply that a vulnerability exists. No expected authorization policy or finding conclusion is supplied.",
    }


def ir_for_project(case_id: str, validation: set[str]) -> Path:
    root = V4_FRESH if case_id in validation else V4_REGRESSION
    path = root / f"{case_id}.json"
    if not path.exists():
        raise RuntimeError(f"missing v4 IR: {relative(path)}")
    return path


def ir_for_control(case_id: str) -> Path:
    v4 = V4_REGRESSION / f"{case_id}.json"
    if v4.exists():
        return v4
    raise RuntimeError(f"missing v4 control IR: {relative(v4)}")


def prepare_project(
    case_id: str,
    case: dict[str, Any],
    ir_path: Path,
    project_id: str,
    check: bool,
) -> dict[str, Any]:
    ir = load(ir_path)
    sources = match_sources(ir, actual_sources(case))
    root = PROJECT_ROOT / project_id
    source_rows = []
    for source in sources:
        output = root / "sources" / f"{source['source_id']}.sol"
        content = source["path"].read_bytes()
        emit(output, content, check)
        source_rows.append({
            "id": source["source_id"],
            "display_path": display_path(source["registry_path"]),
            "sha256": source["sha256"],
            "line_count": source["line_count"],
            "input_path": relative(output),
            "target_scope": source["target_scope"],
        })
    sanitized = sanitize_ir(ir)
    ir_output = root / "ir" / "authorization-ir-v4.json"
    emit(ir_output, canonical(sanitized), check)
    source_map = {
        "schema_version": "authorization-capability-source-map-v1",
        "project_id": project_id,
        "sources": source_rows,
    }
    emit(root / "source-map.json", canonical(source_map), check)
    project_md = [
        "# Solidity project\n",
        "\n",
        "This isolated workspace contains every registered buggy Solidity source for one project. It contains no Ground Truth, report, fixed version, classification, or target function.\n",
        "\n",
        "## Sources\n",
        "\n",
    ]
    project_md.extend(
        f"- `{row['id']}.sol` — `{row['display_path']}` ({row['line_count']} lines)\n"
        for row in source_rows
    )
    emit(root / "PROJECT.md", "".join(project_md).encode("utf-8"), check)
    return {
        "project_id": project_id,
        "case_id": case_id,
        "ir_source": {"path": relative(ir_path), "sha256": sha256_file(ir_path)},
        "prepared_ir": {"path": relative(ir_output), "sha256": sha256_file(ir_output) if check else sha256_bytes(canonical(sanitized))},
        "sources": source_rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    selection = load(SELECTION)
    manifest = load(DATASET_MANIFEST)
    if manifest.get("registry_version") != 203:
        raise RuntimeError("experiment 45 is bound to dataset registry v203")
    cases = case_map(manifest)
    validation = set(selection["validation_findings"])
    development = {item["case_id"] for item in selection["development"]}
    project_cases = sorted(validation | development)
    missing = sorted(set(project_cases) - set(cases))
    if missing:
        raise RuntimeError(f"selected cases missing from test dataset: {missing}")

    project_map = {case_id: opaque("project", case_id) for case_id in project_cases}
    project_rows = [
        prepare_project(
            case_id,
            cases[case_id],
            ir_for_project(case_id, validation),
            project_map[case_id],
            args.check,
        )
        for case_id in project_cases
    ]

    findings = compose_fresh_oracle()
    finding_by_case = {item["case_id"]: item for item in findings}
    if set(finding_by_case) != validation:
        raise RuntimeError("selection and composed finding Oracle differ")

    control_by_id = {
        item.get("control_id", item.get("id")): item
        for item in compose_control_oracle()
    }
    selected_controls = set(selection["judgment_legal_controls"])
    if selected_controls != set(control_by_id):
        raise RuntimeError("selection and legal-control Oracle differ")

    judgment_rows = []
    judgment_map: dict[str, str] = {}
    regression_by_case = {item["case_id"]: item for item in compose_regression_oracle()}
    for case_id in sorted(development):
        if case_id not in regression_by_case:
            raise RuntimeError(f"development case missing from regression Oracle: {case_id}")
        identity = f"development:{case_id}"
        task_id = opaque("judgment", identity)
        judgment_map[identity] = task_id
        ir_path = V4_REGRESSION / f"{case_id}.json"
        ir = load(ir_path)
        sources = match_sources(ir, actual_sources(cases[case_id]))
        packet = build_judgment_packet(task_id, ir, sources, regression_by_case[case_id]["requirements"])
        output = JUDGMENT_ROOT / f"{task_id}.json"
        emit(output, canonical(packet), args.check)
        judgment_rows.append({
            "task_id": task_id,
            "task_kind": "development_finding",
            "case_id": case_id,
            "input": {"path": relative(output), "sha256": sha256_file(output) if args.check else sha256_bytes(canonical(packet))},
        })

    for case_id in sorted(validation):
        identity = f"finding:{case_id}"
        task_id = opaque("judgment", identity)
        judgment_map[identity] = task_id
        ir_path = V4_FRESH / f"{case_id}.json"
        ir = load(ir_path)
        sources = match_sources(ir, actual_sources(cases[case_id]))
        packet = build_judgment_packet(task_id, ir, sources, finding_by_case[case_id]["requirements"])
        output = JUDGMENT_ROOT / f"{task_id}.json"
        emit(output, canonical(packet), args.check)
        judgment_rows.append({
            "task_id": task_id,
            "task_kind": "finding",
            "case_id": case_id,
            "input": {"path": relative(output), "sha256": sha256_file(output) if args.check else sha256_bytes(canonical(packet))},
        })

    for control_id in sorted(selected_controls):
        item = control_by_id[control_id]
        case_id = item["case_id"]
        identity = f"control:{control_id}"
        task_id = opaque("judgment", identity)
        judgment_map[identity] = task_id
        ir_path = ir_for_control(case_id)
        ir = load(ir_path)
        sources = match_sources(ir, actual_sources(cases[case_id]))
        packet = build_judgment_packet(task_id, ir, sources, item["requirements"])
        output = JUDGMENT_ROOT / f"{task_id}.json"
        emit(output, canonical(packet), args.check)
        judgment_rows.append({
            "task_id": task_id,
            "task_kind": "legal_control",
            "control_id": control_id,
            "case_id": case_id,
            "input": {"path": relative(output), "sha256": sha256_file(output) if args.check else sha256_bytes(canonical(packet))},
        })

    opaque_map = {
        "schema_version": "luna-authorization-capability-opaque-map-v1",
        "model_visible": False,
        "projects": project_map,
        "judgment_tasks": judgment_map,
    }
    emit(OPAQUE_MAP, canonical(opaque_map), args.check)

    unique_source_cases = sorted(set(project_cases) | {row["case_id"] for row in judgment_rows})
    source_snapshot = {
        "schema_version": "luna-authorization-capability-source-snapshot-v1",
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
                    for source in actual_sources(cases[case_id])
                ],
            }
            for case_id in unique_source_cases
        ],
    }
    emit(SOURCE_SNAPSHOT, canonical(source_snapshot), args.check)

    input_index = {
        "schema_version": "luna-authorization-capability-input-index-v1",
        "model_calls": 0,
        "selection": {"path": relative(SELECTION), "sha256": sha256_file(SELECTION)},
        "source_snapshot": {"path": relative(SOURCE_SNAPSHOT), "sha256": sha256_file(SOURCE_SNAPSHOT) if args.check else sha256_bytes(canonical(source_snapshot))},
        "projects": project_rows,
        "judgment_tasks": judgment_rows,
        "summary": {
            "development_projects": len(development),
            "validation_projects": len(validation),
            "project_packages": len(project_rows),
            "judgment_findings": sum(row["task_kind"] == "finding" for row in judgment_rows),
            "judgment_development": sum(row["task_kind"] == "development_finding" for row in judgment_rows),
            "judgment_legal_controls": sum(row["task_kind"] == "legal_control" for row in judgment_rows),
        },
    }
    emit(INPUT_INDEX, canonical(input_index), args.check)
    print(json.dumps(input_index["summary"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

