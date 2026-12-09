#!/usr/bin/env python3
"""Bounded authorization-evidence expansion over the frozen v1 fact extractor.

V1 follows callers and callees. V2 preserves that seed and adds two bounded,
source-only views needed for authorization comparison: structurally related
policy neighbors, and small summaries for otherwise disconnected registered
compilation roots. No GT labels or vulnerability conclusions are inputs.
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import importlib.util
import json
from pathlib import Path
from typing import Any, Iterable


REPO_ROOT = Path(__file__).resolve().parents[3]
BASE_PATH = REPO_ROOT / "experiments/15-authorization-path-representation-v2/tools/extract_control_path_facts.py"
SPEC = importlib.util.spec_from_file_location("exp15_frozen_fact_extractor", BASE_PATH)
if SPEC is None or SPEC.loader is None:  # pragma: no cover
    raise RuntimeError(f"cannot load frozen extractor: {BASE_PATH}")
BASE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BASE)


def ordered_unique(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


class EvidenceFactExtractor(BASE.FactExtractor):
    """Extend a v1 capsule without changing the underlying fact semantics."""

    @staticmethod
    def _source_id(record: dict[str, Any]) -> str | None:
        source_ref = record.get("source_ref")
        return source_ref.get("source_id") if source_ref else None

    @staticmethod
    def _line_start(record: dict[str, Any]) -> int | None:
        source_ref = record.get("source_ref")
        return source_ref.get("line_start") if source_ref else None

    def _semantic_key(self, function_id: str) -> tuple[Any, ...]:
        record = self.functions[function_id]
        source_ref = record.get("source_ref") or {}
        return (
            source_ref.get("source_id"),
            source_ref.get("start"),
            record["canonical_name"],
        )

    def _state_refs(self, function_id: str) -> set[str]:
        record = self.functions[function_id]
        return set(record["state_read_refs"] + record["state_write_refs"])

    def _modifier_names(self, function_id: str) -> set[str]:
        return {item["name"] for item in self.functions[function_id]["modifiers"]}

    def _related_policy_functions(self, base_refs: list[str]) -> tuple[list[str], int]:
        base_set = set(base_refs)
        base_states = set().union(*(self._state_refs(item) for item in base_refs)) if base_refs else set()
        base_modifiers = set().union(*(self._modifier_names(item) for item in base_refs)) if base_refs else set()
        base_contracts = {
            (self.functions[item]["unit_id"], self.functions[item]["contract"])
            for item in base_refs
        }
        base_sources = {self._source_id(self.functions[item]) for item in base_refs}
        base_sources.discard(None)
        base_lines: dict[str, list[int]] = defaultdict(list)
        for item in base_refs:
            record = self.functions[item]
            source_id = self._source_id(record)
            line = self._line_start(record)
            if source_id and line is not None:
                base_lines[source_id].append(line)

        max_distance = self.limits.get("max_source_distance", 400)
        candidates: list[tuple[tuple[int, ...], str]] = []
        for function_id, record in self.functions.items():
            if function_id in base_set or record["target_scope"] != "target" or not record["implemented"]:
                continue
            states = self._state_refs(function_id)
            shared_states = len(states & base_states)
            same_contract = int((record["unit_id"], record["contract"]) in base_contracts)
            source_id = self._source_id(record)
            line = self._line_start(record)
            distance: int | None = None
            if source_id in base_sources and line is not None and base_lines[source_id]:
                distance = min(abs(line - base_line) for base_line in base_lines[source_id])
            near_source = int(distance is not None and distance <= max_distance)
            shared_modifiers = len(self._modifier_names(function_id) & base_modifiers)
            if not (shared_states or same_contract or near_source or shared_modifiers):
                continue
            score = (
                shared_states,
                same_contract,
                shared_modifiers,
                near_source,
                max(0, max_distance - (distance if distance is not None else max_distance)),
                len(record["guard_refs"]),
                len(record["effect_refs"]),
                len(record["call_edge_refs"]),
                int(record["external_entry"]),
            )
            candidates.append((score, function_id))
        candidates.sort(
            key=lambda item: (
                tuple(-value for value in item[0]),
                self._record_order(self.functions[item[1]]),
            )
        )

        limit = self.limits.get("max_policy_functions", 24)
        selected: list[str] = []
        semantic_keys = {self._semantic_key(item) for item in base_refs}
        for _, function_id in candidates:
            key = self._semantic_key(function_id)
            if key in semantic_keys:
                continue
            semantic_keys.add(key)
            selected.append(function_id)
            if len(selected) >= limit:
                break
        return selected, len(candidates)

    def _secondary_root_functions(self, selected_refs: list[str]) -> tuple[list[str], int]:
        represented_units = {
            self.functions[item]["unit_id"]
            for item in selected_refs
            if self.functions[item]["target_scope"] == "target"
        }
        semantic_keys = {self._semantic_key(item) for item in selected_refs}
        per_unit: dict[str, list[str]] = defaultdict(list)
        for function_id, record in self.functions.items():
            if (
                record["unit_id"] in represented_units
                or record["target_scope"] != "target"
                or not record["implemented"]
            ):
                continue
            per_unit[record["unit_id"]].append(function_id)

        ranked_units: list[tuple[str, list[str]]] = []
        total = 0
        for unit_id, candidates in sorted(per_unit.items()):
            candidates.sort(
                key=lambda item: (
                    -int(self.functions[item]["external_entry"]),
                    -len(self.functions[item]["effect_refs"]),
                    -len(self.functions[item]["call_edge_refs"]),
                    -len(self.functions[item]["guard_refs"]),
                    self._record_order(self.functions[item]),
                )
            )
            ranked_units.append((unit_id, candidates))
            total += len(candidates)

        limit = self.limits.get("max_secondary_functions", 24)
        selected: list[str] = []
        offset = 0
        while len(selected) < limit:
            progressed = False
            for _, candidates in ranked_units:
                if offset >= len(candidates):
                    continue
                progressed = True
                function_id = candidates[offset]
                key = self._semantic_key(function_id)
                if key not in semantic_keys:
                    semantic_keys.add(key)
                    selected.append(function_id)
                    if len(selected) >= limit:
                        break
            if not progressed:
                break
            offset += 1
        return selected, total

    def _policy_callee_functions(self, seeds: list[str], existing: list[str]) -> list[str]:
        """Expand static/dispatch callees introduced by policy and root summaries."""
        limit = self.limits.get("max_policy_callees", 48)
        selected: list[str] = []
        seen = set(existing)
        semantic_keys = {self._semantic_key(item) for item in existing}
        ordered_seeds = sorted(
            ordered_unique(seeds),
            key=lambda item: (
                -int(self.functions[item]["target_scope"] == "target"),
                -int(self.functions[item]["external_entry"]),
                -len(self.functions[item]["call_edge_refs"]),
                self._record_order(self.functions[item]),
            ),
        )
        queue = deque(ordered_seeds)
        while queue and len(selected) < limit:
            function_id = queue.popleft()
            for edge_id in self.functions[function_id]["call_edge_refs"]:
                edge = self.call_edges[edge_id]
                candidates = list(edge["dispatch_candidate_refs"])
                if edge["target_function_ref"]:
                    candidates.insert(0, edge["target_function_ref"])
                for candidate in candidates:
                    if candidate in seen or not self.functions[candidate]["implemented"]:
                        continue
                    key = self._semantic_key(candidate)
                    seen.add(candidate)
                    if key in semantic_keys:
                        continue
                    semantic_keys.add(key)
                    selected.append(candidate)
                    queue.append(candidate)
                    if len(selected) >= limit:
                        break
                if len(selected) >= limit:
                    break
        return selected

    def _expand_capsule(self, capsule: dict[str, Any]) -> dict[str, Any]:
        base_refs = list(capsule["function_refs"])
        related_refs, related_total = self._related_policy_functions(base_refs)
        secondary_refs, secondary_total = self._secondary_root_functions(base_refs + related_refs)
        policy_callee_refs = self._policy_callee_functions(
            base_refs + related_refs + secondary_refs,
            base_refs + related_refs + secondary_refs,
        )
        function_refs = ordered_unique(
            base_refs + related_refs + secondary_refs + policy_callee_refs
        )
        max_functions = self.limits["max_functions"]
        function_truncated = len(function_refs) > max_functions
        function_refs = function_refs[:max_functions]
        function_set = set(function_refs)

        entrypoint_refs = ordered_unique(
            capsule["entrypoint_refs"]
            + [
                item
                for item in related_refs + secondary_refs
                if item in function_set
                and self.functions[item]["external_entry"]
                and self.functions[item]["target_scope"] == "target"
            ]
        )

        def bounded_refs(
            existing: list[str], additions: Iterable[str], limit_name: str
        ) -> tuple[list[str], bool, int]:
            values = ordered_unique(existing + list(additions))
            total = len(values)
            limit = self.limits[limit_name]
            return values[:limit], total > limit, total

        effect_refs, effect_truncated, effect_total = bounded_refs(
            capsule["effect_refs"],
            (
                effect_id
                for function_id in function_refs
                for effect_id in self.functions[function_id]["effect_refs"]
            ),
            "max_effects",
        )
        guard_refs, guard_truncated, guard_total = bounded_refs(
            capsule["guard_refs"],
            (
                guard_id
                for function_id in function_refs
                for guard_id in self.functions[function_id]["guard_refs"]
            ),
            "max_guards",
        )
        call_refs, call_truncated, call_total = bounded_refs(
            capsule["call_edge_refs"],
            (
                edge_id
                for function_id in function_refs
                for edge_id in self.functions[function_id]["call_edge_refs"]
            ),
            "max_call_edges",
        )

        selected_targets = set(effect_refs + guard_refs + call_refs + capsule["neighbor_call_edge_refs"])
        data_by_target: dict[str, list[str]] = defaultdict(list)
        for data_id, edge in self.data_edges.items():
            data_by_target[edge["target_ref"]].append(data_id)
        for target in data_by_target:
            data_by_target[target].sort(key=lambda item: self._record_order(self.data_edges[item]))
        data_refs = list(capsule["data_edge_refs"])
        seen_data = set(data_refs)
        queue = deque(sorted(selected_targets))
        seen_targets: set[str] = set()
        while queue and len(data_refs) < self.limits["max_data_edges"]:
            target = queue.popleft()
            if target in seen_targets:
                continue
            seen_targets.add(target)
            for data_id in data_by_target.get(target, []):
                if data_id not in seen_data:
                    seen_data.add(data_id)
                    data_refs.append(data_id)
                for source_ref in self.data_edges[data_id]["source_refs"]:
                    if source_ref in self.variables or source_ref in self.guards:
                        queue.append(source_ref)
                if len(data_refs) >= self.limits["max_data_edges"]:
                    break
        reachable_data_total = len(seen_data)
        data_truncated = bool(queue) or reachable_data_total > self.limits["max_data_edges"]

        lifecycle_refs = ordered_unique(
            capsule["lifecycle_fact_refs"]
            + [
                fact_id
                for fact_id, fact in self.lifecycle_facts.items()
                if fact["function_ref"] in function_set
            ]
        )

        variable_candidates = list(capsule["variable_refs"])
        for function_id in function_refs:
            record = self.functions[function_id]
            variable_candidates.append(record["caller_principal_ref"])
            variable_candidates.extend(record["state_read_refs"] + record["state_write_refs"])
            variable_candidates.extend(
                item["variable_ref"] for item in record["parameters"] + record["returns"]
            )
        for guard_id in guard_refs:
            variable_candidates.extend(self.guards[guard_id]["variable_refs"])
        for effect_id in effect_refs:
            effect = self.effects[effect_id]
            variable_candidates.extend(effect["variable_refs"])
            if effect["target_variable_ref"]:
                variable_candidates.append(effect["target_variable_ref"])
        for edge_id in call_refs + capsule["neighbor_call_edge_refs"]:
            edge = self.call_edges[edge_id]
            variable_candidates.extend(edge["destination_variable_refs"])
            for binding in edge["argument_bindings"]:
                variable_candidates.extend(binding["actual_variable_refs"])
                if binding["formal_ref"]:
                    variable_candidates.append(binding["formal_ref"])
        for data_id in data_refs:
            edge = self.data_edges[data_id]
            variable_candidates.extend(item for item in edge["source_refs"] if item in self.variables)
            if edge["target_ref"] in self.variables:
                variable_candidates.append(edge["target_ref"])
        variable_refs = ordered_unique(variable_candidates)
        variable_total = len(variable_refs)
        variable_truncated = variable_total > self.limits["max_variables"]
        variable_refs = variable_refs[: self.limits["max_variables"]]

        unresolved_refs = list(capsule["unresolved_refs"])
        selected_call_set = set(call_refs)
        for unresolved_id, unresolved in self.unresolved.items():
            if (
                unresolved.get("function_ref") in function_set
                or unresolved.get("call_edge_ref") in selected_call_set
            ):
                unresolved_refs.append(unresolved_id)
        unresolved_refs = ordered_unique(unresolved_refs)

        omissions = list(capsule["omissions"])
        if related_total > len(related_refs):
            omissions.append(
                f"policy-neighbor functions limited: kept {len(related_refs)} of {related_total} candidates"
            )
        if secondary_total > len(secondary_refs):
            omissions.append(
                f"secondary-root functions limited: kept {len(secondary_refs)} of {secondary_total} candidates"
            )
        if function_truncated:
            omissions.append(f"combined functions limited: kept {len(function_refs)}")
        for truncated, label, kept, total in (
            (guard_truncated, "guards", len(guard_refs), guard_total),
            (effect_truncated, "effects", len(effect_refs), effect_total),
            (call_truncated, "call edges", len(call_refs), call_total),
            (data_truncated, "data edges", len(data_refs), reachable_data_total),
            (variable_truncated, "variables", len(variable_refs), variable_total),
        ):
            if truncated:
                omissions.append(f"v2 {label} limited: kept {kept} of at least {total}")

        capsule.update(
            {
                "status": "truncated" if omissions else ("complete" if effect_refs else "not_expanded"),
                "entrypoint_refs": entrypoint_refs,
                "function_refs": function_refs,
                "guard_refs": guard_refs,
                "effect_refs": effect_refs,
                "call_edge_refs": call_refs,
                "data_edge_refs": data_refs,
                "lifecycle_fact_refs": lifecycle_refs,
                "variable_refs": variable_refs,
                "unresolved_refs": unresolved_refs,
                "omissions": omissions,
                "counts": {
                    "entrypoints": len(entrypoint_refs),
                    "functions": len(function_refs),
                    "neighbors": len(capsule["neighbor_call_edge_refs"]),
                    "guards": len(guard_refs),
                    "effects": len(effect_refs),
                    "call_edges": len(call_refs),
                    "data_edges": len(data_refs),
                    "lifecycle_facts": len(lifecycle_refs),
                    "variables": len(variable_refs),
                    "unresolved": len(unresolved_refs),
                },
            }
        )
        return capsule

    def _build_capsule(self, focus: dict[str, Any]) -> dict[str, Any]:
        return self._expand_capsule(super()._build_capsule(focus))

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
    extractor = EvidenceFactExtractor(REPO_ROOT, plan_path, plan)
    output = extractor.extract()
    BASE.validate_references(output)

    from jsonschema import Draft202012Validator

    schema_path = REPO_ROOT / "experiments/15-authorization-path-representation-v2/schemas/control-path-facts-v1.schema.json"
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
