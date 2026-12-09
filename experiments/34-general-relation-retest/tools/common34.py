#!/usr/bin/env python3
"""Deterministic helpers for experiment 34."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any


EXP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP_DIR.parents[1]
HANDOFF_PATH = REPO_ROOT / "experiments/26-static-to-llm-handoff/tools/handoff.py"


def _load_module(name: str, path: Path) -> Any:
    previous = list(sys.path)
    try:
        sys.path.insert(0, str(path.parent))
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"cannot load module: {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path[:] = previous


handoff26 = _load_module("exp34_bound_handoff26", HANDOFF_PATH)


def canonical_bytes(value: Any) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any, *, immutable: bool = False) -> None:
    payload = canonical_bytes(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    if immutable and path.exists():
        if path.read_bytes() != payload:
            raise RuntimeError(f"frozen artifact differs: {path}")
        return
    path.write_bytes(payload)


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def stable_id(prefix: str, *parts: Any) -> str:
    return f"{prefix}-{sha256_bytes(canonical_bytes(parts))[:20]}"


def repo_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else REPO_ROOT / path


def rel(path: Path) -> str:
    return path.resolve().relative_to(REPO_ROOT).as_posix()


def verify(path_value: str, expected: str) -> Path:
    path = repo_path(path_value)
    actual = sha256_file(path)
    if actual != expected:
        raise RuntimeError(
            f"binding changed: {path_value} expected={expected} actual={actual}"
        )
    return path


def source_text(ctx: Any, function: dict[str, Any]) -> str:
    source_ref = function["source_ref"]
    payload = ctx.project.source_bytes[source_ref["source_id"]]
    start = int(source_ref["start"])
    length = int(source_ref["length"])
    return payload[start : start + length].decode("utf-8")


def virtual_path(ctx: Any, source_ref: dict[str, Any]) -> str:
    record = ctx.project.source_records[source_ref["source_id"]]
    return f"{source_ref['source_id'][-8:]}-{Path(record['path']).name}"
