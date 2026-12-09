"""Read-only migration audit: old evidence bytes, explicit adapters and aliases.

No models, subprocesses or network calls. The complete pre-move inventory also
includes locally downloaded source archives; missing archives are explicit errors.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents
            if (p / "datasets").is_dir() and (p / "experiments").is_dir())
sys.path.insert(0, str(ROOT / "experiments/_shared"))
from src.legacy_layout import resolve_legacy_reference


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def local(relative: str) -> Path:
    path = ROOT / relative
    if Path(relative).is_absolute() or not path.resolve().is_relative_to(ROOT):
        raise ValueError(f"Migration path escapes repository: {relative}")
    return path


def verify() -> dict:
    before = json.loads((HERE / "before.json").read_text())
    adaptations = json.loads((HERE / "adaptations.json").read_text())
    changes = {row["old_path"]: row for row in adaptations["changes"]}
    errors = []
    unchanged = adapted = archived = retired_configs = total_bytes = 0
    seen = set()
    for row in before["files"]:
        relative = row["path"]
        path = resolve_legacy_reference(ROOT, relative)
        total_bytes += row["bytes"]
        change = changes.get(relative)
        if change:
            seen.add(relative)
            original = local(change["original"])
            if (not original.is_file() or original.stat().st_size != row["bytes"]
                    or sha(original) != row["sha256"]):
                errors.append(f"Original adapter bytes lost: {relative}")
            if change["action"] in {"archive_unused_scaffold", "archive_retired_development_config"}:
                active = ROOT / relative
                if active.exists() or active.is_symlink():
                    errors.append(f"Archived file unexpectedly restored: {relative}")
                if change["action"] == "archive_retired_development_config":
                    retired_configs += 1
                else:
                    archived += 1
            else:
                target = local(change["current"])
                if not target.is_file() or sha(target) != change["current_sha256"]:
                    errors.append(f"Adapted code changed: {relative}")
                if not path.is_file() or path.resolve() != target.resolve():
                    errors.append(f"Legacy adapter path broken: {relative}")
                adapted += 1
        elif (not path.is_file() or path.stat().st_size != row["bytes"]
              or sha(path) != row["sha256"]):
            errors.append(f"Historical bytes changed or missing: {relative}")
        else:
            unchanged += 1
    if set(changes) != seen:
        errors.append("Adaptation list contains paths absent from the original inventory")

    symlinks = adaptations["compatibility_links"]
    for row in symlinks:
        path = ROOT / row["path"]
        target = local(row["target"])
        if not path.is_symlink() or not path.exists() or path.resolve() != target.resolve():
            errors.append(f"Compatibility link changed or broken: {row['path']}")
    retired = adaptations.get("retired_compatibility_links", [])
    retired_config_paths = {row["old_path"] for row in changes.values()
                            if row["action"] == "archive_retired_development_config"}
    for row in [*symlinks, *retired]:
        if (row["path"] in retired_config_paths
                or row["path"] == ".claude" or row["path"].startswith(".claude/")):
            errors.append(f"Retired development configuration registered as alias: {row['path']}")
    for row in retired:
        path = ROOT / row["path"]
        if path.exists() or path.is_symlink():
            errors.append(f"Retired entry still present in checkout: {row['path']}")
    root_directories = sorted(p.name for p in ROOT.iterdir()
                              if p.is_dir() and not p.name.startswith("."))
    if retired and root_directories != ["datasets", "experiments", "misc"]:
        errors.append(f"Unexpected visible root directories: {root_directories}")

    nested_path = HERE / "nested-repositories.json"
    repositories = []
    if not nested_path.is_file():
        errors.append("Independent repository registry missing")
    else:
        for repo in json.loads(nested_path.read_text())["repositories"]:
            for key in ("history_bundle", "worktree_patch"):
                artifact = local(repo[key])
                if not artifact.is_file() or sha(artifact) != repo[key + "_sha256"]:
                    errors.append(f"Independent repository {key} changed: {repo['path']}")
            repositories.append({"path": repo["path"], "head": repo["head"]})
            if repo.get("state") == "integrated_into_main_repository":
                archive = local(repo["archived_git_dir"])
                head_path = archive / "HEAD"
                if not head_path.is_file() or not (archive / "objects").is_dir():
                    errors.append(f"Archived Git metadata missing: {repo['path']}")
                else:
                    head = head_path.read_text().strip()
                    if head.startswith("ref: "):
                        reference = head[5:]
                        ref_path = archive / reference
                        if ref_path.is_file():
                            head = ref_path.read_text().strip()
                        elif (archive / "packed-refs").is_file():
                            matches = [line.split()[0] for line in (archive / "packed-refs").read_text().splitlines()
                                       if line.endswith(" " + reference)]
                            head = matches[0] if len(matches) == 1 else "unresolved"
                    if head != repo["head"]:
                        errors.append(f"Archived Git HEAD changed: {repo['path']}")
    return {
        "ok": not errors,
        "model_calls": 0,
        "original_files": len(before["files"]),
        "original_bytes": total_bytes,
        "historical_files_byte_identical": unchanged,
        "adapted_files_with_originals_preserved": adapted,
        "unused_scaffolds_archived": archived,
        "retired_development_configs_archived": retired_configs,
        "compatibility_links": len(symlinks),
        "retired_links_available_only_in_verification_views": len(retired),
        "visible_root_directories": root_directories,
        "preserved_repository_histories": repositories,
        "errors": errors,
    }


if __name__ == "__main__":
    result = verify()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["ok"] else 1)
