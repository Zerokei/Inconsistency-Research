#!/usr/bin/env python3
"""Read-only offline verification for experiment 14.

This verifier never invokes a model.  It checks the pre-validation freeze,
the 18 sealed validation attempts, the manual adjudication, and the derived
scorecard.
"""

from __future__ import annotations

from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
VALIDATION_IDS = tuple(f"sample-{number:02d}" for number in range(9, 27))
TOOL_EVENT_MARKERS = {
    "command_execution",
    "function_call",
    "mcp_call",
    "tool_call",
    "web_search",
}


class VerifyError(ValueError):
    pass


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise VerifyError(f"module unavailable: {path}")
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(value)
    finally:
        sys.dont_write_bytecode = previous
    return value


def has_tool_event(value: Any) -> bool:
    if isinstance(value, dict):
        kind = value.get("type")
        return ((isinstance(kind, str) and kind.lower() in TOOL_EVENT_MARKERS)
                or any(has_tool_event(child) for child in value.values()))
    if isinstance(value, list):
        return any(has_tool_event(child) for child in value)
    return False


def verify(root: Path = ROOT, experiment_dir: Path = HERE) -> dict[str, Any]:
    root = Path(root).resolve()
    here = Path(experiment_dir).resolve()
    errors: list[str] = []
    checks = 0

    def check(condition: bool, message: str) -> None:
        nonlocal checks
        checks += 1
        if not condition:
            errors.append(message)

    freeze_path = here / "evaluation" / "frozen" / "freeze-record.json"
    freeze = read(freeze_path)
    artifacts = freeze.get("artifact_sha256", {})
    check(freeze.get("freeze_version") == "authorization-path-validation-freeze-v1",
          "wrong freeze version")
    check(freeze.get("validation_locked_before_first_turn") is True,
          "validation was not frozen before the first turn")
    check(freeze.get("semantic_retry_count") == 0,
          "freeze records a semantic retry")
    check(freeze.get("artifact_count") == len(artifacts) == 198,
          "frozen artifact inventory differs")
    for relative, expected in sorted(artifacts.items()):
        path = root / relative
        check(path.is_file(), f"missing frozen artifact: {relative}")
        if path.is_file():
            check(sha256(path) == expected, f"frozen artifact drift: {relative}")

    manifest = read(here / "manifest.json")
    check(manifest.get("id") == "14-authorization-path-representation",
          "wrong experiment identity")
    recovery = manifest.get("recovery", {})
    check((recovery.get("protocol"), recovery.get("model"), recovery.get("reasoning_effort"),
           recovery.get("prompt_version")) == ("luna-high-v6", "gpt-6-luna", "high", "v6"),
          "active recovery protocol differs from Luna/high v6")

    registry = read(here / "evaluation" / "sample-registry.json")
    samples = registry.get("samples", [])
    check(len(samples) == 26, "sample registry must contain 26 cases")
    validation = {item["sample_id"]: item for item in samples if item.get("split") == "validation"}
    check(tuple(sorted(validation)) == VALIDATION_IDS, "validation sample inventory differs")

    schema = module("ac14_verify_schema", here / "tools" / "schema.py")
    oracle_index = read(here / "evaluation" / "frozen" / "oracle-index.json")
    check(oracle_index.get("sample_count") == 26, "Oracle sample count differs")
    check(oracle_index.get("claim_count") == 28, "Oracle atomic-claim count differs")
    for sample_id in (f"sample-{number:02d}" for number in range(1, 27)):
        oracle_path = here / "evaluation" / "frozen" / "oracles" / f"{sample_id}.json"
        try:
            oracle = read(oracle_path)
            schema.validate_document(oracle)
            check(sha256(oracle_path) == oracle_index["oracle_sha256"][sample_id],
                  f"Oracle index hash differs: {sample_id}")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            check(False, f"invalid Oracle {sample_id}: {exc}")

    expected_attempts = {f"validation-{sample_id}-v6" for sample_id in VALIDATION_IDS}
    raw_root = here / "results" / "raw"
    actual_attempts = {
        path.name for path in raw_root.iterdir()
        if path.is_dir() and path.name.startswith("validation-")
    }
    check(actual_attempts == expected_attempts,
          "validation attempt inventory differs or contains a retry")

    statuses: Counter[str] = Counter()
    total_latency = 0.0
    total_input_tokens = 0
    total_output_tokens = 0
    total_reasoning_tokens = 0
    for sample_id in VALIDATION_IDS:
        attempt_id = f"validation-{sample_id}-v6"
        directory = raw_root / attempt_id
        request_path = here / "requests" / f"{attempt_id}.json"
        metadata_path = directory / "metadata.json"
        hashes_path = directory / "hashes.json"
        try:
            request = read(request_path)
            metadata = read(metadata_path)
            seal = read(hashes_path)
        except (OSError, ValueError) as exc:
            check(False, f"cannot read sealed attempt {attempt_id}: {exc}")
            continue

        check(metadata.get("attempt_id") == attempt_id, f"attempt identity differs: {attempt_id}")
        check(metadata.get("sample_id") == sample_id and metadata.get("stage") == "validation",
              f"sample/stage identity differs: {attempt_id}")
        check(metadata.get("model") == "gpt-6-luna"
              and metadata.get("reasoning_effort") == "high"
              and metadata.get("prompt_version") == "v6",
              f"model protocol differs: {attempt_id}")
        check(metadata.get("retry_index") is None
              and metadata.get("automatic_semantic_retries") == 0,
              f"retry recorded: {attempt_id}")
        check(metadata.get("turn_started") is True and metadata.get("turn_completed") is True,
              f"turn lifecycle incomplete: {attempt_id}")
        check(metadata.get("tool_events") == [], f"metadata records a tool event: {attempt_id}")
        check(sha256(request_path) == metadata.get("request_sha256") == seal.get("request_sha256"),
              f"request hash differs: {attempt_id}")
        check(request.get("sample_id") == sample_id and request.get("stage") == "validation",
              f"request identity differs: {attempt_id}")
        check(request.get("model") == "gpt-6-luna"
              and request.get("reasoning_effort") == "high",
              f"request model differs: {attempt_id}")

        for filename, expected in seal.get("artifacts", {}).items():
            path = directory / filename
            check(path.is_file(), f"missing sealed output {attempt_id}/{filename}")
            if path.is_file():
                check(sha256(path) == expected, f"sealed output drift: {attempt_id}/{filename}")

        events = []
        events_path = directory / "events.jsonl"
        try:
            for line in events_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    events.append(json.loads(line))
        except (OSError, ValueError) as exc:
            check(False, f"invalid event stream {attempt_id}: {exc}")
        check(not has_tool_event(events), f"event stream contains a tool call: {attempt_id}")

        usage = metadata.get("usage")
        check(isinstance(usage, dict)
              and all(isinstance(usage.get(key), int) and usage[key] >= 0
                      for key in ("input_tokens", "output_tokens", "reasoning_output_tokens")),
              f"usage missing or invalid: {attempt_id}")
        usage_path = directory / "usage.json"
        if usage_path.is_file():
            check(read(usage_path) == usage, f"usage artifact differs: {attempt_id}")
        status = metadata.get("status")
        statuses[str(status)] += 1
        check(status in {"ok", "unknown"}, f"unexpected terminal status: {attempt_id}")
        if status == "ok":
            check((directory / "wire.json").is_file() and (directory / "parsed.json").is_file(),
                  f"ok attempt lacks canonical artifacts: {attempt_id}")
        else:
            check(not (directory / "wire.json").exists() and not (directory / "parsed.json").exists(),
                  f"unknown attempt should not retain canonical artifacts: {attempt_id}")
            check(bool(metadata.get("errors")), f"unknown attempt lacks recorded error: {attempt_id}")

        if isinstance(usage, dict):
            total_input_tokens += int(usage.get("input_tokens", 0))
            total_output_tokens += int(usage.get("output_tokens", 0))
            total_reasoning_tokens += int(usage.get("reasoning_output_tokens", 0))
        total_latency += float(metadata.get("latency_seconds", 0.0))

    check(statuses == Counter({"ok": 15, "unknown": 3}),
          f"validation terminal status counts differ: {dict(statuses)}")

    adjudication_path = here / "evaluation" / "adjudication-v1.json"
    scorecard_path = here / "evaluation" / "results" / "scorecard-v1.json"
    score_module = module("ac14_verify_score", here / "tools" / "score.py")
    try:
        recomputed = score_module.score(adjudication_path)
        saved = read(scorecard_path)
        recomputed.pop("generated_at", None)
        saved.pop("generated_at", None)
        check(recomputed == saved, "saved scorecard differs from offline recomputation")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        check(False, f"scorecard cannot be recomputed: {exc}")

    baseline = read(here / "evaluation" / "baseline" / "five-type-projection-v1.json")
    check(baseline.get("read_only") is True and len(baseline.get("records", [])) == 26,
          "five-type baseline is not the frozen 26-case read-only projection")
    check((here / "REPORT.md").is_file(), "final report is missing")
    check((here / "README.md").is_file(), "experiment README is missing")
    check((here / "CONTINUE.md").is_file(), "experiment CONTINUE is missing")

    return {
        "status": "ok" if not errors else "failed",
        "checks": checks,
        "errors": errors,
        "freeze_sha256": sha256(freeze_path),
        "validation_attempts": len(expected_attempts),
        "validation_statuses": dict(sorted(statuses.items())),
        "validation_latency_seconds": round(total_latency, 3),
        "validation_input_tokens": total_input_tokens,
        "validation_output_tokens": total_output_tokens,
        "validation_reasoning_output_tokens": total_reasoning_tokens,
        "model_invoked": False,
    }


def main() -> int:
    result = verify()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
