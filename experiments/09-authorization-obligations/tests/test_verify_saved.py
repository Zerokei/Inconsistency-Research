"""Regression tests for the temporary historical-layout overlay."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys


sys.dont_write_bytecode = True
WRAPPER = (
    Path(__file__).resolve().parents[1] / "tools" / "verify_saved.py"
)
SPEC = importlib.util.spec_from_file_location("verify_saved_layout", WRAPPER)
verify_saved = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verify_saved)


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_historical_overlay_is_temporary_and_preserves_active_sources(tmp_path):
    repository = tmp_path / "checkout"
    active = repository / "datasets/curated"
    view_target = tmp_path / "view/datasets/curated"
    view = tmp_path / "view"
    original_rows = []
    overlay_names = [
        "README.md",
        "AGENTS.md",
        "tools/UPDATE_CASE.md",
        "tools/preview.py",
        "tools/update_case.py",
        "tools/build_content.py",
        "tools/check_site.py",
    ]
    retained_names = [
        "tools/classification.py",
        "tools/entry_index.py",
        "tools/site_stats.py",
        "tools/test_database.cjs",
        "tools/test_update_case.py",
    ]
    names = overlay_names + retained_names

    for name in names:
        original = verify_saved._historical_atlas_archive(repository, name)
        current = active / name
        view_copy = view_target / name
        if name in overlay_names:
            original.parent.mkdir(parents=True, exist_ok=True)
        current.parent.mkdir(parents=True, exist_ok=True)
        view_copy.parent.mkdir(parents=True, exist_ok=True)
        current.write_text(f"layout-adapted {name}\n", encoding="utf-8")
        # Reproduce the actual view's hardlink optimization: copying an
        # archived tool onto this inode would overwrite the active tool.
        os.link(current, view_copy)
        expected_path = original if name in overlay_names else current
        if name in overlay_names:
            original.write_text(f"historical {name}\n", encoding="utf-8")
            expected_path = original
        original_rows.append(
            {
                "path": f"vulnerability-atlas/{name}",
                "bytes": expected_path.stat().st_size,
                "sha256": _sha(expected_path),
            }
        )

    assert not (repository / "datasets/curation").exists()
    assert not (repository / "vulnerability-atlas").exists()
    verify_saved._materialize_legacy_atlas_path(repository, view)
    protected_index = tmp_path / "protected.json"
    protected_index.write_text(json.dumps({"files": original_rows}), encoding="utf-8")
    active_hashes = {name: _sha(active / name) for name in names}
    caller_cwd = Path.cwd()

    records = verify_saved._overlay_historical_atlas_files(repository, view, protected_index)

    assert len(records["overlaid"]) == 7
    assert len(records["retained_unchanged"]) == 5
    assert Path.cwd() == caller_cwd
    for row in original_rows:
        relative = row["path"].removeprefix("vulnerability-atlas/")
        assert _sha(view / row["path"]) == row["sha256"]
        assert _sha(active / relative) == active_hashes[relative]
        assert (view / row["path"]).resolve().is_relative_to(view.resolve())
        assert os.path.samefile(active / relative, view / row["path"]) == (relative in retained_names)

