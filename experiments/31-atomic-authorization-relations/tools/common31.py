#!/usr/bin/env python3
"""Shared deterministic helpers for experiment 31."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from typing import Any


EXP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP_DIR.parents[1]
EXP30_TOOLS = REPO_ROOT / "experiments/30-caller-context-authorization-closure/tools"


def load_module(name: str, path: Path) -> Any:
    prior = list(sys.path)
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
        sys.path[:] = prior


closure30 = load_module("exp31_bound_closure30", EXP30_TOOLS / "build_closure.py")
common30 = load_module("exp31_bound_common30", EXP30_TOOLS / "common30.py")


def canonical_bytes(value: Any) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_bytes(value))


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
