"""Run the sealed experiment-09 verifier in an isolated historical-layout view.

This compatibility wrapper adapts repository paths only inside a temporary copy.
It never calls a model, network, probe, or mutating workflow and does not alter
the saved experiment payloads or the active vulnerability-atlas tools.
"""

from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


sys.dont_write_bytecode = True

REPOSITORY = Path(__file__).resolve().parents[3]
EXPERIMENT_ID = "09-authorization-obligations"
CLOSEOUT_ID = "20261023T021245Z-adjudication-closeout"
ORIGINAL_ATLAS_TOOLS = Path(
    "misc/planning/reorganization-2026-10-27/originals/vulnerability-atlas/tools"
)
ORIGINAL_ATLAS_ROOT = Path(
    "misc/planning/reorganization-2026-10-27/raw-curated/originals/vulnerability-atlas"
)
ROOT_CLEANUP_ATLAS_TOOLS = Path(
    "misc/planning/reorganization-2026-10-27/root-cleanup/originals/datasets/curated/tools"
)
FROZEN_DATASET_ARCHIVE = Path("misc/archives/datasets-before-flat-20261029.tar.gz")
IGNORED_NAMES = {
    ".git",
    ".pytest_cache",
    ".sites-runtime",
    ".venv",
    "__pycache__",
    "node_modules",
    "vulnerability-atlas.git",
    "archives",
}
EXPERIMENT_IGNORED_NAMES = IGNORED_NAMES - {"node_modules"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _link_or_copy(source, destination):
    """Use cheap hardlinks when available, with a copy fallback across volumes."""
    try:
        os.link(source, destination)
    except OSError:
        shutil.copy2(source, destination)
    return destination


def _ignore(path, names):
    ignored = IGNORED_NAMES.intersection(names)
    if Path(path).name == "datasets":
        # Restore the historical tree from the frozen archive below; keep
        # active dataset versions out of this disposable verification view.
        ignored = ignored | {"raw", "curated", "test_cases", "excluded_cases"}
    return ignored


def _ignore_experiment_payload(path, names):
    return EXPERIMENT_IGNORED_NAMES.intersection(names)


def locate_active_atlas(repository):
    """Find an already materialized historical atlas in a verification view."""
    repository = Path(repository)
    candidate = repository / "datasets/curated"
    if candidate.is_dir():
        return candidate
    raise FileNotFoundError(
        "No archived atlas root found at datasets/curated in the verification view"
    )


def _materialize_legacy_atlas_path(repository, view):
    """Create the historical top-level path inside the temp repository only."""
    active = locate_active_atlas(view)
    relative = active.relative_to(Path(view))
    target = view / "vulnerability-atlas"
    if target.is_symlink() or target.is_file():
        target.unlink()
    elif target.exists():
        shutil.rmtree(target)
    target.symlink_to(relative, target_is_directory=True)
    return active, target


def _materialize_registered_legacy_paths(repository, view):
    """Create migration-registered aliases only inside this disposable view."""
    shared = str(REPOSITORY / "experiments" / "_shared")
    if shared not in sys.path:
        sys.path.insert(0, shared)
    from src.legacy_layout import materialize_legacy_paths

    return materialize_legacy_paths(
        view, archive_path=Path(repository) / FROZEN_DATASET_ARCHIVE,
    )


def _copy_repository_view(repository, view):
    """Copy the repository tree while keeping the experiment payload independent."""
    experiments_source = repository / "experiments"

    def ignore_experiment_payloads(path, names):
        ignored = _ignore(path, names)
        if Path(path).resolve() == experiments_source.resolve():
            ignored = set(ignored)
            ignored.add(EXPERIMENT_ID)
        return ignored

    shutil.copytree(
        repository,
        view,
        symlinks=True,
        copy_function=_link_or_copy,
        ignore=ignore_experiment_payloads,
    )
    # The verifier resolves __file__ and inventories whole run directories.
    # Give those files independent inodes so an unexpected write cannot reach
    # the user's checkout through a hardlink.
    shutil.copytree(
        experiments_source / EXPERIMENT_ID,
        view / "experiments" / EXPERIMENT_ID,
        symlinks=True,
        copy_function=shutil.copy2,
        ignore=_ignore_experiment_payload,
    )
    _materialize_registered_legacy_paths(repository, view)
    _materialize_legacy_atlas_path(repository, view)


def _historical_atlas_archive(repository, relative_path):
    if relative_path == "tools/UPDATE_CASE.md":
        return Path(repository) / ROOT_CLEANUP_ATLAS_TOOLS / "UPDATE_CASE.md"
    if relative_path in {"README.md", "AGENTS.md"}:
        return Path(repository) / ORIGINAL_ATLAS_ROOT / relative_path
    if relative_path.startswith("tools/"):
        return Path(repository) / ORIGINAL_ATLAS_TOOLS / relative_path.removeprefix("tools/")
    return None


def _overlay_historical_atlas_files(repository, view, protected_index, active_atlas=None):
    """Restore archived atlas file bytes in the temporary old-layout view."""
    inventory = json.loads(protected_index.read_text(encoding="utf-8"))
    prefix = "vulnerability-atlas/"
    all_rows = [row for row in inventory["files"] if row["path"].startswith(prefix)]

    records = []
    retained = []
    active_atlas = Path(active_atlas) if active_atlas is not None else locate_active_atlas(repository)
    for row in all_rows:
        relative_name = row["path"][len(prefix):]
        archived = _historical_atlas_archive(repository, relative_name)
        active = active_atlas / relative_name
        destination = view / row["path"]
        if not active.is_file() or not destination.is_file():
            raise FileNotFoundError(row["path"])

        active_hash = digest(active)
        if digest(destination) != active_hash:
            raise AssertionError(f"Temporary view did not capture current tool bytes: {row['path']}")

        if archived is None or not archived.is_file():
            if active.stat().st_size != row["bytes"] or active_hash != row["sha256"]:
                raise AssertionError(f"Unarchived protected tool changed: {row['path']}")
            retained.append({"path": row["path"], "sha256": active_hash, "unchanged": True})
            continue

        archived_hash = digest(archived)
        if archived.stat().st_size != row["bytes"] or archived_hash != row["sha256"]:
            raise AssertionError(f"Preserved original does not match frozen inventory: {row['path']}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        # Break any hardlink before restoring the historical bytes in the view.
        destination.unlink()
        shutil.copy2(archived, destination)
        if destination.stat().st_size != row["bytes"] or digest(destination) != row["sha256"]:
            raise AssertionError(f"Historical overlay failed verification: {row['path']}")
        records.append(
            {
                "path": row["path"],
                "historical_sha256": archived_hash,
                "active_sha256": active_hash,
                "active_bytes_preserved_in_checkout": True,
            }
        )
    if len(records) != 7:
        raise AssertionError(f"Expected seven archived atlas overlays, found {len(records)}")
    if len(retained) != len(all_rows) - len(records):
        raise AssertionError(
            f"Protected atlas inventory accounting mismatch: {len(all_rows)} total / "
            f"{len(records)} overlaid / {len(retained)} retained"
        )
    for row in all_rows:
        destination = view / row["path"]
        if not destination.is_file() or destination.stat().st_size != row["bytes"]:
            raise AssertionError(f"Protected atlas tool missing from historical view: {row['path']}")
        if digest(destination) != row["sha256"]:
            raise AssertionError(f"Historical view does not match frozen tool inventory: {row['path']}")
    return {"overlaid": records, "retained_unchanged": retained}


def _run_sealed_verifier(view):
    script = (
        view
        / "experiments"
        / EXPERIMENT_ID
        / "runs"
        / CLOSEOUT_ID
        / "tools/verify_final_checkpoint_v1.py"
    )
    if not script.is_file():
        raise FileNotFoundError(script)

    captured = io.StringIO()
    previous_argv = sys.argv
    previous_path = sys.path[:]
    previous_cwd = Path.cwd()
    exit_code = 0
    try:
        sys.argv = [str(script)]
        sys.path.insert(0, str(script.parent))
        with redirect_stdout(captured):
            try:
                exec(
                    compile(script.read_text(encoding="utf-8"), str(script), "exec"),
                    {"__name__": "__main__", "__file__": str(script)},
                )
            except SystemExit as exc:
                exit_code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    finally:
        sys.argv = previous_argv
        sys.path[:] = previous_path

    if Path.cwd() != previous_cwd:
        raise AssertionError("Sealed verifier changed the caller's working directory")
    result = json.loads(captured.getvalue())
    return result, exit_code


def verify_saved(repository=REPOSITORY):
    repository = Path(repository).resolve()
    source_experiment = repository / "experiments" / EXPERIMENT_ID
    closeout_source = source_experiment / "runs" / CLOSEOUT_ID
    protected_index_source = (
        source_experiment
        / "runs/20261022T143552Z-paired-pilot/reference/protected-files.start.json"
    )
    if not source_experiment.is_dir() or not closeout_source.is_dir():
        raise FileNotFoundError("Experiment 09 closeout payload is missing")
    if not protected_index_source.is_file():
        raise FileNotFoundError(protected_index_source)

    protected_inventory = json.loads(protected_index_source.read_text(encoding="utf-8"))
    original_cwd = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="exp09-saved-verification-") as temporary:
        temporary_root = Path(temporary)
        from src.legacy_layout import restore_frozen_dataset_tree

        # The new dataset website is not a historical atlas. Compare and run
        # the sealed verifier against a temporary reconstruction of the exact
        # pre-flat dataset archive instead.
        baseline = temporary_root / "frozen-datasets"
        restore_frozen_dataset_tree(
            baseline, repository / FROZEN_DATASET_ARCHIVE, include_raw=False,
        )
        active_atlas = baseline / "datasets/curated"
        if not active_atlas.is_dir():
            raise FileNotFoundError(f"Frozen curated tree missing from {FROZEN_DATASET_ARCHIVE}")
        active_atlas_paths = [
            active_atlas / row["path"].removeprefix("vulnerability-atlas/")
            for row in protected_inventory["files"]
            if row["path"].startswith("vulnerability-atlas/")
        ]
        active_atlas_before = {str(path): digest(path) for path in active_atlas_paths}

        view = temporary_root / "repository"
        _copy_repository_view(repository, view)
        protected_index = (
            view
            / "experiments"
            / EXPERIMENT_ID
            / "runs/20261022T143552Z-paired-pilot/reference/protected-files.start.json"
        )
        overlays = _overlay_historical_atlas_files(
            repository, view, protected_index, active_atlas=active_atlas,
        )
        result, exit_code = _run_sealed_verifier(view)
        if Path.cwd() != original_cwd:
            raise AssertionError("Verification wrapper changed the caller's working directory")
        active_atlas_after = {str(path): digest(path) for path in active_atlas_paths}
        if active_atlas_after != active_atlas_before:
            raise AssertionError("Frozen dataset archive bytes changed during temporary verification")

    output = {
        "schema_version": "layout-aware-saved-verification.v1",
        "passed": bool(result.get("passed")) and exit_code == 0,
        "layout_context": {
            "temporary_historical_repository_view": True,
            "temporary_view_removed_after_run": True,
            "sealed_verifier_source_sha256": result.get("verifier_sha256"),
            "active_atlas_files_adapted_for_current_layout": any(
                item["active_sha256"] != item["historical_sha256"]
                for item in overlays["overlaid"]
            ),
            "historical_atlas_file_overlays": overlays,
            "active_archived_dataset_files_modified": False,
            "saved_run_files_modified": False,
        },
        "verification": result,
    }
    return output, exit_code


def main():
    try:
        result, exit_code = verify_saved()
    except Exception as exc:
        result = {
            "schema_version": "layout-aware-saved-verification.v1",
            "passed": False,
            "read_only": True,
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        exit_code = 1
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return exit_code if exit_code else (0 if result.get("passed") else 1)


if __name__ == "__main__":
    raise SystemExit(main())
