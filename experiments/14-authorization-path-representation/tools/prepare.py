#!/usr/bin/env python3
"""Build source-only experiment-14 bundles with the frozen neutral builder."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path


HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
BUILDER = ROOT / "experiments" / "12-relational-authorization" / "tools" / "prepare.py"
CALLSITE_BUILDER = HERE / "tools" / "callsite_index.py"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_builder():
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    expected = manifest["input"]["builder_implementation_sha256"]
    if sha256(BUILDER.read_bytes()) != expected:
        raise RuntimeError("neutral builder differs from experiment-14 frozen identity")
    spec = importlib.util.spec_from_file_location("experiment14_neutral_builder", BUILDER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load neutral builder: {BUILDER}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_callsite_builder():
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    expected = manifest["input"]["callsite_index_implementation_sha256"]
    if sha256(CALLSITE_BUILDER.read_bytes()) != expected:
        raise RuntimeError("call-site index builder differs from experiment-14 frozen identity")
    spec = importlib.util.spec_from_file_location("experiment14_callsite_builder", CALLSITE_BUILDER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load call-site index builder: {CALLSITE_BUILDER}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_frozen(path: Path, value: object) -> None:
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() != data:
        raise RuntimeError(f"frozen artifact differs: {path}")
    path.write_bytes(data)


def main() -> int:
    neutral = load_builder()
    index = neutral.prepare(root=ROOT, here=HERE)
    callsite = load_callsite_builder()
    callsite_rows = 0
    for group in index["groups"]:
        sample_dir = HERE / "inputs" / group["sample_id"]
        scope = json.loads((sample_dir / "scope.json").read_text(encoding="utf-8"))
        texts = {
            source["display_name"]: (ROOT / source["registered_path"]).read_text(encoding="utf-8")
            for source in scope["sources"]
        }
        outlines = [neutral.source_outline(text, name) for name, text in texts.items()]
        derived = callsite.build_index(texts, outlines)
        write_frozen(sample_dir / "callsite-index-v1.json", derived)
        callsite_rows += derived["row_count"]
    print(json.dumps({
        "prepared": index["sample_count"],
        "registered_cases": index["registered_case_count"],
        "canonical_gt_metadata_not_model_visible": index["canonical_gt_count"],
        "index": str((HERE / "inputs" / "index.json").relative_to(ROOT)),
        "callsite_index_version": callsite.INDEX_VERSION,
        "callsite_rows": callsite_rows,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
