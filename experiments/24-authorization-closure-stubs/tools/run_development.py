#!/usr/bin/env python3
"""Run the focus-free experiment-24 development pipeline."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import traceback
from typing import Any

from closure_stubs import build_analysis, load_project
from common import (
    EXP_DIR,
    REPO_ROOT,
    load_json,
    rel,
    repo_path,
    sha256_file,
    write_json,
)


DEFAULT_CONFIG = EXP_DIR / "config/closure-stub-v2.json"
SELECTION = EXP_DIR / "config/development-selection-v1.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--reverse-input", action="store_true")
    parser.add_argument("--role", action="append", default=[])
    parser.add_argument("--sample-id", action="append", default=[])
    parser.add_argument("--limit", type=int)
    return parser.parse_args()


def _resolve_output(path: Path) -> Path:
    return path if path.is_absolute() else REPO_ROOT / path


def _verify_binding(binding: dict[str, Any]) -> Path:
    path = repo_path(binding["path"])
    if not path.is_file():
        raise RuntimeError(f"missing bound input: {binding['path']}")
    if sha256_file(path) != binding["sha256"]:
        raise RuntimeError(f"bound input hash mismatch: {binding['path']}")
    if "bytes" in binding and path.stat().st_size != binding["bytes"]:
        raise RuntimeError(f"bound input byte mismatch: {binding['path']}")
    return path


def main() -> int:
    args = parse_args()
    destination_root = _resolve_output(args.output_dir)
    config_path = _resolve_output(args.config)
    config = load_json(config_path)
    selection = load_json(SELECTION)
    _verify_binding(selection["dataset_manifest"])

    role_filter = set(args.role)
    sample_filter = set(args.sample_id)
    selected = [
        item
        for item in selection["samples"]
        if (not role_filter or item["role"] in role_filter)
        and (not sample_filter or item["sample_id"] in sample_filter)
    ]
    if args.limit is not None:
        selected = selected[: args.limit]

    rows: list[dict[str, Any]] = []
    statuses: Counter[str] = Counter()
    totals: Counter[str] = Counter()
    for sample in selected:
        output_path = destination_root / sample["sample_id"] / "analysis.json"
        try:
            catalog_path = _verify_binding(sample["catalog"])
            project = load_project(catalog_path, reverse_input=args.reverse_input)
            analysis, _ = build_analysis(project, config)
            analysis.update(
                {
                    "sample_id": sample["sample_id"],
                    "development_role": sample["role"],
                    "project_group": sample["project_group"],
                    "reverse_input": args.reverse_input,
                    "production_isolation": {
                        "reads_gt": False,
                        "reads_reports": False,
                        "reads_fixed": False,
                        "reads_categories": False,
                        "reads_known_focus": False,
                        "reads_evaluation_facts": False,
                        "model_calls": 0,
                    },
                    "bindings": {
                        "config": {
                            "path": rel(config_path),
                            "sha256": sha256_file(config_path),
                            "bytes": config_path.stat().st_size,
                        },
                        "selection": {
                            "path": rel(SELECTION),
                            "sha256": sha256_file(SELECTION),
                            "bytes": SELECTION.stat().st_size,
                        },
                        "project_catalog": {
                            "path": rel(catalog_path),
                            "sha256": sha256_file(catalog_path),
                            "bytes": catalog_path.stat().st_size,
                        },
                    },
                }
            )
            analysis["project_store"]["path"] = rel(catalog_path)
            write_json(output_path, analysis)
            entry_counts = analysis["closure"]["entry_status_counts"]
            relation_metrics = analysis["relation_index"]["metrics"]
            graph_repairs = analysis["graph_repairs"]
            row = {
                "sample_id": sample["sample_id"],
                "case_id": sample["case_id"],
                "development_role": sample["role"],
                "project_group": sample["project_group"],
                "status": "success",
                "canonical_entries": len(analysis["closure"]["entries"]),
                "entry_status_counts": entry_counts,
                "relation_stubs": relation_metrics["relation_stubs"],
                "stub_payload_bytes": relation_metrics["stub_payload_bytes"],
                "exact_alias_groups": len(graph_repairs["exact_alias_groups"]),
                "virtual_dispatch_edges": len(
                    graph_repairs["virtual_dispatch_edges"]
                ),
                "lifecycle_entries": len(graph_repairs["lifecycle_entry_refs"]),
                "output": {
                    "path": rel(output_path),
                    "sha256": sha256_file(output_path),
                    "bytes": output_path.stat().st_size,
                },
            }
            rows.append(row)
            statuses["success"] += 1
            totals["canonical_entries"] += row["canonical_entries"]
            totals["relation_stubs"] += row["relation_stubs"]
            totals["stub_payload_bytes"] += row["stub_payload_bytes"]
            totals["exact_alias_groups"] += row["exact_alias_groups"]
            totals["virtual_dispatch_edges"] += row["virtual_dispatch_edges"]
            totals["lifecycle_entries"] += row["lifecycle_entries"]
            for status, count in entry_counts.items():
                totals[f"entries_{status}"] += count
        except Exception as exc:  # pragma: no cover - persisted failure path
            rows.append(
                {
                    "sample_id": sample["sample_id"],
                    "case_id": sample["case_id"],
                    "development_role": sample["role"],
                    "project_group": sample["project_group"],
                    "status": "failed",
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                }
            )
            statuses["failed"] += 1

    index = {
        "schema_version": 1,
        "run": (
            "authorization-closure-stubs-development-"
            f"v{config.get('schema_version', 1)}"
        ),
        "reverse_input": args.reverse_input,
        "sample_count": len(rows),
        "status_counts": dict(sorted(statuses.items())),
        "totals": dict(sorted(totals.items())),
        "production_isolation": {
            "oracle_inputs": 0,
            "gt": False,
            "known_focus": False,
            "reports": False,
            "categories": False,
            "fixed": False,
            "evaluation_facts": False,
            "model_calls": 0,
        },
        "bindings": {
            "config": {
                "path": rel(config_path),
                "sha256": sha256_file(config_path),
            },
            "selection": {
                "path": rel(SELECTION),
                "sha256": sha256_file(SELECTION),
            },
        },
        "samples": rows,
    }
    index_path = destination_root / "run-index.json"
    write_json(index_path, index)
    print(rel(index_path))
    print(
        {
            "samples": len(rows),
            "status_counts": dict(statuses),
            "totals": dict(totals),
        }
    )
    return int(bool(statuses.get("failed")))


if __name__ == "__main__":
    raise SystemExit(main())
