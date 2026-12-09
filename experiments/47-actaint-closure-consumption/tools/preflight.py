#!/usr/bin/env python3
"""Zero-model isolation and integrity gate for experiment 47."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

from common47 import EXP_DIR, load_json, relative, repo_path, sha256_bytes, sha256_file, write_json
import run_model


OUTPUT = EXP_DIR / "results/runner-preflight-v1.json"


def main() -> int:
    run_config = run_model.config()
    index = run_model.input_index(run_config)
    audit = load_json(repo_path(run_config["bindings"]["input_audit"]["path"]))
    if audit["status"] != "pass":
        raise RuntimeError("input audit did not pass")
    requests = run_model.prepare_all_sinks()
    if len(requests) != 48:
        raise RuntimeError("sink request count changed")
    visible_manifests = []
    payload_hashes: set[str] = set()
    for path in requests:
        request = load_json(path)
        if request["stage"] != "sink" or request["allowed_tools"]:
            raise RuntimeError("invalid sink request surface")
        payload = repo_path(request["payload"]["path"])
        if sha256_file(payload) != request["payload"]["sha256"]:
            raise RuntimeError("payload hash mismatch")
        payload_hashes.add(request["payload"]["sha256"])
        text = payload.read_text(encoding="utf-8")
        for forbidden in (request["case_id"], request.get("control_id")):
            if forbidden and forbidden in text:
                raise RuntimeError("evaluator identity leaked into model payload")
        with tempfile.TemporaryDirectory(prefix="ac47-preflight-") as name:
            visible = run_model.materialize_workspace(request, Path(name))
        if visible != ["instructions.md", "response.schema.json"]:
            raise RuntimeError("unexpected model workspace")
        visible_manifests.append(visible)

    first = load_json(requests[0])
    fake_taint = dict(first)
    fake_taint["stage"] = "taint"
    fake_taint["instructions"] = [run_config["bindings"]["common_prompt"], run_config["bindings"]["taint_prompt"]]
    fake_taint["response_schema"] = run_config["bindings"]["taint_schema"]
    with tempfile.TemporaryDirectory(prefix="ac47-taint-preflight-") as name:
        taint_visible = run_model.materialize_workspace(fake_taint, Path(name))
    if taint_visible != ["instructions.md", "response.schema.json"]:
        raise RuntimeError("unexpected taint workspace")

    results_root = run_model.result_root(run_config)
    existing_metadata = list(results_root.glob("*/metadata.json")) if results_root.exists() else []
    if existing_metadata:
        raise RuntimeError("preflight must run before the first model turn")
    result = {
        "schema_version": "actaint-closure-runner-preflight-v1",
        "status": "pass",
        "run_config": {"path": relative(run_model.DEFAULT_CONFIG), "sha256": sha256_file(run_model.DEFAULT_CONFIG)},
        "checks": {
            "input_packets": len(index["model_visible_inputs"]),
            "sink_requests": len(requests),
            "unique_sink_payloads": len(payload_hashes),
            "source_closure_pairs": 24,
            "paired_source_payloads_identical": audit["checks"]["paired_source_payloads_identical"],
            "workspace_files": ["instructions.md", "response.schema.json"],
            "allowed_tools": [],
            "existing_model_metadata": 0,
            "semantic_retries": 0,
            "max_cli_tasks": run_config["max_cli_tasks"],
        },
    }
    write_json(OUTPUT, result, immutable=OUTPUT.exists())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
