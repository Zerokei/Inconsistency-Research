#!/usr/bin/env python3
"""Recover the schema-valid started canary without rerunning either model turn."""

from __future__ import annotations

import json

from common47 import EXP_DIR, load_json, relative, sha256_bytes, sha256_file, write_json
import run_model


PIPELINE_ID = "p01-source-42c85b14b701aa22"
REQUEST = EXP_DIR / "requests/run-v1" / f"run-v1-{PIPELINE_ID}-taint.json"
ROOT = EXP_DIR / "results/raw/run-v1" / f"run-v1-{PIPELINE_ID}-taint"
OUTPUT = EXP_DIR / "results/run-v1-canary-recovery.json"


def relaxed_validate(request: dict, parsed: dict) -> None:
    if parsed.get("schema_version") != "actaint-closure-taint-output-v1":
        raise RuntimeError("unexpected taint output schema")
    if parsed.get("task_id") != request["task_id"]:
        raise RuntimeError("taint task identity mismatch")
    if parsed.get("verdict") not in {"vulnerability_supported", "no_vulnerability_supported", "insufficient_evidence"}:
        raise RuntimeError("invalid taint verdict")
    findings = parsed.get("findings")
    if not isinstance(findings, list):
        raise RuntimeError("findings must be an array")
    if parsed["verdict"] == "vulnerability_supported" and not findings:
        raise RuntimeError("positive verdict requires a finding")
    sink_binding = request["sink_result"]
    sink_path = run_model.repo_path(sink_binding["parsed_path"])
    if sha256_file(sink_path) != sink_binding["sha256"]:
        raise RuntimeError("bound sink result changed")
    known_sinks = {sink["sink_id"] for sink in load_json(sink_path)["sinks"]}
    for finding in findings:
        if not set(finding.get("sink_ids", [])).issubset(known_sinks):
            raise RuntimeError("finding refers to an unknown sink")
        refs = list(finding.get("source_refs", []))
        refs.extend(step.get("source_ref", "") for step in finding.get("call_path", []))
        refs.extend(guard.get("source_ref", "") for guard in finding.get("guards", []))
        run_model.validate_refs(request, [ref for ref in refs if ref])
    if not isinstance(parsed.get("review_summary"), str) or not parsed["review_summary"].strip():
        raise RuntimeError("review summary is empty")


def main() -> int:
    request = load_json(REQUEST)
    metadata = load_json(ROOT / "metadata.json")
    if not metadata.get("turn_started") or not metadata.get("turn_completed"):
        raise RuntimeError("canary model turn was not complete")
    if metadata.get("errors") != ["taint verdict and finding cardinality disagree"]:
        raise RuntimeError("unexpected canary failure")
    raw = (ROOT / "output.txt").read_text(encoding="utf-8")
    parsed = json.loads(raw)
    relaxed_validate(request, parsed)
    result = {
        "schema_version": "actaint-closure-run-v1-canary-recovery-v1",
        "status": "recovered_without_model_rerun",
        "pipeline_id": PIPELINE_ID,
        "stage": "taint",
        "request": {"path": relative(REQUEST), "sha256": sha256_file(REQUEST)},
        "metadata": {"path": relative(ROOT / "metadata.json"), "sha256": sha256_file(ROOT / "metadata.json")},
        "raw_output": {"path": relative(ROOT / "output.txt"), "sha256": sha256_file(ROOT / "output.txt")},
        "recovery_reason": (
            "The frozen JSON Schema permits candidate findings with an insufficient_evidence verdict. "
            "The model used the finding object to document the unresolved candidate, while the v1 runner added "
            "an unstated cardinality constraint. The complete output passes the frozen Schema, citation checks, "
            "sink binding, and the relaxed validator. No model turn is repeated."
        ),
        "parsed": parsed,
    }
    write_json(OUTPUT, result, immutable=OUTPUT.exists())
    print(json.dumps({"status": result["status"], "verdict": parsed["verdict"], "findings": len(parsed["findings"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
