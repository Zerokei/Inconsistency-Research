"""Re-audit Solidity import closure from an immutable context index."""
from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import sys
from pathlib import Path, PurePosixPath

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from build_dependency_contexts import imports  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve(import_path: str, importer: str, remappings: list[str]) -> str:
    if import_path.startswith("."):
        return posixpath.normpath(posixpath.join(posixpath.dirname(importer), import_path))
    parsed = []
    for item in remappings:
        if "=" in item:
            prefix, target = item.split("=", 1)
            # Foundry remappings may carry a source-key prefix before ':'.
            if ":" in prefix:
                prefix = prefix.rsplit(":", 1)[1]
            parsed.append((prefix, target))
    for prefix, target in sorted(parsed, key=lambda pair: len(pair[0]), reverse=True):
        if import_path.startswith(prefix):
            suffix = import_path[len(prefix):].lstrip("/")
            return posixpath.normpath(posixpath.join(target, suffix))
    return posixpath.normpath(import_path)


def audit(index_path: Path, plan_path: Path | None = None) -> dict:
    document = json.loads(index_path.read_text(encoding="utf-8"))
    plan_document = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path else None
    plan_by_root = {row["root_id"]: row for row in plan_document.get("entries", [])} if plan_document else {}
    rows = []
    for context in document["contexts"]:
        root = context["neutral_key"]
        overlay = plan_by_root.get(root, {})
        source_dir_value = overlay.get("source_dir", context["source_dir"])
        source_dir = (plan_path.resolve().parent if plan_path else ROOT) / source_dir_value
        entrypoint = overlay.get("entrypoint", context["entrypoint"])
        remappings = overlay.get("remappings", context.get("remappings", []))
        if plan_path and root in plan_by_root:
            declared = {path.relative_to(source_dir).as_posix(): digest(path) for path in source_dir.rglob("*") if path.is_file() and not path.is_symlink()}
        else:
            declared = {item["path"]: item["sha256"] for item in context["files"]}
        hash_errors = []
        for logical, expected_hash in declared.items():
            path = source_dir / PurePosixPath(logical)
            if not path.is_file() or path.is_symlink():
                hash_errors.append({"path": logical, "error": "missing_or_symlink"})
            elif digest(path) != expected_hash:
                hash_errors.append({"path": logical, "error": "sha256_mismatch", "actual": digest(path)})
        reachable = set()
        unresolved = []
        queue = [entrypoint]
        while queue:
            importer = queue.pop(0)
            if importer in reachable:
                continue
            reachable.add(importer)
            if importer not in declared:
                unresolved.append({"importer": "<entrypoint>" if importer == context["entrypoint"] else None,
                                   "path": importer, "reason": "not_declared"})
                continue
            for dependency in imports((source_dir / PurePosixPath(importer)).read_text(encoding="utf-8", errors="replace")):
                target = resolve(dependency, importer, remappings)
                if target not in declared:
                    unresolved.append({"importer": importer, "import": dependency, "resolved": target, "reason": "not_declared"})
                elif target not in reachable:
                    queue.append(target)
        unreachable = sorted(set(declared) - reachable)
        rows.append({"neutral_key": root, "entrypoint": entrypoint, "declared_file_count": len(declared),
                     "reachable_file_count": len(reachable & set(declared)), "unreachable_file_count": len(unreachable),
                     "unreachable_paths": unreachable, "unresolved_imports": unresolved, "hash_errors": hash_errors})
    summary = {"roots": len(rows), "declared_file_instances": sum(r["declared_file_count"] for r in rows),
               "reachable_file_instances": sum(r["reachable_file_count"] for r in rows),
               "unreachable_file_instances": sum(r["unreachable_file_count"] for r in rows),
               "roots_with_unresolved_imports": sum(bool(r["unresolved_imports"]) for r in rows),
               "unresolved_import_count": sum(len(r["unresolved_imports"]) for r in rows),
               "roots_with_hash_errors": sum(bool(r["hash_errors"]) for r in rows),
               "roots_with_unreachable_files": sum(bool(r["unreachable_paths"]) for r in rows)}
    return {"schema_version": 1, "purpose": "Independent full-173 import closure audit using Solidity declaration parsing (quote-as, named-from, wildcard-from); source trees are read-only.",
            "input_context_index": str(index_path), "input_context_index_sha256": digest(index_path),
            "input_plan": str(plan_path) if plan_path else None, "input_plan_sha256": digest(plan_path) if plan_path else None,
            "parser": "build_dependency_contexts.imports with comments and non-import strings ignored",
            "summary": summary, "contexts": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    report = audit(args.index, args.plan)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
