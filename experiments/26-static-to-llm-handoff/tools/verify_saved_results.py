#!/usr/bin/env python3
"""Read-only integrity and acceptance verification for experiment 26."""

from __future__ import annotations

from common import EXP_DIR, load_json, repo_path, sha256_file


def main() -> int:
    manifest = load_json(EXP_DIR / "manifest.json")
    if manifest["status"] != "complete":
        raise RuntimeError(f"experiment not complete: {manifest['status']}")
    if manifest["scope"]["model_calls"] != 0:
        raise RuntimeError("saved manifest reports model calls")
    for artifact in manifest["artifacts"]:
        path = repo_path(artifact["path"])
        if not path.is_file():
            raise RuntimeError(f"missing artifact: {artifact['path']}")
        if path.stat().st_size != artifact["bytes"]:
            raise RuntimeError(f"artifact byte drift: {artifact['path']}")
        if sha256_file(path) != artifact["sha256"]:
            raise RuntimeError(f"artifact hash drift: {artifact['path']}")

    run_path = EXP_DIR / "results/all-v1/run-index.json"
    run = load_json(run_path)
    if run["sample_count"] != 117 or run["status_counts"].get("success") != 117:
        raise RuntimeError("production run is not 117/117")
    if run["production_isolation"]["violation_count"] != 0:
        raise RuntimeError("production isolation violation saved")
    if run["status_counts"]["canonical_entries"] != 6704:
        raise RuntimeError("canonical entry count drift")
    for row in run["samples"]:
        if row["status"] != "success":
            raise RuntimeError(f"failed production row: {row['sample_id']}")
        path = repo_path(row["output"]["path"])
        if path.stat().st_size != row["output"]["bytes"]:
            raise RuntimeError(f"queue byte drift: {row['sample_id']}")
        if sha256_file(path) != row["output"]["sha256"]:
            raise RuntimeError(f"queue hash drift: {row['sample_id']}")

    strict_failure = load_json(EXP_DIR / "evaluation/acceptance-v3.json")
    if strict_failure["overall_pass"]:
        raise RuntimeError("acceptance-v3 must preserve the strict failed attempt")
    if strict_failure["summary"]["delivered_typed_obligations"] != 1160:
        raise RuntimeError("acceptance-v3 failure count drift")

    final = load_json(EXP_DIR / "evaluation/acceptance-v5.json")
    if not final["overall_pass"]:
        raise RuntimeError("final acceptance did not pass")
    if not all(item["pass"] for item in final["gate_results"].values()):
        raise RuntimeError("at least one final gate failed")
    expected = {
        "projects": 117,
        "candidates": 6704,
        "resolved_known_cases": 117,
        "resolved_root_traces": 195,
        "delivered_typed_obligations": 1374,
        "delivered_cross_boundary_typed_obligations": 1065,
        "retained_controls": 12,
        "stable_development_samples": 26,
        "closed_exact_continuations": 5,
    }
    for key, value in expected.items():
        if final["summary"].get(key) != value:
            raise RuntimeError(
                f"final metric drift: {key} expected={value} "
                f"actual={final['summary'].get(key)}"
            )
    if final["isolation_violations"] or final["source_ref_failures"]:
        raise RuntimeError("final acceptance contains evidence failures")
    print(
        {
            "experiment": manifest["experiment"],
            "status": manifest["status"],
            "production": "117/117",
            "entries": 6704,
            "root_traces": "195/195",
            "typed_obligations": "1374/1374",
            "cross_boundary_obligations": "1065/1065",
            "tests": manifest["final_result"]["tests"],
            "model_calls": 0,
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
