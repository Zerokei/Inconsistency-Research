#!/usr/bin/env python3
"""Audit source-grounded GT witness anchors against facts and materialized capsules."""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


ROLE_NODE_TYPES = {
    "root_cause": {"guard", "effect", "call", "data", "lifecycle", "unresolved", "variable"},
    "path": {"guard", "effect", "call", "data", "lifecycle"},
    "authorization_boundary": {
        "function",
        "guard",
        "effect",
        "call",
        "data",
        "lifecycle",
        "variable",
    },
    "precondition": {"guard", "call", "data", "variable", "lifecycle"},
    "impact": {"effect", "call", "data", "lifecycle", "variable"},
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--witnesses",
        type=Path,
        default=Path("experiments/16-gt-evidence-sufficiency-audit/oracle/gt-witnesses-v1.json"),
    )
    parser.add_argument(
        "--run-index",
        action="append",
        type=Path,
        required=True,
        help="May be supplied more than once; sample IDs must be unique.",
    )
    parser.add_argument("--label", required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def overlap(source_ref: dict[str, Any] | None, source_ids: set[str], start: int, end: int) -> bool:
    if not source_ref or source_ref.get("source_id") not in source_ids:
        return False
    line_start = source_ref.get("line_start")
    line_end = source_ref.get("line_end")
    if line_start is None or line_end is None:
        return False
    return line_start <= end and line_end >= start


def typed_nodes(artifact: dict[str, Any], include_index: bool) -> list[dict[str, Any]]:
    groups = [
        ("function", "functions"),
        ("guard", "guards"),
        ("effect", "effects"),
        ("call", "call_edges"),
        ("data", "data_edges"),
        ("lifecycle", "lifecycle_facts"),
        ("unresolved", "unresolved"),
        ("variable", "variables"),
    ]
    nodes: list[dict[str, Any]] = []
    if include_index:
        for record in artifact.get("function_index", []):
            nodes.append({"node_type": "index", **record})
    for node_type, key in groups:
        for record in artifact.get(key, []):
            nodes.append({"node_type": node_type, **record})
    return nodes


def combine_capsules(paths: list[Path]) -> dict[str, Any]:
    if not paths:
        return {}
    artifacts = [load_json(path) for path in paths]
    combined: dict[str, Any] = {"sources": [], "function_index": []}
    keys = [
        "functions",
        "guards",
        "effects",
        "call_edges",
        "data_edges",
        "lifecycle_facts",
        "unresolved",
        "variables",
    ]
    for key in ["sources", "function_index", *keys]:
        by_id: dict[str, dict[str, Any]] = {}
        for artifact in artifacts:
            for record in artifact.get(key, []):
                by_id[record["id"]] = record
        combined[key] = list(by_id.values())
    return combined


def connect(graph: dict[str, set[str]], left: str | None, right: str | None) -> None:
    if not left or not right:
        return
    graph[left].add(right)
    graph[right].add(left)


def build_graph(
    artifact: dict[str, Any], *, include_dispatch_candidates: bool = False
) -> dict[str, set[str]]:
    graph: dict[str, set[str]] = defaultdict(set)
    variable_origins = {
        variable["id"]: variable.get("origin") for variable in artifact.get("variables", [])
    }
    function_units = {
        function["id"]: function.get("unit_id")
        for function in artifact.get("function_index", []) + artifact.get("functions", [])
    }

    def scoped(reference: str | None, function_id: str | None) -> str | None:
        # msg.sender, msg.value and similar context values are frame-local.
        # Their stable fact IDs are intentionally shared, but that must not
        # create a synthetic edge between unrelated functions or roots.
        if reference and function_id:
            origin = variable_origins.get(reference)
            if origin in {"context", "constant"}:
                return f"{reference}@{function_id}"
            if origin == "state":
                # Two independent compilation roots are not proven to share a
                # storage instance merely because Slither assigned the same
                # canonical variable identity.
                return f"{reference}@{function_units.get(function_id, function_id)}"
        return reference

    for function in artifact.get("functions", []):
        function_id = function["id"]
        graph.setdefault(function_id, set())
        for key in (
            "guard_refs",
            "effect_refs",
            "call_edge_refs",
            "data_edge_refs",
            "unresolved_refs",
            "state_read_refs",
            "state_write_refs",
            "variable_read_refs",
        ):
            for reference in function.get(key, []):
                connect(graph, function_id, scoped(reference, function_id))
        connect(graph, function_id, scoped(function.get("caller_principal_ref"), function_id))
        for parameter in function.get("parameters", []):
            connect(graph, function_id, scoped(parameter.get("variable_ref"), function_id))
        for returned in function.get("returns", []):
            connect(graph, function_id, scoped(returned.get("variable_ref"), function_id))
    for guard in artifact.get("guards", []):
        function_id = guard.get("function_ref")
        connect(graph, guard["id"], function_id)
        for reference in guard.get("variable_refs", []):
            connect(graph, guard["id"], scoped(reference, function_id))
    for effect in artifact.get("effects", []):
        function_id = effect.get("function_ref")
        connect(graph, effect["id"], function_id)
        connect(graph, effect["id"], effect.get("call_edge_ref"))
        connect(graph, effect["id"], scoped(effect.get("target_variable_ref"), function_id))
        for reference in effect.get("variable_refs", []):
            connect(graph, effect["id"], scoped(reference, function_id))
    for edge in artifact.get("call_edges", []):
        function_id = edge.get("source_function_ref")
        connect(graph, edge["id"], function_id)
        connect(graph, edge["id"], edge.get("target_function_ref"))
        if include_dispatch_candidates:
            for reference in edge.get("dispatch_candidate_refs", []):
                connect(graph, edge["id"], reference)
        for reference in edge.get("destination_variable_refs", []):
            connect(graph, edge["id"], scoped(reference, function_id))
        for binding in edge.get("argument_bindings", []):
            connect(graph, edge["id"], binding.get("formal_ref"))
            for reference in binding.get("actual_variable_refs", []):
                connect(graph, edge["id"], scoped(reference, function_id))
    for edge in artifact.get("data_edges", []):
        function_id = edge.get("function_ref")
        connect(graph, edge["id"], function_id)
        connect(graph, edge["id"], scoped(edge.get("target_ref"), function_id))
        for reference in edge.get("source_refs", []):
            connect(graph, edge["id"], scoped(reference, function_id))
    for fact in artifact.get("lifecycle_facts", []):
        connect(graph, fact["id"], fact.get("function_ref"))
        connect(graph, fact["id"], fact.get("state_variable_ref"))
        for reference in fact.get("guard_refs", []):
            connect(graph, fact["id"], reference)
        for reference in fact.get("write_effect_refs", []):
            connect(graph, fact["id"], reference)
    for unresolved in artifact.get("unresolved", []):
        connect(graph, unresolved["id"], unresolved.get("function_ref"))
        connect(graph, unresolved["id"], unresolved.get("call_edge_ref"))
    for variable in artifact.get("variables", []):
        if variable.get("origin") not in {"context", "constant"}:
            connect(graph, variable["id"], variable.get("function_ref"))
    return graph


def components(graph: dict[str, set[str]]) -> dict[str, int]:
    result: dict[str, int] = {}
    component_id = 0
    for start in sorted(graph):
        if start in result:
            continue
        component_id += 1
        queue = deque([start])
        result[start] = component_id
        while queue:
            current = queue.popleft()
            for neighbor in graph[current]:
                if neighbor not in result:
                    result[neighbor] = component_id
                    queue.append(neighbor)
    return result


def audit_anchor(anchor: dict[str, Any], artifact: dict[str, Any]) -> dict[str, Any]:
    source_ids = {
        source["id"]
        for source in artifact.get("sources", [])
        if source.get("sha256") == anchor["sha256"] or source.get("path") == anchor["path"]
    }
    hits = [
        node
        for node in typed_nodes(artifact, include_index=True)
        if overlap(node.get("source_ref"), source_ids, anchor["line_start"], anchor["line_end"])
    ]
    index_hits = [node for node in hits if node["node_type"] == "index"]
    detail_hits = [node for node in hits if node["node_type"] != "index"]
    role_results: dict[str, Any] = {}
    for role in anchor["supports"]:
        allowed = ROLE_NODE_TYPES[role]
        role_hits = [node for node in detail_hits if node["node_type"] in allowed]
        role_results[role] = {
            "covered": bool(role_hits),
            "node_types": sorted({node["node_type"] for node in role_hits}),
            "node_ids": sorted(node["id"] for node in role_hits),
        }
    return {
        "anchor_id": anchor["id"],
        "evidence_id": anchor["evidence_id"],
        "path": anchor["path"],
        "line_start": anchor["line_start"],
        "line_end": anchor["line_end"],
        "supports": anchor["supports"],
        "required": anchor["required"],
        "source_provenance": anchor["source_provenance"],
        "source_flags": anchor["source_flags"],
        "source_present": bool(source_ids),
        "index_covered": bool(index_hits),
        "index_node_ids": sorted(node["id"] for node in index_hits),
        "detail_node_types": sorted({node["node_type"] for node in detail_hits}),
        "detail_node_ids": sorted(node["id"] for node in detail_hits),
        "roles": role_results,
        "covered": bool(source_ids) and all(value["covered"] for value in role_results.values()),
    }


def witness_connectivity(
    anchor_results: Iterable[dict[str, Any]],
    artifact: dict[str, Any],
    *,
    include_dispatch_candidates: bool,
) -> dict[str, Any]:
    graph_components = components(
        build_graph(artifact, include_dispatch_candidates=include_dispatch_candidates)
    )
    component_sets: list[set[int]] = []
    required_anchor_ids: list[str] = []
    for result in anchor_results:
        if not result["required"] or not result["covered"]:
            continue
        node_ids = {
            node_id
            for role in result["roles"].values()
            for node_id in role["node_ids"]
            if node_id in graph_components
        }
        if node_ids:
            component_sets.append({graph_components[node_id] for node_id in node_ids})
            required_anchor_ids.append(result["anchor_id"])
    common = set.intersection(*component_sets) if component_sets else set()
    return {
        "covered_required_anchors": required_anchor_ids,
        "common_component_ids": sorted(common),
        "connected": bool(component_sets) and bool(common),
    }


def summarize(samples: list[dict[str, Any]]) -> dict[str, Any]:
    by_split: dict[str, dict[str, int]] = {}
    for split in sorted({sample["split"] for sample in samples}):
        subset = [sample for sample in samples if sample["split"] == split]
        by_split[split] = {
            "samples": len(subset),
            "facts_evidence_complete": sum(sample["facts_evidence_complete"] for sample in subset),
            "capsule_evidence_complete": sum(sample["capsule_evidence_complete"] for sample in subset),
            "facts_sufficient": sum(sample["facts_sufficient"] for sample in subset),
            "capsule_sufficient": sum(sample["capsule_sufficient"] for sample in subset),
            "capsule_connected": sum(sample["capsule_connectivity"]["connected"] for sample in subset),
            "facts_candidate_sufficient": sum(
                sample["facts_candidate_sufficient"] for sample in subset
            ),
            "capsule_candidate_sufficient": sum(
                sample["capsule_candidate_sufficient"] for sample in subset
            ),
            "capsule_candidate_connected": sum(
                sample["capsule_candidate_connectivity"]["connected"] for sample in subset
            ),
            "required_anchors": sum(sample["required_anchor_count"] for sample in subset),
            "facts_covered_anchors": sum(sample["facts_covered_anchor_count"] for sample in subset),
            "capsule_covered_anchors": sum(sample["capsule_covered_anchor_count"] for sample in subset),
        }
    return {
        "samples": len(samples),
        "facts_evidence_complete": sum(sample["facts_evidence_complete"] for sample in samples),
        "capsule_evidence_complete": sum(sample["capsule_evidence_complete"] for sample in samples),
        "facts_sufficient": sum(sample["facts_sufficient"] for sample in samples),
        "capsule_sufficient": sum(sample["capsule_sufficient"] for sample in samples),
        "capsule_connected": sum(sample["capsule_connectivity"]["connected"] for sample in samples),
        "facts_candidate_sufficient": sum(
            sample["facts_candidate_sufficient"] for sample in samples
        ),
        "capsule_candidate_sufficient": sum(
            sample["capsule_candidate_sufficient"] for sample in samples
        ),
        "capsule_candidate_connected": sum(
            sample["capsule_candidate_connectivity"]["connected"] for sample in samples
        ),
        "required_anchors": sum(sample["required_anchor_count"] for sample in samples),
        "facts_covered_anchors": sum(sample["facts_covered_anchor_count"] for sample in samples),
        "capsule_covered_anchors": sum(sample["capsule_covered_anchor_count"] for sample in samples),
        "by_split": by_split,
    }


def main() -> None:
    args = parse_args()
    root = args.repo_root.resolve()
    witness_path = (root / args.witnesses).resolve()
    witnesses = load_json(witness_path)
    sample_runs: dict[str, dict[str, Any]] = {}
    run_index_records: list[dict[str, str]] = []
    for supplied in args.run_index:
        run_index_path = supplied if supplied.is_absolute() else root / supplied
        index = load_json(run_index_path)
        run_index_records.append(
            {"path": str(run_index_path.relative_to(root)), "sha256": sha256_file(run_index_path)}
        )
        for sample in index["samples"]:
            if sample["sample_id"] in sample_runs:
                raise ValueError(f"duplicate sample in run indexes: {sample['sample_id']}")
            sample_runs[sample["sample_id"]] = sample

    audited: list[dict[str, Any]] = []
    for witness in witnesses["samples"]:
        run = sample_runs.get(witness["sample_id"])
        if run is None or run.get("status") != "success":
            audited.append(
                {
                    "sample_id": witness["sample_id"],
                    "split": witness["split"],
                    "case_id": witness["case_id"],
                    "status": "missing_successful_facts",
                    "required_anchor_count": sum(anchor["required"] for anchor in witness["anchors"]),
                    "facts_covered_anchor_count": 0,
                    "capsule_covered_anchor_count": 0,
                    "facts_sufficient": False,
                    "capsule_sufficient": False,
                    "facts_evidence_complete": False,
                    "capsule_evidence_complete": False,
                    "facts_candidate_sufficient": False,
                    "capsule_candidate_sufficient": False,
                    "facts_connectivity": {"connected": False},
                    "capsule_connectivity": {"connected": False},
                    "facts_candidate_connectivity": {"connected": False},
                    "capsule_candidate_connectivity": {"connected": False},
                    "evidence_ceiling": witness["evidence_ceiling"],
                }
            )
            continue
        facts_path = root / run["facts"]["path"]
        capsule_paths = [root / capsule["path"] for capsule in run["capsules"]]
        facts = load_json(facts_path)
        capsule = combine_capsules(capsule_paths)
        facts_anchors = [audit_anchor(anchor, facts) for anchor in witness["anchors"]]
        capsule_anchors = [audit_anchor(anchor, capsule) for anchor in witness["anchors"]]
        required_count = sum(anchor["required"] for anchor in witness["anchors"])
        facts_covered = sum(result["required"] and result["covered"] for result in facts_anchors)
        capsule_covered = sum(result["required"] and result["covered"] for result in capsule_anchors)
        facts_connectivity = witness_connectivity(
            facts_anchors, facts, include_dispatch_candidates=False
        )
        capsule_connectivity = witness_connectivity(
            capsule_anchors, capsule, include_dispatch_candidates=False
        )
        facts_candidate_connectivity = witness_connectivity(
            facts_anchors, facts, include_dispatch_candidates=True
        )
        capsule_candidate_connectivity = witness_connectivity(
            capsule_anchors, capsule, include_dispatch_candidates=True
        )
        facts_evidence_complete = facts_covered == required_count
        capsule_evidence_complete = capsule_covered == required_count
        audited.append(
            {
                "sample_id": witness["sample_id"],
                "split": witness["split"],
                "case_id": witness["case_id"],
                "status": "audited",
                "facts_path": str(facts_path.relative_to(root)),
                "facts_sha256": sha256_file(facts_path),
                "capsules": [
                    {"path": str(path.relative_to(root)), "sha256": sha256_file(path)}
                    for path in capsule_paths
                ],
                "required_anchor_count": required_count,
                "facts_covered_anchor_count": facts_covered,
                "capsule_covered_anchor_count": capsule_covered,
                "facts_evidence_complete": facts_evidence_complete,
                "capsule_evidence_complete": capsule_evidence_complete,
                "facts_sufficient": facts_evidence_complete and facts_connectivity["connected"],
                "capsule_sufficient": capsule_evidence_complete and capsule_connectivity["connected"],
                "facts_candidate_sufficient": (
                    facts_evidence_complete and facts_candidate_connectivity["connected"]
                ),
                "capsule_candidate_sufficient": (
                    capsule_evidence_complete and capsule_candidate_connectivity["connected"]
                ),
                "facts_connectivity": facts_connectivity,
                "capsule_connectivity": capsule_connectivity,
                "facts_candidate_connectivity": facts_candidate_connectivity,
                "capsule_candidate_connectivity": capsule_candidate_connectivity,
                "facts_anchors": facts_anchors,
                "capsule_anchors": capsule_anchors,
                "evidence_ceiling": witness["evidence_ceiling"],
            }
        )

    output = {
        "schema_version": 1,
        "label": args.label,
        "witnesses": {"path": str(witness_path.relative_to(root)), "sha256": sha256_file(witness_path)},
        "run_indexes": run_index_records,
        "coverage_definition": {
            "index_only_is_insufficient": True,
            "required_roles": {key: sorted(value) for key, value in ROLE_NODE_TYPES.items()},
            "case_sufficient_requires": [
                "all required source anchors have role-appropriate detailed facts",
                "all covered anchor facts share a graph component without source-compatible dispatch candidates",
            ],
            "candidate_sufficient_allows": [
                "source-compatible dispatch candidate edges",
                "an explicit unresolved deployment binding remains required",
            ],
        },
        "summary": summarize(audited),
        "samples": audited,
    }
    output_path = args.output if args.output.is_absolute() else root / args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(canonical_bytes(output))
    print(json.dumps({"output": str(output_path), "summary": output["summary"]}, sort_keys=True))


if __name__ == "__main__":
    main()

