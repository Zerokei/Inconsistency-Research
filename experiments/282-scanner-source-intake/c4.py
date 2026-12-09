"""Freeze Code4rena dependency closures from registered audit commits and lockfiles."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
from functools import lru_cache
import gzip
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import sys
import tomllib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PENDING = HERE.parent / "281-scanner-source-readiness"
GIT_ORIGIN = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/blob/([0-9a-f]{40})/(.+)")
AUXILIARY = re.compile(r"(?:^|/)(?:tests?|mocks?|pocs?)(?:/|$)", re.I)
FILENAME_MARKER = re.compile(rb"(?m)^\s*//\s*(?:File\s*:?|Source:)\s*([^\n\r]+\.sol)\s*$")
LOCKS = ("package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock")
AUDIT_SCOPE_DECLARATIONS = {
    "contracts/clob/types/Book.sol": ["BookLib", "CLOBStorageLib"],
    "contracts/launchpad/libraries/RewardsTracker.sol": ["RewardsTrackerLib", "RewardsTrackerStorage"],
    "src/vendor/AuraVault.sol": ["AuraVault"],
}

sys.path.insert(0, str(HERE / "c4"))
from git_tree import Tree, remote_pin
from packages import NAME, UNPKG, VERSION, Package, package_record
sys.path.insert(0, str(ROOT / "Scanner"))
from scanner.source import imports


def sha(raw):
    return sha256(raw).hexdigest()


def key(*parts):
    joined = posixpath.normpath(posixpath.join(*parts))
    if joined.startswith(("../", "/")) or joined in {"..", "."}:
        return None
    return joined


def parents(path):
    current = str(PurePosixPath(path).parent)
    while current != ".":
        yield current
        current = str(PurePosixPath(current).parent)
    yield ""


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


class Archive:
    def __init__(self, git, npm, options):
        self.git = git
        self.npm = npm
        self.options = options
        self.trees = {}
        self.want_git = set()
        self.want_npm = set()
        self.kept_prefixes = {}
        self.registered = {}

    def tree(self, pin):
        if pin not in self.trees:
            self.trees[pin] = Tree(self.git, pin)
        return self.trees[pin]

    def close(self):
        for tree in self.trees.values():
            tree.close()

    @lru_cache(maxsize=18000)
    def git_file(self, pin, path):
        tree = self.tree(pin)
        if tree.regular(path):
            raw = tree.read(path)
            return raw, {
                "kind": "git_blob",
                "url": f"https://github.com/{tree.repo}/blob/{tree.commit}/{path}",
                "blob": tree.object(path),
            }
        for parent in parents(path):
            if tree.entries.get(parent, ("", ""))[0] != "160000":
                continue
            child = remote_pin(pin, tree.links.get(parent, ""), tree.object(parent))
            if not child:
                return None
            if not self.tree(child).entries:
                self.want_git.add(child)
            file = self.git_file(child, path[len(parent) + 1:])
            if file:
                raw, provenance = file
                link = {"repository_commit": pin, "gitlink": parent, "pin": child}
                return raw, {**provenance, "gitlinks": [link, *provenance.get("gitlinks", [])]}
            return None
        return None

    def package_file(self, package, file, evidence):
        raw = package.source(self.npm, file)
        if raw is None:
            if not package.path(self.npm).is_file():
                self.want_npm.add(package)
            return None
        return raw, {
            "kind": "npm_file",
            "url": package.url,
            "package": package.key,
            "package_integrity": package.integrity,
            "archive_sha256": self.package_digest(package),
            "package_file": file,
            "version_evidence": evidence,
        }

    @lru_cache(maxsize=400)
    def package_digest(self, package):
        return sha(package.path(self.npm).read_bytes())

    def inventory(self, evidence, inventory):
        for case, row in evidence.items():
            d = ROOT / "datasets" / "pending_review" / case
            records = json.loads((d / "description/assets/source-records.json").read_text())
            reference = {s["path"]: s for s in inventory[case]["sources"]}
            upstream = {item["url"]: item for item in records["records"].get("assets", ())}
            for source in records["sources"]:
                local = d / source["path"].removeprefix("../")
                relative = local.relative_to(ROOT).as_posix()
                raw = local.read_bytes()
                if relative not in reference or reference[relative]["sha256"] != sha(raw) or sha(raw) != source["sha256"]:
                    raise ValueError(f"{case}: changed registration for {relative}")
                origin = source["source_origin"]
                git = GIT_ORIGIN.fullmatch(origin)
                npm = UNPKG.fullmatch(origin)
                asset = upstream.get(origin, {})
                original = raw
                if "scope-pruned" in source.get("source_flags", []):
                    prune = asset["production_prefix"]
                    original = (d / prune["original_archive"]).read_bytes()
                    prefix = b"".join(original.splitlines(keepends=True)[:prune["end_line"]])
                    if prefix != raw or sha(original[len(raw):]) != prune["suffix_sha256"]:
                        raise ValueError(relative)
                    self.kept_prefixes[sha(original)] = (raw, relative, sha(original))
                if git:
                    repo, commit, unit = git.groups()
                    origin_pin = f"{repo}@{commit}"
                    archive = self.git_file(origin_pin, unit)
                    if archive and archive[0] != original:
                        raise ValueError(f"{case}: upstream Git bytes changed for {unit}")
                    target_proof = {
                        "registered": relative, "origin": origin,
                        **(archive[1] if archive else {"kind": "registered_only", "blob": asset.get("git_blob_sha")}),
                    }
                elif npm:
                    name, version, npm_path = npm.groups()
                    unit = f"node_modules/{name}/{npm_path}"
                    origin_pin = row["build_project"][0]
                    locked = self.package(origin_pin, self.project_root(origin_pin, unit), name)
                    package, version_proof = locked if locked and locked[0].version == version else (
                        Package(name, version), {"registered_url": origin})
                    actual = self.package_file(package, npm_path, version_proof)
                    if actual is not None and actual[0] != raw:
                        raise ValueError(f"{case}: upstream npm bytes changed for {unit}")
                    target_proof = {"kind": "registered_npm_file", "registered": relative, "origin": origin,
                                    **(actual[1] if actual is not None else {"package": package.key})}
                    target_proof["kind"] = "registered_npm_file"
                else:
                    raise ValueError(f"{case}: unresolved registered source {origin}")
                if original != raw:
                    target_proof["projection_parent_sha256"] = sha(original)
                self.registered.setdefault(case, []).append((origin_pin, unit, relative, raw, target_proof))

    @lru_cache(maxsize=2000)
    def settings(self, pin, root):
        tree = self.tree(pin)
        doc = {}
        file = posixpath.join(root, "foundry.toml")
        if tree.regular(file):
            try:
                doc = tomllib.loads(tree.read(file).decode())
            except (tomllib.TOMLDecodeError, UnicodeDecodeError):
                pass
        default = {**doc, **doc.get("profile", {}).get("default", {})}
        compiler = default.get("solc", default.get("solc_version"))
        if not isinstance(compiler, str) or not re.fullmatch(VERSION, compiler):
            compiler = None
        settings = {}
        if isinstance(default.get("optimizer"), bool):
            settings["optimizer"] = {"enabled": default["optimizer"]}
            if isinstance(default.get("optimizer_runs"), int):
                settings["optimizer"]["runs"] = default["optimizer_runs"]
        if isinstance(default.get("via_ir"), bool):
            settings["viaIR"] = default["via_ir"]
        if isinstance(default.get("evm_version"), str):
            settings["evmVersion"] = default["evm_version"]
        profile = self.options.get(pin, {}).get("compiler_profile")
        if profile:
            metadata = posixpath.join(root, profile["path"])
            if not tree.regular(metadata):
                raise ValueError(f"{pin}: missing compiler profile {metadata}")
            settings.update(profile.get("settings", {}))
            compiler = profile["version"]
            proof = {**profile, "path": metadata, "blob": tree.object(metadata)}
        else:
            proof = {"path": file, "blob": tree.object(file), "profile": "default"} if tree.regular(file) else None
        return settings, compiler, proof

    @lru_cache(maxsize=1000)
    def project_root(self, pin, path):
        tree = self.tree(pin)
        for root in parents(path):
            if any(tree.regular(posixpath.join(root, item)) for item in
                   ("foundry.toml", "hardhat.config.ts", "hardhat.config.js", "hardhat.config.cjs")):
                return root
        return ""

    @lru_cache(maxsize=2000)
    def remappings(self, pin, root):
        tree = self.tree(pin)
        mappings = {}
        for folder in dict.fromkeys(("", root)):
            txt = posixpath.join(folder, "remappings.txt")
            foundry = posixpath.join(folder, "foundry.toml")
            definitions = []
            if tree.regular(foundry):
                try:
                    config = tomllib.loads(tree.read(foundry).decode())
                    default = config.get("profile", {}).get("default", {})
                    definitions.extend(config.get("remappings", []) + default.get("remappings", []))
                except (TypeError, tomllib.TOMLDecodeError):
                    pass
            if tree.regular(txt):
                definitions.extend(tree.read(txt).decode().splitlines())
            for rule in definitions:
                left, sep, right = rule.partition("=")
                if not sep or ":" in left or not right.strip():
                    continue
                left, right = left.strip(), right.strip()
                target = key(folder, right)
                if not target:
                    continue
                mappings[left] = target.rstrip("/") + ("/" if right.endswith("/") or left.endswith("/") else "")
        mappings.update(self.options.get(pin, {}).get("remappings", {}))
        return sorted(mappings.items(), key=lambda item: (-len(item[0]), item[0]))

    @lru_cache(maxsize=4000)
    def package(self, pin, root, name):
        tree = self.tree(pin)
        override = self.options.get(pin, {}).get("packages", {}).get(name)
        if override:
            return Package(name, override["version"], override.get("integrity")), override["evidence"]
        spec = None
        for folder in dict.fromkeys((root, *parents(posixpath.join(root, "package.json")))):
            manifest = posixpath.join(folder, "package.json")
            declared = {}
            manifest_data = {}
            if tree.regular(manifest):
                try:
                    manifest_data = json.loads(tree.read(manifest))
                except json.JSONDecodeError:
                    pass
                declared = {**manifest_data.get("devDependencies", {}), **manifest_data.get("dependencies", {})}
                spec = spec or declared.get(name)
            for lock in LOCKS:
                path = posixpath.join(folder, lock)
                package = package_record(tree, path, name, spec)
                if package:
                    return package, {"repository_commit": pin, "path": path, "blob": tree.object(path)}
            if isinstance(spec, str) and re.fullmatch(VERSION, spec) and name in declared:
                return Package(name, spec), {"repository_commit": pin, "path": manifest, "blob": tree.object(manifest)}
        return None

    @lru_cache(maxsize=1000)
    def path_package(self, pin, root, name):
        tree = self.tree(pin)
        manifest = posixpath.join(root, "package.json")
        if not tree.regular(manifest):
            return None
        doc = json.loads(tree.read(manifest))
        declared = {**doc.get("devDependencies", {}), **doc.get("dependencies", {})}
        spec = declared.get(name, "")
        if spec.startswith("file:"):
            return key(root, spec.removeprefix("file:"))
        return None

    def find_file(self, pin, root, path, fixed_packages):
        git = self.git_file(pin, path)
        if git:
            raw, provenance = git
            if (projection := self.kept_prefixes.get(sha(raw))) is not None:
                raw, registered, original_hash = projection
                provenance = {**provenance, "scope_projection": registered, "original_sha256": original_hash}
            return raw, provenance
        package_name = re.fullmatch(rf"({NAME})/(.+)", path.partition("node_modules/")[2])
        if package_name:
            name, file = package_name.groups()
            git_package = self.options.get(pin, {}).get("git_packages", {}).get(name)
            if git_package:
                if not self.tree(git_package["pin"]).entries:
                    self.want_git.add(git_package["pin"])
                found = self.git_file(git_package["pin"], file)
                if found:
                    raw, provenance = found
                    return raw, {**provenance, "version_evidence": git_package["evidence"]}
            fixed = fixed_packages.get(name)
            package = self.package(pin, root, name)
            if fixed:
                expected, proof = fixed
                if not package or package[0].version != expected.version:
                    package = (expected, proof)
            if package:
                found = self.package_file(package[0], file, package[1])
                if found:
                    return found
        return None

    def resolution(self, pin, root, requested):
        remappings = self.remappings(pin, root)
        for prefix, path in remappings:
            if requested.startswith(prefix):
                suffix = requested[len(prefix):]
                sep = "/" if suffix and not suffix.startswith("/") and not path.endswith("/") else ""
                derived = key(path + sep + suffix)
                if derived:
                    return [derived]
        namespace = re.fullmatch(rf"({NAME})/(.+)", requested)
        possibilities = [requested]
        if root and not requested.startswith(root + "/"):
            possibilities.append(posixpath.join(root, requested))
        if namespace and "node_modules/" not in requested:
            name, location = namespace.groups()
            fallback = self.options.get(pin, {}).get("aliases", {}).get(name, [])
            possibilities.extend(key(location_root, location) for location_root in fallback)
            if local := self.path_package(pin, root, name):
                possibilities.append(key(local, location))
            possibilities.append(posixpath.join("node_modules", requested))
            if self.tree(pin).regular(posixpath.join(root, "foundry.toml")):
                if name in {"@openzeppelin/contracts", "@openzeppelin/contracts-upgradeable"}:
                    library = "openzeppelin-" + name.split("/", 1)[1]
                    possibilities.append(key(root, "lib", library, "contracts", location))
                elif not name.startswith("@"):
                    possibilities.extend(key(root, "lib", name, folder, location) for folder in ("", "src"))
        return list(dict.fromkeys(path for path in possibilities if path))

    def closure(self, pin, root, rows):
        sources = {unit: raw for _, unit, _, raw, _ in rows}
        targets = {unit: relative for _, unit, relative, _, _ in rows}
        provenance = {unit: proof for _, unit, _, _, proof in rows}
        fixed_packages = {}
        for proof in provenance.values():
            if npm := UNPKG.fullmatch(proof["origin"]):
                name, version, _ = npm.groups()
                fixed_packages[name] = Package(name, version), {"registered_url": proof["origin"]}
        queue = sorted(sources, reverse=True)
        remappings = {}
        missing = {}
        while queue:
            unit = queue.pop()
            for original, requested in imports(unit, sources[unit].decode(), []):
                if key(requested) is None:
                    missing[(unit, original)] = {"reason": "import_outside_source_tree"}
                    continue
                candidates = self.resolution(pin, root, requested)
                for path in candidates:
                    if path in sources:
                        break
                    found = self.find_file(pin, root, path, fixed_packages)
                    if found is None:
                        continue
                    raw, source = found
                    marker_paths = [match[1].decode(errors="replace") for match in FILENAME_MARKER.finditer(raw)]
                    if AUXILIARY.search(path) or any(AUXILIARY.search(m) for m in marker_paths):
                        missing[(unit, original)] = {"reason": "dependency_role_requires_review", "path": path}
                        break
                    sources[path] = raw
                    provenance[path] = source
                    queue.append(path)
                    break
                else:
                    missing[(unit, original)] = {"reason": "no_pinned_source", "candidates": candidates}
                    continue
                if path in sources and requested != path:
                    if remappings.setdefault(requested, path) != path:
                        raise ValueError(f"conflicting remapping: {pin} {requested}")
        return sources, targets, provenance, [f"{a}={b}" for a, b in sorted(remappings.items())], [
            {"importer": unit, "import": name, **item} for (unit, name), item in sorted(missing.items())
        ]

    def scope(self, pin, targets, provenance):
        selected = {unit: [] for unit, proof in provenance.items()
                    if unit in targets and proof["kind"] == "registered_npm_file"}
        tree = self.tree(pin)
        scope_file = "scope.txt"
        if tree.regular(scope_file):
            scoped = {line.strip().removeprefix("./") for line in tree.read(scope_file).decode().splitlines()}
            for unit in set(targets) & scoped & AUDIT_SCOPE_DECLARATIONS.keys():
                declarations = AUDIT_SCOPE_DECLARATIONS[unit]
                selected[unit] = declarations
                provenance[unit]["explicit_scope"] = {
                    "url": f"https://github.com/{tree.repo}/blob/{tree.commit}/{scope_file}",
                    "blob": tree.object(scope_file),
                    "path": unit,
                    "declarations": declarations,
                }
        return selected

    def emit(self, output, case, bundle_id, pin, root, closure, *, context_only):
        sources, targets, provenance, remappings, missing = closure
        settings, compiler, compiler_profile = self.settings(pin, root)
        declarations = self.scope(pin, targets, provenance)
        bundle = output(
            "pending_review", case, bundle_id,
            sources=sources,
            targets={} if context_only else targets,
            contracts=None if context_only else declarations,
            remappings=remappings,
            compiler=compiler,
            settings=settings,
            provenance={
                "audit_commit": pin,
                "build_root": root,
                "units": provenance,
                "registered_targets": targets,
                "missing_imports": missing,
                "compiler_profile": compiler_profile,
                "pinned_build_config": [
                    {"path": name, "blob": self.tree(pin).object(name)}
                    for item in ("remappings.txt", "foundry.toml", "hardhat.config.ts", "hardhat.config.js")
                    for name in [posixpath.join(root, item)] if self.tree(pin).regular(name)
                ],
            },
        )
        return bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git", type=Path, default=Path("/private/tmp/exp282-c4-git"))
    parser.add_argument("--npm", type=Path, default=Path("/private/tmp/exp282-c4-npm"))
    parser.add_argument("--emit", action="store_true")
    parser.add_argument("--prefix", default="")
    args = parser.parse_args()
    with gzip.open(PENDING / "pending-evidence.json.gz", "rt") as stream:
        evidence = {case: row for case, row in json.load(stream)["rows"].items() if row["source_id"].startswith("c4/")}
    inventory = {row["case_id"]: row for row in json.loads((PENDING / "cases.json").read_text())["cases"]
                 if row["layer"] == "pending_review"}
    options_path = HERE / "c4/resolution.json"
    options = json.loads(options_path.read_text()) if options_path.is_file() else {}
    archive = Archive(args.git, args.npm, options)
    if args.emit:
        from pack import emit
    output = {}
    try:
        archive.inventory(evidence, inventory)
        for case, rows in archive.registered.items():
            if not case.startswith(args.prefix):
                continue
            groups = defaultdict(list)
            for row in rows:
                groups[(row[0], archive.project_root(row[0], row[1]))].append(row)
            candidate_groups = []
            for i, ((pin, root), targets_rows) in enumerate(sorted(groups.items()), 1):
                closure = archive.closure(pin, root, targets_rows)
                sources, targets, _, _, missing = closure
                status = "input_closed" if not missing else "missing_imports"
                bundle = subset = None
                closed_units = []
                if args.emit and (not missing or len(sources) > len(targets)):
                    tag = f"c4-{i}" + ("-partial" if missing else "")
                    bundle = archive.emit(emit, case, tag, pin, root, closure, context_only=bool(missing))
                    if not missing:
                        for suffix in ("partial", "closed-subset"):
                            bundle.with_name(f"c4-{i}-{suffix}.json").unlink(missing_ok=True)
                    bundle = str(bundle.relative_to(ROOT))
                if missing and len(targets_rows) > 1:
                    closed = [row for row in targets_rows if not archive.closure(pin, root, [row])[-1]]
                    closed_units = [row[1] for row in closed]
                    if args.emit and closed:
                        subset_closure = archive.closure(pin, root, closed)
                        if not subset_closure[-1]:
                            subset_path = archive.emit(
                                emit, case, f"c4-{i}-closed-subset", pin, root, subset_closure, context_only=False,
                            )
                            subset = str(subset_path.relative_to(ROOT))
                candidate_groups.append({"pin": pin, "build_root": root, "status": status, "bundle": bundle,
                                         "targets": list(targets), "units": len(sources), "missing": missing,
                                         "closed_subset": subset, "closed_subset_units": closed_units})
            output[case] = candidate_groups
        result = HERE / ("c4-result.json" if args.emit and not args.prefix else "c4/candidate-result.json")
        dump(result, output)
        dump(HERE / "c4/wanted-gitlinks.json", sorted(archive.want_git))
        packages = {}
        for pkg in sorted(archive.want_npm, key=lambda value: (value.key, value.integrity or "")):
            packages[pkg.key] = asdict(pkg)
        dump(HERE / "c4/wanted-npm.json", list(packages.values()))
        print(Counter(group["status"] for groups in output.values() for group in groups))
    finally:
        archive.close()


if __name__ == "__main__":
    main()
