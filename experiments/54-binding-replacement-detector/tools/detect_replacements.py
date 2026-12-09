#!/usr/bin/env python3
"""Generate atomic binding-replacement claims from the neutral relation index."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from typing import Any, Iterable

from common54 import (
    EXP_DIR,
    REPO_ROOT,
    dedupe_refs,
    load_json,
    relative,
    sha256_file,
    stable_id,
    verify_binding,
    write_json,
)


COHORT = EXP_DIR / "config/cohort-v1.json"
RELATION_INDEX = EXP_DIR / "results/relation-index-v1.json"
OUTPUT_ROOT = EXP_DIR / "results/claims"
INDEX_ROOT = EXP_DIR / "results"


def normalize(value: Any) -> str:
    return "".join(str(value or "").split()).casefold()


def assertion(statement: str, status: str, refs: Iterable[dict[str, Any]]) -> dict[str, Any]:
    return {
        "statement": statement,
        "epistemic_status": status,
        "source_refs": dedupe_refs(list(refs)),
    }


def binding(
    expression: str,
    producer_ref: str,
    refs: Iterable[dict[str, Any]],
    *,
    status: str = "source_fact",
) -> dict[str, Any]:
    return {
        "expression": expression,
        "normalized_expression": normalize(expression),
        "producer_ref": producer_ref,
        "epistemic_status": status,
        "source_refs": dedupe_refs(list(refs)),
    }


def atomic_claim(
    *,
    project_id: str,
    query_id: str,
    carrier_kind: str,
    consumer: dict[str, Any],
    observed: dict[str, Any],
    competing: dict[str, Any],
    continuation: dict[str, Any],
    trace: list[str],
    source_refs: list[dict[str, Any]],
) -> dict[str, Any]:
    claim_id = stable_id(
        "br-claim", project_id, query_id, consumer["consumer_ref"],
        consumer["slot"], observed["producer_ref"], competing["producer_ref"],
    )
    all_refs = dedupe_refs([
        *source_refs,
        *consumer["source_refs"],
        *observed["source_refs"],
        *competing["source_refs"],
        *continuation["source_refs"],
    ])
    return {
        "schema_version": "authorization-binding-replacement-claim-v1",
        "claim_id": claim_id,
        "project_ref": project_id,
        "origin": {
            "detector": "binding_replacement",
            "detector_version": "v1",
            "fact_query_id": query_id,
        },
        "delta_kind": "replace",
        "carrier_kind": carrier_kind,
        "consumer": consumer,
        "observed_binding": observed,
        "competing_binding": competing,
        "controlled_continuation": {
            **continuation,
            "call_trace": trace,
        },
        "separation_condition": assertion(
            f"Determine whether {observed['expression']} and {competing['expression']} can denote different effective subjects on this route.",
            "hypothesis",
            [*observed["source_refs"], *competing["source_refs"]],
        ),
        "benign_hypotheses": [
            assertion(
                "The two expressions may be equal on every feasible execution reaching the controlled continuation.",
                "hypothesis",
                [*observed["source_refs"], *competing["source_refs"]],
            ),
            assertion(
                "The different binding may be an intentional policy distinction between the two routes.",
                "hypothesis",
                all_refs,
            ),
        ],
        "open_obligations": [
            assertion(
                "Establish subject separability, the intended protected subject, and whether the observed substitution changes authorization outcome.",
                "hypothesis",
                all_refs,
            )
        ],
        "source_refs": all_refs,
    }


def consumer_components(sites: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Partition same-signature sites by resolved callee identity.

    A signature alone is not a consumer identity: unrelated contracts can expose
    the same ABI.  Interface and implementation calls may still join when their
    statically resolved callee-frame sets overlap.
    """

    parent = list(range(len(sites)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    for left in range(len(sites)):
        left_frames = set(sites[left]["consumer_frame_refs"])
        for right in range(left + 1, len(sites)):
            right_frames = set(sites[right]["consumer_frame_refs"])
            same_resolved_consumer = bool(left_frames and right_frames and left_frames & right_frames)
            same_exact_target = normalize(sites[left]["target"]) == normalize(sites[right]["target"])
            if same_resolved_consumer or same_exact_target:
                union(left, right)
    components: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for index, site in enumerate(sites):
        components[find(index)].append(site)
    return [sorted(rows, key=lambda row: row["site_id"]) for _, rows in sorted(components.items())]


def call_formal_claims(project_id: str, relation: dict[str, Any]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str, int], list[dict[str, Any]]] = defaultdict(list)
    for site in relation["call_formal_sites"]:
        groups[(site["consumer_signature"], normalize(site["formal"]), site["position"])].append(site)
    claims: list[dict[str, Any]] = []
    for (signature, formal, position), same_signature_sites in groups.items():
        for sites in consumer_components(same_signature_sites):
            claims.extend(call_formal_component_claims(project_id, signature, formal, position, sites))
    return claims


def call_formal_component_claims(
    project_id: str,
    signature: str,
    formal: str,
    position: int,
    sites: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    claims: list[dict[str, Any]] = []
    resolved_frames = sorted({frame for site in sites for frame in site["consumer_frame_refs"]})
    exact_targets = sorted({normalize(site["target"]) for site in sites})
    consumer_identity = stable_id(
        "consumer", signature, resolved_frames if resolved_frames else exact_targets
    )
    by_expression: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for site in sites:
        by_expression[site["normalized_actual"]].append(site)
    if len(by_expression) < 2 or not any(site["authorization_relevant"] for site in sites):
        return []
    for observed in sites:
        if not observed["authorization_relevant"]:
            continue
        for normalized_competing, alternatives in by_expression.items():
            if normalized_competing == observed["normalized_actual"]:
                continue
            # The producer site is part of the relation.  Two legal-neighbor
            # calls that happen to spell the actual expression identically
            # are not interchangeable evidence, so retain one atomic Claim
            # per producer instead of selecting a representative by rank.
            for competing in alternatives:
                consumer_refs = dedupe_refs([*observed["source_refs"], *competing["source_refs"]])
                consumer = {
                    "consumer_ref": f"call-formal:{consumer_identity}:{position}",
                    "canonical_name": signature,
                    "slot": {"kind": "formal", "name": observed["formal"], "position": position},
                    "entrypoint_refs": sorted(set(observed["entrypoint_refs"])),
                    "source_refs": consumer_refs,
                }
                continuation_refs = dedupe_refs(observed["continuation_source_refs"])
                continuation = {
                    "statement": f"The binding controls the continuation guarded or consumed at {observed['caller_name']}.",
                    "effect_refs": observed["controlled_effect_refs"],
                    "source_refs": continuation_refs,
                }
                claims.append(atomic_claim(
                    project_id=project_id,
                    query_id="call_formal_contrast",
                    carrier_kind="call_formal",
                    consumer=consumer,
                    observed=binding(
                        observed["actual_expression"], observed["site_id"], observed["source_refs"]
                    ),
                    competing=binding(
                        competing["actual_expression"], competing["site_id"], competing["source_refs"]
                    ),
                    continuation=continuation,
                    trace=[observed["caller_frame_ref"], *observed["consumer_frame_refs"]],
                    source_refs=consumer_refs,
                ))
    return claims


def authority_claims(project_id: str, relation: dict[str, Any]) -> list[dict[str, Any]]:
    policies = {item["policy_id"]: item for item in relation["modifier_policies"]}
    claims: list[dict[str, Any]] = []
    for app in relation["authority_applications"]:
        for observed_id in app["observed_policy_ids"]:
            observed = policies[observed_id]
            for competing_id in app["alternative_policy_ids"]:
                competing = policies[competing_id]
                if normalize(observed["authority_expression"]) == normalize(competing["authority_expression"]):
                    continue
                consumer_refs = dedupe_refs([
                    *app["source_refs"], *observed["source_refs"], *competing["source_refs"]
                ])
                consumer = {
                    "consumer_ref": f"authority-entry:{app['entry_frame_ref']}",
                    "canonical_name": app["entry_name"],
                    "slot": {"kind": "authority_reference", "actor": observed["actor_expression"]},
                    "entrypoint_refs": app["reachable_entry_refs"],
                    "source_refs": consumer_refs,
                }
                claims.append(atomic_claim(
                    project_id=project_id,
                    query_id="authority_reference_contrast",
                    carrier_kind="authority_reference",
                    consumer=consumer,
                    observed=binding(
                        observed["authority_expression"], observed_id, observed["source_refs"]
                    ),
                    competing=binding(
                        competing["authority_expression"], competing_id, competing["source_refs"]
                    ),
                    continuation={
                        "statement": f"The applied authority guard controls the body of {app['entry_name']}.",
                        "effect_refs": app["controlled_effect_refs"],
                        "source_refs": app["continuation_source_refs"],
                    },
                    trace=[app["entry_frame_ref"]],
                    source_refs=[*consumer_refs, *app["call_trace_refs"]],
                ))
    return claims


def state_key_claims(project_id: str, relation: dict[str, Any]) -> list[dict[str, Any]]:
    sites = {item["site_id"]: item for item in relation["call_formal_sites"]}
    claims: list[dict[str, Any]] = []
    for route in relation["keyed_state_routes"]:
        for site_id in route["subject_site_ids"]:
            site = sites[site_id]
            consumer = {
                "consumer_ref": f"state-key:{route['guard_frame_ref']}:{normalize(route['state_expression'])}:0",
                "canonical_name": f"{route['state_expression']}[]",
                "slot": {"kind": "mapping_key", "position": 0, "guard": route["guard_name"]},
                "entrypoint_refs": [route["entry_frame_ref"]],
                "source_refs": route["consumer_source_refs"],
            }
            continuation_refs = dedupe_refs([
                *site["source_refs"], *site["continuation_source_refs"]
            ])
            claims.append(atomic_claim(
                project_id=project_id,
                query_id="keyed_state_subject_contrast",
                carrier_kind="keyed_state_subject",
                consumer=consumer,
                observed=binding(
                    route["key_expression"], route["guard_frame_ref"], route["consumer_source_refs"]
                ),
                competing=binding(
                    site["actual_expression"], site_id, site["source_refs"]
                ),
                continuation={
                    "statement": f"The keyed guard and update precede an operation whose affected formal {site['formal']} is bound to {site['actual_expression']}.",
                    "effect_refs": sorted(set([*route["controlled_effect_refs"], *site["controlled_effect_refs"]])),
                    "source_refs": continuation_refs,
                },
                trace=[route["entry_frame_ref"], route["guard_frame_ref"], site["caller_frame_ref"]],
                source_refs=[*route["consumer_source_refs"], *site["source_refs"]],
            ))
    return claims


def stage_projects(cohort: dict[str, Any], stage_id: str) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    found = False
    for stage in cohort["stages"]:
        result.extend(stage["added_projects"])
        if stage["stage_id"] == stage_id:
            found = True
            break
    if not found:
        raise ValueError(f"unknown stage: {stage_id}")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", default="BR-1")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    cohort = load_json(COHORT)
    relation_bundle = load_json(RELATION_INDEX)
    verify_binding(relation_bundle["cohort"])
    relation_rows = {row["project_id"]: row for row in relation_bundle["projects"]}
    project_rows = []
    for project in stage_projects(cohort, args.stage):
        project_id = project["project_id"]
        row = relation_rows[project_id]
        path = REPO_ROOT / row["path"]
        if sha256_file(path) != row["sha256"]:
            raise RuntimeError(f"relation index changed: {project_id}")
        relation = load_json(path)
        claims = [
            *call_formal_claims(project_id, relation),
            *authority_claims(project_id, relation),
            *state_key_claims(project_id, relation),
        ]
        claims = sorted(
            {claim["claim_id"]: claim for claim in claims}.values(),
            key=lambda claim: claim["claim_id"],
        )
        output = OUTPUT_ROOT / args.stage / f"{project_id}.json"
        bundle = {
            "schema_version": "authorization-binding-replacement-claim-bundle-v1",
            "project_ref": project_id,
            "relation_index": {"path": row["path"], "sha256": row["sha256"]},
            "claims": claims,
            "metrics": {
                "claim_count": len(claims),
                "by_carrier": {
                    carrier: sum(claim["carrier_kind"] == carrier for claim in claims)
                    for carrier in ("call_formal", "authority_reference", "keyed_state_subject")
                },
            },
        }
        write_json(output, bundle, check=args.check)
        project_rows.append({
            "project_id": project_id,
            "path": relative(output),
            "sha256": sha256_file(output),
            **bundle["metrics"],
        })
    limit = cohort["scope"]["candidate_overflow_per_project"]
    index = {
        "schema_version": "authorization-binding-replacement-claim-index-v1",
        "stage_id": args.stage,
        "cohort": {"path": relative(COHORT), "sha256": sha256_file(COHORT)},
        "relation_index": {"path": relative(RELATION_INDEX), "sha256": sha256_file(RELATION_INDEX)},
        "candidate_overflow_per_project": limit,
        "projects": project_rows,
        "overflow": any(row["claim_count"] > limit for row in project_rows),
        "model_calls": 0,
    }
    output_index = INDEX_ROOT / f"claim-index-{args.stage}.json"
    write_json(output_index, index, check=args.check)
    summary = {
        "stage": args.stage,
        "projects": len(project_rows),
        "claims": sum(row["claim_count"] for row in project_rows),
        "max_claims_per_project": max((row["claim_count"] for row in project_rows), default=0),
        "overflow": index["overflow"],
    }
    print(json.dumps(summary, indent=2))
    return 1 if index["overflow"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
