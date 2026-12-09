#!/usr/bin/env python3
"""Zero-model evidence and isolation preflight for experiment 46."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile

from common46 import EXP_DIR, load_json, relative, repo_path, sha256_file, write_json
import run_model


OUTPUT = EXP_DIR / "results/runner-preflight-v1.json"


def main() -> int:
    config = run_model.config()
    raw_root = run_model.result_root(config)
    if raw_root.exists() and any(raw_root.iterdir()):
        raise RuntimeError("preflight must be frozen before the first experiment 46 model result")
    check = subprocess.run(
        ["uv", "run", "--offline", "--no-cache", "python", str(EXP_DIR / "tools/prepare_inputs.py"), "--check"],
        cwd=run_model.REPO_ROOT if hasattr(run_model, "REPO_ROOT") else EXP_DIR.parents[1],
        capture_output=True,
        text=True,
    )
    if check.returncode:
        raise RuntimeError(f"deterministic input check failed: {check.stdout}\n{check.stderr}")
    evidence = load_json(repo_path(config["bindings"]["evidence_audit"]["path"]))
    if evidence["summary"]["passed"] != 24:
        raise RuntimeError("not all evidence packets passed")
    oracle = load_json(repo_path(config["bindings"]["evaluation_oracle"]["path"]))
    forbidden = []
    for target in oracle["targets"]:
        forbidden.extend(
            value for value in [target["case_id"], target.get("control_id"), target.get("target_title"), target.get("target_description")]
            if isinstance(value, str) and len(value) >= 8
        )
        forbidden.extend(
            requirement.get("claim")
            for requirement in target["requirements"]
            if isinstance(requirement.get("claim"), str)
        )
    requests = run_model.prepare_all()
    leaks = []
    workspace_files = set()
    for request_path in requests:
        request = load_json(request_path)
        if request["allowed_tools"] or request["arm"] != "J":
            raise RuntimeError("non-J or tool-bearing request prepared")
        payload = repo_path(request["payload"]["path"]).read_text(encoding="utf-8")
        for value in forbidden:
            if value and value in payload:
                leaks.append({"request_id": request["request_id"], "value": value})
        with tempfile.TemporaryDirectory(prefix="ac46-preflight-") as temp_name:
            names = run_model.materialize_workspace(request, Path(temp_name))
            workspace_files.update(names)
            if names != ["instructions.md", "response.schema.json"]:
                raise RuntimeError("isolated workspace exposes unexpected files")
    if leaks:
        raise RuntimeError(f"evaluator information leaked into model payloads: {leaks[:3]}")
    result = {
        "schema_version": "j-only-runner-preflight-v1",
        "model_calls": 0,
        "run_config": {"path": relative(run_model.DEFAULT_CONFIG), "sha256": sha256_file(run_model.DEFAULT_CONFIG)},
        "requests": len(requests),
        "finding_requests": 14,
        "legal_control_requests": 10,
        "evidence_packets_passed": evidence["summary"]["passed"],
        "model_workspace_files": sorted(workspace_files),
        "allowed_tools": [],
        "mcp_servers": {},
        "semantic_retries": 0,
        "deterministic_input_rebuild": "pass",
        "evaluator_leak_check": "pass",
        "isolation_check": "pass",
        "claim_boundary": "This preflight performs no model call. It proves deterministic request construction and a two-file tool-free workspace, not model compliance or semantic correctness.",
    }
    write_json(OUTPUT, result, immutable=OUTPUT.exists())
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

