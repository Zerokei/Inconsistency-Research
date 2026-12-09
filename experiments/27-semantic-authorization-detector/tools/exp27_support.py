#!/usr/bin/env python3
"""Deterministic helpers for experiment 27."""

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


def write_json(path: Path, value: Any, *, replace: bool = False) -> None:
    payload = canonical_bytes(value)
    if path.exists() and not replace:
        if path.read_bytes() != payload:
            raise RuntimeError(f"refusing to overwrite changed artifact: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def sha256_value(value: Any) -> str:
    return sha256_bytes(canonical_bytes(value))


def stable_id(prefix: str, *parts: Any) -> str:
    return f"{prefix}-{sha256_value(parts)[:20]}"


def repo_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else REPO_ROOT / path


def rel(path: Path) -> str:
    return path.resolve().relative_to(REPO_ROOT).as_posix()


def virtual_source_path(path: str) -> str:
    marker = "/buggy/"
    normalized = path.replace("\\", "/")
    if marker in normalized:
        virtual = normalized.split(marker, 1)[1]
    elif "/src/" in normalized and "/contexts/" in normalized:
        virtual = normalized.split("/src/", 1)[1]
    else:
        raise RuntimeError(f"source cannot be mapped to a neutral project path: {path}")
    if not virtual or virtual.startswith("/") or ".." in Path(virtual).parts:
        raise RuntimeError(f"unsafe virtual source path: {path}")
    return virtual


def neutral_source_ref(source_ref: dict[str, Any]) -> dict[str, Any]:
    path = source_ref.get("path")
    if not isinstance(path, str):
        raise RuntimeError("source reference lacks a registered path")
    output = {
        key: value
        for key, value in source_ref.items()
        if key not in {"path"}
    }
    output["virtual_path"] = virtual_source_path(path)
    return output


def assert_model_visible_is_neutral(payload: Any, forbidden_literals: set[str]) -> None:
    raw = canonical_bytes(payload).decode("utf-8")
    generic_forbidden = {
        "datasets/test_cases/",
        "datasets\\test_cases\\",
        '"case_id"',
        '"finding_id"',
        '"ground_truth"',
        '"preclassification"',
        '"fixed_source"',
    }
    violations = sorted(item for item in generic_forbidden | forbidden_literals if item and item in raw)
    if violations:
        raise RuntimeError(f"model-visible isolation violation: {violations}")

