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
    return str(path.resolve().relative_to(REPO_ROOT.resolve()))


def repo_path(value: str) -> Path:
    path = (REPO_ROOT / value).resolve()
    path.relative_to(REPO_ROOT.resolve())
    return path


def write_json(path: Path, value: Any, *, check: bool = False, immutable: bool = False) -> None:
    payload = canonical_bytes(value)
    if check or (immutable and path.exists()):
        if not path.is_file() or path.read_bytes() != payload:
            raise RuntimeError(f"generated artifact differs: {relative(path)}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


ANCHOR = re.compile(r"^(S[1-9][0-9]*):L([1-9][0-9]*)(?:-L([1-9][0-9]*))?$")


def parse_anchor(value: str) -> tuple[str, int, int]:
    match = ANCHOR.fullmatch(value)
    if not match:
        raise ValueError(f"invalid source anchor: {value}")
    start = int(match.group(2))
    end = int(match.group(3) or start)
    if end < start:
        raise ValueError(f"reversed source anchor: {value}")
    return match.group(1), start, end

