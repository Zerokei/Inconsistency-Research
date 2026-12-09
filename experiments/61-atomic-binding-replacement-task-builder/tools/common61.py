from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Any


EXP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP_DIR.parents[1]


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_bytes(value: Any) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def digest_value(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(path: Path) -> str:
    return path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()


def binding(path: Path) -> dict[str, Any]:
    return {"path": relative(path), "sha256": sha256_file(path)}


def verify_binding(value: dict[str, Any]) -> Path:
    path = REPO_ROOT / value["path"]
    if not path.is_file():
        raise RuntimeError(f"bound file is missing: {value['path']}")
    actual = sha256_file(path)
    if actual != value["sha256"]:
        raise RuntimeError(f"hash mismatch for {value['path']}: {actual}")
    return path


def stable_id(prefix: str, *parts: Any, length: int = 20) -> str:
    payload = "\0".join(
        json.dumps(part, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        for part in parts
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:length]
    return f"{prefix}-{digest}"


def normalize(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or "")).casefold()


def dedupe_dicts(values: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique = {canonical_bytes(value): value for value in values}
    return [unique[key] for key in sorted(unique)]


def dedupe_strings(values: list[str]) -> list[str]:
    return sorted({value for value in values if value})


def write_json(path: Path, value: Any, *, check: bool = False) -> None:
    payload = canonical_bytes(value)
    if check:
        if not path.is_file() or path.read_bytes() != payload:
            raise RuntimeError(f"artifact is not reproducible: {relative(path)}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
