#!/usr/bin/env python3
"""Generic identity fallback for drifted evaluation navigation locations.

The v1 run is immutable.  This adapter keeps the same frozen experiment-16
expansion and changes only location resolution: exact source containment first,
then compiled function/contract identity, then nearest function in the named
contract.  It contains no case-specific symbols.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
V1_ADAPTER = REPO_ROOT / "experiments/17-generic-expansion-validation/tools/extract_with_location_focus.py"
SPEC = importlib.util.spec_from_file_location("exp17_location_v1", V1_ADAPTER)
if SPEC is None or SPEC.loader is None:  # pragma: no cover
    raise RuntimeError(f"cannot import {V1_ADAPTER}")
V1 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(V1)


class IdentityFallbackExtractor(V1.LocationFocusExtractor):
    def _resolve_location_focus(self, focus: dict[str, Any]) -> dict[str, str]:
        source_path = focus["source_path"]
        line = int(focus["line_start"])
        contract = focus.get("contract")
        hint_name = self._hint_name(focus.get("function_hint"))
        candidates: list[tuple[tuple[int, ...], dict[str, Any]]] = []
        for record in self.functions.values():
            if not record.get("implemented"):
                continue
            source_ref = record.get("source_ref") or {}
            source = self.sources.get(source_ref.get("source_id"), {})
            source_match = int(source.get("path") == source_path)
            start = source_ref.get("line_start")
            end = source_ref.get("line_end")
            contains = int(
                bool(source_match)
                and start is not None
                and end is not None
                and start <= line <= end
            )
            contract_match = int(bool(contract) and record.get("contract") == contract)
            canonical_leaf = record["canonical_name"].split(".")[-1].split("(")[0]
            hint_match = int(bool(hint_name) and canonical_leaf == hint_name)
            distance = (
                0
                if contains
                else min(abs(line - value) for value in (start, end) if value is not None)
                if source_match and (start is not None or end is not None)
                else 10**9
            )
            # Identity beats proximity when evaluation locations have drifted
            # to the wrong file or line.  These are structural compiled names,
            # not vulnerability-specific predicates.
            score = (
                contains,
                contract_match * hint_match,
                hint_match,
                contract_match,
                source_match,
                int(record.get("target_scope") == "target"),
                int(record.get("external_entry", False)),
                -distance,
            )
            candidates.append((score, record))
        if not candidates:
            raise ValueError(f"no compiled functions available for {source_path}:{line}")
        candidates.sort(
            key=lambda item: (
                tuple(-value for value in item[0]),
                self._record_order(item[1]),
            )
        )
        score, best = candidates[0]
        if not any(score[:5]):
            raise ValueError(
                f"no source or compiled identity match: {source_path}:{line} "
                f"contract={contract!r} hint={focus.get('function_hint')!r}"
            )
        return {"unit_id": best["unit_id"], "function": best["canonical_name"]}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    plan_path = args.plan if args.plan.is_absolute() else REPO_ROOT / args.plan
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    extractor = IdentityFallbackExtractor(REPO_ROOT, plan_path, plan)
    output = extractor.extract()
    V1.EXP16.BASE.validate_references(output)

    from jsonschema import Draft202012Validator

    schema_path = REPO_ROOT / "experiments/15-authorization-path-representation-v2/schemas/control-path-facts-v1.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(output)
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(V1.EXP16.BASE.canonical_bytes(output))
    print(json.dumps(output["metrics"], ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
