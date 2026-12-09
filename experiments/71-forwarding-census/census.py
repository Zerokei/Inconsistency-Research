"""Aggregate the frozen experiment-70 corpus using experiment-71 syntax facts.

This driver records source shape only. It does not interpret authorization,
assets, call safety, or the meaning of a forwarded operation.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics
from typing import Any

from flows import analyze_source


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXP70_MANIFEST = ROOT / "experiments/70-delegated-payer-census/manifest.json"
SAMPLE_SALT = "exp71/sample-v1|"
CANDIDATE_SALT = "exp71/candidate-v1|"
SAMPLE_SIZE = 8
NON_SOURCE_PROVENANCE = {"reconstructed", "public-reproduction", "report-excerpt"}
NON_SOURCE_FLAGS = {"reconstructed", "public-reproduction", "report-excerpt", "test", "mock"}
TEST_PATH_PARTS = {"test", "tests", "mock", "mocks", "fixture", "fixtures", "harness"}


def encode(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def digest(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def _dedupe(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique = {encode(row): row for row in rows}
    return [unique[key] for key in sorted(unique)]


def _source_metadata(frozen: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    registry_path = ROOT / frozen["registry_snapshot"]
    registry_raw = gzip.decompress(registry_path.read_bytes())
    if digest(registry_raw) != frozen["registry_sha256"]:
        raise ValueError("registry-203 source metadata hash mismatch")
    registry = json.loads(registry_raw)
    rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for case in registry["cases"]:
        for source in case.get("source_files", []):
            rows[source["path"]].append(source)
    return rows


def _is_test_path(path: str) -> bool:
    path_parts = [part.lower() for part in Path(path).parts]
    try:
        buggy_index = path_parts.index("buggy")
    except ValueError:
        return True
    return bool(set(path_parts[buggy_index + 1:-1]) & TEST_PATH_PARTS)


def _is_dependency_entry(start_line: int, end_line: int, sections: list[dict[str, Any]]) -> bool:
    return any(
        start_line <= section["end_line"] and end_line >= section["start_line"]
        for section in sections
    )


def _entry_source(source: str, entry: dict[str, Any]) -> str:
    start = int(entry["start_offset"])
    end = int(entry["end_offset"])
    if start < 0 or end <= start or end > len(source):
        raise ValueError(f"invalid entry offsets: {entry}")
    return source[start:end]


def _sample_id(project: str, declaration: str, entry_hash: str) -> str:
    return sha256((SAMPLE_SALT + "|".join((project, declaration, entry_hash))).encode()).hexdigest()


def _candidate_key(project: str, declaration: str, entry_hash: str) -> str:
    identity = "|".join((project, declaration, entry_hash))
    return sha256((CANDIDATE_SALT + identity).encode()).hexdigest()


def _project_distribution(projects: list[str], project_candidates: dict[str, set[str]]) -> dict[str, Any]:
    counts = [len(project_candidates[project]) for project in projects]
    sorted_counts = sorted(counts)
    return {
        "total": sum(counts),
        "mean_including_zero": round(statistics.mean(counts), 3) if counts else 0,
        "median_including_zero": statistics.median(counts) if counts else 0,
        "p90_including_zero": sorted_counts[math.ceil(.90 * len(sorted_counts)) - 1] if sorted_counts else 0,
        "maximum": max(counts, default=0),
        "projects_with_candidates": sum(count > 0 for count in counts),
    }


def _selected_sample_ids(candidates: list[dict[str, Any]]) -> list[str]:
    return sorted({candidate["sample_id"] for candidate in candidates})[:SAMPLE_SIZE]


def _dependency_sections(unit: dict[str, Any], raw: bytes) -> list[dict[str, Any]]:
    lines = raw.splitlines(keepends=True)
    sections = unit.get("dependency_only", [])
    for section in sections:
        if section.get("sha256"):
            data = b"".join(lines[section["start_line"] - 1:section["end_line"]])
            if digest(data) != section["sha256"]:
                raise ValueError(f"dependency-only source hash mismatch: {unit['paths'][0]}")
    return sections


def collect() -> tuple[dict[str, Any], dict[str, Any]]:
    frozen = json.loads(EXP70_MANIFEST.read_text())
    if frozen.get("experiment") != 70 or frozen.get("registry_version") != 203:
        raise ValueError("expected experiment-70 registry-203 source manifest")

    metadata = _source_metadata(frozen)
    projects = sorted({unit["project"] for unit in frozen["sources"] if unit["runtime_active"]})
    if len(projects) != frozen["scope"]["runtime_active_projects"]:
        raise ValueError("runtime-active project denominator mismatch")

    by_project: dict[str, dict[str, Any]] = {project: {} for project in projects}
    staging_by_candidate: dict[str, dict[str, Any]] = {}
    project_candidates: dict[str, set[str]] = {project: set() for project in projects}
    scanned_units = 0
    scanned_paths = 0
    excluded_source_units: dict[str, int] = defaultdict(int)

    for unit in frozen["sources"]:
        if not unit["runtime_active"]:
            continue
        project = unit["project"]
        source_sha = unit["sha"]
        raw = (ROOT / unit["paths"][0]).read_bytes()
        if digest(raw) != source_sha:
            raise ValueError(f"frozen source hash mismatch: {unit['paths'][0]}")
        sections = _dependency_sections(unit, raw)
        source = raw.decode("utf-8")

        eligible_paths = []
        eligible_paths = []
        for source_path in unit["paths"]:
            source_infos = metadata.get(source_path, [])
            if not source_infos or any(info.get("sha256") != source_sha for info in source_infos):
                raise ValueError(f"current source metadata missing frozen path/hash: {source_path}")
            excluded = any(
                info.get("source_provenance") in NON_SOURCE_PROVENANCE
                or bool(NON_SOURCE_FLAGS.intersection(info.get("source_flags", [])))
                for info in source_infos
            )
            if not excluded and not _is_test_path(source_path):
                eligible_paths.append(source_path)
        if not eligible_paths:
            excluded_source_units["source_role_or_provenance"] += 1
            continue
        scanned_units += 1
        scanned_paths += len(eligible_paths)

        facts = analyze_source(source)
        for fact in facts:
            entry = fact["entry"]
            declaration = str(entry["declaration"])
            signature = str(entry["signature"])
            start_line = int(entry["start_line"])
            end_line = int(entry["end_line"])
            if _is_dependency_entry(start_line, end_line, sections):
                continue
            if not fact.get("selector", {}).get("controlled", False):
                continue

            entry_text = _entry_source(source, entry)
            entry_hash = digest(entry_text.encode())
            candidate_key = _candidate_key(project, declaration, entry_hash)
            sample_id = _sample_id(project, declaration, entry_hash)
            candidate = by_project[project].setdefault(candidate_key, {
                "candidate_key": candidate_key,
                "sample_id": sample_id,
                "entry_hash": entry_hash,
                "variants": {},
            })
            variant_key = "|".join((source_sha, declaration, signature, str(entry["start_offset"])))
            variant = candidate["variants"].setdefault(variant_key, {
                "source_sha256": source_sha,
                "paths": [],
                "declaration": declaration,
                "signature": signature,
                "entry": entry,
                "forwarding_paths": [],
                "entry_source": entry_text,
            })
            variant["forwarding_paths"].append({
                "call": fact["call"],
                "selector": fact["selector"],
                "call_path": fact.get("call_path", []),
                "target_sources": fact.get("target_sources", []),
                "target_constraints": fact.get("target_constraints", []),
            })
            variant["paths"].extend(eligible_paths)
            project_candidates[project].add(candidate_key)
            staging_by_candidate[candidate_key] = candidate

    candidates = []
    for candidate_key in sorted(staging_by_candidate):
        candidate = staging_by_candidate[candidate_key]
        variants = []
        for variant_key in sorted(candidate["variants"]):
            variant = candidate["variants"][variant_key]
            variant["paths"] = sorted(set(variant["paths"]))
            variant["forwarding_paths"] = _dedupe(variant["forwarding_paths"])
            variants.append(variant)
        candidates.append({**candidate, "variants": variants})
    selected_ids = _selected_sample_ids(candidates)
    selected = []
    for sample_id in selected_ids:
        variants = sorted(
            (candidate for candidate in candidates if candidate["sample_id"] == sample_id),
            key=lambda item: (item["entry_hash"], item["candidate_key"]),
        )
        selected.extend(variants)

    distribution = _project_distribution(projects, project_candidates)

    results = {
        "schema_version": 1,
        "experiment": 71,
        "input": {
            "source_manifest": "experiments/70-delegated-payer-census/manifest.json",
            "registry_version": frozen["registry_version"],
            "registry_sha256": frozen["registry_sha256"],
            "projects": len(projects),
            "runtime_active_source_units": len([unit for unit in frozen["sources"] if unit["runtime_active"]]),
            "registered_paths": sum(len(unit["paths"]) for unit in frozen["sources"] if unit["runtime_active"]),
            "eligible_scanned_source_units": scanned_units,
            "eligible_scanned_paths": scanned_paths,
            "excluded_source_units": dict(sorted(excluded_source_units.items())),
            "project_selection": "experiment-70 runtime_active projects",
        },
        "syntax_scope": {
            "unit": "public/external mutable entry with a caller-controlled calldata selector reaching an ordinary low-level CALL",
            "exclusions": [
                "test, mock, fixture and harness source entries",
                "registry-marked dependency-only source sections",
                "reconstructed, public-reproduction and report-excerpt source entries",
                "fixed selectors with caller-controlled ABI arguments but no selector control",
            ],
        },
        "candidate_count": sum(len(keys) for keys in project_candidates.values()),
        "distribution": distribution,
        "projects": {
            project: {
                "candidate_count": len(project_candidates[project]),
                "candidate_keys": sorted(project_candidates[project]),
            }
            for project in projects
        },
        "sample": {
            "salt": SAMPLE_SALT,
            "selection_rule": "ascending SHA-256 of salt + project + declaration + entry implementation hash",
            "requested_size": SAMPLE_SIZE,
            "selected_ids": selected_ids,
            "selected_candidate_keys": [
                candidate["candidate_key"] for candidate in candidates
                if candidate["sample_id"] in set(selected_ids)
            ],
        },
    }
    staging = {
        "schema_version": 1,
        "purpose": "private evidence for post-census manual evaluation",
        "sample_ids": selected_ids,
        "all_candidates": candidates,
        "selected_sample_candidates": selected,
    }
    return results, staging


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=HERE / "results.json")
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="compare results with an existing results.json")
    args = parser.parse_args()

    results, staging = collect()
    encoded_results = encode(results)
    if args.check:
        if not args.results.exists() or args.results.read_text() != encoded_results:
            raise ValueError(f"result changed: {args.results}")
    else:
        args.results.write_text(encoded_results)
    args.staging.parent.mkdir(parents=True, exist_ok=True)
    args.staging.write_text(encode(staging))
    print(f"results {digest(encoded_results.encode())}")
    print(f"staging {args.staging}")


if __name__ == "__main__":
    main()
