from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


EXP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP_DIR.parents[1]
UPSTREAM_DIR = REPO_ROOT / "experiments/53-principal-binding-detector-staged"


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def stable_id(prefix: str, *parts: Any) -> str:
    payload = json.dumps(parts, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"{prefix}-{hashlib.sha256(payload.encode()).hexdigest()[:16]}"


def relative(path: Path) -> str:
    return str(path.resolve().relative_to(REPO_ROOT))


def write_json(path: Path, value: Any, *, check: bool = False) -> None:
    payload = canonical_bytes(value)
    if check:
        if not path.is_file() or path.read_bytes() != payload:
            raise RuntimeError(f"generated artifact differs: {relative(path)}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def verify_binding(binding: dict[str, Any]) -> Path:
    path = REPO_ROOT / binding["path"]
    if not path.is_file():
        raise RuntimeError(f"missing bound artifact: {binding['path']}")
    actual = sha256_file(path)
    if actual != binding["sha256"]:
        raise RuntimeError(f"hash mismatch for {binding['path']}: {actual}")
    return path


def source_ref_text(ref: dict[str, Any]) -> str:
    suffix = f"-L{ref['end_line']}" if ref["end_line"] != ref["start_line"] else ""
    return f"{ref['source_id']}:L{ref['start_line']}{suffix}"


def dedupe_refs(refs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = {
        (ref["source_id"], ref["sha256"], ref["start_line"], ref["end_line"]): ref
        for ref in refs
    }
    return sorted(rows.values(), key=lambda row: (row["source_id"], row["start_line"], row["end_line"]))

