#!/usr/bin/env python3
"""Build isolated, import-closed C4-A source contexts without compiling them.

The script reads only manifest/source-record provenance and Solidity sources. It
does not read evaluation_reference, descriptions, findings, or detector outputs.
"""
from __future__ import annotations

import hashlib
import json
import posixpath
import re
import shutil
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "datasets/test_cases"
BASE = ROOT / "experiments/11-actaint-buggy-batch/.runtime/dependencies/c4-a"
OUT = ROOT / "experiments/11-actaint-buggy-batch/.runtime/contexts/c4-a"
REPORT = ROOT / "experiments/11-actaint-buggy-batch/provenance/dependency-contexts-c4-a.json"
CASE_IDS = ["benddao-h7", "decent-bridge-m2", "gondi-m10", "wildcat-h3", "mimo-h2", "mimo-m6"]
IMPORT_RE = re.compile(r"\bimport\s+(?:[^;]*?\s+from\s+)?[\"']([^\"']+)[\"']\s*;", re.S)
PRAGMA_RE = re.compile(r"\bpragma\s+solidity\s+([^;]+);", re.I)
URL_RE = re.compile(r"github\.com/([^/]+/[^/]+)/blob/([0-9a-f]{40})/(.+)$")

PROJECTS = {
    "benddao": {
        "repo": "code-423n4/2024-07-benddao", "commit": "117ef61967d4b318fc65170061c9577e674fffa1",
        "aliases": {
            "src/": ("src", "src/"),
            "@openzeppelin/contracts/": ("../npm-artifacts/benddao/openzeppelin-contracts-4.9.6/source", "__deps__/openzeppelin/contracts/"),
            "@openzeppelin/contracts-upgradeable/": ("../npm-artifacts/benddao/openzeppelin-contracts-upgradeable-4.9.6/source", "__deps__/openzeppelin/contracts-upgradeable/"),
            "@chainlink/": ("../npm-artifacts/benddao/chainlink-contracts-0.8.0/source", "__deps__/chainlink/"),
        },
        "compiler": {"candidate": "0.8.25", "basis": "foundry.toml pins 0.8.25; optimizer 200, via_ir=false", "status": "repo-pinned-not-compiled"},
    },
    "decent": {
        "repo": "code-423n4/2024-01-decent", "commit": "011f62059f3a0b1f3577c8ccd1140f0cf3e7bb29",
        "aliases": {
            "src/": ("src", "src/"),
            "forge-std/": ("lib/forge-std/src", "__deps__/forge-std/"),
            "solmate/": ("lib/solmate/src", "__deps__/solmate/"),
            "decent-bridge/": ("lib/decent-bridge", "__deps__/decent-bridge/"),
            "@uniswap/swap-contracts/": ("lib/swap-router-contracts/contracts", "__deps__/swap-contracts/"),
        },
        "compiler": {"candidate": "0.8.20", "basis": "root foundry.toml pins 0.8.20", "status": "repo-pinned-not-compiled"},
    },
    "gondi": {
        "repo": "code-423n4/2024-04-gondi", "commit": "b9863d73c08fcdd2337dc80a8b5e0917e18b036c",
        "aliases": {
            "@forge-std/": ("lib/forge-std/src", "__deps__/forge-std/"),
            "@openzeppelin/": ("lib/openzeppelin-contracts/contracts", "__deps__/openzeppelin/"),
            "@solmate/": ("lib/solmate/src", "__deps__/solmate/"),
            "@delegate/": ("lib/delegate-registry/src", "__deps__/delegate/"),
            "@seaport/": ("lib/seaport/lib", "__deps__/seaport/"),
            "src/": ("src", "src/"),
        },
        "compiler": {"candidate": "0.8.21", "basis": "foundry.toml pins 0.8.21; optimizer 20, via_ir=true", "status": "repo-pinned-not-compiled"},
    },
    "wildcat": {
        "repo": "wildcat-finance/wildcat-protocol", "commit": "dd55925cb5c688742adb094115bb95326c826f97",
        "aliases": {
            "src/": ("src", "src/"),
            "openzeppelin/": ("lib/openzeppelin-contracts", "__deps__/openzeppelin/"),
            "solady/": ("lib/solady/src", "__deps__/solady/"),
        },
        "compiler": {"candidate": "0.8.20", "basis": "registered root begins pragma >=0.8.20; foundry.toml does not pin solc; Hardhat's 0.8.17 is incompatible with these registered roots", "status": "pragma_lower_bound_candidate_only-not-compiled"},
    },
    "mimo": {
        "repo": "code-423n4/2022-08-mimo", "commit": "9adf46f2efc61898247c719f2f948b41d5d62bbe",
        "aliases": {
            "@openzeppelin/contracts/": ("../npm-artifacts/mimo/openzeppelin-contracts-4.6.0/source", "__deps__/openzeppelin/contracts/"),
            "@aave/core-v3/": ("../npm-artifacts/mimo/aave-core-v3-1.13.1/source", "__deps__/aave/core-v3/"),
        },
        "compiler": {"candidate": "0.8.10", "basis": "Hardhat config pins 0.8.10; optimizer enabled", "status": "repo-pinned-not-compiled"},
    },
}


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def logical_and_physical(rec: dict, case_id: str):
    case_root = DATA / case_id
    registered = (case_root / "description" / rec["path"]).resolve()
    m = URL_RE.search(rec.get("source_origin", ""))
    project_key = None
    physical = None
    logical = None
    if m:
        repo, commit, rel = m.groups()
        project_key = next((k for k, v in PROJECTS.items() if (v["repo"], v["commit"]) == (repo, commit)), None)
        if project_key:
            physical = BASE / project_key / rel
            logical = rel
    elif case_id == "mimo-m6" and rec["sha256"] == "9f9b51f857d86b7509055794ab881b720a04307a0a067d4917034258fd2a4d47":
        project_key = "mimo"
        physical = BASE / "mimo/contracts/proxy/MIMOProxyRegistry.sol"
        logical = "contracts/proxy/MIMOProxyRegistry.sol"
    if registered.exists() and sha(registered) != rec["sha256"]:
        raise ValueError(f"registered source hash changed: {case_id}/{rec['path']}")
    if physical and physical.is_file() and sha(physical) != rec["sha256"]:
        raise ValueError(f"upstream source hash mismatch: {case_id}/{logical}")
    if not registered.is_file():
        raise FileNotFoundError(registered)
    return registered, project_key, physical if physical and physical.is_file() else None, logical


def resolve_import(project_key: str | None, context_src: Path, importer_rel: str, spec: str):
    # Relative imports are resolved at the logical repository/source path.
    if spec.startswith("."):
        rel = posixpath.normpath(posixpath.join(posixpath.dirname(importer_rel), spec))
        return rel, context_src / rel, None
    if project_key is None:
        return None, None, f"no pinned project mapping for import {spec!r}"
    aliases = PROJECTS[project_key]["aliases"]
    for prefix in sorted(aliases, key=len, reverse=True):
        if spec.startswith(prefix):
            subpath = spec[len(prefix):]
            physical_root, destination_prefix = aliases[prefix]
            logical = posixpath.normpath(posixpath.join(destination_prefix, subpath))
            physical = BASE / project_key / physical_root / subpath
            return logical, physical, None
    return None, None, f"no remapping for import {spec!r}"


def build_one(index: int, case_id: str, rec: dict):
    source_root, project_key, upstream, upstream_rel = logical_and_physical(rec, case_id)
    if upstream_rel:
        entry = upstream_rel
    else:
        entry = f"__registered__/{Path(rec['path']).name}"
    ctx = OUT / f"r{index:03d}"
    ctx_src = ctx / "src"
    if ctx.exists():
        shutil.rmtree(ctx)
    imported: dict[str, str] = {}
    missing: list[dict] = []
    conflicts: list[dict] = []
    used_aliases: set[str] = set()
    root_file = ctx_src / entry
    root_file.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source_root, root_file)
    imported[entry] = sha(root_file)
    queue = [(entry, root_file, upstream)]
    # A work item also has a source-repository path for resolving relative imports.
    while queue:
        logical, local_copy, repo_copy = queue.pop(0)
        text = local_copy.read_text(errors="replace")
        for spec in IMPORT_RE.findall(text):
            if project_key:
                for prefix in sorted(PROJECTS[project_key]["aliases"], key=len, reverse=True):
                    if spec.startswith(prefix):
                        used_aliases.add(prefix)
                        break
            target_rel, physical, error = resolve_import(project_key, ctx_src, logical, spec)
            if error:
                missing.append({"importer": logical, "specifier": spec, "reason": error})
                continue
            if spec.startswith("."):
                # For sources sourced from the pinned repo, use the repo file as truth.
                if repo_copy:
                    source_candidate = (repo_copy.parent / spec).resolve()
                    try:
                        source_candidate.relative_to(BASE.resolve())
                    except ValueError:
                        missing.append({"importer": logical, "specifier": spec, "reason": "relative import escapes pinned dependency workspace"})
                        continue
                    physical = source_candidate
                else:
                    physical = ctx_src / target_rel
            if not physical.is_file():
                missing.append({"importer": logical, "specifier": spec, "resolved_path": str(physical.relative_to(BASE / project_key)) if project_key and physical.is_relative_to(BASE / project_key) else str(physical), "reason": "resolved source file absent"})
                continue
            dest = ctx_src / target_rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            digest = sha(physical)
            if target_rel in imported:
                if imported[target_rel] != digest:
                    conflicts.append({"path": target_rel, "existing_sha256": imported[target_rel], "incoming_sha256": digest, "importer": logical, "specifier": spec})
                continue
            shutil.copyfile(physical, dest)
            imported[target_rel] = digest
            queue.append((target_rel, dest, physical))
    pragmas = {}
    for rel in imported:
        t = (ctx_src / rel).read_text(errors="replace")
        for value in PRAGMA_RE.findall(t):
            pragmas[value.strip()] = pragmas.get(value.strip(), 0) + 1
    project = PROJECTS.get(project_key) if project_key else None
    return {
        "neutral_key": f"r{index:03d}", "case_id_host_only": case_id,
        "registered_path": rec["path"], "registered_sha256": rec["sha256"],
        "registered_source_path_host_only": str(source_root),
        "source_dir": str(ctx_src.relative_to(ROOT)), "entrypoint": f"src/{entry}",
        "entrypoint_relative_to_source_dir": entry,
        "upstream_repository": project["repo"] if project else None,
        "upstream_commit": project["commit"] if project else None,
        "upstream_path": upstream_rel,
        "files": [{"path": rel, "sha256": digest} for rel, digest in sorted(imported.items())],
        "file_count": len(imported), "remappings": [
            {"prefix": prefix, "target": f"src/{dest}", "dependency_root": root}
            for prefix, (root, dest) in (project["aliases"].items() if project else []) if prefix in used_aliases
        ],
        "compiler": project["compiler"] if project else {"candidate": None, "basis": "no exact upstream compiler metadata; inspect root pragma only", "status": "unresolved"},
        "observed_pragmas": pragmas,
        "closure_missing": missing, "closure_conflicts": conflicts,
        "closure_status": "complete_by_import_resolution_only" if not missing and not conflicts else "incomplete_or_conflicted",
        "build_or_compile_verified": False,
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    records = []
    index = 1
    for case_id in CASE_IDS:
        source_records = json.loads((DATA / case_id / "description/assets/source-records.json").read_text())["sources"]
        for rec in source_records:
            records.append(build_one(index, case_id, rec))
            index += 1
    report = {
        "schema_version": 1,
        "scope": "isolated import contexts for registered C4-A source roots; no detector/model/compiler/test was run",
        "source_of_truth": "case description/assets/source-records.json plus the exact registered source and pinned official repository files only; no evaluation_reference or finding text is read",
        "contexts": records,
        "summary": {
            "registered_roots": len(records),
            "import_contexts_complete_by_resolution": sum(r["closure_status"] == "complete_by_import_resolution_only" for r in records),
            "contexts_with_missing_imports": sum(bool(r["closure_missing"]) for r in records),
            "contexts_with_conflicts": sum(bool(r["closure_conflicts"]) for r in records),
            "compile_verified": False,
        },
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
