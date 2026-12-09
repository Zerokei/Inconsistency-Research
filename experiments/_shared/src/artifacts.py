"""Portable artifact locations without changing historical payloads or hashes.

Relative paths are always relative to the repository, never the shell's cwd.
Only declared filesystem fields are translated; prompts, excerpts, CLI arguments
and hash values are left untouched. Historical JSON stays unchanged on disk.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
import tarfile
import tempfile
from typing import Any


PATH_FIELDS = frozenset({
    "output_path", "request_path", "response_path", "sample_path",
    "ground_truth_path", "metadata_path", "previous_summary_path",
})

LEGACY_DATASET_PREFIXES = {
    "Code4rena": "datasets/raw/2021-2024/Code4rena",
    "DeFiHackLabsCVEs": "datasets/raw/2021-2024/DeFiHackLabsCVEs",
    "metadata": "datasets/raw/2021-2024/metadata",
}
FROZEN_DATASET_ARCHIVE = Path("misc/archives/datasets-before-flat-20261029.tar.gz")
_ARCHIVE_TEMP: tempfile.TemporaryDirectory | None = None
_ARCHIVE_CACHE: dict[tuple[Path, str], Path] = {}


def archived_relative_path(path: Path) -> Path | None:
    """Return the frozen dataset path for a path in the temporary cache."""
    if _ARCHIVE_TEMP is None:
        return None
    try:
        return Path(path).relative_to(Path(_ARCHIVE_TEMP.name))
    except ValueError:
        return None


def _archived_dataset_path(path: Path, root: Path) -> Path | None:
    """Resolve a missing historical dataset path from the frozen archive.

    Only the requested file or subtree is extracted, and only under a process
    temporary directory. This keeps archived raw data out of the active tree.
    """
    global _ARCHIVE_TEMP
    try:
        relative = path.relative_to(root).as_posix()
    except ValueError:
        return None
    if not (relative.startswith("datasets/raw/") or relative.startswith("datasets/curated/")):
        return None
    archive = root / FROZEN_DATASET_ARCHIVE
    if not archive.is_file():
        return None
    cached = _ARCHIVE_CACHE.get((root, relative))
    if cached is not None and cached.exists():
        return cached

    if _ARCHIVE_TEMP is None:
        _ARCHIVE_TEMP = tempfile.TemporaryDirectory(prefix="frozen-dataset-paths-")
    destination = Path(_ARCHIVE_TEMP.name) / relative
    prefix = relative.rstrip("/")
    found = False
    destination_is_dir = False
    with tarfile.open(archive, "r:gz") as bundle:
        for member in bundle.getmembers():
            name = Path(member.name)
            if name.is_absolute() or ".." in name.parts:
                raise ValueError(f"Unsafe frozen dataset archive path: {member.name}")
            normalized = name.as_posix().rstrip("/")
            if normalized != prefix and not normalized.startswith(prefix + "/"):
                continue
            if not (normalized.startswith("datasets/raw/") or normalized.startswith("datasets/curated/")):
                raise ValueError(f"Unexpected frozen dataset archive path: {member.name}")
            target = Path(_ARCHIVE_TEMP.name) / normalized
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                found = True
                destination_is_dir = True
                continue
            if not member.isfile():
                raise ValueError(f"Unsupported frozen dataset archive member: {member.name}")
            if target.exists():
                found = True
                if normalized != prefix:
                    destination_is_dir = True
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            source = bundle.extractfile(member)
            if source is None:
                raise ValueError(f"Cannot read frozen dataset archive member: {member.name}")
            with source, target.open("xb") as output:
                output.write(source.read())
            found = True
            if normalized != prefix:
                destination_is_dir = True
    if not found:
        return None
    result = destination if destination_is_dir else destination
    _ARCHIVE_CACHE[(root, relative)] = result
    return result


def _canonical_dataset_path(path: Path, root: Path) -> Path:
    """Resolve removed root-level dataset aliases without rewriting saved JSON."""
    try:
        relative = path.relative_to(root)
    except ValueError:
        return path
    parts = relative.parts
    if len(parts) >= 2 and parts[0] == "datasets" and parts[1] in LEGACY_DATASET_PREFIXES:
        return root / LEGACY_DATASET_PREFIXES[parts[1]] / Path(*parts[2:])
    return path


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
        resolved = _canonical_dataset_path(root / path, root).resolve()
        if not resolved.is_relative_to(root):
            raise ValueError(f"Artifact path escapes repository: {value}")
        if resolved.exists():
            return resolved
        return _archived_dataset_path(resolved, root) or resolved
    # Keep external --output-root and --dataset-root locations. Only a prefix
    # recorded in this repository's historical indexes identifies an old clone.
    if path.is_relative_to(root):
        resolved = _canonical_dataset_path(path, root).resolve()
        if resolved.exists():
            return resolved
        return _archived_dataset_path(resolved, root) or resolved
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
