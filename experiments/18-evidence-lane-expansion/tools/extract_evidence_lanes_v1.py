#!/usr/bin/env python3
"""Add a generic authorization-evidence lane capsule beside frozen v2.

The selector is deliberately case-agnostic.  It ranks compiled functions from
typed program relations, keeps independent quotas for five evidence roles, and
closes selected modifiers/callees.  The frozen v2 capsules are retained so one
run can measure lane-only selection and the monotone v2+v3 portfolio.
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import hashlib
import importlib.util
import json
from pathlib import Path
import re
from typing import Any, Iterable


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP17_ADAPTER = (
    REPO_ROOT
    / "experiments/17-generic-expansion-validation/tools/extract_with_location_focus_v2.py"
)
EXP17_SHA256 = "5ab650e4d8e00832b6a7f28253e6335ce04b973477a67ddc6cee19046d400cbc"
CONFIG_PATH = (
    REPO_ROOT
    / "experiments/18-evidence-lane-expansion/config/evidence-lanes-v1.json"
)
LANES = ("comparison", "authorization", "effect", "principal_boundary", "cross_root")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


if sha256_file(EXP17_ADAPTER) != EXP17_SHA256:
    raise RuntimeError("experiment-17 identity adapter changed after freeze")

SPEC = importlib.util.spec_from_file_location("exp17_frozen_identity", EXP17_ADAPTER)
if SPEC is None or SPEC.loader is None:  # pragma: no cover
    raise RuntimeError(f"cannot import {EXP17_ADAPTER}")
EXP17 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(EXP17)
BASE = EXP17.V1.EXP16.BASE
CONFIG = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def ordered_unique(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def normalized_type(value: str) -> str:
    value = re.sub(r"\b(memory|storage|calldata)\b", "", value or "")
    value = re.sub(r"uint\d*", "uint", value)
    value = re.sub(r"int\d*", "int", value)
    return re.sub(r"\s+", "", value)


def identifier_tokens(value: str) -> set[str]:
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value or "")
    return {
        token.lower()
        for token in re.split(r"[^A-Za-z0-9]+", value)
        if len(token) >= 3 and not token.isdigit()
    }


class EvidenceLaneExtractor(EXP17.IdentityFallbackExtractor):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._feature_cache: dict[str, dict[str, Any]] = {}
        self._body_hash_cache: dict[str, str | None] = {}
        self._source_bytes: dict[str, bytes] = {}
        self._alias_cache: dict[str, str] | None = None

    def _source_path(self, function_id: str) -> str | None:
        ref = self.functions[function_id].get("source_ref") or {}
        source = self.sources.get(ref.get("source_id"), {})
        return source.get("path")

    def _body_hash(self, function_id: str) -> str | None:
        if function_id in self._body_hash_cache:
            return self._body_hash_cache[function_id]
        record = self.functions[function_id]
        ref = record.get("source_ref") or {}
        source_id = ref.get("source_id")
        path_value = self.sources.get(source_id, {}).get("path") if source_id else None
        if not path_value or ref.get("start") is None or ref.get("length") is None:
            self._body_hash_cache[function_id] = None
            return None
        path = Path(path_value)
        if not path.is_absolute():
            path = REPO_ROOT / path
        if not path.is_file():
            self._body_hash_cache[function_id] = None
            return None
        if path_value not in self._source_bytes:
            self._source_bytes[path_value] = path.read_bytes()
        start = int(ref["start"])
        end = start + int(ref["length"])
        digest = hashlib.sha256(self._source_bytes[path_value][start:end]).hexdigest()
        self._body_hash_cache[function_id] = digest
        return digest

    def _alias_map(self) -> dict[str, str]:
        if self._alias_cache is not None:
            return self._alias_cache
        groups: dict[tuple[str, str, str], list[str]] = defaultdict(list)
        for function_id, record in self.functions.items():
            body_hash = self._body_hash(function_id)
            if body_hash:
                groups[(record["canonical_name"], record["signature"], body_hash)].append(function_id)
        aliases: dict[str, str] = {}
        for members in groups.values():
            targets = [item for item in members if self.functions[item]["target_scope"] == "target"]
            choices = targets or members
            choices.sort(
                key=lambda item: (
                    -int((self._source_path(item) or "").startswith("datasets/test_cases/")),
                    self._record_order(self.functions[item]),
                )
            )
            preferred = choices[0]
            for member in members:
                aliases[member] = preferred
        self._alias_cache = aliases
        return aliases

    def _canonical_ref(self, function_id: str) -> str:
        return self._alias_map().get(function_id, function_id)

    def _variable_key(self, variable_ref: str) -> tuple[str, str, str] | None:
        variable = self.variables.get(variable_ref)
        if not variable:
            return None
        origin = variable.get("origin", "")
        name = variable.get("name") or variable.get("expression") or ""
        if origin in {"temporary", "reference"} or re.fullmatch(r"(?:TMP|REF)_?\d+", name):
            return None
        return (origin, normalized_type(variable.get("type", "")), name)

    def _contract_lineage(self, function_id: str) -> set[str]:
        runtime = self.function_runtime.get(function_id, {})
        contract = runtime.get("contract")
        if contract is None:
            return {self.functions[function_id]["contract"]}
        values = {getattr(contract, "name", self.functions[function_id]["contract"])}
        for inherited in getattr(contract, "inheritance", []) or []:
            values.add(getattr(inherited, "name", str(inherited)))
        return values

    def _features(self, function_id: str) -> dict[str, Any]:
        if function_id in self._feature_cache:
            return self._feature_cache[function_id]
        record = self.functions[function_id]
        state_refs = set(record["state_read_refs"] + record["state_write_refs"])
        state_keys = {key for ref in state_refs if (key := self._variable_key(ref)) is not None}
        modifier_names = {item["name"] for item in record["modifiers"]}
        modifier_refs = {
            item["function_ref"] for item in record["modifiers"] if item.get("function_ref")
        }
        callee_names: set[str] = set()
        callee_contracts: set[str] = set()
        destination_types: set[str] = set()
        call_kinds: set[str] = set()
        used_variable_refs: set[str] = set()
        for edge_id in record["call_edge_refs"]:
            edge = self.call_edges[edge_id]
            call_kinds.add(edge["kind"])
            targets = list(edge["dispatch_candidate_refs"])
            if edge.get("target_function_ref"):
                targets.append(edge["target_function_ref"])
            for target in targets:
                target_record = self.functions.get(target)
                if target_record:
                    callee_names.add(target_record["canonical_name"])
                    callee_contracts.add(target_record["contract"])
            for ref in edge["destination_variable_refs"]:
                variable = self.variables.get(ref)
                if variable:
                    destination_types.add(normalized_type(variable.get("type", "")))
            for binding in edge["argument_bindings"]:
                used_variable_refs.update(binding["actual_variable_refs"])
        effect_kinds: set[str] = set()
        effect_targets: set[tuple[str, str, str]] = set()
        for effect_id in record["effect_refs"]:
            effect = self.effects[effect_id]
            effect_kinds.add(effect["kind"])
            used_variable_refs.update(effect["variable_refs"])
            target_ref = effect.get("target_variable_ref")
            if target_ref and (key := self._variable_key(target_ref)) is not None:
                effect_targets.add(key)
        guard_keys: set[tuple[str, str, str]] = set()
        for guard_id in record["guard_refs"]:
            guard = self.guards[guard_id]
            used_variable_refs.update(guard["variable_refs"])
            for ref in guard["variable_refs"]:
                if (key := self._variable_key(ref)) is not None:
                    guard_keys.add(key)
        unresolved_kinds = {
            self.unresolved[item]["kind"]
            for item in record["unresolved_refs"]
            if item in self.unresolved
        }
        context_sensitive = any(
            self.variables.get(ref, {}).get("origin") == "context" for ref in used_variable_refs
        )
        boundary = bool(
            record["function_kind"] in {"fallback", "receive"}
            or {"delegate_call", "external_call"} & effect_kinds
            or {"assembly_semantics", "low_level_target", "deployment_binding"}
            & unresolved_kinds
        )
        parameter_shape = tuple(
            normalized_type(item["type"]) for item in record.get("parameters", [])
        )
        source_ref = record.get("source_ref") or {}
        feature = {
            "state_refs": state_refs,
            "state_keys": state_keys,
            "modifier_names": modifier_names,
            "modifier_refs": modifier_refs,
            "callee_names": callee_names,
            "callee_contracts": callee_contracts,
            "destination_types": destination_types,
            "call_kinds": call_kinds,
            "effect_kinds": effect_kinds,
            "effect_targets": effect_targets,
            "guard_keys": guard_keys,
            "guard_count": len(record["guard_refs"]),
            "effect_count": len([item for item in effect_kinds if item != "return_value"]),
            "call_count": len(record["call_edge_refs"]),
            "context_sensitive": context_sensitive,
            "boundary": boundary,
            "assembly": "assembly_semantics" in unresolved_kinds,
            "external_entry": bool(record["external_entry"]),
            "function_kind": record["function_kind"],
            "parameter_shape": parameter_shape,
            "contract": record["contract"],
            "lineage": self._contract_lineage(function_id),
            "unit": record["unit_id"],
            "source": source_ref.get("source_id"),
            "line": source_ref.get("line_start"),
            "tokens": identifier_tokens(record["canonical_name"]),
        }
        self._feature_cache[function_id] = feature
        return feature

    def _path_functions(self, focus_ref: str) -> list[str]:
        forward: dict[str, list[str]] = defaultdict(list)
        reverse: dict[str, list[str]] = defaultdict(list)
        for edge in self.call_edges.values():
            source = edge["source_function_ref"]
            targets = list(edge["dispatch_candidate_refs"])
            if edge.get("target_function_ref"):
                targets.append(edge["target_function_ref"])
            for target in ordered_unique(targets):
                forward[source].append(target)
                reverse[target].append(source)

        budget = int(CONFIG["path_budget"])
        depth_limit = int(self.limits.get("max_depth", 8))
        selected: list[str] = []
        seen: set[str] = set()
        queue = deque([(focus_ref, 0, "forward"), (focus_ref, 0, "reverse")])
        while queue and len(selected) < budget:
            current, depth, direction = queue.popleft()
            current = self._canonical_ref(current)
            if current not in seen:
                seen.add(current)
                selected.append(current)
            if depth >= depth_limit:
                continue
            adjacency = forward if direction == "forward" else reverse
            neighbors = sorted(
                ordered_unique(adjacency.get(current, [])),
                key=lambda item: self._record_order(self.functions[item]),
            )
            for neighbor in neighbors:
                if self.functions[neighbor]["implemented"]:
                    queue.append((neighbor, depth + 1, direction))
        return selected

    def _aggregate(self, seeds: list[str]) -> dict[str, Any]:
        features = [self._features(item) for item in seeds]
        aggregate: dict[str, Any] = {
            "state_refs": set(),
            "state_keys": set(),
            "modifier_names": set(),
            "callee_names": set(),
            "callee_contracts": set(),
            "destination_types": set(),
            "effect_targets": set(),
            "guard_keys": set(),
            "contracts": set(),
            "lineages": set(),
            "units": set(),
            "sources": set(),
            "tokens": set(),
            "parameter_shapes": set(),
            "dynamic_boundary": False,
        }
        for feature in features:
            for key in (
                "state_refs",
                "state_keys",
                "modifier_names",
                "callee_names",
                "callee_contracts",
                "destination_types",
                "effect_targets",
                "guard_keys",
                "tokens",
            ):
                aggregate[key].update(feature[key])
            aggregate["lineages"].update(feature["lineage"])
            aggregate["contracts"].add(feature["contract"])
            aggregate["units"].add(feature["unit"])
            if feature["source"]:
                aggregate["sources"].add(feature["source"])
            if feature["parameter_shape"]:
                aggregate["parameter_shapes"].add(feature["parameter_shape"])
            aggregate["dynamic_boundary"] = aggregate["dynamic_boundary"] or feature["boundary"]
        direct: set[str] = set()
        seed_set = set(seeds)
        for edge in self.call_edges.values():
            targets = set(edge["dispatch_candidate_refs"])
            if edge.get("target_function_ref"):
                targets.add(edge["target_function_ref"])
            if edge["source_function_ref"] in seed_set:
                direct.update(targets)
            if targets & seed_set:
                direct.add(edge["source_function_ref"])
        aggregate["direct"] = {self._canonical_ref(item) for item in direct}
        return aggregate

    @staticmethod
    def _shape_similarity(shape: tuple[str, ...], shapes: set[tuple[str, ...]]) -> int:
        if not shape or not shapes:
            return 0
        shape_multiset = sorted(shape)
        if any(shape == other for other in shapes):
            return 3
        if any(shape_multiset == sorted(other) for other in shapes):
            return 2
        address_count = shape_multiset.count("address")
        return int(address_count > 0 and any(sorted(other).count("address") == address_count for other in shapes))

    def _signals(self, function_id: str, aggregate: dict[str, Any]) -> dict[str, int]:
        feature = self._features(function_id)
        line = feature["line"]
        near_source = 0
        if feature["source"] in aggregate["sources"] and line is not None:
            seed_lines = [
                self._features(item)["line"]
                for item in aggregate.get("seed_refs", [])
                if self._features(item)["source"] == feature["source"]
                and self._features(item)["line"] is not None
            ]
            if seed_lines:
                distance = min(abs(int(line) - int(seed_line)) for seed_line in seed_lines)
                near_source = int(distance <= int(self.limits.get("max_source_distance", 400)))
        shared_lineage = int(bool(feature["lineage"] & aggregate["lineages"]))
        return {
            "direct": int(function_id in aggregate["direct"]),
            "shared_state": min(3, len(feature["state_refs"] & aggregate["state_refs"])),
            "shared_state_key": min(3, len(feature["state_keys"] & aggregate["state_keys"])),
            "shared_callee": min(3, len(feature["callee_names"] & aggregate["callee_names"])),
            "shared_callee_contract": min(
                3, len(feature["callee_contracts"] & aggregate["callee_contracts"])
            ),
            "shared_destination": min(
                3, len(feature["destination_types"] & aggregate["destination_types"])
            ),
            "shared_effect_target": min(
                3, len(feature["effect_targets"] & aggregate["effect_targets"])
            ),
            "shared_modifier": min(
                2, len(feature["modifier_names"] & aggregate["modifier_names"])
            ),
            "shared_guard": min(2, len(feature["guard_keys"] & aggregate["guard_keys"])),
            "same_contract": int(feature["contract"] in aggregate["contracts"]),
            "shared_lineage": shared_lineage,
            "same_unit": int(feature["unit"] in aggregate["units"]),
            "same_source": int(feature["source"] in aggregate["sources"]),
            "near_source": near_source,
            "lexical": min(3, len(feature["tokens"] & aggregate["tokens"])),
            "shape": self._shape_similarity(feature["parameter_shape"], aggregate["parameter_shapes"]),
        }

    @staticmethod
    def _relation_score(signals: dict[str, int]) -> int:
        return (
            14 * signals["direct"]
            + 9 * signals["shared_state"]
            + 7 * signals["shared_state_key"]
            + 8 * signals["shared_callee"]
            + 4 * signals["shared_callee_contract"]
            + 3 * signals["shared_destination"]
            + 8 * signals["shared_effect_target"]
            + 6 * signals["shared_modifier"]
            + 4 * signals["shared_guard"]
            + 5 * signals["same_contract"]
            + 6 * signals["shared_lineage"]
            + 2 * signals["same_unit"]
            + 2 * signals["same_source"]
            + signals["near_source"]
            + 2 * signals["lexical"]
            + 3 * signals["shape"]
        )

    def _lane_score(
        self, lane: str, function_id: str, aggregate: dict[str, Any]
    ) -> int | None:
        feature = self._features(function_id)
        signals = self._signals(function_id, aggregate)
        relation = self._relation_score(signals)
        structured_relation = any(
            signals[key]
            for key in (
                "direct",
                "shared_state",
                "shared_state_key",
                "shared_callee",
                "shared_callee_contract",
                "shared_effect_target",
                "shared_modifier",
                "same_contract",
                "shared_lineage",
                "shape",
            )
        )
        weak_relation = structured_relation or signals["same_source"] or signals["lexical"]
        impactful = feature["effect_count"] > 0 or feature["call_count"] > 0
        if lane == "comparison":
            if not structured_relation:
                return None
            paired_entry = int(
                signals["shared_state"]
                and signals["shape"] >= 2
                and signals["same_contract"]
            )
            local_pair = int(signals["same_contract"] and signals["near_source"])
            return (
                relation
                + 30 * paired_entry
                + 10 * local_pair
                + 5 * int(feature["external_entry"])
                + 3 * impactful
                + feature["guard_count"]
            )
        if lane == "authorization":
            if not (feature["guard_count"] or feature["function_kind"] == "modifier"):
                return None
            if not weak_relation:
                return None
            return relation + 8 * int(feature["function_kind"] == "modifier") + 3 * feature["guard_count"]
        if lane == "effect":
            if not impactful or not weak_relation:
                return None
            return relation + 5 * feature["effect_count"] + 2 * feature["call_count"] + 3 * int(feature["external_entry"])
        if lane == "principal_boundary":
            if not (feature["context_sensitive"] or feature["boundary"] or feature["assembly"]):
                return None
            if not (weak_relation or aggregate["dynamic_boundary"]):
                return None
            return (
                relation
                + 10 * int(feature["boundary"])
                + 8 * int(feature["context_sensitive"])
                + 6 * int(feature["assembly"])
                + 4 * int(feature["external_entry"])
            )
        if lane == "cross_root":
            if feature["unit"] in aggregate["units"]:
                return None
            if not (impactful or feature["guard_count"] or feature["boundary"]):
                return None
            if not (structured_relation or aggregate["dynamic_boundary"] or signals["lexical"]):
                return None
            return relation + 9 + 4 * int(feature["external_entry"]) + 3 * impactful
        raise ValueError(f"unknown lane: {lane}")

    def _rank_lane(
        self, lane: str, seeds: list[str], excluded: set[str], quota: int
    ) -> list[str]:
        aggregate = self._aggregate(seeds)
        aggregate["seed_refs"] = seeds
        ranked: list[tuple[int, str]] = []
        seen_aliases: set[str] = set()
        for raw_id, record in self.functions.items():
            function_id = self._canonical_ref(raw_id)
            if function_id in seen_aliases or function_id in excluded:
                continue
            seen_aliases.add(function_id)
            record = self.functions[function_id]
            if record["target_scope"] != "target" or not record["implemented"]:
                continue
            score = self._lane_score(lane, function_id, aggregate)
            if score is not None:
                ranked.append((score, function_id))
        ranked.sort(
            key=lambda item: (-item[0], self._record_order(self.functions[item[1]]))
        )
        cap = int(CONFIG["max_per_contract_per_lane"])
        selected: list[str] = []
        per_contract: dict[tuple[str, str], int] = defaultdict(int)
        for _, function_id in ranked:
            feature = self._features(function_id)
            key = (feature["unit"], feature["contract"])
            if per_contract[key] >= cap:
                continue
            per_contract[key] += 1
            selected.append(function_id)
            if len(selected) >= quota:
                return selected
        if len(selected) < quota:
            for _, function_id in ranked:
                if function_id not in selected:
                    selected.append(function_id)
                    if len(selected) >= quota:
                        break
        return selected

    @staticmethod
    def _interleave(values: dict[str, list[str]]) -> list[str]:
        result: list[str] = []
        offset = 0
        while True:
            progressed = False
            for lane in LANES:
                items = values.get(lane, [])
                if offset < len(items):
                    result.append(items[offset])
                    progressed = True
            if not progressed:
                break
            offset += 1
        return ordered_unique(result)

    def _closure_functions(self, seeds: list[str], excluded: set[str]) -> list[str]:
        candidates: list[tuple[int, str]] = []
        for function_id in seeds:
            record = self.functions[function_id]
            for modifier in record["modifiers"]:
                target = modifier.get("function_ref")
                if target:
                    candidates.append((0, self._canonical_ref(target)))
            for edge_id in record["call_edge_refs"]:
                edge = self.call_edges[edge_id]
                targets = list(edge["dispatch_candidate_refs"])
                if edge.get("target_function_ref"):
                    targets.insert(0, edge["target_function_ref"])
                for target in targets:
                    candidates.append((1, self._canonical_ref(target)))
        candidates.sort(
            key=lambda item: (
                item[0],
                -int(self.functions[item[1]]["target_scope"] == "target"),
                self._record_order(self.functions[item[1]]),
            )
        )
        return ordered_unique(
            item
            for _, item in candidates
            if item not in excluded and self.functions[item]["implemented"]
        )[: int(CONFIG["closure_budget"])]

    def _round_robin_function_refs(
        self, function_refs: list[str], field: str, limit: int
    ) -> tuple[list[str], int]:
        per_function = [list(self.functions[item][field]) for item in function_refs]
        total = len(ordered_unique(item for values in per_function for item in values))
        selected: list[str] = []
        offset = 0
        while len(selected) < limit:
            progressed = False
            for values in per_function:
                if offset < len(values):
                    selected.append(values[offset])
                    progressed = True
                    if len(ordered_unique(selected)) >= limit:
                        break
            if not progressed:
                break
            offset += 1
        return ordered_unique(selected)[:limit], total

    def _build_lane_capsule(self, baseline: dict[str, Any]) -> dict[str, Any]:
        focus_ref = self._canonical_ref(baseline["focus_function_ref"])
        path_refs = self._path_functions(focus_ref)
        selected = ordered_unique([focus_ref] + path_refs)
        selected_set = set(selected)

        first: dict[str, list[str]] = {}
        for lane in LANES:
            first[lane] = self._rank_lane(
                lane,
                selected,
                selected_set,
                int(CONFIG["first_hop_quotas"][lane]),
            )
        first_refs = self._interleave(first)
        selected.extend(item for item in first_refs if item not in selected_set)
        selected_set.update(first_refs)

        closure_refs = self._closure_functions(selected, selected_set)
        selected.extend(closure_refs)
        selected_set.update(closure_refs)

        second: dict[str, list[str]] = {}
        for lane in LANES:
            second[lane] = self._rank_lane(
                lane,
                selected,
                selected_set,
                int(CONFIG["second_hop_quotas"][lane]),
            )
        second_refs = self._interleave(second)
        selected.extend(item for item in second_refs if item not in selected_set)
        selected_set.update(second_refs)

        max_functions = int(self.limits["max_functions"])
        function_truncated = len(selected) > max_functions
        function_refs = selected[:max_functions]
        function_set = set(function_refs)
        entrypoint_refs = [
            item
            for item in function_refs
            if self.functions[item]["external_entry"]
            and self.functions[item]["target_scope"] == "target"
        ]

        guard_refs, guard_total = self._round_robin_function_refs(
            function_refs, "guard_refs", int(self.limits["max_guards"])
        )
        effect_refs, effect_total = self._round_robin_function_refs(
            function_refs, "effect_refs", int(self.limits["max_effects"])
        )
        call_refs, call_total = self._round_robin_function_refs(
            function_refs, "call_edge_refs", int(self.limits["max_call_edges"])
        )

        reverse_neighbors: list[str] = []
        for edge_id, edge in self.call_edges.items():
            targets = set(edge["dispatch_candidate_refs"])
            if edge.get("target_function_ref"):
                targets.add(edge["target_function_ref"])
            if edge["source_function_ref"] not in function_set and targets & function_set:
                reverse_neighbors.append(edge_id)
        reverse_neighbors.sort(key=lambda item: self._record_order(self.call_edges[item]))
        neighbor_total = len(reverse_neighbors)
        neighbor_refs = reverse_neighbors[: int(self.limits["max_neighbors"])]

        selected_targets = ordered_unique(effect_refs + guard_refs + call_refs + neighbor_refs)
        data_by_target: dict[str, list[str]] = defaultdict(list)
        for data_id, edge in self.data_edges.items():
            data_by_target[edge["target_ref"]].append(data_id)
        for target in data_by_target:
            data_by_target[target].sort(key=lambda item: self._record_order(self.data_edges[item]))
        data_refs: list[str] = []
        seen_data: set[str] = set()
        queue = deque(selected_targets)
        seen_targets: set[str] = set()
        while queue and len(data_refs) < int(self.limits["max_data_edges"]):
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
                if len(data_refs) >= int(self.limits["max_data_edges"]):
                    break
        data_truncated = bool(queue)

        lifecycle_refs = ordered_unique(
            fact_id
            for fact_id, fact in self.lifecycle_facts.items()
            if fact["function_ref"] in function_set
        )
        variable_candidates: list[str] = []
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
            if effect.get("target_variable_ref"):
                variable_candidates.append(effect["target_variable_ref"])
        for edge_id in call_refs + neighbor_refs:
            edge = self.call_edges[edge_id]
            variable_candidates.extend(edge["destination_variable_refs"])
            for binding in edge["argument_bindings"]:
                variable_candidates.extend(binding["actual_variable_refs"])
                if binding.get("formal_ref"):
                    variable_candidates.append(binding["formal_ref"])
        for data_id in data_refs:
            edge = self.data_edges[data_id]
            variable_candidates.extend(item for item in edge["source_refs"] if item in self.variables)
            if edge["target_ref"] in self.variables:
                variable_candidates.append(edge["target_ref"])
        variable_candidates = ordered_unique(variable_candidates)
        variable_total = len(variable_candidates)
        variable_refs = variable_candidates[: int(self.limits["max_variables"])]

        selected_call_set = set(call_refs)
        unresolved_refs = ordered_unique(
            unresolved_id
            for unresolved_id, unresolved in self.unresolved.items()
            if unresolved.get("function_ref") in function_set
            or unresolved.get("call_edge_ref") in selected_call_set
        )
        omissions: list[str] = []
        lane_counts = {
            lane: len(ordered_unique(first[lane] + second[lane])) for lane in LANES
        }
        for lane in LANES:
            expected = int(CONFIG["first_hop_quotas"][lane]) + int(
                CONFIG["second_hop_quotas"][lane]
            )
            if lane_counts[lane] < expected:
                omissions.append(
                    f"v3 {lane} frontier exhausted: selected {lane_counts[lane]} of quota {expected}"
                )
        if function_truncated:
            omissions.append(f"v3 lane functions limited: kept {len(function_refs)} of {len(selected)}")
        for label, kept, total in (
            ("neighbors", len(neighbor_refs), neighbor_total),
            ("guards", len(guard_refs), guard_total),
            ("effects", len(effect_refs), effect_total),
            ("call edges", len(call_refs), call_total),
            ("variables", len(variable_refs), variable_total),
        ):
            if kept < total:
                omissions.append(f"v3 {label} limited: kept {kept} of {total}")
        if data_truncated:
            omissions.append(f"v3 data edges limited: kept {len(data_refs)}")

        limits = dict(self.limits)
        limits.update(
            {
                "v3_path_budget": int(CONFIG["path_budget"]),
                "v3_closure_budget": int(CONFIG["closure_budget"]),
                "v3_relation_hops": int(CONFIG["relation_hops"]),
                "v3_max_per_contract": int(CONFIG["max_per_contract_per_lane"]),
                "v3_lane_functions": max_functions,
            }
        )
        capsule_id = BASE.stable_id("capsule-v3-lanes", focus_ref, CONFIG, self.limits)
        if omissions:
            unresolved_id = BASE.stable_id("unresolved", capsule_id, "truncation")
            self.unresolved[unresolved_id] = {
                "id": unresolved_id,
                "kind": "truncation",
                "function_ref": focus_ref,
                "call_edge_ref": None,
                "reason": "; ".join(omissions),
                "required_evidence": "manual_resolution",
                "source_ref": self.functions[focus_ref]["source_ref"],
            }
            unresolved_refs.append(unresolved_id)
        counts = {
            "entrypoints": len(entrypoint_refs),
            "functions": len(function_refs),
            "neighbors": len(neighbor_refs),
            "guards": len(guard_refs),
            "effects": len(effect_refs),
            "call_edges": len(call_refs),
            "data_edges": len(data_refs),
            "lifecycle_facts": len(lifecycle_refs),
            "variables": len(variable_refs),
            "unresolved": len(unresolved_refs),
            **{f"lane_{lane}": count for lane, count in lane_counts.items()},
        }
        return {
            "id": capsule_id,
            "focus_function_ref": focus_ref,
            "status": "truncated" if omissions else ("complete" if effect_refs else "not_expanded"),
            "entrypoint_refs": ordered_unique(entrypoint_refs),
            "function_refs": ordered_unique(function_refs),
            "neighbor_call_edge_refs": ordered_unique(neighbor_refs),
            "guard_refs": ordered_unique(guard_refs),
            "effect_refs": ordered_unique(effect_refs),
            "call_edge_refs": ordered_unique(call_refs),
            "data_edge_refs": ordered_unique(data_refs),
            "lifecycle_fact_refs": ordered_unique(lifecycle_refs),
            "variable_refs": ordered_unique(variable_refs),
            "unresolved_refs": ordered_unique(unresolved_refs),
            "limits": dict(sorted(limits.items())),
            "counts": counts,
            "omissions": omissions,
        }

    def extract(self) -> dict[str, Any]:
        output = super().extract()
        baseline_capsules = list(output["capsules"])
        lane_capsules = [self._build_lane_capsule(item) for item in baseline_capsules]
        capsules = baseline_capsules + lane_capsules
        projection = self._project_output(capsules)
        for key, value in projection.items():
            output[key] = value
        output["capsules"] = sorted(capsules, key=lambda item: item["id"])
        output["provenance"]["extractor_sha256"] = self._hash(Path(__file__))
        output["metrics"].update(
            {
                "emitted_functions": len(projection["functions"]),
                "emitted_variables": len(projection["variables"]),
                "emitted_guards": len(projection["guards"]),
                "emitted_effects": len(projection["effects"]),
                "emitted_call_edges": len(projection["call_edges"]),
                "emitted_data_edges": len(projection["data_edges"]),
                "emitted_lifecycle_facts": len(projection["lifecycle_facts"]),
                "emitted_unresolved": len(projection["unresolved"]),
                "capsules": len(capsules),
            }
        )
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
    extractor = EvidenceLaneExtractor(REPO_ROOT, plan_path, plan)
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
