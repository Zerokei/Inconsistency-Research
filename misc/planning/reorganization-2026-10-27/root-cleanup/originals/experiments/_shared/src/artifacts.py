"""Portable artifact locations without changing historical payloads or hashes.

Relative paths are always relative to the repository, never the shell's cwd.
Only declared filesystem fields are translated; prompts, excerpts, CLI arguments
and hash values are left untouched. Historical JSON stays unchanged on disk.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any


PATH_FIELDS = frozenset({
    "output_path", "request_path", "response_path", "sample_path",
    "ground_truth_path", "metadata_path", "previous_summary_path",
})


@lru_cache(maxsize=16)
def _legacy_roots(root: Path) -> tuple[Path, ...]:
    """Discover old checkout prefixes from the saved evaluation indexes."""
    prefixes = set()
    for index in (root / "experiments").glob("*/requests/eval/index.json"):
        sample = json.loads(index.read_text(encoding="utf-8")).get("sample_path", "")
        suffix = f"/experiments/{index.parents[2].name}/sample.json"
        if sample.endswith(suffix) and Path(sample).is_absolute():
            prefixes.add(Path(sample[:-len(suffix)]))
    return tuple(sorted(prefixes, key=lambda path: len(path.parts), reverse=True))


def resolve_path(value: str | Path, root: Path) -> Path:
    root = root.resolve()
    path = Path(value)
    if not path.is_absolute():
        resolved = (root / path).resolve()
        if not resolved.is_relative_to(root):
            raise ValueError(f"Artifact path escapes repository: {value}")
        return resolved
    # Keep external --output-root and --dataset-root locations. Only a prefix
    # recorded in this repository's historical indexes identifies an old clone.
    if path.is_relative_to(root):
        return path.resolve()
    for prefix in _legacy_roots(root):
        if path.is_relative_to(prefix):
            return resolve_path(path.relative_to(prefix), root)
    return path.resolve()


def translate_paths(data: Any, root: Path, *, portable: bool = False) -> Any:
    """Return a copy with only known path fields resolved or serialized."""
    if isinstance(data, list):
        return [translate_paths(item, root, portable=portable) for item in data]
    if not isinstance(data, dict):
        return data
    result = {}
    for key, value in data.items():
        is_report_path = key == "path" and "model" in data and "status" in data
        if (key in PATH_FIELDS or is_report_path) and isinstance(value, str) and value:
            path = resolve_path(value, root)
            result[key] = (path.relative_to(root.resolve()).as_posix()
                           if portable and path.is_relative_to(root.resolve()) else str(path))
        elif key in {"prompt", "instructions", "output_schema"}:
            # These form the model-visible identity, including schema property names.
            result[key] = value
        else:
            result[key] = translate_paths(value, root, portable=portable)
    return result


def read_json(path: Path, root: Path) -> Any:
    return translate_paths(json.loads(path.read_text(encoding="utf-8")), root)


def write_json(path: Path, data: Any, root: Path, *, immutable: bool = False) -> None:
    """Keep equivalent saved artifacts byte-for-byte; reject changed requests."""
    if path.exists():
        if (json.dumps(read_json(path, root), sort_keys=True)
                == json.dumps(translate_paths(data, root), sort_keys=True)):
            return
        if immutable:
            raise ValueError(f"existing request changed; preserve the original run: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(translate_paths(data, root, portable=True),
                               ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
