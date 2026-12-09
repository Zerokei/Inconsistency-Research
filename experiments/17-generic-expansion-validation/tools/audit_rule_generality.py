#!/usr/bin/env python3
"""Fail closed if the frozen expansion contains case-specific selection logic."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
EXP_DIR = REPO_ROOT / "experiments/17-generic-expansion-validation"

FROZEN = {
    "experiments/16-gt-evidence-sufficiency-audit/tools/extract_control_path_facts_v2.py":
        "cc3d9635151a962bd3042c944dad1751f5cb8b85ef214b16d61c1f777411fba7",
    "experiments/16-gt-evidence-sufficiency-audit/tools/materialize_capsule_v2.py":
        "0011f4cec1cbe22ee76717eb1c3c19749f5926beb3a77b8f8dd87dcb439215e9",
    "experiments/15-authorization-path-representation-v2/tools/extract_control_path_facts.py":
        "fbb7fb0ffe9e290109cc991fc22185285809f20fbfcaae3b3d36761d665918f5",
    "experiments/15-authorization-path-representation-v2/tools/materialize_capsule.py":
        "63640b2a49250635eb0dd483224c75e5b55436b462d672ada487c06f82e1d432",
}

EXPECTED_LIMITS = {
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


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def string_literals(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }


def main() -> int:
    checks: list[dict[str, Any]] = []
    for relative, expected in FROZEN.items():
        path = REPO_ROOT / relative
        actual = sha256_file(path)
        checks.append(
            {
                "check": "frozen_hash",
                "path": relative,
                "expected": expected,
                "actual": actual,
                "passed": actual == expected,
            }
        )

    selection = load_json(EXP_DIR / "navigation/registry-remainder-v1.json")
    plan_index = load_json(EXP_DIR / "plans/plan-index-v1.json")
    oracle = load_json(EXP_DIR / "oracle/registered-source-anchors-v1.json")
    manifest = load_json(REPO_ROOT / "datasets/manifest.json")
    exp16 = load_json(
        REPO_ROOT / "experiments/16-gt-evidence-sufficiency-audit/oracle/gt-witnesses-v1.json"
    )
    included_ids = {
        item["case_id"]
        for item in manifest["cases"]
        if item["directory"].startswith("datasets/test_cases/")
    }
    exp16_ids = {item["case_id"] for item in exp16["samples"]}
    selected_ids = {item["case_id"] for item in selection["samples"]}
    complement_ok = selected_ids == included_ids - exp16_ids
    checks.append(
        {
            "check": "complete_registry_remainder_no_case_sampling",
            "included": len(included_ids),
            "exp16": len(exp16_ids),
            "selected": len(selected_ids),
            "passed": complement_ok,
        }
    )

    plan_limits: set[str] = set()
    adapters: set[str] = set()
    for item in plan_index["samples"]:
        plan = load_json(EXP_DIR / item["plan"])
        plan_limits.add(json.dumps(plan["limits"], sort_keys=True))
        adapters.add(plan["compiler_adapter"])
    uniform_limits = plan_limits == {json.dumps(EXPECTED_LIMITS, sort_keys=True)}
    checks.append(
        {
            "check": "uniform_policy_and_limits_for_every_case",
            "distinct_limit_profiles": len(plan_limits),
            "adapters": sorted(adapters),
            "passed": uniform_limits and len(adapters) == 1,
        }
    )

    frozen_extractor = REPO_ROOT / next(iter(FROZEN))
    frozen_text = frozen_extractor.read_text(encoding="utf-8")
    forbidden_inputs = [
        "datasets/",
        "evaluation-reference",
        "ground_truth",
        "ac_categories",
        "finding_id",
        "pattern_ids",
    ]
    found_forbidden = [item for item in forbidden_inputs if item in frozen_text]
    checks.append(
        {
            "check": "extractor_has_no_evaluation_or_label_input",
            "forbidden_substrings_found": found_forbidden,
            "passed": not found_forbidden,
        }
    )

    literals = string_literals(frozen_extractor)
    case_id_hits = sorted(selected_ids & literals | exp16_ids & literals)
    symbols = {
        value
        for sample in oracle["samples"]
        for nav in sample["navigation"]
        for value in (nav.get("contract"), nav.get("function_hint"))
        if value
    }
    symbol_hits = sorted(symbols & literals)
    checks.append(
        {
            "check": "extractor_has_no_case_or_oracle_symbol_literals",
            "case_id_hits": case_id_hits,
            "symbol_hits": symbol_hits,
            "passed": not case_id_hits and not symbol_hits,
        }
    )

    wrapper_paths = [
        EXP_DIR / "tools/extract_with_location_focus.py",
        EXP_DIR / "tools/extract_with_location_focus_v2.py",
    ]
    wrapper_case_hits = sorted(
        selected_ids
        & set().union(*(string_literals(path) for path in wrapper_paths))
    )
    checks.append(
        {
            "check": "navigation_adapter_has_no_case_literals",
            "case_id_hits": wrapper_case_hits,
            "passed": not wrapper_case_hits
            and all("case_id ==" not in path.read_text(encoding="utf-8") for path in wrapper_paths),
        }
    )

    passed = all(item["passed"] for item in checks)
    output = {
        "schema_version": 1,
        "status": "passed" if passed else "failed",
        "claim": (
            "The frozen expansion is case-agnostic at the rule/code level. "
            "This does not by itself prove statistical generalization."
        ),
        "checks": checks,
    }
    output_path = EXP_DIR / "evaluation/generality-audit-v1.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": output["status"], "checks": len(checks)}, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
