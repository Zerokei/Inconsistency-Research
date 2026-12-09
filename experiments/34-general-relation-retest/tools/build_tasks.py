#!/usr/bin/env python3
"""Build general, source-first authorization relation tasks for experiment 34."""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import importlib.util
import math
from pathlib import Path
import re
import sys
from typing import Any, Iterable

from common34 import (
    EXP_DIR,
    REPO_ROOT,
    canonical_bytes,
    handoff26,
    load_json,
    rel,
    repo_path,
    sha256_bytes,
    sha256_file,
    source_text,
    stable_id,
    verify,
    virtual_path,
    write_json,
)


CONFIG = EXP_DIR / "config/task-generator-v1.json"
ORACLE = EXP_DIR / "evaluation/oracle-v1.json"
ATOM_DIR = EXP_DIR / "results/atoms-v1"
PACKET_DIR = EXP_DIR / "results/packets-v1"
INPUT_DIR = EXP_DIR / "inputs/packets-v1"
INDEX = EXP_DIR / "results/task-index-v1.json"
EVIDENCE = EXP_DIR / "evaluation/evidence-v1.json"
TRANSFER = EXP_DIR / "evaluation/frozen-system-transfer-v1.json"


def load_config(path: Path = CONFIG) -> dict[str, Any]:
    config = load_json(path)
    if config["status"] != "frozen_before_materialization":
        raise RuntimeError("task generator config is not frozen")
    verify(config["dataset_manifest"]["path"], config["dataset_manifest"]["sha256"])
    verify(config["selection"]["path"], config["selection"]["sha256"])
    verify(config["static_handoff"]["config_path"], config["static_handoff"]["config_sha256"])
    verify(config["static_handoff"]["sample_registry_path"], config["static_handoff"]["sample_registry_sha256"])
    for binding in config["prior_system"].values():
        verify(binding["path"], binding["sha256"])
    if config.get("model_calls") != 0:
        raise RuntimeError("task generation must remain zero-model")
    return config


def source_key(function: dict[str, Any]) -> tuple[str, int, int]:
    ref = function.get("source_ref") or {}
    return (str(ref.get("source_id", "")), int(ref.get("start", -1)), int(ref.get("length", -1)))


class ProjectView:
    def __init__(self, ctx: Any, config: dict[str, Any]):
        self.ctx = ctx
        self.config = config
        grouped: dict[tuple[str, int, int], list[dict[str, Any]]] = defaultdict(list)
        for function in ctx.functions.values():
            if function.get("implemented", True) and function.get("source_ref"):
                grouped[source_key(function)].append(function)
        self.functions: dict[str, dict[str, Any]] = {}
        self.alias_to_ref: dict[str, str] = {}
        for records in grouped.values():
            records.sort(
                key=lambda item: (
                    item.get("target_scope") != "target",
                    not item.get("external_entry", False),
                    item["id"],
                )
            )
            chosen = records[0]
            self.functions[chosen["id"]] = chosen
            for record in records:
                self.alias_to_ref[record["id"]] = chosen["id"]
        self.texts = {ref: source_text(ctx, function) for ref, function in self.functions.items()}
        self.adjacency: dict[str, set[str]] = defaultdict(set)
        self.reverse: dict[str, set[str]] = defaultdict(set)
        for raw_source, raw_targets in ctx.graph.adjacency.items():
            source = self.alias_to_ref.get(raw_source)
            if not source:
                continue
            for raw_target in raw_targets:
                target = self.alias_to_ref.get(raw_target)
                if target and target != source:
                    self.adjacency[source].add(target)
                    self.reverse[target].add(source)
        self.effect_kinds: dict[str, set[str]] = defaultdict(set)
        for raw_ref, effects in ctx.effects_by_function.items():
            ref = self.alias_to_ref.get(raw_ref)
            if ref:
                self.effect_kinds[ref].update(item.get("kind", "") for item in effects)
        self.guard_expressions: dict[str, list[str]] = defaultdict(list)
        for raw_ref, guards in ctx.guards_by_function.items():
            ref = self.alias_to_ref.get(raw_ref)
            if ref:
                self.guard_expressions[ref].extend(str(item.get("expression", "")) for item in guards)
        self.sensitive_kinds = set(config["sensitive_effect_kinds"])

    def forward_distances(self, root: str, radius: int | None = None) -> dict[str, int]:
        limit = int(radius if radius is not None else self.config["limits"]["forward_radius"])
        distances = {root: 0}
        queue = deque([root])
        while queue:
            current = queue.popleft()
            if distances[current] >= limit:
                continue
            for target in sorted(self.adjacency.get(current, set())):
                if target not in distances:
                    distances[target] = distances[current] + 1
                    queue.append(target)
        return distances

    def shortest_path(self, source: str, target: str, radius: int | None = None) -> list[str]:
        limit = int(radius if radius is not None else self.config["limits"]["forward_radius"])
        parents: dict[str, str | None] = {source: None}
        queue = deque([source])
        while queue:
            current = queue.popleft()
            if current == target:
                break
            depth = 0
            cursor: str | None = current
            while cursor is not None:
                cursor = parents[cursor]
                depth += 1
            if depth - 1 >= limit:
                continue
            for neighbor in sorted(self.adjacency.get(current, set())):
                if neighbor not in parents:
                    parents[neighbor] = current
                    queue.append(neighbor)
        if target not in parents:
            return []
        path = []
        cursor: str | None = target
        while cursor is not None:
            path.append(cursor)
            cursor = parents[cursor]
        return list(reversed(path))

    def sensitive(self, ref: str) -> bool:
        return bool(self.effect_kinds.get(ref, set()) & self.sensitive_kinds)

    def reachable_sensitive(self, root: str, radius: int | None = None) -> list[str]:
        distances = self.forward_distances(root, radius)
        rows = [ref for ref in distances if self.sensitive(ref)]
        rows.sort(key=lambda ref: (distances[ref], self.functions[ref]["canonical_name"], ref))
        return rows

    def external(self, ref: str) -> bool:
        function = self.functions.get(ref, {})
        return bool(function.get("external_entry") and function.get("function_kind") != "constructor")

    def nearest_entries(self, root: str, radius: int = 5) -> list[str]:
        if self.external(root):
            return [root]
        distances = {root: 0}
        queue = deque([root])
        found: list[tuple[int, str, str]] = []
        while queue:
            current = queue.popleft()
            distance = distances[current]
            if distance >= radius:
                continue
            for parent in sorted(self.reverse.get(current, set())):
                if parent in distances:
                    continue
                distances[parent] = distance + 1
                if self.external(parent):
                    found.append((distance + 1, self.functions[parent]["canonical_name"], parent))
                else:
                    queue.append(parent)
        if not found:
            return []
        minimum = min(item[0] for item in found)
        return [item[2] for item in sorted(found) if item[0] == minimum]

    def source_unit(self, ref: str) -> dict[str, Any]:
        function = self.functions[ref]
        source_ref = function["source_ref"]
        text = self.texts[ref]
        return {
            "source_unit_ref": stable_id("source34", self.ctx.sample_id, *source_key(function)),
            "function_ref": ref,
            "canonical_name": function["canonical_name"],
            "contract": function.get("contract"),
            "signature": function.get("signature"),
            "function_kind": function.get("function_kind"),
            "visibility": function.get("visibility"),
            "external_entry": bool(function.get("external_entry")),
            "virtual_path": virtual_path(self.ctx, source_ref),
            "source_ref": {key: source_ref.get(key) for key in ("source_id", "start", "length", "line_start", "line_end")},
            "source_sha256": self.ctx.project.source_records[source_ref["source_id"]]["sha256"],
            "text_sha256": sha256_bytes(text.encode("utf-8")),
            "source_text": text,
        }

    def entry_handle(self, ref: str) -> str:
        function = self.functions[ref]
        return stable_id("entry34", self.ctx.sample_id, *source_key(function))


def source_set_for_paths(view: ProjectView, roots: Iterable[str], effects: Iterable[str]) -> set[str]:
    result = set(roots)
    for root in roots:
        for effect in effects:
            result.update(view.shortest_path(root, effect))
    return {ref for ref in result if ref in view.functions}


def make_atom(
    view: ProjectView,
    *,
    family: str,
    relation_key: dict[str, Any],
    source_refs: Iterable[str],
    entry_refs: Iterable[str],
    question: str,
    basis: list[str],
    score: int,
) -> dict[str, Any] | None:
    sources = sorted(
        {ref for ref in source_refs if ref in view.functions},
        key=lambda ref: (view.functions[ref]["canonical_name"], ref),
    )
    entries = sorted(
        {ref for ref in entry_refs if ref in view.functions and view.external(ref)},
        key=lambda ref: (view.functions[ref]["canonical_name"], ref),
    )
    if not sources or not entries:
        return None
    unit_refs = [view.source_unit(ref)["source_unit_ref"] for ref in sources]
    atom_id = stable_id("atom34", view.ctx.snapshot_sha256, family, relation_key, sources)
    return {
        "schema_version": "general-authorization-relation-v1",
        "atom_id": atom_id,
        "sample_id": view.ctx.sample_id,
        "opaque_project_id": stable_id("project34", view.ctx.sample_id, view.ctx.snapshot_sha256),
        "family": family,
        "relation_key": relation_key,
        "entry_function_refs": entries,
        "entry_refs": [view.entry_handle(ref) for ref in entries],
        "source_function_refs": sources,
        "source_function_names": [view.functions[ref]["canonical_name"] for ref in sources],
        "source_unit_refs": unit_refs,
        "source_bytes": sum(len(view.texts[ref].encode("utf-8")) for ref in sources),
        "estimated_source_tokens": math.ceil(sum(len(view.texts[ref].encode("utf-8")) for ref in sources) / 4),
        "question": question,
        "mechanical_basis": basis,
        "expected_authorization_inferred": False,
        "selection_score": score,
    }


def modifier_atoms(view: ProjectView) -> list[dict[str, Any]]:
    actor = re.compile(r"(?:msg\.sender|_msgSender\s*\(|\bcaller\s*\(\s*\)|tx\.origin)")
    comparison = re.compile(r"(?:==|!=)")
    enforcement = re.compile(r"\b(?:require|revert|assert)\b|\bif\s*\(")
    rows: list[dict[str, Any]] = []
    for ref, function in view.functions.items():
        if function.get("function_kind") != "modifier":
            continue
        text = view.texts[ref]
        if not actor.search(text) or not comparison.search(text) or enforcement.search(text):
            continue
        callers = sorted(parent for parent in view.reverse.get(ref, set()) if view.external(parent))
        if not callers:
            continue
        effects = []
        for caller in callers:
            effects.extend(view.reachable_sensitive(caller))
        effects = list(dict.fromkeys(effects))[:6]
        sources = source_set_for_paths(view, [*callers, ref], effects)
        atom = make_atom(
            view,
            family="modifier_enforcement",
            relation_key={"modifier": ref, "protected_entries": callers},
            source_refs=sources,
            entry_refs=callers,
            question=(
                f"Inspect modifier {function['canonical_name']} as executable enforcement, then trace every supplied "
                "entry to its concrete effects. Does a failed caller comparison necessarily stop execution, or is it "
                "only evaluated? Keep standard mint/transfer invariants as possible benign boundaries."
            ),
            basis=["caller_comparison_in_modifier", "no_local_revert_require_assert_or_branch", "modifier_to_effect_path"],
            score=100 + 10 * len(callers) + len(effects),
        )
        if atom:
            rows.append(atom)
    rows.sort(key=lambda item: (-item["selection_score"], item["atom_id"]))
    return rows[: int(view.config["limits"]["max_modifier_atoms"])]


def privileged_atoms(view: ProjectView) -> list[dict[str, Any]]:
    name_pattern = re.compile(view.config["privileged_name_pattern"], re.IGNORECASE)
    actor_pattern = re.compile(r"(?:msg\.sender|_msgSender\s*\(|hasRole\s*\(|onlyOwner|onlyAdmin|_checkOwner\s*\()")
    rows: list[dict[str, Any]] = []
    for ref, function in view.functions.items():
        if not view.external(ref) or function.get("target_scope") != "target":
            continue
        short_name = function["canonical_name"].split(".")[-1]
        if not name_pattern.search(short_name):
            continue
        effects = view.reachable_sensitive(ref)[:8]
        if not effects:
            continue
        sources = source_set_for_paths(view, [ref], effects)
        combined = "\n".join(view.texts[item] for item in sources)
        no_actor_guard = not actor_pattern.search(combined)
        severe = any(view.effect_kinds[item] & {"delegate_call", "selfdestruct", "contract_creation"} for item in effects)
        upgrade = "upgrade" in short_name.lower() or "implementation" in short_name.lower()
        atom = make_atom(
            view,
            family="privileged_transition",
            relation_key={"entry": ref, "effect_domain": effects},
            source_refs=sources,
            entry_refs=[ref],
            question=(
                f"Trace {function['canonical_name']} to the selected privileged state or code effects. Enumerate which "
                "checks constrain the initiating principal and which only establish proxy context, deployment provenance, "
                "target membership or implementation validity. Determine whether caller authority is source-confirmed."
            ),
            basis=["privileged_operation_name", "bounded_sensitive_effect_reachability", "principal_vs_integrity_check_separation"],
            score=(60 if no_actor_guard else 0) + (30 if upgrade else 0) + (20 if severe else 0) + len(effects),
        )
        if atom:
            rows.append(atom)
    rows.sort(key=lambda item: (-item["selection_score"], item["atom_id"]))
    return rows[: int(view.config["limits"]["max_privileged_atoms"])]


def shared_route_atoms(view: ProjectView) -> list[dict[str, Any]]:
    asset_pattern = re.compile(view.config["asset_name_pattern"], re.IGNORECASE)
    rows: list[dict[str, Any]] = []
    for callee, function in view.functions.items():
        if view.external(callee):
            continue
        direct_routes = sorted(parent for parent in view.reverse.get(callee, set()) if view.external(parent))
        if len(direct_routes) < 2:
            continue
        effects = view.reachable_sensitive(callee)[:8]
        if not effects:
            continue
        names = " ".join([function["canonical_name"], *(view.functions[item]["canonical_name"] for item in direct_routes)])
        if not asset_pattern.search(names):
            continue
        upstream: set[str] = set()
        for route in direct_routes:
            upstream.update(parent for parent in view.reverse.get(route, set()) if view.external(parent))
        entries = sorted(set(direct_routes) | upstream)
        sources = source_set_for_paths(view, [callee, *direct_routes], effects) | upstream
        role_tokens = set(re.findall(r"\b[A-Z][A-Z0-9_]*(?:ROLE|RESTRICTED)[A-Z0-9_]*\b", view.texts[callee]))
        if role_tokens:
            related = [
                ref
                for ref, text in view.texts.items()
                if ref not in sources and any(token in text for token in role_tokens)
            ]
            related.sort(key=lambda ref: (view.functions[ref]["contract"] != function["contract"], view.functions[ref]["canonical_name"]))
            sources.update(related[:3])
        route_identity_forms = {
            form
            for route in direct_routes
            for form in (
                ("tx.origin",) if "tx.origin" in view.texts[route] else ()
            ) + (
                ("msg.sender",) if "msg.sender" in view.texts[route] else ()
            ) + (
                ("effective_sender_helper",) if re.search(r"(?:_msgSender|msgSender)\s*\(", view.texts[route]) else ()
            )
        }
        identity_diversity = len(route_identity_forms) >= 2
        atom = make_atom(
            view,
            family="shared_effect_routes",
            relation_key={"shared_callee": callee, "direct_routes": direct_routes, "upstream_routes": sorted(upstream)},
            source_refs=sources,
            entry_refs=entries,
            question=(
                f"Compare every supplied public route into shared effect domain {function['canonical_name']}. Trace caller, "
                "owner/affected subject, beneficiary and address-argument bindings, plus workflow steps performed before "
                "or after the shared call. Determine whether one route bypasses a required principal constraint or whether "
                "it is an intentionally separate direct-use interface."
            ),
            basis=[
                "multiple_external_routes_to_shared_callee",
                "asset_or_control_effect_domain",
                "route_argument_and_workflow_comparison",
                *( ["distinct_caller_identity_forms"] if identity_diversity else [] ),
            ],
            score=80 + 10 * len(direct_routes) + 5 * len(upstream) + len(effects) + len(role_tokens) + (80 if identity_diversity else 0),
        )
        if atom:
            rows.append(atom)
    rows.sort(key=lambda item: (-item["selection_score"], item["atom_id"]))
    return rows[: int(view.config["limits"]["max_shared_route_atoms"])]


def storage_alias_records(view: ProjectView) -> list[dict[str, Any]]:
    field_terms = ("owner", "admin", "bidder", "sender", "recipient", "beneficiary", "operator", "delegate", "borrower", "lender", "user", "account")
    declaration = re.compile(r"\b[A-Za-z_][A-Za-z0-9_.]*(?:\[[^;]+\])?\s+storage\s+(?P<alias>[A-Za-z_]\w*)\s*=")
    assignment = re.compile(r"\b(?P<alias>[A-Za-z_]\w*)\.(?P<field>[A-Za-z_]\w*)\s*(?<![=!<>])=(?!=)\s*(?P<rhs>[^;]+);", re.IGNORECASE)
    records = []
    for ref, text in view.texts.items():
        aliases = {match.group("alias") for match in declaration.finditer(text)}
        for match in assignment.finditer(text):
            if match.group("alias") in aliases and any(term in match.group("field").lower() for term in field_terms):
                records.append(
                    {
                        "writer": ref,
                        "alias": match.group("alias"),
                        "field": match.group("field"),
                        "rhs": " ".join(match.group("rhs").split()),
                    }
                )
    return records


def stored_principal_atoms(view: ProjectView) -> list[dict[str, Any]]:
    effect_pattern = re.compile(r"\b(?:transfer|send|withdraw|redeem|liquidat|burn|mint|claim|settle|execute)[A-Za-z0-9_]*\s*\(", re.IGNORECASE)
    subject_pattern = re.compile(r"\b(?:sender|recipient|beneficiary|owner|bidder|account|user|borrower|to|from)\b", re.IGNORECASE)
    declaration_template = r"\bstorage\s+{alias}\s*="
    grouped: dict[tuple[str, str, str], dict[str, Any]] = {}
    for record in storage_alias_records(view):
        if "address(0)" in record["rhs"].replace(" ", ""):
            continue
        key = (record["writer"], record["alias"], record["field"].lower())
        grouped[key] = record
    rows: list[dict[str, Any]] = []
    for record in grouped.values():
        writer = record["writer"]
        alias = record["alias"]
        field = record["field"]
        consumers = []
        for ref, text in view.texts.items():
            if ref == writer or view.functions[ref].get("contract") != view.functions[writer].get("contract"):
                continue
            if not re.search(declaration_template.format(alias=re.escape(alias)), text):
                continue
            if effect_pattern.search(text) and subject_pattern.search(text):
                consumers.append(ref)
        consumers.sort(
            key=lambda ref: (
                -len(effect_pattern.findall(view.texts[ref])),
                -int(bool(re.search(r"(?:erc721|nft|collateral)", view.texts[ref], re.IGNORECASE))),
                -int(bool(re.search(r"(?:transferOut|liquidat)", view.texts[ref], re.IGNORECASE))),
                view.functions[ref]["canonical_name"],
            )
        )
        consumers = consumers[:4]
        if not consumers:
            continue
        entries = set(view.nearest_entries(writer))
        for consumer in consumers:
            entries.update(view.nearest_entries(consumer))
        sources = {writer, *consumers}
        for consumer in consumers:
            effects = view.reachable_sensitive(consumer, 1)[:4]
            sources.update(source_set_for_paths(view, [consumer], effects))
        atom = make_atom(
            view,
            family="stored_principal_effect",
            relation_key={**record, "consumers": consumers},
            source_refs=sources,
            entry_refs=entries,
            question=(
                f"Trace persisted principal field {alias}.{field}, written as `{record['rhs']}`, into every supplied later "
                "effect route. Compare the recorded authority/beneficiary with the address that receives or controls the "
                "later asset effect; identify any missing equality or explain why a different recipient is legitimate."
            ),
            basis=["function_local_storage_alias", "address_like_field_write", "same_contract_alias_read_with_asset_effect"],
            score=90 + 10 * len(consumers) + len(entries),
        )
        if atom:
            rows.append(atom)
    rows.sort(key=lambda item: (-item["selection_score"], item["atom_id"]))
    return rows[: int(view.config["limits"]["max_stored_principal_atoms"])]


def payload_atoms(view: ProjectView) -> list[dict[str, Any]]:
    reader = re.compile(r"calldataload\s*\(\s*[A-Za-z_]\w*\.offset\s*\)", re.IGNORECASE)
    dispatch = re.compile(r"delegatecall[^;]{0,300}\(\s*[A-Za-z_]\w*\s*\)", re.IGNORECASE | re.DOTALL)
    rows: list[dict[str, Any]] = []
    for ref, text in view.texts.items():
        if not view.external(ref) or not reader.search(text) or not dispatch.search(text):
            continue
        contract = view.functions[ref].get("contract")
        helpers = [
            other
            for other, other_text in view.texts.items()
            if other != ref
            and view.functions[other].get("contract") == contract
            and "_permissions" in other_text
            and re.search(r"(?<![=!<>])=(?!=)", other_text)
        ]
        helpers.sort(key=lambda item: view.functions[item]["canonical_name"])
        atom = make_atom(
            view,
            family="payload_boundary",
            relation_key={"reader_dispatch": ref, "permission_writers": helpers[:3]},
            source_refs={ref, *helpers[:3]},
            entry_refs=[ref],
            question=(
                f"Compare the exact bounded bytes read for authorization in {view.functions[ref]['canonical_name']} with "
                "the target and bytes dispatched by delegatecall. Determine whether short, padded or otherwise different "
                "payloads can authorize one selector while executing another; include valid exact-selector behavior as a boundary."
            ),
            basis=["calldata_offset_selector_read", "same_function_delegatecall_payload", "authorization_execution_byte_comparison"],
            score=120 + len(helpers),
        )
        if atom:
            rows.append(atom)
    rows.sort(key=lambda item: (-item["selection_score"], item["atom_id"]))
    return rows[: int(view.config["limits"]["max_payload_atoms"])]


def dedupe_atoms(atoms: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    chosen: dict[tuple[str, tuple[str, ...]], dict[str, Any]] = {}
    for atom in atoms:
        key = (atom["family"], tuple(atom["source_function_refs"]))
        prior = chosen.get(key)
        if prior is None or atom["selection_score"] > prior["selection_score"]:
            chosen[key] = atom
    return sorted(chosen.values(), key=lambda item: (item["family"], -item["selection_score"], item["atom_id"]))


def packetize(view: ProjectView, atoms: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_family: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for atom in atoms:
        by_family[atom["family"]].append(atom)
    packets = []
    limits = view.config["limits"]
    for family in sorted(by_family):
        current: list[dict[str, Any]] = []
        current_sources: set[str] = set()
        for atom in by_family[family]:
            proposed = current_sources | set(atom["source_function_refs"])
            proposed_bytes = sum(len(view.texts[ref].encode("utf-8")) for ref in proposed)
            overflow = current and (
                len(current) >= int(limits["max_atoms_per_packet"])
                or proposed_bytes > int(limits["target_source_bytes_per_packet"])
            )
            if overflow:
                packets.append(build_packet(view, family, current, current_sources))
                current = []
                current_sources = set()
            current.append(atom)
            current_sources.update(atom["source_function_refs"])
            actual_bytes = sum(len(view.texts[ref].encode("utf-8")) for ref in current_sources)
            if actual_bytes > int(limits["hard_source_bytes_per_packet"]):
                raise RuntimeError(f"single packet exceeds hard source limit: {view.ctx.sample_id} {family}")
        if current:
            packets.append(build_packet(view, family, current, current_sources))
    return packets


def build_packet(view: ProjectView, family: str, atoms: list[dict[str, Any]], source_refs: set[str]) -> dict[str, Any]:
    ordered_sources = sorted(source_refs, key=lambda ref: (view.functions[ref]["canonical_name"], ref))
    units = [view.source_unit(ref) for ref in ordered_sources]
    packet_id = stable_id("packet34", view.ctx.snapshot_sha256, family, [item["atom_id"] for item in atoms], ordered_sources)
    return {
        "schema_version": "general-authorization-packet-v1",
        "packet_id": packet_id,
        "sample_id": view.ctx.sample_id,
        "opaque_project_id": stable_id("project34", view.ctx.sample_id, view.ctx.snapshot_sha256),
        "packet_family": family,
        "atoms": atoms,
        "source_units": units,
        "source_bytes": sum(len(item["source_text"].encode("utf-8")) for item in units),
    }


def render_packet(packet: dict[str, Any]) -> str:
    lines = [
        "BEGIN GENERAL AUTHORIZATION RELATION PACKET",
        f"packet_id: {packet['packet_id']}",
        f"packet_family: {packet['packet_family']}",
        "",
        "## Independent relation atoms",
    ]
    for atom in packet["atoms"]:
        lines += [
            f"### {atom['atom_id']} | family={atom['family']}",
            f"- entry_refs: {','.join(atom['entry_refs'])}",
            f"- evidence_refs: {','.join(atom['source_unit_refs'])}",
            f"- mechanical_basis: {','.join(atom['mechanical_basis'])}",
            f"- question: {atom['question']}",
        ]
    lines += ["", "## Solidity source units"]
    for unit in packet["source_units"]:
        ref = unit["source_ref"]
        entry = ""
        for atom in packet["atoms"]:
            if unit["function_ref"] in atom["entry_function_refs"]:
                entry = f" | entry={stable_id('entry34', packet['sample_id'], ref['source_id'], ref['start'], ref['length'])}"
                break
        lines += [
            "",
            f"### {unit['source_unit_ref']} | {unit['canonical_name']} | {unit['virtual_path']}:{ref.get('line_start')}{entry}",
            "~~~~solidity",
            unit["source_text"].rstrip(),
            "~~~~",
        ]
    lines += ["END GENERAL AUTHORIZATION RELATION PACKET", ""]
    return "\n".join(lines)


def model_input_violations(text: str, config: dict[str, Any]) -> list[str]:
    lowered = text.lower()
    return [item for item in config["model_input_forbidden_fragments"] if item.lower() in lowered]


def load_views(config: dict[str, Any]) -> list[ProjectView]:
    selection = load_json(repo_path(config["selection"]["path"]))
    sample_ids = [item["sample_id"] for item in selection[config["selection"]["subset"]]]
    handoff_config = handoff26.load_config(repo_path(config["static_handoff"]["config_path"]))
    registry = handoff26.load_registry(handoff_config)
    rows = {item["sample_id"]: item for item in registry["samples"]}
    if set(sample_ids) - set(rows):
        raise RuntimeError("selected sample missing from frozen registry")
    return [ProjectView(handoff26.load_context(rows[sample_id], handoff_config), config) for sample_id in sample_ids]


def load_exp30_module() -> Any:
    path = REPO_ROOT / "experiments/30-caller-context-authorization-closure/tools/build_closure_v3.py"
    previous = list(sys.path)
    try:
        sys.path.insert(0, str(path.parent))
        spec = importlib.util.spec_from_file_location("exp34_bound_closure30", path)
        if spec is None or spec.loader is None:
            raise RuntimeError("cannot load experiment 30 closure")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path[:] = previous


def frozen_system_transfer(views: list[ProjectView], config: dict[str, Any]) -> dict[str, Any]:
    closure30 = load_exp30_module()
    closure_config, base_config = closure30.load_config(repo_path(config["prior_system"]["closure_config"]["path"]))
    patterns = closure30.v1.compile_patterns(base_config)
    prior = load_json(repo_path(config["prior_system"]["result"]["path"]))
    prior_outcomes = {item["sample_id"]: item["strict_outcome"] for item in prior.get("projects", [])}
    rows = []
    for view in views:
        functions = closure30.v1.unique_functions(view.ctx)
        texts = {ref: source_text(view.ctx, function) for ref, function in functions.items()}
        tags = {ref: closure30.v1.classify(view.ctx, function, texts[ref], patterns) for ref, function in functions.items()}
        tasks = []
        for protocol in ("trailing_identity", "bounded_payload"):
            task = closure30.v1.build_task(view.ctx, protocol, functions, texts, tags, base_config)
            if task:
                tasks.append(task)
        rows.append(
            {
                "sample_id": view.ctx.sample_id,
                "case_id": view.ctx.case_id,
                "eligible_protocols": sorted(item["protocol"] for item in tasks),
                "scheduler_eligible": bool(tasks),
                "prior_strict_outcome_if_measured": prior_outcomes.get(view.ctx.sample_id),
            }
        )
    result = {
        "schema_version": "frozen-system-transfer-audit-v1",
        "status": "complete_zero_model",
        "bindings": {
            "closure_config": config["prior_system"]["closure_config"],
            "prior_result": config["prior_system"]["result"],
        },
        "cases": rows,
        "summary": {
            "cases": len(rows),
            "scheduler_eligible": sum(item["scheduler_eligible"] for item in rows),
            "scheduler_ineligible": sum(not item["scheduler_eligible"] for item in rows),
            "carried_prior_strict_hits": sum(item["prior_strict_outcome_if_measured"] == "hit" for item in rows),
        },
        "interpretation": "This is a transfer ceiling for the frozen experiment-32 scheduler, not a new model run. Ineligible cases never reach Luna.",
    }
    write_json(TRANSFER, result)
    return result


def evaluate_evidence(index: dict[str, Any]) -> dict[str, Any]:
    oracle = load_json(ORACLE)
    packets = []
    for row in index["packets"]:
        packet = load_json(repo_path(row["packet"]["path"]))
        packets.append(packet)
    cases = []
    for expected in oracle["cases"]:
        sample_packets = [packet for packet in packets if packet["sample_id"] == expected["sample_id"]]
        atom_matches = []
        packet_matches = []
        for packet in sample_packets:
            packet_names = {unit["canonical_name"] for unit in packet["source_units"]}
            if all(any(name in packet_names for name in group) for group in expected["required_groups"]):
                packet_matches.append(packet["packet_id"])
            for atom in packet["atoms"]:
                names = set(atom["source_function_names"])
                if all(any(name in names for name in group) for group in expected["required_groups"]):
                    atom_matches.append({"packet_id": packet["packet_id"], "atom_id": atom["atom_id"], "family": atom["family"]})
        cases.append(
            {
                "sample_id": expected["sample_id"],
                "case_id": expected["case_id"],
                "complete_in_single_atom": bool(atom_matches),
                "complete_in_single_packet": bool(packet_matches),
                "matching_atoms": atom_matches,
                "matching_packets": packet_matches,
            }
        )
    result = {
        "schema_version": "general-relation-evidence-evaluation-v1",
        "status": "complete_zero_model",
        "bindings": {
            "oracle": {"path": rel(ORACLE), "sha256": sha256_file(ORACLE)},
            "task_index": {"path": rel(INDEX), "sha256": sha256_file(INDEX)},
        },
        "cases": cases,
        "summary": {
            "cases": len(cases),
            "complete_in_single_atom": sum(item["complete_in_single_atom"] for item in cases),
            "complete_in_single_packet": sum(item["complete_in_single_packet"] for item in cases),
        },
    }
    write_json(EVIDENCE, result)
    return result


def build(config_path: Path = CONFIG) -> dict[str, Any]:
    config = load_config(config_path)
    views = load_views(config)
    transfer = frozen_system_transfer(views, config)
    packet_rows = []
    violations = []
    project_rows = []
    for view in views:
        producers = (modifier_atoms, privileged_atoms, shared_route_atoms, stored_principal_atoms, payload_atoms)
        atoms = dedupe_atoms(atom for producer in producers for atom in producer(view))
        project_atom_dir = ATOM_DIR / stable_id("project34", view.ctx.sample_id, view.ctx.snapshot_sha256)
        for atom in atoms:
            path = project_atom_dir / f"{atom['atom_id']}.json"
            write_json(path, atom)
        packets = packetize(view, atoms)
        families = defaultdict(int)
        for atom in atoms:
            families[atom["family"]] += 1
        project_rows.append(
            {
                "sample_id": view.ctx.sample_id,
                "case_id": view.ctx.case_id,
                "opaque_project_id": stable_id("project34", view.ctx.sample_id, view.ctx.snapshot_sha256),
                "atoms": len(atoms),
                "packets": len(packets),
                "families": dict(sorted(families.items())),
            }
        )
        for packet in packets:
            packet_path = PACKET_DIR / packet["opaque_project_id"] / f"{packet['packet_id']}.json"
            write_json(packet_path, packet)
            rendered = render_packet(packet)
            input_path = INPUT_DIR / f"{packet['packet_id']}.txt"
            input_path.parent.mkdir(parents=True, exist_ok=True)
            input_path.write_text(rendered, encoding="utf-8")
            current_violations = model_input_violations(rendered, config)
            violations.extend({"packet_id": packet["packet_id"], "fragment": item} for item in current_violations)
            packet_rows.append(
                {
                    "packet_id": packet["packet_id"],
                    "sample_id": packet["sample_id"],
                    "opaque_project_id": packet["opaque_project_id"],
                    "packet_family": packet["packet_family"],
                    "atoms": [
                        {
                            "atom_id": atom["atom_id"],
                            "family": atom["family"],
                            "entry_refs": atom["entry_refs"],
                            "evidence_refs": atom["source_unit_refs"],
                        }
                        for atom in packet["atoms"]
                    ],
                    "packet": {"path": rel(packet_path), "sha256": sha256_file(packet_path), "bytes": packet_path.stat().st_size},
                    "model_input": {"path": rel(input_path), "sha256": sha256_file(input_path), "bytes": input_path.stat().st_size},
                    "source_bytes": packet["source_bytes"],
                    "estimated_source_tokens": math.ceil(packet["source_bytes"] / 4),
                }
            )
    packet_rows.sort(key=lambda item: (item["model_input"]["bytes"], item["packet_id"]))
    index = {
        "schema_version": "general-relation-task-index-v1",
        "status": "materialized_zero_model",
        "bindings": {
            "config": {"path": rel(config_path), "sha256": sha256_file(config_path)},
            "implementation": {"path": rel(Path(__file__)), "sha256": sha256_file(Path(__file__))},
            "selection": config["selection"],
            "static_handoff": config["static_handoff"],
        },
        "projects": project_rows,
        "packets": packet_rows,
        "totals": {
            "projects": len(project_rows),
            "atoms": sum(item["atoms"] for item in project_rows),
            "packets": len(packet_rows),
            "model_input_bytes": sum(item["model_input"]["bytes"] for item in packet_rows),
            "source_bytes": sum(item["source_bytes"] for item in packet_rows),
        },
        "production_isolation": {"violation_count": len(violations), "violations": violations},
        "model_calls": 0,
    }
    write_json(INDEX, index)
    evidence = evaluate_evidence(index)
    return {"index": index, "evidence": evidence, "transfer": transfer}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=CONFIG)
    args = parser.parse_args()
    result = build(args.config)
    print(canonical_bytes({
        "totals": result["index"]["totals"],
        "isolation": result["index"]["production_isolation"],
        "evidence": result["evidence"]["summary"],
        "frozen_transfer": result["transfer"]["summary"],
    }).decode("utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
