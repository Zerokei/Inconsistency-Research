#!/usr/bin/env python3
"""Normalize over-broad citations to the exact visible-window intersections.

The model sometimes cites one continuous range across several disjoint source
windows.  Raw attempts remain immutable.  This recovery creates separately
hashed parsed outputs and records every mechanical range split.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from common47 import EXP_DIR, load_json, parse_anchor, relative, sha256_file, write_json
import run_model as v1
import run_model_v1_1 as v11


RUN = "run-v1.1"
REQUESTS = EXP_DIR / "requests" / RUN
RAW = EXP_DIR / "results/raw" / RUN
RECOVERED = EXP_DIR / "results/recovered" / RUN
REPORT = EXP_DIR / "results/citation-recovery-v1.json"

TARGETS = (
    "run-v1.1-p20-source-9b0aeac77ec18e2c-taint",
    "run-v1.1-p33-source-563ec95afd46df18-taint",
    "run-v1.1-p35-closure-203ee8a2a7ba2c49-sink",
    "run-v1.1-p40-source-d76379f747cddaa8-sink",
)


def anchor(source_id: str, start: int, end: int) -> str:
    return f"{source_id}:L{start}" if start == end else f"{source_id}:L{start}-L{end}"


def visible_intersections(request: dict[str, Any], value: str) -> list[str]:
    source_id, start, end = parse_anchor(value)
    intersections: list[str] = []
    for window in request["source_windows"]:
        if window["source_id"] != source_id:
            continue
        left = max(start, window["start"])
        right = min(end, window["end"])
        if left <= right:
            intersections.append(anchor(source_id, left, right))
    return intersections


def normalize_source_ref_arrays(
    value: Any,
    request: dict[str, Any],
    replacements: list[dict[str, Any]],
    location: str = "$",
) -> Any:
    if isinstance(value, list):
        return [
            normalize_source_ref_arrays(item, request, replacements, f"{location}[{index}]")
            for index, item in enumerate(value)
        ]
    if not isinstance(value, dict):
        return value
    result: dict[str, Any] = {}
    for key, item in value.items():
        child = f"{location}.{key}"
        if key != "source_refs":
            result[key] = normalize_source_ref_arrays(item, request, replacements, child)
            continue
        if not isinstance(item, list) or not all(isinstance(ref, str) for ref in item):
            raise RuntimeError(f"invalid source_refs at {child}")
        normalized: list[str] = []
        for ref in item:
            if v1.citation_in_packet(request, ref):
                parts = [ref]
            else:
                parts = visible_intersections(request, ref)
                if not parts:
                    raise RuntimeError(f"citation has no visible overlap: {ref}")
                replacements.append({"location": child, "original": ref, "normalized": parts})
            for part in parts:
                if part not in normalized:
                    normalized.append(part)
        result[key] = normalized
    return result


def retained_union_refs(value: Any, request: dict[str, Any], location: str = "$") -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    if isinstance(value, list):
        for index, item in enumerate(value):
            records.extend(retained_union_refs(item, request, f"{location}[{index}]"))
        return records
    if not isinstance(value, dict):
        return records
    for key, item in value.items():
        child = f"{location}.{key}"
        if key == "source_ref" and isinstance(item, str) and not v1.citation_in_packet(request, item):
            parts = visible_intersections(request, item)
            if not parts:
                raise RuntimeError(f"citation has no visible overlap: {item}")
            records.append({"location": child, "original": item, "visible_union": parts})
        else:
            records.extend(retained_union_refs(item, request, child))
    return records


def validate_single(request: dict[str, Any], parsed: dict[str, Any]) -> None:
    original = v1.validate_refs

    def union_validate(_request: dict[str, Any], refs: list[str]) -> None:
        if not refs:
            raise RuntimeError("output lacks source references")
        for ref in refs:
            if not v1.citation_in_packet(_request, ref) and not visible_intersections(_request, ref):
                raise RuntimeError(f"citation has no visible overlap: {ref}")

    v1.validate_refs = union_validate
    try:
        if request["stage"] == "sink":
            v1.validate_sink_output(request, parsed)
        else:
            v11.validate_taint_output(request, parsed)
    finally:
        v1.validate_refs = original


def main() -> int:
    records: list[dict[str, Any]] = []
    for request_id in TARGETS:
        request_path = REQUESTS / f"{request_id}.json"
        raw_root = RAW / request_id
        metadata_path = raw_root / "metadata.json"
        output_path = raw_root / "output.txt"
        request = load_json(request_path)
        metadata = load_json(metadata_path)
        if metadata.get("status") != "failed":
            raise RuntimeError(f"target is not a failed attempt: {request_id}")
        if not metadata.get("turn_started") or not metadata.get("turn_completed"):
            raise RuntimeError(f"target model turn is incomplete: {request_id}")
        if not any(str(error).startswith("citation outside supplied evidence windows:") for error in metadata["errors"]):
            raise RuntimeError(f"target did not fail citation validation: {request_id}")
        raw = json.loads(output_path.read_text(encoding="utf-8"))
        replacements: list[dict[str, Any]] = []
        parsed = normalize_source_ref_arrays(raw, request, replacements)
        retained = retained_union_refs(parsed, request)
        if not replacements and not retained:
            raise RuntimeError(f"target has no recoverable citation: {request_id}")
        validate_single(request, parsed)
        recovered_path = RECOVERED / request_id / "parsed.json"
        write_json(recovered_path, parsed, immutable=recovered_path.exists())
        records.append({
            "request_id": request_id,
            "pipeline_id": request["pipeline_id"],
            "stage": request["stage"],
            "status": "recovered_without_model_rerun",
            "request": {"path": relative(request_path), "sha256": sha256_file(request_path)},
            "metadata": {"path": relative(metadata_path), "sha256": sha256_file(metadata_path)},
            "raw_output": {"path": relative(output_path), "sha256": sha256_file(output_path)},
            "recovered_parsed": {"path": relative(recovered_path), "sha256": sha256_file(recovered_path)},
            "citation_replacements": replacements,
            "retained_union_citations": retained,
        })
    report = {
        "schema_version": "actaint-closure-citation-recovery-v1",
        "status": "complete",
        "policy": (
            "Over-broad citations in source_refs arrays are split into exact intersections with frozen visible "
            "windows. A singular source_ref cannot represent a list without changing the frozen Schema, so it "
            "is retained and explicitly interpreted as the recorded union of visible intersections. No semantic "
            "field, verdict, sink, or finding is added, removed, or rewritten; raw artifacts remain unchanged."
        ),
        "records": records,
    }
    write_json(REPORT, report, immutable=REPORT.exists())
    print(json.dumps({
        "status": report["status"],
        "recovered": len(records),
        "sink": sum(row["stage"] == "sink" for row in records),
        "taint": sum(row["stage"] == "taint" for row in records),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
