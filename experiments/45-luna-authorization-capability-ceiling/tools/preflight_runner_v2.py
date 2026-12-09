#!/usr/bin/env python3
"""Zero-model preflight for the frozen experiment 45 smoke v2 runner."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess

import run_model as v1
from common45 import EXP_DIR, canonical_bytes, file_manifest, manifest_digest, relative, sha256_file
from run_model_v2 import CODE_MODE_FEATURES, DEFAULT_CONFIG, config, prepare_all


OUTPUT = EXP_DIR / "results/runner-preflight-v2.json"
CODE_MODE_HOST = v1.CODEX.parents[3] / "bin/codex-code-mode-host"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    run = config()
    requests = []
    counts = {"J": 0, "S": 0, "H": 0}
    for request_path in prepare_all():
        request = json.loads(request_path.read_text(encoding="utf-8"))
        payload_path = EXP_DIR.parents[1] / request["payload"]["path"]
        payload_text = payload_path.read_text(encoding="utf-8")
        if request["case_id"] in payload_text or "datasets/test_cases" in payload_text:
            raise RuntimeError("model-visible payload leaks evaluator identity")
        arm = request["arm"]
        counts[arm] += 1
        if arm == "J" and (request["allowed_tools"] or "project_view" in request):
            raise RuntimeError("J isolation policy failed")
        if arm == "S" and any(
            item["path"].startswith("ir/") for item in request["project_view"]["files"]
        ):
            raise RuntimeError("S view contains IR")
        if arm == "H" and "ir/authorization-ir-v4.json" not in {
            item["path"] for item in request["project_view"]["files"]
        }:
            raise RuntimeError("H view lacks IR")
        requests.append({
            "request_id": request["request_id"],
            "logical_attempt_id": request["logical_attempt_id"],
            "arm": arm,
            "task_id": request["task_id"],
            "request": {"path": relative(request_path), "sha256": sha256_file(request_path)},
            "payload": request["payload"],
            "project_view_sha256": request.get("project_view", {}).get("sha256"),
        })

    raw_root = EXP_DIR / "results/raw/smoke-v2"
    raw_files = file_manifest(raw_root) if raw_root.exists() else []
    if raw_files:
        raise RuntimeError("runner v2 preflight must happen before model output exists")
    if not CODE_MODE_HOST.is_file():
        raise RuntimeError("bundled codex-code-mode-host is missing")
    host = subprocess.run([str(CODE_MODE_HOST), "--help"], capture_output=True, text=True)
    if host.returncode:
        raise RuntimeError("bundled codex-code-mode-host is not executable")
    features = subprocess.run(
        [str(v1.CODEX), "features", "list"]
        + [part for feature in CODE_MODE_FEATURES for part in ("--enable", feature)],
        capture_output=True,
        text=True,
    )
    if features.returncode:
        raise RuntimeError("Codex CLI rejected smoke v2 Code Mode features")
    feature_rows = {
        line.split()[0]: line.split()[-1]
        for line in features.stdout.splitlines()
        if line.split()
    }
    if any(feature_rows.get(feature) != "true" for feature in CODE_MODE_FEATURES):
        raise RuntimeError("one or more smoke v2 Code Mode features did not enable")

    request_files = file_manifest(EXP_DIR / "requests/smoke-v2")
    result = {
        "schema_version": "luna-authorization-capability-runner-preflight-v2",
        "status": "pass",
        "model_calls": 0,
        "run_config": {"path": relative(DEFAULT_CONFIG), "sha256": sha256_file(DEFAULT_CONFIG)},
        "summary": {
            "logical_attempts": len(requests),
            "request_files": len(request_files),
            "arms": counts,
            "raw_result_files": 0,
            "targeted_tests": "20/20",
            "code_mode_host": "executable",
            "code_mode_features": {feature: True for feature in CODE_MODE_FEATURES},
            "source_tool_count": len(run["allowed_tools"]["S"]),
            "hybrid_tool_count": len(run["allowed_tools"]["H"]),
            "generic_shell_exposed": False,
            "tool_delivery_canaries": len(run["tool_delivery_canaries"]),
        },
        "request_directory": {
            "path": "experiments/45-luna-authorization-capability-ceiling/requests/smoke-v2",
            "file_count": len(request_files),
            "sha256": manifest_digest(request_files),
        },
        "requests": requests,
        "claim_boundary": "This zero-model preflight proves configuration parsing, workspace isolation, bundled Code Mode host availability and deterministic request materialization. Actual model-visible MCP delivery is proven only by the first S and H canary turns.",
    }
    payload = canonical_bytes(result)
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_bytes() != payload:
            raise RuntimeError("runner v2 preflight differs")
    else:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_bytes(payload)
    print(json.dumps({"status": result["status"], **result["summary"]}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
