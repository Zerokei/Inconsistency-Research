#!/usr/bin/env python3
"""Small deterministic helpers for experiment 26."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


EXP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP_DIR.parents[1]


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


def sha256_value(value: Any) -> str:
    return sha256_bytes(canonical_bytes(value))


def stable_id(prefix: str, *parts: Any) -> str:
    digest = sha256_bytes(canonical_bytes(parts))[:20]
    return f"{prefix}-{digest}"


def repo_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else REPO_ROOT / path


def rel(path: Path) -> str:
    return path.resolve().relative_to(REPO_ROOT).as_posix()


def verify_binding(binding: dict[str, Any]) -> Path:
    path = repo_path(binding["path"])
    actual = sha256_file(path)
    if actual != binding["sha256"]:
        raise RuntimeError(
            f"binding changed: {binding['path']} expected={binding['sha256']} actual={actual}"
        )
    return path
