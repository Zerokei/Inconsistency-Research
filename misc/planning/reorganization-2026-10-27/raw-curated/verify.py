"""Read-only raw/curated migration and dataset-version verification."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / "datasets/curated").is_dir()
            and (p / "experiments").is_dir())
sys.path.insert(0, str(ROOT / "experiments/_shared"))
from src.legacy_layout import resolve_legacy_reference


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inside(relative):
    path = ROOT / relative
    if Path(relative).is_absolute() or not path.resolve().is_relative_to(ROOT):
        raise ValueError(f"Path outside repository: {relative}")
    return path


def verify():
    before = json.loads((HERE / "before.json").read_text())
    changes = {r["old_path"]: r for r in json.loads((HERE / "adaptations.json").read_text())["changes"]}
    unchanged = adapted = archived = 0
    errors = []
    for row in before["files"]:
        current = resolve_legacy_reference(ROOT, row["path"])
        if row["path"] in changes:
            change = changes[row["path"]]
            original = inside(change["original"])
            if (not original.is_file() or digest(original) != row["sha256"]
                    or original.stat().st_size != row["bytes"]):
                errors.append(f"Original adapter missing: {row['path']}")
            if change.get("action") == "archive_layout_note":
                if current.exists() or current.is_symlink():
                    errors.append(f"Obsolete layout note restored at old path: {row['path']}")
                archived += 1
                continue
            if (not current.is_file() or digest(current) != change["current_sha256"]):
                errors.append(f"Current adapter mismatch: {row['path']}")
            adapted += 1
        elif (not current.is_file() or current.stat().st_size != row["bytes"]
              or digest(current) != row["sha256"]):
            errors.append(f"Original dataset file changed or missing: {row['path']}")
        else:
            unchanged += 1
    canonical = {p.name for p in (ROOT / "datasets").iterdir()
                 if p.is_dir() and not p.is_symlink()}
    if canonical != {"raw", "curated"}:
        errors.append(f"Unexpected formal dataset directories: {sorted(canonical)}")
    if (ROOT / "datasets/curated/.git").exists():
        errors.append("Curated is still a nested repository")
    archived_git = HERE / "vulnerability-atlas.git"
    if not (archived_git / "HEAD").is_file() or not (archived_git / "objects").is_dir():
        errors.append("Original atlas Git history missing")

    # Import the same curated loader used by new experiments. It verifies the
    # registry's source version, all selected source hashes and path boundaries.
    sys.path.insert(0, str(ROOT))
    from src.detection.curated import load_registry
    registry = load_registry(statuses=None)
    return {
        "ok": not errors,
        "model_calls": 0,
        "original_dataset_files": len(before["files"]),
        "byte_identical_files": unchanged,
        "path_or_navigation_adapters_with_originals": adapted,
        "obsolete_layout_notes_archived": archived,
        "canonical_dataset_directories": sorted(canonical),
        "curated_registry_loaded": True,
        "curated_registry_cases": len(registry.cases),
        "curated_default_classified_cases": sum(c["status"] == "classified" for c in registry.cases),
        "errors": errors,
    }


if __name__ == "__main__":
    try:
        result = verify()
    except Exception as exc:
        result = {"ok": False, "model_calls": 0, "error": str(exc)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
