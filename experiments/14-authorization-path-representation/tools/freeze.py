#!/usr/bin/env python3
"""Freeze the experiment-14 validation protocol after development smoke review."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
FREEZE = HERE / "evaluation" / "frozen" / "freeze-record.json"
SNAPSHOT = HERE / "evaluation" / "frozen" / "protocol-snapshot-v1.json"


class FreezeError(ValueError):
    pass


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(path: Path) -> str:
    return str(path.resolve().relative_to(ROOT.resolve()))


def write_once(path: Path, value: Any) -> None:
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise FreezeError(f"frozen artifact differs: {path}")
        return
    path.write_bytes(data)


def stable_paths() -> list[Path]:
    paths = [
        ROOT / "datasets" / "manifest.json",
        ROOT / "misc" / "writing" / "semantic-preclassification.json",
        ROOT / "experiments" / "12-relational-authorization" / "tools" / "prepare.py",
        HERE / "prompts" / "recovery-v6.md",
        HERE / "tools" / "schema.py",
        HERE / "tools" / "wire_schema.py",
        HERE / "tools" / "callsite_index.py",
        HERE / "tools" / "prepare.py",
        HERE / "tools" / "run.py",
        HERE / "tools" / "score.py",
        HERE / "tools" / "freeze.py",
        HERE / "tools" / "build_oracles.py",
        HERE / "tools" / "build_evaluation_assets.py",
        HERE / "evaluation" / "scoring-rubric-v1.json",
        HERE / "evaluation" / "adjudication-template-v1.json",
        HERE / "evaluation" / "sample-registry.json",
        HERE / "evaluation" / "oracle-pass1" / "oracle-spec-v1.json",
        HERE / "evaluation" / "oracle-pass2" / "reviews-v1.json",
        HERE / "evaluation" / "frozen" / "authorization-path-v1.schema.json",
        HERE / "evaluation" / "frozen" / "authorization-path-recovery-wire-v3.schema.json",
        HERE / "evaluation" / "frozen" / "oracle-index.json",
        HERE / "evaluation" / "benign-controls-v1.json",
        HERE / "evaluation" / "frozen" / "benign-controls-v1.json",
        HERE / "evaluation" / "baseline" / "five-type-projection-v1.json",
        HERE / "inputs" / "index.json",
        SNAPSHOT,
    ]
    paths.extend(sorted((HERE / "evaluation" / "frozen" / "oracles").glob("sample-*.json")))
    paths.extend(sorted((HERE / "evaluation" / "oracle-pass1" / "expanded").glob("sample-*.json")))
    paths.extend(sorted((HERE / "evaluation" / "protocol-history").glob("*.json")))
    for sample in [f"sample-{value:02d}" for value in range(1, 27)]:
        paths.extend([
            HERE / "inputs" / sample / "bundle.txt",
            HERE / "inputs" / sample / "scope.json",
            HERE / "inputs" / sample / "callsite-index-v1.json",
        ])
    paths.extend(sorted((HERE / "requests").glob("*-v6.json")))
    for attempt in ("smoke-sample-01-v6", "smoke-sample-04-v6"):
        paths.extend(sorted(path for path in (HERE / "results" / "raw" / attempt).iterdir() if path.is_file()))
    unique = sorted(set(path.resolve() for path in paths))
    missing = [str(path) for path in unique if not path.is_file()]
    if missing:
        raise FreezeError(f"missing freeze artifacts: {missing}")
    return unique


def verify_preconditions(manifest: dict[str, Any]) -> None:
    recovery = manifest["recovery"]
    if (recovery["protocol"], recovery["model"], recovery["reasoning_effort"], recovery["prompt_version"]) != (
        "luna-high-v6", "gpt-6-luna", "high", "v6"
    ):
        raise FreezeError("active protocol is not Luna/high v6")
    if manifest["interface"]["wire_version"] != "authorization-path-recovery-wire-v3":
        raise FreezeError("wire v3 is not active")
    if list((HERE / "results" / "raw").glob("validation-sample-*-v6")):
        raise FreezeError("validation results exist before protocol freeze")
    for attempt in ("smoke-sample-01-v6", "smoke-sample-04-v6"):
        metadata = read(HERE / "results" / "raw" / attempt / "metadata.json")
        if metadata.get("status") != "ok" or metadata.get("turn_completed") is not True:
            raise FreezeError(f"final smoke is not terminal/valid: {attempt}")
    requests = sorted((HERE / "requests").glob("*-v6.json"))
    if len(requests) != 20:
        raise FreezeError("v6 must have exactly 2 smoke and 18 validation requests")
    validation = [path for path in requests if path.name.startswith("validation-")]
    if len(validation) != 18:
        raise FreezeError("v6 validation request count differs")
    oracle_index = read(HERE / "evaluation" / "frozen" / "oracle-index.json")
    if oracle_index.get("sample_count") != 26 or oracle_index.get("claim_count") != 28:
        raise FreezeError("Oracle inventory differs")
    template = read(HERE / "evaluation" / "adjudication-template-v1.json")
    if len(template.get("samples", [])) != 18 or len(template.get("benign_controls", [])) != 12:
        raise FreezeError("adjudication template inventory differs")


def make_snapshot(manifest: dict[str, Any]) -> dict[str, Any]:
    requests = sorted((HERE / "requests").glob("*-v6.json"))
    return {
        "snapshot_version": "authorization-path-protocol-snapshot-v1",
        "dataset": manifest["dataset"],
        "input": manifest["input"],
        "interface": manifest["interface"],
        "recovery": manifest["recovery"],
        "budget": manifest["budget"],
        "evaluation": manifest["evaluation"],
        "groups": manifest["groups"],
        "active_request_sha256": {relative(path): sha256(path) for path in requests},
        "final_smoke_attempts": ["smoke-sample-01-v6", "smoke-sample-04-v6"],
        "known_development_miss": "sample-01 canonical Decent bridgeWithPayload fee-bypass path was not recovered by v6",
    }


def main() -> int:
    if FREEZE.exists():
        record = read(FREEZE)
        for name, expected in record["artifact_sha256"].items():
            path = ROOT / name
            if not path.is_file() or sha256(path) != expected:
                raise FreezeError(f"frozen artifact drift: {name}")
        print(json.dumps({"status": "verified", "artifact_count": len(record["artifact_sha256"])}, ensure_ascii=False))
        return 0

    manifest = read(HERE / "manifest.json")
    verify_preconditions(manifest)
    write_once(SNAPSHOT, make_snapshot(manifest))
    artifacts = {relative(path): sha256(path) for path in stable_paths()}
    record = {
        "freeze_version": "authorization-path-validation-freeze-v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "protocol": "luna-high-v6",
        "model": "gpt-6-luna",
        "reasoning_effort": "high",
        "artifact_count": len(artifacts),
        "artifact_sha256": artifacts,
        "validation_locked_before_first_turn": True,
        "semantic_retry_count": 0,
    }
    write_once(FREEZE, record)
    print(json.dumps({"status": "frozen", "artifact_count": len(artifacts), "freeze_sha256": sha256(FREEZE)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
