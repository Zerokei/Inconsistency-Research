#!/usr/bin/env python3
"""Shared deterministic helpers for experiment 29."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
from typing import Any


EXP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP_DIR.parents[1]
EXP28_TOOLS = REPO_ROOT / "experiments/28-source-first-authorization-tasks/tools"
if str(EXP28_TOOLS) not in sys.path:
    # Keep this experiment's tools ahead of inherited helpers with generic names
    # such as evaluate.py; planner/query_source still resolve from this fallback.
    sys.path.append(str(EXP28_TOOLS))


def canonical_bytes(value: Any) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def pretty_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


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


def repo_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else REPO_ROOT / path


def rel(path: Path) -> str:
    return path.resolve().relative_to(REPO_ROOT).as_posix()


def stable_id(prefix: str, *parts: Any) -> str:
    return f"{prefix}-{sha256_bytes(canonical_bytes(parts))[:20]}"


def verify(path_value: str, expected: str) -> Path:
    path = repo_path(path_value)
    actual = sha256_file(path)
    if actual != expected:
        raise RuntimeError(
            f"binding changed: {path_value} expected={expected} actual={actual}"
        )
    return path

