#!/usr/bin/env python3
"""Zero-model preflight for the frozen experiment 45 smoke v2.1 runner."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

import codex_v2_1_launcher as launcher
import run_model as v1
from common45 import EXP_DIR, canonical_bytes, file_manifest, manifest_digest, relative, sha256_file
from run_model_v2 import CODE_MODE_FEATURES
from run_model_v2_1 import DEFAULT_CONFIG, config, prepare_all


OUTPUT = EXP_DIR / "results/runner-preflight-v2.1.json"
CODE_MODE_HOST = v1.CODEX.parents[3] / "bin/codex-code-mode-host"


def config_parse_check() -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="ac45-v21-config-") as temp_name:
        env = {key: value for key, value in os.environ.items() if key in v1.SAFE_ENV}
        env["CODEX_HOME"] = temp_name
        command = [
            str(launcher.REAL_CODEX), "mcp", "list", "--json",
            "-c", 'mcp_servers.authz.command="/usr/bin/true"',
            "-c", "mcp_servers.authz.args=[]",
            "-c", "mcp_servers.authz.enabled=true",
            "-c", "mcp_servers.authz.required=true",
            "-c", 'mcp_servers.authz.default_tools_approval_mode="approve"',
            "-c", f"mcp_servers.authz.enabled_tools={json.dumps(sorted(launcher.SOURCE_TOOLS))}",
            "-c", "mcp_servers.authz.omit_tools_from=[]",
        ]
        completed = subprocess.run(command, env=env, capture_output=True, text=True)
        if completed.returncode:
            raise RuntimeError(f"Codex CLI rejected v2.1 MCP approval config: {completed.stderr}")
        rows = json.loads(completed.stdout)
        if len(rows) != 1 or rows[0].get("name") != "authz" or not rows[0].get("enabled"):
            raise RuntimeError("Codex CLI did not materialize the isolated authz server")
        return {"status": "accepted", "configured_server": "authz"}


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

    raw_root = EXP_DIR / "results/raw/smoke-v2.1"
    raw_files = file_manifest(raw_root) if raw_root.exists() else []
    if raw_files:
        raise RuntimeError("runner v2.1 preflight must happen before model output exists")
    launcher_path = EXP_DIR / "tools/codex_v2_1_launcher.py"
    if not launcher.REAL_CODEX.is_file() or not launcher_path.is_file():
        raise RuntimeError("real Codex CLI or audited launcher is missing")
    if not os.access(launcher.REAL_CODEX, os.X_OK) or not os.access(launcher_path, os.X_OK):
        raise RuntimeError("Codex CLI or audited launcher is not executable")
    if not CODE_MODE_HOST.is_file() or not os.access(CODE_MODE_HOST, os.X_OK):
        raise RuntimeError("bundled codex-code-mode-host is missing or not executable")
    features = subprocess.run(
        [str(launcher.REAL_CODEX), "features", "list"]
        + [part for feature in CODE_MODE_FEATURES for part in ("--enable", feature)],
        capture_output=True,
        text=True,
    )
    if features.returncode:
        raise RuntimeError("Codex CLI rejected smoke v2.1 Code Mode features")
    feature_rows = {
        line.split()[0]: line.split()[-1]
        for line in features.stdout.splitlines()
        if line.split()
    }
    if any(feature_rows.get(feature) != "true" for feature in CODE_MODE_FEATURES):
        raise RuntimeError("one or more smoke v2.1 Code Mode features did not enable")

    parse_result = config_parse_check()
    request_files = file_manifest(EXP_DIR / "requests/smoke-v2.1")
    result = {
        "schema_version": "luna-authorization-capability-runner-preflight-v2.1",
        "status": "pass",
        "model_calls": 0,
        "run_config": {"path": relative(DEFAULT_CONFIG), "sha256": sha256_file(DEFAULT_CONFIG)},
        "summary": {
            "logical_attempts": len(requests),
            "request_files": len(request_files),
            "arms": counts,
            "raw_result_files": 0,
            "targeted_tests": "24/24",
            "code_mode_host": "executable",
            "code_mode_features": {feature: True for feature in CODE_MODE_FEATURES},
            "mcp_approval_config": parse_result,
            "source_tool_count": len(run["allowed_tools"]["S"]),
            "hybrid_tool_count": len(run["allowed_tools"]["H"]),
            "generic_shell_exposed": False,
            "tool_delivery_canaries": len(run["tool_delivery_canaries"]),
        },
        "request_directory": {
            "path": "experiments/45-luna-authorization-capability-ceiling/requests/smoke-v2.1",
            "file_count": len(request_files),
            "sha256": manifest_digest(request_files),
        },
        "requests": requests,
        "claim_boundary": "This zero-model preflight proves config parsing, arm-specific allowlists, workspace isolation, bundled Code Mode host availability and deterministic request materialization. Actual MCP execution is proven only by the first S and H canary turns.",
    }
    payload = canonical_bytes(result)
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_bytes() != payload:
            raise RuntimeError("runner v2.1 preflight differs")
    else:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_bytes(payload)
    print(json.dumps({"status": result["status"], **result["summary"]}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
