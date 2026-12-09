#!/usr/bin/env python3
"""Measure the registered buggy-source footprint behind experiment 31 tasks."""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
EXP = ROOT / "experiments/31-atomic-authorization-relations"
MANIFEST = ROOT / "datasets/manifest.json"
FREEZE = ROOT / "experiments/23-static-screening-feasibility/config/feasibility-freeze-v1.json"
INDEX = EXP / "results/index-v2.json"
OUTPUT = EXP / "results/project-size-v1.json"


SAMPLES = {
    "sample-002": "benddao-h7",
    "sample-041": "dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report",
    "sample-054": "holograph-m1",
    "sample-30": "mimo-h4",
}


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def physical_lines(text: str) -> int:
    if not text:
        return 0
    return text.count("\n") + (0 if text.endswith("\n") else 1)


def strip_comments(text: str) -> str:
    """Remove Solidity comments while preserving strings and line structure."""
    output: list[str] = []
    index = 0
    state = "code"
    quote = ""
    while index < len(text):
        char = text[index]
        nxt = text[index + 1] if index + 1 < len(text) else ""
        if state == "line_comment":
            if char == "\n":
                output.append(char)
                state = "code"
            else:
                output.append(" ")
            index += 1
            continue
        if state == "block_comment":
            if char == "*" and nxt == "/":
                output.extend((" ", " "))
                index += 2
                state = "code"
            else:
                output.append("\n" if char == "\n" else " ")
                index += 1
            continue
        if state == "string":
            output.append(char)
            if char == "\\" and index + 1 < len(text):
                output.append(text[index + 1])
                index += 2
                continue
            if char == quote:
                state = "code"
            index += 1
            continue
        if char == "/" and nxt == "/":
            output.extend((" ", " "))
            index += 2
            state = "line_comment"
        elif char == "/" and nxt == "*":
            output.extend((" ", " "))
            index += 2
            state = "block_comment"
        elif char in {'"', "'"}:
            output.append(char)
            quote = char
            state = "string"
            index += 1
        else:
            output.append(char)
            index += 1
    return "".join(output)


def source_metrics(paths: list[Path]) -> dict[str, Any]:
    declarations: list[tuple[str, str]] = []
    declaration_occurrences = Counter()
    callable_count = 0
    total_bytes = 0
    lines = 0
    nonblank = 0
    code_lines = 0
    file_rows = []
    type_pattern = re.compile(r"\b(?:(?:abstract)\s+)?(contract|interface|library)\s+([A-Za-z_]\w*)")
    callable_pattern = re.compile(
        r"\b(?:function\s+[A-Za-z_]\w*|constructor\s*\(|modifier\s+[A-Za-z_]\w*|fallback\s*\(|receive\s*\()"
    )
    for path in paths:
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        clean = strip_comments(text)
        file_lines = physical_lines(text)
        file_nonblank = sum(bool(line.strip()) for line in text.splitlines())
        file_code = sum(bool(line.strip()) for line in clean.splitlines())
        found = type_pattern.findall(clean)
        declarations.extend(found)
        declaration_occurrences.update(kind for kind, _ in found)
        file_callables = len(callable_pattern.findall(clean))
        callable_count += file_callables
        total_bytes += len(raw)
        lines += file_lines
        nonblank += file_nonblank
        code_lines += file_code
        file_rows.append(
            {
                "path": path.relative_to(ROOT).as_posix(),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "bytes": len(raw),
                "physical_lines": file_lines,
                "nonblank_lines": file_nonblank,
                "code_lines_without_comments": file_code,
                "type_declarations": len(found),
                "callable_declarations": file_callables,
            }
        )
    unique = sorted(set(declarations))
    unique_counts = Counter(kind for kind, _ in unique)
    return {
        "physical_source_files": len(paths),
        "source_bytes": total_bytes,
        "physical_lines": lines,
        "nonblank_lines": nonblank,
        "code_lines_without_comments": code_lines,
        "type_declaration_occurrences": len(declarations),
        "unique_named_types": len(unique),
        "unique_named_types_by_kind": {
            "contracts": unique_counts["contract"],
            "interfaces": unique_counts["interface"],
            "libraries": unique_counts["library"],
        },
        "callable_declaration_occurrences": callable_count,
        "files": file_rows,
    }


def main() -> int:
    manifest = load(MANIFEST)
    freeze = load(FREEZE)
    index = load(INDEX)
    cases = {row["case_id"]: row for row in manifest["cases"]}
    catalogs = {row["sample_id"]: row["catalog"] for row in freeze["samples"]}
    task_rows = {row["sample_id"]: row for row in index["projects"]}
    rows = []
    for sample_id, case_id in SAMPLES.items():
        case = cases[case_id]
        registered_paths = [ROOT / item["path"] for item in case["source_files"]]
        for item, path in zip(case["source_files"], registered_paths, strict=True):
            if sha256(path) != item["sha256"]:
                raise RuntimeError(f"source binding changed: {item['path']}")
        footprint = source_metrics(registered_paths)
        catalog_binding = catalogs[sample_id]
        catalog = load(ROOT / catalog_binding["path"])
        if sha256(ROOT / catalog_binding["path"]) != catalog_binding["sha256"]:
            raise RuntimeError(f"catalog binding changed: {sample_id}")
        task = task_rows[sample_id]
        footprint.update(
            {
                "sample_id": sample_id,
                "case_id": case_id,
                "project": case["project"],
                "reference": case["ref"],
                "static_fact_metrics": {
                    key: catalog["metrics"][key]
                    for key in (
                        "compilation_units",
                        "sources",
                        "functions",
                        "target_functions",
                        "call_edges",
                        "effects",
                        "guards",
                        "unresolved",
                    )
                },
                "atomic_split": {
                    "atoms": task["atoms"],
                    "packets": task["packets"],
                    "packet_source_bytes_total_with_repetition": task["packet_source_bytes_total"],
                    "rendered_input_bytes_total": task["model_input_bytes_total"],
                    "estimated_source_tokens_total": task["estimated_source_tokens_total"],
                },
            }
        )
        rows.append(footprint)
    result = {
        "schema_version": "experiment-31-project-size-v1",
        "scope": "registered buggy Solidity sources only; fixed sources and evaluation assets excluded",
        "definitions": {
            "physical_lines": "newline-delimited source lines including blanks and comments",
            "code_lines_without_comments": "non-empty lines after lexical removal of line and block comments",
            "unique_named_types": "unique (contract|interface|library, name) pairs across registered physical files",
            "callable_declaration_occurrences": "function, constructor, modifier, fallback and receive declarations in registered files; duplicate flattened declarations are not deduplicated",
            "static_fact_metrics": "experiment 22 catalog nodes; compilation-unit duplication may differ from source-level declaration counts",
        },
        "bindings": {
            "dataset_manifest": {"path": MANIFEST.relative_to(ROOT).as_posix(), "sha256": sha256(MANIFEST)},
            "sample_freeze": {"path": FREEZE.relative_to(ROOT).as_posix(), "sha256": sha256(FREEZE)},
            "atomic_index": {"path": INDEX.relative_to(ROOT).as_posix(), "sha256": sha256(INDEX)},
        },
        "projects": rows,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    compact = [
        {
            "project": row["project"],
            "files": row["physical_source_files"],
            "lines": row["physical_lines"],
            "code_lines": row["code_lines_without_comments"],
            "types": row["unique_named_types_by_kind"],
            "callables": row["callable_declaration_occurrences"],
            "static_functions": row["static_fact_metrics"]["functions"],
            "atoms": row["atomic_split"]["atoms"],
            "tasks": row["atomic_split"]["packets"],
        }
        for row in rows
    ]
    print(json.dumps(compact, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
