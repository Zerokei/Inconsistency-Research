"""Read-only hash and Solidity import-closure audit for restored contexts."""
from __future__ import annotations

import hashlib
import json
import posixpath
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "experiments/11-actaint-buggy-batch"
PROV = BASE / "provenance"
IMPORT_RE = re.compile(r'import\s+(?:[^;]*?\s+from\s+)?["\']([^"\']+)["\']\s*;', re.S)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(name: str):
    return json.loads((PROV / name).read_text())


def resolve_import(importer: str, literal: str, available: set[str], remappings=(), mode="plain"):
    candidates = []
    if literal.startswith("."):
        candidates.append(posixpath.normpath(posixpath.join(posixpath.dirname(importer), literal)))
    else:
        candidates.append(literal)
        for prefix, target in remappings:
            if literal.startswith(prefix):
                target_path = target.rstrip("/") + "/" + literal[len(prefix):].lstrip("/")
                # C4-A remapping targets are written from the context parent ("src/...");
                # its descriptor source_dir is already that src directory.
                if mode == "c4a" and target_path.startswith("src/"):
                    target_path = target_path[4:]
                candidates.append(posixpath.normpath(target_path))
    for candidate in candidates:
        candidate = posixpath.normpath(candidate)
        if candidate in available:
            return candidate
    return None


def inspect_graph(file_paths: dict[str, Path], start: str, remappings=(), mode="plain"):
    available = set(file_paths)
    reached, unresolved, queue = set(), [], [start]
    while queue:
        current = posixpath.normpath(queue.pop())
        if current in reached:
            continue
        if current not in available:
            unresolved.append({"from": "<entrypoint>", "import": current})
            continue
        reached.add(current)
        text = file_paths[current].read_text(errors="replace")
        for literal in IMPORT_RE.findall(text):
            dest = resolve_import(current, literal, available, remappings, mode)
            if dest is None:
                unresolved.append({"from": current, "import": literal})
            else:
                queue.append(dest)
    return sorted(reached), unresolved


def audit_simple_contexts(name: str, rows: list[dict], kind: str):
    results = []
    for row in rows:
        source_dir = (BASE / row["source_dir"]) if kind == "c4b" and row["source_dir"].startswith(".runtime/") else (ROOT / row["source_dir"])
        file_rows = row.get("files")
        if file_rows is not None:
            declared = {f["path"]: f["sha256"] for f in file_rows}
        else:
            declared = row["files_sha256"]
        actual_paths = {p.relative_to(source_dir).as_posix(): p for p in source_dir.rglob("*") if p.is_file()}
        hash_mismatches = []
        missing_files = sorted(set(declared) - set(actual_paths))
        extra_files = sorted(set(actual_paths) - set(declared))
        for rel, expected in declared.items():
            if rel in actual_paths and sha(actual_paths[rel]) != expected:
                hash_mismatches.append(rel)
        if kind == "c4a":
            entry = row["entrypoint_relative_to_source_dir"]
            remappings = [(r["prefix"], r["target"]) for r in row.get("remappings", [])]
            mode = "c4a"
        else:
            entry = row["entrypoint"]
            remappings = []
            mode = "plain"
        reached, unresolved = inspect_graph(actual_paths, entry, remappings, mode)
        inferred = []
        if kind == "c4b" and unresolved:
            # The base C4-B descriptor has no effective remapping map. Resolve only
            # imports that have one unique exact suffix match in its declared tree;
            # retain this as inferred evidence, never as a claimed compiler remapping.
            pending = unresolved
            unresolved = []
            queue = [r["import"] for r in pending if r.get("from") == "<entrypoint>"]
            queue.extend(reached)
            visited = set()
            while queue:
                current = posixpath.normpath(queue.pop())
                if current in visited or current not in actual_paths:
                    continue
                visited.add(current)
                text = actual_paths[current].read_text(errors="replace")
                for literal in IMPORT_RE.findall(text):
                    dest = resolve_import(current, literal, set(declared))
                    if dest is None and not literal.startswith("."):
                        parts = literal.strip("/").split("/")
                        suffix_matches = set()
                        for cut in range(len(parts)):
                            suffix = "/".join(parts[cut:])
                            suffix_matches.update(x for x in declared if x.endswith("/" + suffix))
                        if len(suffix_matches) == 1:
                            dest = next(iter(suffix_matches))
                            inferred.append({"from": current, "import": literal, "matched_context_path": dest})
                    if dest is None:
                        unresolved.append({"from": current, "import": literal})
                    elif dest not in visited:
                        queue.append(dest)
            reached = sorted(visited)
        registered_abs = row.get("registered_source_path_host_only")
        registered_path = Path(registered_abs) if registered_abs else ROOT / row["registered_path"]
        registered_sha = sha(registered_path) if registered_path.is_file() else None
        entry_sha = sha(actual_paths[entry]) if entry in actual_paths else None
        expected_registered = row["registered_sha256"]
        results.append({
            "key": row.get("neutral_key", row.get("key")),
            "registered_path": row["registered_path"],
            "registered_sha256_expected": expected_registered,
            "registered_sha256_actual": registered_sha,
            "registered_hash_exact": registered_sha == expected_registered,
            "entrypoint": entry,
            "entrypoint_sha256": entry_sha,
            "entrypoint_matches_registered": entry_sha == expected_registered,
            "declared_file_count": len(declared),
            "actual_file_count": len(actual_paths),
            "missing_files": missing_files,
            "extra_files": extra_files,
            "hash_mismatches": hash_mismatches,
            "reachable_file_count": len(reached),
            "declared_vs_reachable_mismatch": sorted(set(declared) - set(reached)),
            "unresolved_imports": unresolved,
            "inferred_suffix_resolutions": inferred,
            "recorded_missing": row.get("closure_missing", row.get("missing", [])),
            "recorded_conflicts": row.get("closure_conflicts", []),
            "recorded_closure_claim": row.get("closure_status", row.get("closure_complete")),
            "remapping_resolution_basis": ("explicit C4-A remappings translated relative to source_dir" if kind == "c4a" else "no explicit remappings in base descriptor; unique suffix matches are exploratory only"),
            "source_dir": row["source_dir"],
        })
    return results


def audit_c4b_libs(rows: list[dict]):
    results = []
    for row in rows:
        source_dir = BASE / row["source_dir"]
        declared = {rel: meta["sha256"] for rel, meta in row["source_files"].items()}
        actual_paths = {p.relative_to(source_dir).as_posix(): p for p in source_dir.rglob("*") if p.is_file()}
        mismatch = [rel for rel, expected in declared.items() if rel in actual_paths and sha(actual_paths[rel]) != expected]
        rm = []
        for line in row.get("remappings", "").splitlines():
            if "=" in line:
                rm.append(tuple(line.split("=", 1)))
        reached, unresolved = inspect_graph(actual_paths, row["entrypoint"], rm, "plain")
        registered = ROOT / row["registered_path"]
        registered_sha = sha(registered) if registered.is_file() else None
        entry_sha = sha(actual_paths[row["entrypoint"]]) if row["entrypoint"] in actual_paths else None
        results.append({
            "context_id": row["context_id"], "registered_path": row["registered_path"],
            "registered_sha256_expected": row["registered_sha256"], "registered_sha256_actual": registered_sha,
            "registered_hash_exact": registered_sha == row["registered_sha256"],
            "entrypoint_sha256": entry_sha, "entrypoint_matches_registered": entry_sha == row["registered_sha256"],
            "declared_file_count": len(declared), "actual_file_count": len(actual_paths),
            "missing_files": sorted(set(declared) - set(actual_paths)), "extra_files": sorted(set(actual_paths) - set(declared)),
            "hash_mismatches": mismatch, "reachable_file_count": len(reached),
            "declared_vs_reachable_mismatch": sorted(set(declared) - set(reached)),
            "unresolved_imports": unresolved, "recorded_unresolved": row["unresolved_imports"],
            "source_dir": row["source_dir"],
        })
    return results


def audit_verified(rows: list[dict]):
    results = []
    for row in rows:
        key_to_path = {s["source_key"]: ROOT / s["context_path"] for s in row["sources"]}
        key_hash = {s["source_key"]: s["sha256"] for s in row["sources"]}
        hash_mismatches, missing = [], []
        physical_mapping_differences = []
        for s in row["sources"]:
            p = ROOT / s["context_path"]
            if not p.is_file():
                missing.append(s["source_key"])
            elif sha(p) != s["sha256"]:
                hash_mismatches.append(s["source_key"])
            # source_key is the compiler's import namespace; context_path is the physical path.
            # They may deliberately differ (leading slash, src/ prefix, or package source key).
            phys_rel = p.relative_to(ROOT / "experiments/11-actaint-buggy-batch/.runtime/dependencies/verified" / row["context_id"] / "src").as_posix()
            source_key_rel = s["source_key"].lstrip("/")
            if phys_rel != source_key_rel:
                physical_mapping_differences.append({"source_key": s["source_key"], "physical_relative_path": phys_rel})
        remappings = []
        for item in row.get("compiler_settings", {}).get("remappings", []):
            spec = item.split(":", 1)[-1]
            if "=" in spec:
                remappings.append(tuple(spec.split("=", 1)))
        remappings.sort(key=lambda pair: -len(pair[0]))
        reached, unresolved = set(), []
        queue = [m["source_key"] for m in row["registered_source_matches"]]
        while queue:
            key = queue.pop()
            if key in reached:
                continue
            if key not in key_to_path:
                unresolved.append({"from": "<registered>", "import": key})
                continue
            reached.add(key)
            text = key_to_path[key].read_text(errors="replace")
            for literal in IMPORT_RE.findall(text):
                # Solc source-unit names are compiler keys, not physical context paths.
                options = []
                if literal.startswith("."):
                    options.append(posixpath.normpath(posixpath.join(posixpath.dirname(key), literal)))
                else:
                    options.append(literal)
                    for prefix, target in remappings:
                        if literal.startswith(prefix):
                            options.append(posixpath.normpath(target.rstrip("/") + "/" + literal[len(prefix):].lstrip("/")))
                dest = next((x for x in options if x in key_to_path), None)
                if dest is None:
                    unresolved.append({"from": key, "import": literal})
                else:
                    queue.append(dest)
        root_checks = []
        for m in row["registered_source_matches"]:
            p = ROOT / m["registered_path"]
            actual = sha(p) if p.is_file() else None
            mapped = key_hash.get(m["source_key"])
            context_actual = sha(key_to_path[m["source_key"]]) if m["source_key"] in key_to_path and key_to_path[m["source_key"]].is_file() else None
            root_checks.append({"registered_path":m["registered_path"],"source_key":m["source_key"],"registered_hash_exact":actual == m["registered_sha256"],"source_key_hash_exact":mapped == m["registered_sha256"],"context_hash_exact":context_actual == m["registered_sha256"]})
        results.append({"context_id":row["context_id"],"project":row["project"],"compiler_version":row["compiler_version"],
          "source_count_declared":row["source_count"],"source_count_actual":len(key_to_path),"missing_sources":missing,"hash_mismatches":hash_mismatches,
          "registered_source_checks":root_checks,"reachable_source_count":len(reached),"unreachable_source_keys":sorted(set(key_to_path)-reached),
          "unresolved_imports":unresolved,"recorded_recursive_counts":[m.get("recursive_context_source_count") for m in row["registered_source_matches"]],
          "physical_mapping_differences":physical_mapping_differences})
    return results


def main():
    a = read_json("dependency-contexts-c4-a.json")
    b = read_json("dependency-contexts-c4-b-base-v1.json")
    c = read_json("dependency-research-c4-b-libs.json")
    v = read_json("dependency-research-verified.json")
    report = {
        "schema_version": 1,
        "purpose": "Read-only independent integrity/import-closure audit; no compile, model, or source mutation.",
        "c4_a": audit_simple_contexts("c4-a", a["contexts"], "c4a"),
        "c4_b_base": audit_simple_contexts("c4-b-base", b["contexts"], "c4b"),
        "c4_b_libs": audit_c4b_libs(c["contexts"]),
        "verified": audit_verified(v["resolved"]),
    }
    output = PROV / "dependency-context-audit-v1.json"
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: {"items": len(rows), "bad": sum(bool(r.get("unresolved_imports")) or bool(r.get("missing_files")) or bool(r.get("extra_files")) or bool(r.get("hash_mismatches")) or not all(x.get("registered_hash_exact", x.get("registered_hash_exact", True)) for x in r.get("registered_source_checks", [])) for r in rows)} for k, rows in report.items() if isinstance(rows, list)}, indent=2))
    print(output)


if __name__ == "__main__":
    main()
