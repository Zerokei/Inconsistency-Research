#!/usr/bin/env python3
"""Resolve evaluation navigation by source location, then use frozen v2 expansion.

This adapter changes only how a focus function is named.  The graph expansion,
ranking, thresholds and fact semantics are inherited byte-for-byte from the
experiment-16 implementation whose hash is asserted below.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
FROZEN_EXTRACTOR = REPO_ROOT / "experiments/16-gt-evidence-sufficiency-audit/tools/extract_control_path_facts_v2.py"
EXPECTED_SHA256 = "cc3d9635151a962bd3042c944dad1751f5cb8b85ef214b16d61c1f777411fba7"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


if sha256_file(FROZEN_EXTRACTOR) != EXPECTED_SHA256:
    raise RuntimeError("experiment-16 expansion extractor changed after freeze")

SPEC = importlib.util.spec_from_file_location("exp16_frozen_expansion", FROZEN_EXTRACTOR)
if SPEC is None or SPEC.loader is None:  # pragma: no cover
    raise RuntimeError(f"cannot import {FROZEN_EXTRACTOR}")
EXP16 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(EXP16)


class LocationFocusExtractor(EXP16.EvidenceFactExtractor):
    """Map a source location to one compiled function before frozen expansion."""

    @staticmethod
    def _hint_name(value: str | None) -> str | None:
        if not value:
            return None
        head = value.split("(", maxsplit=1)[0].strip()
        return head.split()[-1] if head else None

    def _resolve_location_focus(self, focus: dict[str, Any]) -> dict[str, str]:
        source_path = focus["source_path"]
        line = int(focus["line_start"])
        contract = focus.get("contract")
        hint_name = self._hint_name(focus.get("function_hint"))
        candidates: list[tuple[tuple[int, ...], dict[str, Any]]] = []
        for record in self.functions.values():
            source_ref = record.get("source_ref") or {}
            source = self.sources.get(source_ref.get("source_id"), {})
            if source.get("path") != source_path or not record.get("implemented"):
                continue
            start = source_ref.get("line_start")
            end = source_ref.get("line_end")
            contains = int(start is not None and end is not None and start <= line <= end)
            contract_match = int(bool(contract) and record.get("contract") == contract)
            canonical_leaf = record["canonical_name"].split(".")[-1].split("(")[0]
            hint_match = int(bool(hint_name) and canonical_leaf == hint_name)
            distance = (
                0
                if contains
                else min(abs(line - value) for value in (start, end) if value is not None)
                if start is not None or end is not None
                else 10**9
            )
            score = (
                contains,
                contract_match,
                hint_match,
                int(record.get("target_scope") == "target"),
                int(record.get("external_entry", False)),
                -distance,
            )
            candidates.append((score, record))
        if not candidates:
            raise ValueError(f"no compiled function for {source_path}:{line}")
        candidates.sort(
            key=lambda item: (
                tuple(-value for value in item[0]),
                self._record_order(item[1]),
            )
        )
        best_score, best = candidates[0]
        if not best_score[0] and not (best_score[1] and best_score[2]):
            raise ValueError(
                f"location does not fall inside a matching function: {source_path}:{line} "
                f"contract={contract!r} hint={focus.get('function_hint')!r}"
            )
        return {"unit_id": best["unit_id"], "function": best["canonical_name"]}

    def _build_capsule(self, focus: dict[str, Any]) -> dict[str, Any]:
        if "source_path" in focus:
            focus = self._resolve_location_focus(focus)
        return super()._build_capsule(focus)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    plan_path = args.plan if args.plan.is_absolute() else REPO_ROOT / args.plan
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    extractor = LocationFocusExtractor(REPO_ROOT, plan_path, plan)
    output = extractor.extract()
    EXP16.BASE.validate_references(output)

    from jsonschema import Draft202012Validator

    schema_path = REPO_ROOT / "experiments/15-authorization-path-representation-v2/schemas/control-path-facts-v1.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(output)
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(EXP16.BASE.canonical_bytes(output))
    print(json.dumps(output["metrics"], ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
