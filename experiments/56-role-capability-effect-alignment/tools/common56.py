from __future__ import annotations

import sys
from pathlib import Path


EXP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP_DIR.parents[1]
EXP55_TOOLS = REPO_ROOT / "experiments/55-binding-replacement-taint-gate/tools"
sys.path.insert(0, str(EXP55_TOOLS))

from common55 import (  # noqa: E402,F401
    canonical_bytes,
    load_json,
    normalize,
    sha256_bytes,
    sha256_file,
    stable_id,
    validate_pipeline_definition,
    validate_schema,
)


def relative(path: Path) -> str:
    return str(path.resolve().relative_to(REPO_ROOT))


def write_json(path: Path, value, *, check: bool = False) -> None:
    payload = canonical_bytes(value)
    if check:
        if not path.is_file() or path.read_bytes() != payload:
            raise RuntimeError(f"generated artifact differs: {relative(path)}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def binding(path: Path) -> dict:
    return {"path": relative(path), "sha256": sha256_file(path)}
