#!/usr/bin/env python3
"""V3: preserve exact navigation-focus identity while folding other aliases."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
V1_PATH = REPO_ROOT / "experiments/18-evidence-lane-expansion/tools/extract_evidence_lanes_v1.py"
V1_SHA256 = "9374478e7c5466c46640d661c2d3207f87e83d63616af0f0c8e5823b8d35bb35"


def sha256_file(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


if sha256_file(V1_PATH) != V1_SHA256:
    raise RuntimeError("experiment-18 v1 extractor changed after freeze")

SPEC = importlib.util.spec_from_file_location("exp18_frozen_lane_v1", V1_PATH)
if SPEC is None or SPEC.loader is None:  # pragma: no cover
    raise RuntimeError(f"cannot import {V1_PATH}")
V1 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(V1)
BASE = V1.BASE


class FocusIdentityLaneExtractor(V1.EvidenceLaneExtractor):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._protected_focus_refs: set[str] = set()

    def _canonical_ref(self, function_id: str) -> str:
        if function_id in self._protected_focus_refs:
            return function_id
        return super()._canonical_ref(function_id)

    def _build_lane_capsule(self, baseline: dict[str, Any]) -> dict[str, Any]:
        self._protected_focus_refs.add(baseline["focus_function_ref"])
        return super()._build_lane_capsule(baseline)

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
    extractor = FocusIdentityLaneExtractor(REPO_ROOT, plan_path, plan)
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
