from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Any


EXP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP_DIR.parents[1]


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def relative(path: Path) -> str:
    return str(path.resolve().relative_to(REPO_ROOT))


def repo_path(value: str) -> Path:
    return REPO_ROOT / value


def write_json(path: Path, value: Any, *, immutable: bool = False) -> None:
    payload = canonical_bytes(value)
    if immutable and path.exists():
        if path.read_bytes() != payload:
            raise RuntimeError(f"immutable artifact differs: {relative(path)}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def directory_digest(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    files = sorted(item for item in path.rglob("*") if item.is_file())
    for item in files:
        digest.update(str(item.relative_to(path)).encode())
        digest.update(b"\0")
        digest.update(bytes.fromhex(sha256_file(item)))
    return digest.hexdigest(), len(files)


ANCHOR = re.compile(r"^S([1-9][0-9]*):L([1-9][0-9]*)(?:-L([1-9][0-9]*))?$")


def parse_anchor(value: str) -> tuple[str, int, int]:
    match = ANCHOR.fullmatch(value)
    if not match:
        raise ValueError(f"invalid source anchor: {value}")
    start = int(match.group(2))
    end = int(match.group(3) or start)
    if end < start:
        raise ValueError(f"reversed source anchor: {value}")
    return f"S{match.group(1)}", start, end


def source_key(ref: dict[str, Any] | None) -> tuple[str, int, int]:
    ref = ref or {}
    return str(ref.get("source_id", "")), int(ref.get("start", -1)), int(ref.get("length", -1))


def record_order(record: dict[str, Any]) -> tuple[Any, ...]:
    ref = record.get("source_ref") or {}
    return (str(ref.get("source_id", "")), int(ref.get("start", -1)), record.get("kind", ""), record.get("id", ""))

