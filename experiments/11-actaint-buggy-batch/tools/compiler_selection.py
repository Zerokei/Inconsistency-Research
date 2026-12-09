#!/usr/bin/env python3
"""Select a compatible installed solc version from one isolated source closure.

This tool reads only the source files explicitly listed for one root context.
Callers must not pass a whole case directory containing unrelated roots.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

COMMENT_RE = re.compile(r"//[^\n]*|/\*[\s\S]*?\*/")
PRAGMA_RE = re.compile(r"\bpragma\s+solidity\s+([^;]+);", re.I)
VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
TOKEN_RE = re.compile(r"(\^|~|>=|<=|>|<|=)?\s*(\d+|[xX*])(?:\.(\d+|[xX*]))?(?:\.(\d+|[xX*]))?")
HYPHEN_RE = re.compile(r"^\s*(\d+\.\d+\.\d+)\s+-\s+(\d+\.\d+\.\d+)\s*$")


@dataclass(frozen=True, order=True)
class Version:
    major: int
    minor: int
    patch: int

    @classmethod
    def parse(cls, value: str) -> "Version":
        match = VERSION_RE.fullmatch(value.strip())
        if not match:
            raise ValueError(f"unsupported version format: {value!r}")
        return cls(*(int(part) for part in match.groups()))

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"


Clause = tuple[str, Version]
Alternative = tuple[Clause, ...]


def strip_comments(source: str) -> str:
    return COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), source)


def _upper_for_caret(v: Version) -> Version:
    if v.major:
        return Version(v.major + 1, 0, 0)
    if v.minor:
        return Version(0, v.minor + 1, 0)
    return Version(0, 0, v.patch + 1)


def _partial_bounds(parts: list[str]) -> tuple[Version, Version]:
    values = [int(p) for p in parts if p not in ("x", "X", "*")]
    if not values:
        return Version(0, 0, 0), Version(999999, 0, 0)
    padded = values + [0] * (3 - len(values))
    lower = Version(*padded[:3])
    if len(values) == 1:
        upper = Version(lower.major + 1, 0, 0)
    elif len(values) == 2:
        upper = Version(lower.major, lower.minor + 1, 0)
    else:
        upper = Version(lower.major, lower.minor, lower.patch + 1)
    return lower, upper


def _clause_for(op: str, raw_parts: list[str]) -> list[Clause]:
    wildcard_at = next((i for i, part in enumerate(raw_parts) if part in ("x", "X", "*")), None)
    if wildcard_at is not None:
        if op not in ("", "="):
            raise ValueError("wildcard versions support only bare or exact constraints")
        lower, upper = _partial_bounds(raw_parts[:wildcard_at])
        return [(">=", lower), ("<", upper)]
    values = [int(p) for p in raw_parts if p is not None]
    if len(values) < 3 and op in ("", "=", "^", "~"):
        lower, upper = _partial_bounds([str(v) for v in values])
        if op == "^":
            return [(">=", lower), ("<", _upper_for_caret(lower))]
        if op == "~":
            if len(values) == 1:
                return [(">=", lower), ("<", Version(lower.major + 1, 0, 0))]
            return [(">=", lower), ("<", Version(lower.major, lower.minor + 1, 0))]
        return [(">=", lower), ("<", upper)]
    values += [0] * (3 - len(values))
    version = Version(*values[:3])
    if op == "^":
        return [(">=", version), ("<", _upper_for_caret(version))]
    if op == "~":
        return [(">=", version), ("<", Version(version.major, version.minor + 1, 0))]
    return [(op or "=", version)]


def parse_alternative(expression: str) -> Alternative:
    expression = expression.strip()
    hyphen = HYPHEN_RE.fullmatch(expression)
    if hyphen:
        return ((">=", Version.parse(hyphen.group(1))), ("<=", Version.parse(hyphen.group(2))))
    clauses: list[Clause] = []
    cursor = 0
    for match in TOKEN_RE.finditer(expression):
        if expression[cursor:match.start()].strip():
            raise ValueError(f"unrecognized constraint syntax near {expression[cursor:match.start()]!r}")
        op = match.group(1) or ""
        parts = [match.group(2), match.group(3), match.group(4)]
        parts = [part for part in parts if part is not None]
        clauses.extend(_clause_for(op, parts))
        cursor = match.end()
    if cursor == 0 or expression[cursor:].strip():
        raise ValueError(f"unrecognized constraint syntax near {expression[cursor:]!r}")
    return tuple(clauses)


def parse_pragma(expression: str) -> tuple[Alternative, ...]:
    alternatives = []
    for branch in expression.split("||"):
        if not branch.strip():
            raise ValueError("empty disjunction branch")
        alternatives.append(parse_alternative(branch))
    return tuple(alternatives)


def _matches_clause(version: Version, clause: Clause) -> bool:
    op, bound = clause
    return {
        "=": version == bound,
        ">=": version >= bound,
        "<=": version <= bound,
        ">": version > bound,
        "<": version < bound,
    }[op]


def matches_pragma(version: Version, alternatives: tuple[Alternative, ...]) -> bool:
    return any(all(_matches_clause(version, clause) for clause in alt) for alt in alternatives)


def scan_context(source_root: Path, sources: Iterable[dict | str]) -> tuple[list[dict], list[dict]]:
    """Parse pragmas from exactly the files enumerated in a root's closure."""
    constraints: list[dict] = []
    errors: list[dict] = []
    seen: set[Path] = set()
    for item in sources:
        rel = item["path"] if isinstance(item, dict) else str(item)
        path = (source_root / rel).resolve()
        try:
            path.relative_to(source_root.resolve())
        except ValueError:
            errors.append({"path": rel, "error": "source path escapes isolated context"})
            continue
        if path in seen:
            continue
        seen.add(path)
        if not path.is_file():
            errors.append({"path": rel, "error": "source file is missing"})
            continue
        raw = path.read_bytes()
        expected = item.get("sha256") if isinstance(item, dict) else None
        actual = hashlib.sha256(raw).hexdigest()
        if expected and actual != expected:
            errors.append({"path": rel, "error": "source SHA-256 differs from context index", "expected": expected, "actual": actual})
            continue
        source = strip_comments(raw.decode("utf-8", errors="replace"))
        expressions = PRAGMA_RE.findall(source)
        for expression in expressions:
            try:
                alternatives = parse_pragma(expression)
            except ValueError as exc:
                errors.append({"path": rel, "pragma": expression.strip(), "error": str(exc)})
                continue
            constraints.append({"path": rel, "expression": expression.strip(), "parsed": alternatives})
    return constraints, errors


def select_version(source_root: Path, sources: Iterable[dict | str], installed_versions: Iterable[str], preferred: str | None = None) -> dict:
    constraints, errors = scan_context(source_root, sources)
    try:
        versions = sorted({Version.parse(v) for v in installed_versions})
    except ValueError as exc:
        return {"selected": None, "status": "invalid_installed_version", "reason": str(exc), "constraints": [], "errors": errors}
    if errors:
        return {"selected": None, "status": "fail_closed_parse_or_source_error", "reason": "at least one source or pragma could not be interpreted safely", "constraints": [simplify(c) for c in constraints], "errors": errors}
    if not constraints:
        return {"selected": None, "status": "no_solidity_pragma", "reason": "no pragma constraint and no compiler can be selected from source evidence alone", "constraints": [], "errors": []}
    valid = [v for v in versions if all(matches_pragma(v, c["parsed"]) for c in constraints)]
    preferred_parsed = None
    preferred_error = None
    if preferred is not None:
        try:
            preferred_parsed = Version.parse(preferred)
        except ValueError as exc:
            preferred_error = str(exc)
    if preferred_parsed and preferred_parsed in versions and all(matches_pragma(preferred_parsed, c["parsed"]) for c in constraints):
        return {"selected": str(preferred_parsed), "status": "preferred_pin_satisfies_all", "reason": "verified preferred compiler is installed and satisfies every pragma in the isolated closure", "constraints": [simplify(c) for c in constraints], "errors": [], "valid_installed_versions": [str(v) for v in valid], "preferred": preferred}
    if not valid:
        return {"selected": None, "status": "no_installed_compatible_version", "reason": "no installed compiler satisfies every pragma in the isolated closure", "constraints": [simplify(c) for c in constraints], "errors": [], "preferred": preferred, "preferred_error": preferred_error}
    conflicts = []
    if preferred:
        if preferred_error:
            conflicts.append({"type": "invalid_preferred_version", "detail": preferred_error})
        elif preferred_parsed not in versions:
            conflicts.append({"type": "preferred_version_not_installed", "version": preferred})
        elif not all(matches_pragma(preferred_parsed, c["parsed"]) for c in constraints):
            conflicts.append({"type": "preferred_pin_conflicts_with_closure_pragmas", "version": preferred, "violating_sources": [c["path"] for c in constraints if not matches_pragma(preferred_parsed, c["parsed"])]})
    return {"selected": str(valid[0]), "status": "minimum_compatible_installed" if not conflicts else "minimum_compatible_with_preferred_conflict", "reason": "selected the lowest installed stable release satisfying all constraints" if not conflicts else "preferred pin was unavailable or incompatible; selected the lowest installed compatible version and recorded the conflict", "constraints": [simplify(c) for c in constraints], "errors": [], "valid_installed_versions": [str(v) for v in valid], "preferred": preferred, "preferred_conflicts": conflicts}


def simplify(item: dict) -> dict:
    return {"path": item["path"], "expression": item["expression"]}


def discover_versions(directory: Path) -> list[str]:
    versions = set()
    for child in directory.iterdir():
        match = re.fullmatch(r"solc-(\d+\.\d+\.\d+)", child.name)
        if match and child.is_dir() and (child / child.name).is_file():
            versions.add(match.group(1))
    return sorted(versions, key=Version.parse)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def run_index(index_path: Path, installed: list[str]) -> dict:
    index = json.loads(index_path.read_text(encoding="utf-8"))
    contexts = index.get("contexts")
    if not isinstance(contexts, list):
        raise ValueError("context index must contain a contexts list")
    results = []
    for context in contexts:
        source_root = Path(context["source_dir"])
        if not source_root.is_absolute():
            source_root = Path.cwd() / source_root
        files = context.get("files")
        if not isinstance(files, list) or not files:
            results.append({"neutral_key": context.get("neutral_key"), "selected": None, "status": "missing_explicit_closure_file_list", "errors": []})
            continue
        compiler = context.get("compiler", {})
        preferred = compiler.get("candidate") if compiler.get("status") == "repo-pinned-not-compiled" else None
        result = select_version(source_root, files, installed, preferred)
        if context.get("provisional_root_only"):
            result["root_only_candidate"] = result.get("selected")
            result["selected"] = None
            result["status"] = "closure_pending_root_only_candidate" if result.get("root_only_candidate") else result["status"]
        result.update({"neutral_key": context.get("neutral_key"), "entrypoint": context.get("entrypoint"), "source_dir": context.get("source_dir"), "closure_status": context.get("closure_status"), "provisional_root_only": context.get("provisional_root_only", False), "file_count": len(files), "preferred_basis": compiler.get("basis") if preferred else None})
        if context.get("previous_candidate"):
            result["previous_candidate"] = context["previous_candidate"]
            current = result.get("selected") or result.get("root_only_candidate")
            result["candidate_changed_from_previous"] = current != context["previous_candidate"]
        results.append(result)
    counts: dict[str, int] = {}
    for result in results:
        counts[result["status"]] = counts.get(result["status"], 0) + 1
    return {"schema_version": 1, "input_index": str(index_path), "installed_versions": installed, "results": results, "summary": counts, "compile_verified": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context-index", type=Path, required=True, help="isolated root-context JSON with explicit files per root")
    parser.add_argument("--installed-dir", type=Path, required=True, help="solc-select artifact directory; binaries are listed, never executed")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    installed = discover_versions(args.installed_dir)
    report = run_index(args.context_index, installed)
    for result in report["results"]:
        selected = result.get("selected") or result.get("root_only_candidate")
        if selected:
            artifact = args.installed_dir / f"solc-{selected}" / f"solc-{selected}"
            if artifact.is_file():
                result["compiler_artifact_sha256"] = file_sha256(artifact)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
