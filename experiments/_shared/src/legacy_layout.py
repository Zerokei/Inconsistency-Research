"""Resolve retired paths and recreate them only in disposable verification views."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path


MIGRATION = Path("misc/planning/reorganization-2026-10-27/adaptations.json")
FROZEN_DATASET_ARCHIVE = Path("misc/archives/datasets-before-flat-20261029.tar.gz")


def restore_frozen_dataset_tree(
    view: Path, archive_path: Path | None = None, *, include_raw: bool = True,
) -> list[str]:
    """Restore the pre-flat datasets tree into a disposable verification view.

    The archives are read from the active checkout, while files are written
    only beneath ``view``. The supplemental site archive contains protected
    historical website assets omitted from the main dataset snapshot.
    """
    import hashlib
    import tarfile

    view = Path(view).resolve()
    archive = Path(archive_path) if archive_path else view / FROZEN_DATASET_ARCHIVE
    if not archive.is_file():
        return []
    supplement = archive.with_name("datasets-historical-protected-20261029.tar.gz")
    manifest = archive.parents[1] / "planning/datasets-flat-2026-10-29/historical-protected-files.json"
    expected_assets = {}
    if supplement.is_file():
        if not manifest.is_file():
            raise FileNotFoundError(f"Missing supplemental asset manifest: {manifest}")
        data = json.loads(manifest.read_text(encoding="utf-8"))
        expected_path = supplement.relative_to(archive.parents[2]).as_posix()
        if data.get("supplement_archive") != expected_path:
            raise ValueError("Supplemental site archive does not match its manifest")
        expected_assets = {row["tar_path"]: row for row in data["files"]}

    restored: list[str] = []
    asset_members: set[str] = set()
    for source_archive, is_supplement in ((archive, False), (supplement, True)):
        if not source_archive.is_file():
            continue
        with tarfile.open(source_archive, "r:gz") as bundle:
            for member in bundle.getmembers():
                name = Path(member.name)
                if name.is_absolute() or ".." in name.parts:
                    raise ValueError(f"Unsafe frozen dataset archive path: {member.name}")
                normalized = name.as_posix().rstrip("/")
                if is_supplement:
                    if not normalized.startswith("datasets/curated/"):
                        raise ValueError(f"Unexpected supplemental archive path: {member.name}")
                    expected = expected_assets.get(normalized)
                    if expected is None:
                        raise ValueError(f"Unregistered supplemental asset: {normalized}")
                    asset_members.add(normalized)
                else:
                    if not include_raw and (normalized == "datasets/raw" or normalized.startswith("datasets/raw/")):
                        continue
                    if not (normalized in {"datasets/raw", "datasets/curated"}
                            or normalized.startswith("datasets/raw/")
                            or normalized.startswith("datasets/curated/")):
                        raise ValueError(f"Unexpected frozen dataset archive path: {member.name}")
                if member.isdir():
                    continue
                if not member.isfile():
                    raise ValueError(f"Unsupported frozen dataset archive member: {member.name}")
                destination = _local(view, normalized)
                if destination.exists():
                    if normalized.startswith("datasets/raw/") and not is_supplement:
                        continue
                    if is_supplement:
                        if not destination.is_file() or destination.is_symlink():
                            raise ValueError(f"Unexpected existing supplemental target: {normalized}")
                        content = destination.read_bytes()
                        digest = hashlib.sha256(content).hexdigest()
                        if len(content) == expected["bytes"] and digest == expected["sha256"]:
                            continue
                        destination.unlink()
                        restored.append(normalized)
                    else:
                        raise ValueError(f"Frozen curated path already exists in verification view: {normalized}")
                destination.parent.mkdir(parents=True, exist_ok=True)
                source = bundle.extractfile(member)
                if source is None:
                    raise ValueError(f"Cannot read frozen dataset archive member: {member.name}")
                with source:
                    content = source.read()
                if is_supplement:
                    digest = hashlib.sha256(content).hexdigest()
                    if len(content) != expected["bytes"] or digest != expected["sha256"]:
                        raise ValueError(f"Supplemental historical file integrity mismatch: {normalized}")
                with destination.open("xb") as output:
                    output.write(content)
                restored.append(normalized)
    if supplement.is_file() and asset_members != set(expected_assets):
        raise ValueError("Supplemental archive file inventory does not match its manifest")
    return restored


def _local(root: Path, relative: str) -> Path:
    path = root / relative
    if Path(relative).is_absolute() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Layout reference escapes repository: {relative}")
    return path


@lru_cache(maxsize=8)
def _registered_aliases(registry: Path, modified_ns: int, size: int) -> tuple[tuple[str, str], ...]:
    data = json.loads(registry.read_text(encoding="utf-8"))
    aliases = data.get("retired_compatibility_links", []) + data["compatibility_links"]
    if len({row["path"] for row in aliases}) != len(aliases):
        raise ValueError("Duplicate layout alias registration")
    return tuple((row["path"], row["target"]) for row in aliases)


def registered_aliases(repository: Path) -> list[dict]:
    registry = Path(repository) / MIGRATION
    stat = registry.stat()
    return [{"path": path, "target": target} for path, target in
            _registered_aliases(registry, stat.st_mtime_ns, stat.st_size)]


def resolve_legacy_reference(repository: Path, relative: str) -> Path:
    """Map a saved logical path to its current file without creating old entries."""
    repository = Path(repository).resolve()
    _local(repository, relative)
    logical = Path(relative).as_posix()
    for row in sorted(registered_aliases(repository), key=lambda row: len(row["path"]), reverse=True):
        prefix = row["path"]
        if logical == prefix or logical.startswith(prefix + "/"):
            suffix = logical[len(prefix):].lstrip("/")
            return _local(repository, str(Path(row["target"]) / suffix))
    return _local(repository, relative)


def materialize_legacy_paths(
    view: Path, *, archive_path: Path | None = None, include_raw: bool = True,
) -> list[dict]:
    """Create registered historical aliases inside an already copied temp view.

    The caller must copy the canonical repository first. Existing paths must
    already resolve to their registered target; this never replaces content.
    """
    import os

    view = Path(view).resolve()
    restore_frozen_dataset_tree(view, archive_path, include_raw=include_raw)
    records = []
    # Ancestors such as datasets/curation must exist before deeper aliases.
    for row in sorted(registered_aliases(view), key=lambda row: (row["path"].count("/"), row["path"])):
        target = _local(view, row["target"])
        if not target.exists():
            raise FileNotFoundError(f"Missing canonical verification target: {row['target']}")
        alias = _local(view, row["path"])
        if alias.exists() or alias.is_symlink():
            if alias.resolve() != target.resolve():
                raise ValueError(f"Verification alias conflicts with existing content: {row['path']}")
        else:
            alias.parent.mkdir(parents=True, exist_ok=True)
            alias.symlink_to(os.path.relpath(target, alias.parent), target_is_directory=target.is_dir())
        records.append(row)
    return records
