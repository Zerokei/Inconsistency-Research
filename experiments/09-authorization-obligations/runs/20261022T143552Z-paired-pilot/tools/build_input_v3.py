"""Build neutral, complete-file source bundles using outcome-independent rules."""

import argparse
import hashlib
import json
from pathlib import Path
import re

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]
EXCLUDED = {".git", "test", "tests", "testing", "mock", "mocks", "script", "scripts",
            "deploy", "deployments", "migration", "migrations", "example", "examples",
            "artifacts", "cache", "out", "coverage", "docs", "audit", "audits"}
DEPENDENCY_DIRS = {"node_modules", "lib", "libs", "vendor", "dependencies", "modules"}
IMPORT = re.compile(r'\bimport\s+(?:[^;]*?\bfrom\s+)?[\"\x27]([^\"\x27]+)[\"\x27]\s*;', re.MULTILINE)
MAX_CHARS = 1_500_000


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source_files(root):
    """Entire production trees; neither finding locations nor changed lines are inputs."""
    all_sol = sorted(path for path in root.rglob("*.sol") if path.is_file())
    valid = [path for path in all_sol if not any(part.lower() in EXCLUDED for part in path.relative_to(root).parts)
             and not path.name.endswith((".t.sol", ".s.sol"))]
    primary = [path for path in valid if not any(part in DEPENDENCY_DIRS for part in path.relative_to(root).parts)]
    structured = [path for path in primary if any(part in {"src", "contracts"} for part in path.relative_to(root).parts[:-1])]
    return primary, all_sol


def build(source_root, dependency_roots=None):
    source_root = source_root.resolve()
    if not source_root.is_relative_to(RUN):
        raise ValueError("Input snapshots must live inside the independent run directory")
    primary, valid = source_files(source_root)
    if not primary:
        raise ValueError(f"No production Solidity files in {source_root}")
    dependency_roots = [path.resolve() for path in (dependency_roots or [])]
    if any(not path.is_relative_to(RUN) for path in dependency_roots):
        raise ValueError("Dependencies must be copied into the independent run directory")
    roots = [source_root] + dependency_roots
    for root in dependency_roots:
        valid.extend(path for path in root.rglob("*.sol") if path.is_file())
    valid = sorted(set(valid))
    aliases = {}
    package_names = {}
    for root in roots:
        package_file = root / "package.json"
        if package_file.exists():
            try:
                package_name = json.loads(package_file.read_text()).get("name")
                if package_name:
                    package_names[root] = package_name
            except (ValueError, TypeError):
                pass
    for path in valid:
        for root in roots:
            if path.is_relative_to(root):
                relative = path.relative_to(root).as_posix()
                aliases.setdefault(relative, set()).add(path)
                if root in package_names:
                    aliases.setdefault(package_names[root] + "/" + relative, set()).add(path)
                for marker in ("node_modules/", "dependencies/"):
                    if marker in relative:
                        aliases.setdefault(relative.split(marker, 1)[1], set()).add(path)
                scoped = relative.find("@")
                if scoped >= 0 and (scoped == 0 or relative[scoped-1] == "/"):
                    aliases.setdefault(relative[scoped:], set()).add(path)
    remappings = []
    remap_path = source_root / "remappings.txt"
    if remap_path.exists():
        for line in remap_path.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                prefix, target = line.strip().split("=", 1)
                # Context remappings are not guessed; preserve them as unresolved.
                if ":" not in prefix:
                    remappings.append((prefix, target))
    foundry = source_root / "foundry.toml"
    if foundry.exists():
        try:
            import tomllib
            config = tomllib.loads(foundry.read_text())
            for line in config.get("profile", {}).get("default", {}).get("remappings", []):
                if "=" in line:
                    prefix, target = line.split("=", 1)
                    if ":" not in prefix:
                        remappings.append((prefix, target))
        except (ValueError, TypeError):
            pass

    def resolve(origin, imported):
        relative = (origin.parent / imported).resolve()
        if relative in valid:
            return relative
        # A recovered multi-contract snapshot can contain separate package roots.
        # Respect the nearest enclosing supplied dependency namespace first.
        if not imported.startswith("."):
            for parent in origin.parents:
                if not parent.is_relative_to(source_root):
                    break
                for candidate in (parent / imported, parent / "node_modules" / imported):
                    candidate = candidate.resolve()
                    if candidate in valid:
                        return candidate
        choices = set(aliases.get(imported, set()))
        for prefix, target in remappings:
            if imported.startswith(prefix):
                mapped = (source_root / target.rstrip("/") / imported[len(prefix):].lstrip("/")).resolve()
                if mapped in valid:
                    choices.add(mapped)
        return next(iter(choices)) if len(choices) == 1 else None

    included = set(primary)
    pending = list(primary)
    edges = []
    unresolved = []
    while pending:
        path = pending.pop()
        content = path.read_text(encoding="utf-8")
        for imported in IMPORT.findall(content):
            resolved = resolve(path, imported)
            if resolved is None:
                unresolved.append({"file": str(path.relative_to(ROOT)), "import": imported})
            else:
                edges.append((path, imported, resolved))
                if resolved not in included:
                    included.add(resolved)
                    pending.append(resolved)
    # Sort by relative module path, independent of target labels and diff locations.
    ordered = sorted(included, key=lambda path: (next(i for i, root in enumerate(roots) if path.is_relative_to(root)),
                                                next(str(path.relative_to(root)) for root in roots if path.is_relative_to(root))))
    ids = {path: f"unit_{index:03d}.sol" for index, path in enumerate(ordered, 1)}
    lines = ["The following is the supplied production Solidity scope. Source identifiers and original comments are retained. No execution tests have been performed.",
             "BEGIN IMPORT RESOLUTION"]
    for origin, imported, target in sorted(edges, key=lambda item: (ids[item[0]], item[1])):
        lines.append(f"{ids[origin]} imports {imported!r} -> {ids[target]}")
    for item in sorted(unresolved, key=lambda item: (item["file"], item["import"])):
        lines.append(f"{ids[ROOT / item['file']]} imports {item['import']!r} -> SOURCE NOT PROVIDED; do not invent implementation")
    lines.append("END IMPORT RESOLUTION")
    mapping = []
    for path in ordered:
        raw = path.read_bytes()
        content = raw.decode("utf-8")
        lines.append(f"BEGIN SOURCE {ids[path]}")
        lines.extend(f"{number:05d} | {line}" for number, line in enumerate(content.splitlines(), 1))
        lines.append(f"END SOURCE {ids[path]}")
        mapping.append({"neutral_file": ids[path], "source_path": str(path.relative_to(ROOT)),
                        "sha256": digest(raw), "bytes": len(raw), "line_count": len(content.splitlines()),
                        "role": "production" if path in primary else "imported_dependency"})
    prompt = "\n".join(lines) + "\n"
    input_id = "input-" + digest(prompt.encode())[:20]
    metadata = {
        "input_id": input_id, "source_root": str(source_root.relative_to(ROOT)),
        "construction_rule": "v3: All non-test primary Solidity files including supplemental modules; recursively include every actually imported supplied file even under testing directories; resolve closest enclosing dependency namespace before global aliases; no report/patch filtering",
        "source_files": mapping, "unresolved_imports": unresolved,
        "source_file_count": len(mapping), "prompt_chars": len(prompt), "prompt_sha256": digest(prompt.encode()),
        "maximum_prompt_chars": MAX_CHARS, "within_size_limit": len(prompt) <= MAX_CHARS,
        "static_imports_resolved": not unresolved,
        "limitations": ["Imports and transitive code availability are statically checked; deployment-specific external callees and semantic completeness still require case review.",
                        "No compiler or historical exploit execution is claimed.",
                        "The source itself can contain recognizable identifiers, comments or historical code; pretraining familiarity is not excluded."],
    }
    destination = RUN / "inputs" / input_id
    destination.mkdir(parents=True, exist_ok=True)
    origin_name = "origin-v3-" + digest(str(source_root.relative_to(ROOT)).encode())[:16] + ".json"
    for name, text in (("source.txt", prompt), (origin_name, json.dumps(metadata, ensure_ascii=False, indent=2) + "\n")):
        path = destination / name
        if path.exists():
            if path.read_text() != text:
                raise ValueError("Immutable input artifact differs")
        else:
            with path.open("x") as handle:
                handle.write(text)
    canonical = destination / "mapping.json"
    if not canonical.exists():
        with canonical.open("x") as handle:
            json.dump(metadata, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    else:
        existing = json.loads(canonical.read_text())
        if existing["prompt_sha256"] != metadata["prompt_sha256"]:
            raise ValueError("Shared neutral input identity differs")
    metadata["origin_manifest"] = str((destination / origin_name).relative_to(ROOT))
    return metadata


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_root", type=Path)
    parser.add_argument("--dependency-root", action="append", type=Path, default=[])
    args = parser.parse_args()
    result = build(args.source_root, args.dependency_root)
    print(json.dumps({key: result[key] for key in ("input_id", "source_file_count", "prompt_chars", "within_size_limit", "unresolved_imports")}, indent=2))
