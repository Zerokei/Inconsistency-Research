#!/usr/bin/env python3
"""Frozen evidence-lane v3 plus hash-bound dependency-only source sections."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
PARENT_PATH = REPO_ROOT / "experiments/18-evidence-lane-expansion/tools/extract_evidence_lanes_v3.py"
PARENT_SHA256 = "7bcff7bfad31ced7d6a7187ddea16134d3bfe54f81a5d5f2bc8f5936ffd5d4c3"
SCOPE_PATH = REPO_ROOT / "misc/dataset-workbench/source_target_scope.py"
SCOPE_SHA256 = "1a0a0bf8da72a4c3f837c928a67f77febb2f3351aa15c7061cda3be916de1360"


def sha256_file(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if sha256_file(PARENT_PATH) != PARENT_SHA256:
    raise RuntimeError("frozen experiment-18 lane extractor changed")
if sha256_file(SCOPE_PATH) != SCOPE_SHA256:
    raise RuntimeError("hash-bound source target-scope helper changed")

PARENT = load_module("exp18_frozen_lane_v3", PARENT_PATH)
SCOPE = load_module("source_target_scope_frozen", SCOPE_PATH)
BASE = PARENT.BASE


class TargetScopedLaneExtractor(PARENT.FocusIdentityLaneExtractor):
    """Keep dependency-only declarations compiled but exclude them as detector targets."""

    def _index_functions(self) -> None:
        super()._index_functions()
        for unit_id, unit in sorted(self.unit_runtime.items()):
            scope = unit.get("target_scope")
            scope_path = unit.get("target_scope_source_path")
            if scope is None:
                if scope_path is not None:
                    raise ValueError(f"{unit_id}: null target scope has a source path")
                continue
            if not scope_path:
                raise ValueError(f"{unit_id}: target scope source path is missing")
            source = self.repo_root / scope_path
            validated = SCOPE.require_scope_coverage(source.read_bytes(), scope)
            aliases = [
                compiled
                for compiled, canonical in unit["source_aliases"].items()
                if canonical == scope_path
            ]
            if len(aliases) != 1:
                raise ValueError(f"{unit_id}: scoped source alias is not unique")
            _, excluded = SCOPE.select_contracts(unit["slither"].contracts, validated, aliases[0])
            excluded_names = {item["contract"] for item in excluded}
            marked_names: set[str] = set()
            for record in self.functions.values():
                if record["unit_id"] != unit_id or record["contract"] not in excluded_names:
                    continue
                source_ref = record.get("source_ref") or {}
                source_record = self.sources.get(source_ref.get("source_id"), {})
                if source_record.get("path") != scope_path:
                    continue
                record["target_scope"] = "dependency"
                marked_names.add(record["contract"])
            if marked_names != excluded_names:
                missing = sorted(excluded_names - marked_names)
                raise ValueError(f"{unit_id}: dependency declarations were not indexed: {missing}")

    def extract(self) -> dict[str, Any]:
        output = super().extract()
        output["provenance"]["extractor_sha256"] = self._hash(Path(__file__))
        for _ in range(8):
            size = len(BASE.canonical_bytes(output))
            if output["metrics"]["serialized_bytes"] == size:
                break
            output["metrics"]["serialized_bytes"] = size
        return output


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    plan_path = args.plan if args.plan.is_absolute() else REPO_ROOT / args.plan
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    extractor = TargetScopedLaneExtractor(REPO_ROOT, plan_path, plan)
    output = extractor.extract()
    BASE.validate_references(output)

    from jsonschema import Draft202012Validator

    schema_path = (
        REPO_ROOT
        / "experiments/15-authorization-path-representation-v2/schemas/control-path-facts-v1.schema.json"
    )
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(output)
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(BASE.canonical_bytes(output))
    print(json.dumps(output["metrics"], ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
