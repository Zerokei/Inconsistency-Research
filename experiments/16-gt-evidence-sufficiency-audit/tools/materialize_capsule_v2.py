#!/usr/bin/env python3
"""Materialize v1 capsules while preserving referenced function identities.

The frozen materializer keeps the selected facts but can omit a compact
function-index row for synthetic Slither functions referenced only by a data
edge. That does not lose the fact, but it loses the compilation-unit identity
needed to distinguish shared state from cross-root name collisions. V2 adds
only those referenced index rows; it does not add guards, effects, calls, or
data edges beyond the capsule selection.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
BASE_MATERIALIZER = (
    REPO_ROOT
    / "experiments/15-authorization-path-representation-v2/tools/materialize_capsule.py"
)


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--facts", required=True, type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--capsule-id")
    group.add_argument("--capsule-index", type=int)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    with tempfile.TemporaryDirectory(prefix="exp16-capsule-") as temp_dir:
        temporary = Path(temp_dir) / "capsule.json"
        command = [
            sys.executable,
            str(BASE_MATERIALIZER),
            "--facts",
            str(args.facts),
            "--output",
            str(temporary),
        ]
        if args.capsule_id:
            command.extend(["--capsule-id", args.capsule_id])
        else:
            command.extend(["--capsule-index", str(args.capsule_index)])
        completed = subprocess.run(command, text=True, capture_output=True, check=False)
        if completed.returncode != 0:
            raise RuntimeError(completed.stderr or completed.stdout)
        payload = json.loads(temporary.read_text(encoding="utf-8"))

    facts = json.loads(args.facts.read_text(encoding="utf-8"))
    function_ids = {item["id"] for item in payload.get("function_index", [])}
    function_ids.update(item["id"] for item in payload.get("functions", []))
    for key in ("guards", "effects", "data_edges", "lifecycle_facts", "unresolved"):
        function_ids.update(
            item["function_ref"]
            for item in payload.get(key, [])
            if item.get("function_ref")
        )
    for edge in payload.get("call_edges", []):
        function_ids.add(edge["source_function_ref"])
        if edge.get("target_function_ref"):
            function_ids.add(edge["target_function_ref"])
        function_ids.update(edge.get("dispatch_candidate_refs", []))

    payload["function_index"] = [
        item for item in facts["function_index"] if item["id"] in function_ids
    ]
    payload["provenance"]["materializer_sha256"] = sha256_file(Path(__file__))
    for _ in range(8):
        size = len(canonical_bytes(payload))
        if payload["metrics"]["serialized_bytes"] == size:
            break
        payload["metrics"]["serialized_bytes"] = size
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(canonical_bytes(payload))
    print(json.dumps(payload["metrics"], ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
