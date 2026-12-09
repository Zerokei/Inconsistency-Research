#!/usr/bin/env python3
"""Revalidate a completed v2 output after a deterministic validator amendment.

The original attempt metadata remains immutable.  This tool only accepts an
exit-code-zero, tool-free model output with recorded usage and writes a separate
hash-bound validation amendment plus the parsed JSON used by the evaluator.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from exp27_support import EXP_DIR, REPO_ROOT, load_json, rel, sha256_bytes, sha256_file, write_json
from run_model import RAW_RESULTS, validate_decision


RUNNER = EXP_DIR / "tools/run_model.py"


def revalidate(request_id: str) -> dict:
    directory = RAW_RESULTS / request_id
    metadata_path = directory / "metadata.json"
    output_path = directory / "output.txt"
    if not metadata_path.is_file() or not output_path.is_file():
        raise RuntimeError("attempt lacks immutable metadata or output")
    metadata = load_json(metadata_path)
    if metadata.get("stage") != "decision-v2":
        raise RuntimeError("only decision-v2 attempts may be amended")
    if metadata.get("exit_code") != 0 or not metadata.get("usage"):
        raise RuntimeError("model turn did not complete with recorded usage")
    if metadata.get("tool_events"):
        raise RuntimeError("tool-using output cannot be amended")
    output_raw = output_path.read_text(encoding="utf-8")
    if sha256_bytes(output_raw.encode("utf-8")) != metadata.get("output_sha256"):
        raise RuntimeError("output hash differs from immutable metadata")
    request_path = REPO_ROOT / metadata["request_path"]
    if sha256_file(request_path) != metadata["request_sha256"]:
        raise RuntimeError("request hash differs from immutable metadata")
    request = load_json(request_path)
    parsed = json.loads(output_raw)
    validate_decision(request, parsed)
    parsed_path = directory / "parsed.json"
    write_json(parsed_path, parsed, replace=True)
    amendment = {
        "schema_version": "semantic-decision-v2-validation-amendment-v1",
        "status": "accepted_after_deterministic_validator_scope_fix",
        "request_id": request_id,
        "opaque_project_id": metadata["opaque_project_id"],
        "model_turn_resampled": False,
        "original_metadata": {
            "path": rel(metadata_path),
            "sha256": sha256_file(metadata_path),
            "status": metadata["status"],
            "errors": metadata["errors"],
            "usage": metadata["usage"],
        },
        "raw_output": {
            "path": rel(output_path),
            "sha256": sha256_file(output_path),
        },
        "parsed_output": {
            "path": rel(parsed_path),
            "sha256": sha256_file(parsed_path),
        },
        "validator": {
            "path": rel(RUNNER),
            "sha256": sha256_file(RUNNER),
            "scope_fix": [
                "accept every effect handle supplied anywhere in the frozen input, including selected-but-not-materialized effects",
                "accept a supplied function, call, or trace handle as authorization-claim-v1 frame_ref",
                "recognize supplied lifecycle handles in fact_queries",
            ],
        },
    }
    amendment_path = directory / "validation-amendment.json"
    write_json(amendment_path, amendment, replace=True)
    return amendment


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("request_id")
    args = parser.parse_args()
    amendment = revalidate(args.request_id)
    print(
        f"accepted {amendment['request_id']} without model resampling; "
        f"parsed={amendment['parsed_output']['sha256']}"
    )


if __name__ == "__main__":
    main()
