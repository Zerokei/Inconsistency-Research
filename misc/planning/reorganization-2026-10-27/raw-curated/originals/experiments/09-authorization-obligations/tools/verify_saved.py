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
IGNORED_NAMES = {
    ".git",
    ".pytest_cache",
    ".sites-runtime",
    ".venv",
    "__pycache__",
    "node_modules",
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
    return IGNORED_NAMES.intersection(names)


def _ignore_experiment_payload(path, names):
    return EXPERIMENT_IGNORED_NAMES.intersection(names)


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


def _overlay_historical_tools(repository, view, protected_index):
    """Restore only the archived tool bytes expected by the frozen inventory."""
    inventory = json.loads(protected_index.read_text(encoding="utf-8"))
    prefix = "vulnerability-atlas/tools/"
    all_rows = [row for row in inventory["files"] if row["path"].startswith(prefix)]

    records = []
    retained = []
    archive = repository / ORIGINAL_ATLAS_TOOLS
    active_tools = repository / "datasets/curation/vulnerability-atlas/tools"
    view_tools = view / "vulnerability-atlas/tools"
    for row in all_rows:
        relative_name = row["path"][len(prefix):]
        archived = archive / relative_name
        active = active_tools / relative_name
        destination = view_tools / relative_name
        if not active.is_file() or not destination.is_file():
            raise FileNotFoundError(row["path"])

        active_hash = digest(active)
        if digest(destination) != active_hash:
            raise AssertionError(f"Temporary view did not capture current tool bytes: {row['path']}")

        if not archived.is_file():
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
    if len(records) != 4:
        raise AssertionError(f"Expected four archived atlas tool overlays, found {len(records)}")
    if len(all_rows) != 10 or len(retained) != 6:
        raise AssertionError(
            f"Expected ten protected atlas tools (four overlaid, six retained), found "
            f"{len(all_rows)} total / {len(retained)} retained"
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
    active_atlas_paths = [
        repository / "datasets/curation" / row["path"]
        for row in protected_inventory["files"]
        if row["path"].startswith("vulnerability-atlas/tools/")
    ]
    active_atlas_before = {str(path): digest(path) for path in active_atlas_paths}
    original_cwd = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="exp09-saved-verification-") as temporary:
        view = Path(temporary) / "repository"
        _copy_repository_view(repository, view)
        protected_index = (
            view
            / "experiments"
            / EXPERIMENT_ID
            / "runs/20261022T143552Z-paired-pilot/reference/protected-files.start.json"
        )
        overlays = _overlay_historical_tools(repository, view, protected_index)
        result, exit_code = _run_sealed_verifier(view)
        if Path.cwd() != original_cwd:
            raise AssertionError("Verification wrapper changed the caller's working directory")

    active_atlas_after = {str(path): digest(path) for path in active_atlas_paths}
    if active_atlas_after != active_atlas_before:
        raise AssertionError("Active atlas tool files changed during temporary verification")

    output = {
        "schema_version": "layout-aware-saved-verification.v1",
        "passed": bool(result.get("passed")) and exit_code == 0,
        "layout_context": {
            "temporary_historical_repository_view": True,
            "temporary_view_removed_after_run": True,
            "sealed_verifier_source_sha256": result.get("verifier_sha256"),
            "active_atlas_tools_adapted_for_current_layout": any(
                item["active_sha256"] != item["historical_sha256"]
                for item in overlays["overlaid"]
            ),
            "historical_atlas_tool_overlays": overlays,
            "active_atlas_tools_modified": False,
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
