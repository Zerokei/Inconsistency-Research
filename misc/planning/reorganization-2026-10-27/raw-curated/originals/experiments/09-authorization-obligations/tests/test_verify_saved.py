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
    originals = repository / verify_saved.ORIGINAL_ATLAS_TOOLS
    active = repository / "datasets/curation/vulnerability-atlas/tools"
    view_target = tmp_path / "view/datasets/curation/vulnerability-atlas/tools"
    view = tmp_path / "view"
    original_rows = []
    overlay_names = ["preview.py", "update_case.py", "build_content.py", "check_site.py"]
    retained_names = [
        "UPDATE_CASE.md",
        "classification.py",
        "entry_index.py",
        "site_stats.py",
        "test_database.cjs",
        "test_update_case.py",
    ]
    names = overlay_names + retained_names

    for name in names:
        original = originals / name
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
                "path": f"vulnerability-atlas/tools/{name}",
                "bytes": expected_path.stat().st_size,
                "sha256": _sha(expected_path),
            }
        )

    (view / "vulnerability-atlas").symlink_to(
        Path("datasets/curation/vulnerability-atlas"), target_is_directory=True
    )
    protected_index = tmp_path / "protected.json"
    protected_index.write_text(json.dumps({"files": original_rows}), encoding="utf-8")
    active_hashes = {name: _sha(active / name) for name in names}
    caller_cwd = Path.cwd()

    records = verify_saved._overlay_historical_tools(repository, view, protected_index)

    assert len(records["overlaid"]) == 4
    assert len(records["retained_unchanged"]) == 6
    assert Path.cwd() == caller_cwd
    for row in original_rows:
        name = Path(row["path"]).name
        assert _sha(view / row["path"]) == row["sha256"]
        assert _sha(active / name) == active_hashes[name]
        assert (view / row["path"]).resolve().is_relative_to(view.resolve())
        assert os.path.samefile(active / name, view / row["path"]) == (name in retained_names)

