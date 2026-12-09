#!/usr/bin/env python3
"""Prepare the complete registry-remainder validation without choosing cases by outcome.

The expansion policy is frozen from experiment 16.  Evaluation references are
used only to select navigation focuses and to build the post-run Oracle; they
are never read by the fact extractor.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/17-generic-expansion-validation"
MANIFEST = REPO_ROOT / "datasets/manifest.json"
EXP16_ORACLE = REPO_ROOT / "experiments/16-gt-evidence-sufficiency-audit/oracle/gt-witnesses-v1.json"
CONTEXT_PLAN = REPO_ROOT / "experiments/11-actaint-buggy-batch/plan.complete-v1.json"
SOURCE_MAP = REPO_ROOT / "experiments/11-actaint-buggy-batch/prepared/20261030-v1/provenance/source-map.json"

EXPECTED_MANIFEST_SHA256 = "4a254ccd751206e818b2992c5771aadbaa277bc6b5a65dc6a70a25cb1085bb2a"

LIMITS = {
    "max_functions": 96,
    "max_policy_functions": 24,
    "max_policy_callees": 48,
    "max_secondary_functions": 24,
    "max_source_distance": 400,
    "max_guards": 256,
    "max_effects": 224,
    "max_call_edges": 384,
    "max_data_edges": 768,
    "max_variables": 512,
    "max_neighbors": 64,
    "max_depth": 8,
    "max_dispatch_candidates": 32,
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_bytes(value))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def registered_sources_sha256(paths: list[str]) -> str:
    digest = hashlib.sha256()
    for value in sorted(set(paths)):
        relative = value.encode("utf-8")
        payload = (REPO_ROOT / value).read_bytes()
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(len(payload).to_bytes(8, "big"))
        digest.update(payload)
    return digest.hexdigest()


def rel(path: Path) -> str:
    return str(path.resolve().relative_to(REPO_ROOT))


def evaluation_reference_path(case: dict[str, Any]) -> Path:
    matches = [
        REPO_ROOT / item["path"]
        for item in case.get("assets", [])
        if item["path"].endswith("/description/assets/evaluation-reference.json")
    ]
    if len(matches) != 1:
        raise ValueError(f"{case['case_id']}: expected one evaluation reference, got {len(matches)}")
    return matches[0]


def canonical_source_path(case: dict[str, Any], evaluation_path: str) -> str:
    directory = Path(case["directory"])
    normalized = evaluation_path.removeprefix("./")
    candidate = directory / normalized
    registered = {Path(item["path"]) for item in case.get("source_files", [])}
    if candidate not in registered:
        raise ValueError(
            f"{case['case_id']}: evaluation source {evaluation_path!r} is not a registered buggy source"
        )
    return str(candidate)


def verify_quote(path: Path, start: int, end: int, quote: str) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    actual = "\n".join(lines[start - 1 : end])
    if actual != quote:
        raise ValueError(f"quote mismatch: {rel(path)}:{start}-{end}")


def source_checked_finding(case: dict[str, Any]) -> tuple[Path, dict[str, Any]]:
    reference_path = evaluation_reference_path(case)
    reference = load_json(reference_path)
    findings = [
        item
        for item in reference.get("findings", [])
        if item.get("review", {}).get("status") == "source_checked"
    ]
    if len(findings) != 1:
        raise ValueError(f"{case['case_id']}: expected one source_checked finding, got {len(findings)}")
    return reference_path, findings[0]


def navigation_locations(case: dict[str, Any], finding: dict[str, Any]) -> list[dict[str, Any]]:
    registered = {item["path"] for item in case["source_files"]}
    locations: list[dict[str, Any]] = []
    for role in ("root_cause", "entry_point", "affected_operation", "context"):
        for location in finding.get("locations", []):
            if location.get("role") != role or not location.get("start_line"):
                continue
            try:
                source_path = canonical_source_path(case, location["path"])
            except ValueError:
                continue
            if source_path not in registered:
                continue
            key = (
                source_path,
                int(location["start_line"]),
                location.get("contract"),
                location.get("function"),
            )
            if any(item["key"] == key for item in locations):
                continue
            locations.append(
                {
                    "key": key,
                    "source_path": source_path,
                    "line_start": int(location["start_line"]),
                    "line_end": int(location.get("end_line") or location["start_line"]),
                    "contract": location.get("contract"),
                    "function_hint": location.get("function"),
                    "role": role,
                }
            )
        if locations and role in {"root_cause", "entry_point"}:
            # All locations at the strongest available role are kept.  Lower
            # roles are fallback navigation, not extra case-specific expansion.
            break
    if not locations:
        raise ValueError(f"{case['case_id']}: no registered navigation location")
    for item in locations:
        item.pop("key")
    return locations


def oracle_anchors(case: dict[str, Any], finding: dict[str, Any]) -> list[dict[str, Any]]:
    anchors: list[dict[str, Any]] = []
    for evidence in finding.get("evidence", []):
        if evidence.get("kind") != "source":
            continue
        source_path = canonical_source_path(case, evidence["path"])
        source = REPO_ROOT / source_path
        actual_sha = sha256_file(source)
        if actual_sha != evidence["sha256"]:
            raise ValueError(f"{case['case_id']}: evidence source hash mismatch for {source_path}")
        start = int(evidence["start_line"])
        end = int(evidence["end_line"])
        verify_quote(source, start, end, evidence["quote"])
        anchors.append(
            {
                "id": evidence["id"],
                "kind": "registered_source_span",
                "source_path": source_path,
                "source_sha256": actual_sha,
                "line_start": start,
                "line_end": end,
                "supports": sorted(evidence.get("supports", [])),
                "quote_sha256": hashlib.sha256(evidence["quote"].encode("utf-8")).hexdigest(),
            }
        )
    if not anchors:
        raise ValueError(f"{case['case_id']}: source_checked finding has no source anchors")
    return anchors


def main() -> int:
    if sha256_file(MANIFEST) != EXPECTED_MANIFEST_SHA256:
        raise ValueError("datasets/manifest.json changed from the frozen experiment-16 registry")

    manifest = load_json(MANIFEST)
    exp16_case_ids = {item["case_id"] for item in load_json(EXP16_ORACLE)["samples"]}
    included = [
        case for case in manifest["cases"] if case["directory"].startswith("datasets/test_cases/")
    ]
    remainder = sorted(
        (case for case in included if case["case_id"] not in exp16_case_ids),
        key=lambda item: item["case_id"],
    )
    if len(included) != 117 or len(exp16_case_ids) != 26 or len(remainder) != 91:
        raise ValueError(
            f"unexpected registry partition: included={len(included)}, exp16={len(exp16_case_ids)}, remainder={len(remainder)}"
        )

    source_map = load_json(SOURCE_MAP)
    source_cases = {item["case_id"]: item for item in source_map["cases"]}
    context_plan = load_json(CONTEXT_PLAN)
    contexts_by_alias: dict[str, list[dict[str, Any]]] = {}
    for context in context_plan["entries"]:
        contexts_by_alias.setdefault(context["sample_id"], []).append(context)

    selection_samples: list[dict[str, Any]] = []
    oracle_samples: list[dict[str, Any]] = []
    plan_samples: list[dict[str, Any]] = []
    plans_dir = EXP_DIR / "plans"
    plans_dir.mkdir(parents=True, exist_ok=True)

    for ordinal, case in enumerate(remainder, start=1):
        case_id = case["case_id"]
        sample_id = f"sample-{ordinal:03d}"
        reference_path, finding = source_checked_finding(case)
        navigation = navigation_locations(case, finding)
        anchors = oracle_anchors(case, finding)

        source_case = source_cases[case_id]
        registered_by_sha = {
            item["sha256"]: item["original_path"] for item in source_case["sources"]
        }
        contexts = sorted(
            contexts_by_alias[source_case["opaque_alias"]],
            key=lambda item: (item["entrypoint"], item["entrypoint_sha256"], item["source_dir"]),
        )
        units: list[dict[str, Any]] = []
        skipped_contexts: list[dict[str, str]] = []
        for context in contexts:
            context_dir = REPO_ROOT / "experiments/11-actaint-buggy-batch" / context["source_dir"]
            aliases: dict[str, str] = {}
            for compiled_path in sorted(context_dir.rglob("*.sol")):
                compiled_sha = sha256_file(compiled_path)
                canonical = registered_by_sha.get(compiled_sha)
                if (
                    canonical is not None
                    and (REPO_ROOT / canonical).is_file()
                    and sha256_file(REPO_ROOT / canonical) == compiled_sha
                ):
                    aliases[str(compiled_path.relative_to(context_dir))] = canonical
            if context["entrypoint"] not in aliases:
                skipped_contexts.append(
                    {
                        "entrypoint": context["entrypoint"],
                        "reason": "frozen context entrypoint is not byte-identical to current registered source",
                    }
                )
                continue
            unit_id = f"{sample_id}-unit-{len(units):02d}"
            units.append(
                {
                    "unit_id": unit_id,
                    "source_dir": f"experiments/11-actaint-buggy-batch/{context['source_dir']}",
                    "entrypoint": context["entrypoint"],
                    "entrypoint_sha256": context["entrypoint_sha256"],
                    "source_tree_sha256": context["source_tree_sha256"],
                    "source_tree_basis": "frozen_directory",
                    "compiler_version": context["compiler_version"],
                    "solcjs_module_env": "EXP17_SOLCJS_" + context["compiler_version"].replace(".", "_"),
                    "remappings": context["remappings"],
                    "target_source_paths": sorted(set(aliases.values())),
                    "source_aliases": aliases,
                }
            )
        represented = {
            canonical
            for unit in units
            for canonical in unit["source_aliases"].values()
        }
        missing_navigation = sorted({item["source_path"] for item in navigation} - represented)
        registered_paths = [item["path"] for item in case["source_files"]]
        buggy_root = Path(case["directory"]) / "buggy"
        for source_path in missing_navigation:
            relative_entrypoint = str(Path(source_path).relative_to(buggy_root))
            matching_contexts = [
                context
                for context in contexts
                if context["entrypoint"] == relative_entrypoint
                or Path(context["entrypoint"]).name == Path(relative_entrypoint).name
            ]
            context = (matching_contexts or contexts)[0]
            aliases = {
                str(Path(path).relative_to(buggy_root)): path
                for path in registered_paths
                if Path(path).is_relative_to(buggy_root)
            }
            unit_id = f"{sample_id}-unit-{len(units):02d}"
            units.append(
                {
                    "unit_id": unit_id,
                    "source_dir": str(buggy_root),
                    "entrypoint": relative_entrypoint,
                    "entrypoint_sha256": sha256_file(REPO_ROOT / source_path),
                    "source_tree_sha256": registered_sources_sha256(registered_paths),
                    "source_tree_basis": "registered_sources",
                    "compiler_version": context["compiler_version"],
                    "solcjs_module_env": "EXP17_SOLCJS_" + context["compiler_version"].replace(".", "_"),
                    "remappings": context["remappings"],
                    "target_source_paths": sorted(registered_paths),
                    "source_aliases": aliases,
                }
            )
            represented.update(aliases.values())
        if not units:
            raise ValueError(f"{case_id}: no usable compilation unit")
        missing_navigation = sorted({item["source_path"] for item in navigation} - represented)
        if missing_navigation:
            raise ValueError(f"{case_id}: navigation sources absent from valid contexts: {missing_navigation}")

        plan = {
            "schema_version": 1,
            "case_id": case_id,
            "compiler_adapter": "experiments/17-generic-expansion-validation/tools/solcjs_ast_standard_json_compat.js",
            "compilation_units": units,
            "focus": navigation,
            "limits": LIMITS,
        }
        plan_path = plans_dir / f"{sample_id}-plan-v1.json"
        write_json(plan_path, plan)
        plan_samples.append(
            {
                "sample_id": sample_id,
                "case_id": case_id,
                "plan": str(plan_path.relative_to(EXP_DIR)),
                "plan_sha256": sha256_file(plan_path),
                "compilation_units": len(units),
                "focus_locations": len(navigation),
                "skipped_contexts": skipped_contexts,
            }
        )
        selection_samples.append(
            {
                "sample_id": sample_id,
                "case_id": case_id,
                "dataset": case["dataset"],
                "audit": case["audit"],
                "ref": case["ref"],
                "directory": case["directory"],
                "case_json_sha256": case["case_json_sha256"],
                "source_files": [
                    {"path": item["path"], "sha256": item["sha256"]}
                    for item in case["source_files"]
                ],
                "evaluation_reference": rel(reference_path),
                "evaluation_reference_sha256": sha256_file(reference_path),
            }
        )
        oracle_samples.append(
            {
                "sample_id": sample_id,
                "case_id": case_id,
                "finding_id": finding["id"],
                "review_status": "source_checked",
                "navigation": navigation,
                "anchors": anchors,
            }
        )

    selection = {
        "schema_version": 1,
        "selection_policy": "complete included registry remainder after removing experiment-16 cases",
        "manifest": rel(MANIFEST),
        "manifest_sha256": sha256_file(MANIFEST),
        "included_registry_cases": len(included),
        "excluded_experiment_16_cases": len(exp16_case_ids),
        "sample_count": len(selection_samples),
        "samples": selection_samples,
    }
    oracle = {
        "schema_version": 1,
        "scope": "evaluation_only_not_extractor_input",
        "anchor_semantics": "exact registered source spans from the sole source_checked finding",
        "sample_count": len(oracle_samples),
        "anchor_count": sum(len(item["anchors"]) for item in oracle_samples),
        "samples": oracle_samples,
    }
    plan_index = {
        "schema_version": 1,
        "selection": "navigation/registry-remainder-v1.json",
        "selection_sha256": None,
        "frozen_expansion_policy": {
            "extractor": "experiments/16-gt-evidence-sufficiency-audit/tools/extract_control_path_facts_v2.py",
            "extractor_sha256": "cc3d9635151a962bd3042c944dad1751f5cb8b85ef214b16d61c1f777411fba7",
            "limits": LIMITS,
        },
        "sample_count": len(plan_samples),
        "samples": plan_samples,
    }
    selection_path = EXP_DIR / "navigation/registry-remainder-v1.json"
    oracle_path = EXP_DIR / "oracle/registered-source-anchors-v1.json"
    write_json(selection_path, selection)
    plan_index["selection_sha256"] = sha256_file(selection_path)
    write_json(oracle_path, oracle)
    write_json(EXP_DIR / "plans/plan-index-v1.json", plan_index)
    print(
        json.dumps(
            {
                "samples": len(selection_samples),
                "anchors": oracle["anchor_count"],
                "plans": len(plan_samples),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
