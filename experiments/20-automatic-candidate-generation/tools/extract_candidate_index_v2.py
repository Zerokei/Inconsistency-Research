#!/usr/bin/env python3
"""Focus-free static index with authorization-relevant aggregate features."""

from __future__ import annotations

import argparse
from collections import Counter
import importlib.metadata
import importlib.util
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
PARENT_PATH = (
    REPO_ROOT
    / "experiments/17-generic-expansion-validation/tools/extract_infrastructure_retest.py"
)
PARENT_SHA256 = "c087d587a3d8af8ec7628df74f660d46d20043344ccb41d1f0b1e97239ec6d2e"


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
    raise RuntimeError("frozen target-scoped extractor changed")

PARENT = load_module("exp19_target_scoped_lane", PARENT_PATH)
BASE = PARENT.BASE


def bucket_type(value: str | None) -> str:
    text = value or ""
    if "mapping" in text:
        return "mapping"
    if "address" in text or "contract " in text:
        return "address_like"
    if "bool" in text:
        return "bool"
    if "int" in text or "fixed" in text:
        return "numeric"
    if "bytes" in text or "string" in text:
        return "bytes_like"
    return "other"


class CandidateIndexExtractor(PARENT.TargetScopedLaneExtractor):
    """Run complete static extraction but emit no focus or capsule projection."""

    def _aggregate_index(self) -> list[dict[str, Any]]:
        base = {item["id"]: item for item in super()._function_index()}
        output: list[dict[str, Any]] = []
        for function_id in sorted(base):
            item = dict(base[function_id])
            record = self.functions[function_id]
            runtime = self.function_runtime[function_id]["function"]
            caller_ref = record["caller_principal_ref"]
            guards = [self.guards[ref] for ref in record["guard_refs"]]
            effects = [self.effects[ref] for ref in record["effect_refs"]]
            calls = [self.call_edges[ref] for ref in record["call_edge_refs"]]
            unresolved = [self.unresolved[ref] for ref in record["unresolved_refs"]]
            parameter_refs = {entry["variable_ref"] for entry in record["parameters"]}

            external_calls = [
                call
                for call in calls
                if call.get("kind") in {"external", "low_level", "high_level"}
                or call.get("caller_context") == "changes_to_calling_contract"
            ]
            destination_uses_parameter = any(
                parameter_refs & set(call.get("destination_variable_refs", []))
                for call in external_calls
            )
            argument_uses_caller = any(
                caller_ref in binding.get("actual_variable_refs", [])
                for call in calls
                for binding in call.get("argument_bindings", [])
            )
            state_write_types = Counter(
                bucket_type(self.variables[ref].get("type"))
                for ref in record["state_write_refs"]
                if ref in self.variables
            )

            is_pure = bool(getattr(runtime, "pure", False))
            is_view = bool(getattr(runtime, "view", False))
            is_payable = bool(getattr(runtime, "payable", False))
            if is_pure:
                mutability = "pure"
            elif is_view:
                mutability = "view"
            elif is_payable:
                mutability = "payable"
            else:
                mutability = "nonpayable"

            item["authorization_features"] = {
                "state_mutability": mutability,
                "direct_caller_read": caller_ref in record["variable_read_refs"],
                "guard_uses_caller": any(
                    caller_ref in guard.get("variable_refs", []) for guard in guards
                ),
                "call_argument_uses_caller": argument_uses_caller,
                "external_destination_uses_parameter": destination_uses_parameter,
                "address_parameter_count": sum(
                    bucket_type(self.variables[entry["variable_ref"]].get("type"))
                    == "address_like"
                    for entry in record["parameters"]
                ),
                "effect_kind_counts": dict(
                    sorted(Counter(effect["kind"] for effect in effects).items())
                ),
                "guard_kind_counts": dict(
                    sorted(Counter(guard["kind"] for guard in guards).items())
                ),
                "call_kind_counts": dict(
                    sorted(Counter(call["kind"] for call in calls).items())
                ),
                "caller_context_counts": dict(
                    sorted(Counter(call["caller_context"] for call in calls).items())
                ),
                "unresolved_kind_counts": dict(
                    sorted(Counter(entry["kind"] for entry in unresolved).items())
                ),
                "state_write_type_counts": dict(sorted(state_write_types.items())),
                "external_call_count": len(external_calls),
            }
            output.append(item)
        return output

    def extract_candidate_index(self) -> dict[str, Any]:
        if self.plan.get("schema_version") != 1:
            raise ValueError("plan schema_version must be 1")
        if "focus" in self.plan:
            raise ValueError("focus-free candidate plan must not contain a focus field")
        if not self.adapter.is_file():
            raise FileNotFoundError(self.adapter)
        for unit in self.plan["compilation_units"]:
            self._compile_unit(unit)
        self._index_functions()
        for function_id in sorted(self.functions):
            self._extract_function_facts(function_id)
        self._add_control_dependencies()
        self._resolve_calls()
        self._derive_lifecycle_facts()
        self._sort_function_refs()
        function_index = self._aggregate_index()
        output: dict[str, Any] = {
            "schema_version": "candidate-static-index-v2",
            "case_id": self.plan["case_id"],
            "provenance": {
                "plan_sha256": self._hash(self.plan_path),
                "extractor_sha256": self._hash(Path(__file__)),
                "parent_extractor_sha256": PARENT_SHA256,
                "adapter_sha256": self._hash(self.adapter),
                "slither_version": importlib.metadata.version("slither-analyzer"),
                "crytic_compile_version": importlib.metadata.version("crytic-compile"),
            },
            "compilation_units": sorted(self.compilation_units, key=lambda item: item["unit_id"]),
            "sources": sorted(self.sources.values(), key=lambda item: item["id"]),
            "function_index": function_index,
            "metrics": {
                "compilation_units": len(self.compilation_units),
                "sources": len(self.sources),
                "indexed_functions": len(self.functions),
                "indexed_target_functions": sum(
                    record["target_scope"] == "target" for record in self.functions.values()
                ),
                "eligible_external_target_functions": sum(
                    record["target_scope"] == "target"
                    and record["external_entry"]
                    and record["implemented"]
                    and record["function_kind"] in {"function", "fallback", "receive"}
                    for record in self.functions.values()
                ),
                "analyzed_guards": len(self.guards),
                "analyzed_effects": len(self.effects),
                "analyzed_call_edges": len(self.call_edges),
                "analyzed_data_edges": len(self.data_edges),
                "focus_count": 0,
                "serialized_bytes": 0,
            },
        }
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
    extractor = CandidateIndexExtractor(REPO_ROOT, plan_path, plan)
    output = extractor.extract_candidate_index()
    output_path = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(BASE.canonical_bytes(output))
    print(json.dumps(output["metrics"], ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
