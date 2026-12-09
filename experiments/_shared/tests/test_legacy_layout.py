"""Retired paths may exist in verification views, never escape those views."""
import json
import io
from pathlib import Path
import tarfile

import pytest

from src.legacy_layout import (
    MIGRATION, materialize_legacy_paths, resolve_legacy_reference,
    restore_frozen_dataset_tree,
)


def _registry(root, aliases):
    path = root / MIGRATION
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"compatibility_links": [], "retired_compatibility_links": aliases}))


def test_retired_paths_are_resolved_without_restoring_them(tmp_path):
    source = tmp_path / "experiments/_shared/src/example.py"
    source.parent.mkdir(parents=True)
    source.write_text("original bytes\n")
    _registry(tmp_path, [{"path": "src", "target": "experiments/_shared/src"}])

    assert resolve_legacy_reference(tmp_path, "src/example.py") == source
    assert not (tmp_path / "src").exists()
    materialize_legacy_paths(tmp_path)
    assert (tmp_path / "src/example.py").read_bytes() == source.read_bytes()
    assert (tmp_path / "src").resolve().is_relative_to(tmp_path)


def test_temporary_alias_cannot_escape_view_or_replace_content(tmp_path):
    source = tmp_path / "canonical"
    source.mkdir()
    _registry(tmp_path, [{"path": "alias", "target": "canonical"}])
    existing = tmp_path / "alias"
    existing.write_text("keep me")
    with pytest.raises(ValueError, match="conflicts"):
        materialize_legacy_paths(tmp_path)
    assert existing.read_text() == "keep me"

    path = tmp_path / MIGRATION
    path.write_text(json.dumps({"compatibility_links": [], "retired_compatibility_links": [
        {"path": "outside", "target": "../outside"}
    ]}))
    with pytest.raises(ValueError, match="escapes repository"):
        materialize_legacy_paths(tmp_path)


def test_frozen_dataset_archive_restores_only_into_view_and_keeps_current_raw(tmp_path):
    archive_path = tmp_path / "frozen.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        for name, payload in (
            ("datasets/raw/a.sol", b"archived raw\n"),
            ("datasets/curated/tools/check.py", b"historical tool\n"),
        ):
            info = tarfile.TarInfo(name)
            info.size = len(payload)
            archive.addfile(info, io.BytesIO(payload))

    view = tmp_path / "view"
    raw = view / "datasets/raw/a.sol"
    raw.parent.mkdir(parents=True)
    raw.write_bytes(b"current frozen raw\n")
    restored = restore_frozen_dataset_tree(view, archive_path)

    assert restored == ["datasets/curated/tools/check.py"]
    assert raw.read_bytes() == b"current frozen raw\n"
    assert (view / "datasets/curated/tools/check.py").read_bytes() == b"historical tool\n"
    assert not (tmp_path / "datasets").exists()


def test_frozen_dataset_archive_rejects_escape_and_non_dataset_members(tmp_path):
    for member_name in ("../../outside", "README.md"):
        archive_path = tmp_path / "bad.tar.gz"
        payload = b"bad\n"
        with tarfile.open(archive_path, "w:gz") as archive:
            info = tarfile.TarInfo(member_name)
            info.size = len(payload)
            archive.addfile(info, io.BytesIO(payload))
        safe_view = tmp_path / f"view-{len(member_name)}"
        with pytest.raises(ValueError, match="Unsafe frozen dataset archive path|Unexpected frozen dataset archive path"):
            restore_frozen_dataset_tree(safe_view, archive_path)
