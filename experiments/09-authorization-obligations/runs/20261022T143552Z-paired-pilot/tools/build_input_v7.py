"""Build neutral, complete-file source bundles using outcome-independent rules."""

import argparse
import configparser
import hashlib
import json
from pathlib import Path
import posixpath

RUN = Path(__file__).resolve().parents[1]
ROOT = RUN.parents[3]
EXCLUDED = {".git", "test", "tests", "testing", "mock", "mocks", "script", "scripts",
            "deploy", "deployments", "migration", "migrations", "example", "examples",
            "artifacts", "cache", "out", "coverage", "docs", "audit", "audits"}
DEPENDENCY_DIRS = {"node_modules", "vendor", "dependencies"}
SCENARIO_DIRS = {"attacker", "attackers", "attack", "exploit", "exploits", "poc", "pocs"}
EXCLUDED |= SCENARIO_DIRS
MAX_CHARS = 1_500_000
TEST_SUPPORT_PACKAGES = {"contract-test-utils", "test-utils", "test_utils", "ds-test", "forge-std"}
SOURCE_ROLES_MANIFEST = RUN / "protocol/source-roles.v1.json"
SOURCE_ROLES_SHA256 = "35d7d0d7e1067bf0da300df60f2062bacf25b7b8f928df862abee4d14ef0f030"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source_role_qualification(manifest=None, expected_sha256=None):
    """Read frozen, independently evidenced exact-file roles; never infer by filename."""
    if manifest is None:
        manifest, expected_sha256 = SOURCE_ROLES_MANIFEST, SOURCE_ROLES_SHA256
    elif not expected_sha256:
        raise ValueError("An explicit qualification manifest requires its expected SHA256")
    manifest = Path(manifest).resolve()
    if not manifest.is_relative_to(RUN):
        raise ValueError("Source-role qualification must live inside the independent run")
    raw = manifest.read_bytes()
    if digest(raw) != expected_sha256:
        raise ValueError("Frozen source-role qualification manifest SHA256 mismatch")
    data = json.loads(raw)
    if data.get("schema_version") != "source-roles.v1" or data.get("status") != "frozen":
        raise ValueError("Source-role qualification must be a frozen source-roles.v1 manifest")
    entries = {}
    for entry in data["entries"]:
        path = Path(entry["path"])
        path = path.resolve() if path.is_absolute() else (ROOT / path).resolve()
        if not path.is_relative_to(RUN):
            raise ValueError("Qualified source path is outside the independent run")
        if not path.is_file() or digest(path.read_bytes()) != entry["sha256"]:
            raise ValueError(f"Qualified source SHA256 mismatch: {path}")
        if entry.get("role") not in {"test_support_only", "deployment_candidate"}:
            raise ValueError("Unknown qualified source role")
        if not isinstance(entry.get("exclude_primary"), bool):
            raise ValueError("Qualified source exclude_primary must be boolean")
        if entry["exclude_primary"] and entry["role"] != "test_support_only":
            raise ValueError("Only evidenced test_support_only files may exclude primary")
        if path in entries:
            raise ValueError("Duplicate qualified source path")
        entries[path] = entry
    identity = {"path": str(manifest.relative_to(ROOT)), "sha256": digest(raw),
                "schema_version": data["schema_version"]}
    return identity, entries


def external_test_packages(root):
    """Declared external testing packages are import-only, never name-based slices."""
    packages = {}
    for manifest in sorted(root.rglob(".gitmodules")):
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read_string(manifest.read_text())
        except (configparser.Error, UnicodeError):
            continue
        for section in parser.sections():
            declared_path = parser.get(section, "path", fallback="")
            url = parser.get(section, "url", fallback="")
            name = url.rstrip("/").split("/")[-1].removesuffix(".git")
            package = (manifest.parent / declared_path).resolve()
            if (declared_path and package.is_relative_to(root) and
                    (name in TEST_SUPPORT_PACKAGES or Path(declared_path).name in TEST_SUPPORT_PACKAGES)):
                packages[package] = {"package_root": str(package.relative_to(ROOT)),
                                     "package_name": name or Path(declared_path).name,
                                     "declared_by": str(manifest.relative_to(ROOT)),
                                     "declaration_sha256": digest(manifest.read_bytes()), "url": url,
                                     "policy": "declared_external_test_support_import_only"}
    return packages


def source_files(root, qualified_exclusions=None):
    """Entire production trees; neither finding locations nor changed lines are inputs."""
    all_sol = sorted(path for path in root.rglob("*.sol") if path.is_file())
    test_packages = external_test_packages(root)
    qualified_exclusions = qualified_exclusions or set()
    valid = [path for path in all_sol if path not in qualified_exclusions
             and not any(part.lower() in EXCLUDED for part in path.relative_to(root).parts)
             and not path.name.endswith((".t.sol", ".s.sol"))]
    def dependency(path):
        parts = path.relative_to(root).parts[:-1]
        if any(part in DEPENDENCY_DIRS for part in parts):
            return True
        if any(path.is_relative_to(package) for package in test_packages):
            return True
        # Top-level Foundry packages are dependencies. A contracts/lib or
        # contracts/modules production subtree is not an external package merely
        # because its directory has a generic name.
        return bool(parts and parts[0] in {"lib", "libs"})
    primary = [path for path in valid if not dependency(path)]
    if not primary:
        primary = [path for path in valid if not any(part in DEPENDENCY_DIRS for part in path.relative_to(root).parts)
                   and not any(path.is_relative_to(package) for package in test_packages)]
    return primary, all_sol


def solidity_imports(content):
    """Tokenize enough Solidity to distinguish import directives from comments/strings.

    The original text is never rewritten in the supplied source bundle. This is
    an import scanner, not a compiler or a claim of Solidity syntax validity.
    """
    tokens = []
    index = 0
    while index < len(content):
        char = content[index]
        if content.startswith("//", index):
            end = content.find("\n", index + 2)
            index = len(content) if end < 0 else end + 1
        elif content.startswith("/*", index):
            end = content.find("*/", index + 2)
            index = len(content) if end < 0 else end + 2
        elif char in "\"'":
            quote = char
            index += 1
            value = []
            while index < len(content) and content[index] != quote:
                if content[index] == "\\" and index + 1 < len(content):
                    value.append(content[index:index + 2])
                    index += 2
                else:
                    value.append(content[index])
                    index += 1
            tokens.append(("string", "".join(value)))
            index += 1
        elif char.isalpha() or char in "_$":
            end = index + 1
            while end < len(content) and (content[end].isalnum() or content[end] in "_$"):
                end += 1
            tokens.append(("identifier", content[index:end]))
            index = end
        elif char.isspace():
            index += 1
        else:
            tokens.append(("punctuation", char))
            index += 1
    imports = []
    index = 0
    while index < len(tokens):
        if tokens[index] == ("identifier", "import"):
            end = index + 1
            while end < len(tokens) and tokens[end] != ("punctuation", ";"):
                end += 1
            statement = tokens[index + 1:end]
            strings = [value for kind, value in statement if kind == "string"]
            if end < len(tokens) and len(strings) == 1:
                imports.append(strings[0])
            index = end
        index += 1
    return imports


def build(source_root, dependency_roots=None, *, output_root=None,
          source_roles_manifest=None, source_roles_expected_sha256=None):
    source_root = source_root.resolve()
    if not source_root.is_relative_to(RUN):
        raise ValueError("Input snapshots must live inside the independent run directory")
    role_manifest, qualified_roles = source_role_qualification(source_roles_manifest, source_roles_expected_sha256)
    qualified_exclusions = {path for path, entry in qualified_roles.items()
                            if entry["role"] == "test_support_only" and entry["exclude_primary"]}
    primary, valid = source_files(source_root, qualified_exclusions)
    if not primary:
        raise ValueError(f"No production Solidity files in {source_root}")
    dependency_roots = [path.resolve() for path in (dependency_roots or [])]
    if any(not path.is_relative_to(RUN) for path in dependency_roots):
        raise ValueError("Dependencies must be copied into the independent run directory")
    roots = list(dict.fromkeys([source_root] + dependency_roots))
    for root in dependency_roots:
        valid.extend(path for path in root.rglob("*.sol") if path.is_file())
    valid = sorted(set(valid))
    valid_set = set(valid)
    test_support = {}
    for root in roots:
        test_support.update(external_test_packages(root))
    aliases = {}
    config_records = {}
    config_errors = []
    foundry_settings = {}

    def owner(path):
        return max((root for root in roots if path.is_relative_to(root)), key=lambda root: len(root.parts))

    def nonproduction_directories(path):
        root = owner(path)
        parts = path.relative_to(root).parts[:-1]
        return [root.joinpath(*parts[:index + 1]) for index, part in enumerate(parts) if part.lower() in EXCLUDED]

    def record_config(path):
        if path not in config_records:
            raw = path.read_bytes()
            config_records[path] = {"path": str(path.relative_to(ROOT)), "sha256": digest(raw), "bytes": len(raw)}

    for package in test_support.values():
        record_config(ROOT / package["declared_by"])

    # Every supplied source's ancestor configs are considered, not only the
    # top-level project file. Nested package remappings get a local context.
    config_dirs = set(roots)
    for path in valid:
        boundary = owner(path)
        for parent in path.parents:
            if not parent.is_relative_to(boundary):
                break
            if any((parent / name).is_file() for name in ("package.json", "remappings.txt", "foundry.toml")):
                config_dirs.add(parent)
    package_names = {}
    for directory in sorted(config_dirs):
        package_file = directory / "package.json"
        if package_file.is_file():
            record_config(package_file)
            try:
                name = json.loads(package_file.read_text()).get("name")
                if isinstance(name, str) and name:
                    package_names[directory] = name
            except (ValueError, TypeError, AttributeError) as exc:
                config_errors.append({"file": str(package_file.relative_to(ROOT)), "error": type(exc).__name__})
    for path in valid:
        for root in roots:
            if path.is_relative_to(root):
                relative = path.relative_to(root).as_posix()
                aliases.setdefault(relative, set()).add(path)
                for marker in ("node_modules/", "dependencies/"):
                    start = 0
                    while (index := relative.find(marker, start)) >= 0:
                        aliases.setdefault(relative[index + len(marker):], set()).add(path)
                        start = index + len(marker)
                scoped = relative.find("@")
                if scoped >= 0 and (scoped == 0 or relative[scoped-1] == "/"):
                    aliases.setdefault(relative[scoped:], set()).add(path)
        for directory, name in package_names.items():
            if path.is_relative_to(directory):
                aliases.setdefault(name + "/" + path.relative_to(directory).as_posix(), set()).add(path)
    remappings = []
    for directory in sorted(config_dirs):
        declarations = []
        text_declarations = []
        remap_path = directory / "remappings.txt"
        if remap_path.is_file():
            record_config(remap_path)
            text_declarations.extend((remap_path, line.strip()) for line in remap_path.read_text().splitlines()
                                if "=" in line and not line.lstrip().startswith("#"))
        foundry = directory / "foundry.toml"
        if foundry.is_file():
            record_config(foundry)
            try:
                import tomllib
                config = tomllib.loads(foundry.read_text())
                settings = config.get("profile", {}).get("default", {})
                foundry_settings[directory] = settings
                declarations.extend((foundry, line) for line in settings.get("remappings", [])
                                    if isinstance(line, str) and "=" in line)
            except (ValueError, TypeError, AttributeError) as exc:
                config_errors.append({"file": str(foundry.relative_to(ROOT)), "error": type(exc).__name__})
        # Foundry's explicit remappings.txt overrides profile.default remappings.
        declarations.extend(text_declarations)
        for config_path, line in declarations:
            left, target = line.split("=", 1)
            context, prefix = left.split(":", 1) if ":" in left else ("", left)
            if not prefix:
                config_errors.append({"file": str(config_path.relative_to(ROOT)), "error": "empty_remapping_prefix"})
                continue
            raw_prefix, raw_target = prefix, target
            # These are Foundry config files, not raw solc CLI mappings.
            # Official Remapping/RelativeRemapping serialization appends '/' to
            # non-file names and targets. Preserve the supplied declaration.
            if prefix and not prefix.endswith(("/", ".sol")):
                prefix += "/"
            if target and not target.endswith(("/", ".sol")):
                target += "/"
            remappings.append({"directory": directory, "context": context, "prefix": prefix,
                               "target": target, "config": config_path, "declaration": line,
                               "effective_declaration": (context + ":" if context else "") + prefix + "=" + target,
                               "raw_prefix": raw_prefix, "raw_target": raw_target,
                               "order": len(remappings)})

    # Infer only from library directories physically present in the supplied
    # project/dependency roots. A same-alias, same-context collision stays unknown.
    auto_remappings = []
    auto_enabled = foundry_settings.get(source_root, {}).get("auto_detect_remappings", True) is not False
    if auto_enabled:
        supplied_directories = {parent for path in valid for parent in path.parents
                                if any(parent.is_relative_to(root) for root in roots)}
        library_scopes = set()
        for directory in set(roots) | config_dirs:
            settings = foundry_settings.get(directory, {})
            if settings.get("auto_detect_remappings", True) is False:
                continue
            libs = settings.get("libs", ["lib"])
            if isinstance(libs, list):
                library_scopes.update(((directory / name).resolve(), directory) for name in libs if isinstance(name, str))
        for path in valid:
            for root in roots:
                if path.is_relative_to(root):
                    parts = path.relative_to(root).parts
                    for index, part in enumerate(parts[:-1]):
                        if part == "lib":
                            library_scopes.add((root.joinpath(*parts[:index + 1]), root.joinpath(*parts[:index])))
        for library, scope in sorted(library_scopes):
            if not library.is_dir() or not any(library.is_relative_to(root) for root in roots):
                continue
            for package in sorted(path for path in library.iterdir() if path.is_dir()):
                windows = [package / name for name in ("src", "contracts") if package / name in supplied_directories]
                if not windows and package in supplied_directories:
                    windows = [package]
                for window in windows:
                    auto_remappings.append({"prefix": package.name + "/", "directory": window,
                                            "scope": scope, "library_root": library})

    resolution_records = []
    source_hashes = {}

    def pick(paths):
        return sorted(set(path for path in paths if path in valid_set))

    def describe(path):
        if path not in source_hashes:
            source_hashes[path] = digest(path.read_bytes())
        return {"path": str(path.relative_to(ROOT)), "sha256": source_hashes[path]}

    def resolve(origin, imported):
        info = {"file": str(origin.relative_to(ROOT)), "import": imported}
        boundary = owner(origin)
        source_unit = (posixpath.normpath(posixpath.join(origin.relative_to(boundary).parent.as_posix(), imported))
                       if imported.startswith(("./", "../")) else imported)
        matching = []
        for rule in remappings:
            directory = rule["directory"]
            # Source-root global remappings apply to all supplied code. Nested
            # and separate dependency configs remain local to their namespace.
            local = origin.is_relative_to(directory)
            if not local and (directory != source_root or rule["context"]):
                continue
            local_name = origin.relative_to(directory).as_posix() if local else ""
            if rule["context"] and not local_name.startswith(rule["context"]):
                continue
            unit = source_unit
            if imported.startswith(("./", "../")) and local:
                unit = posixpath.normpath(posixpath.join(posixpath.dirname(local_name), imported))
            if not unit.startswith(rule["prefix"]):
                continue
            context_length = (0 if directory == source_root and not rule["context"]
                              else len(str(directory)) + len(rule["context"]))
            matching.append(((context_length, len(rule["prefix"]), rule["order"]), rule, unit))
        authoritative = [entry for entry in matching if entry[1]["directory"] == source_root or entry[1]["context"]]
        if authoritative:
            # Root declarations are authoritative over inferred dependency
            # namespaces. An explicit dependency context is not an inferred
            # context and remains eligible for Solidity's specificity rules.
            matching = authoritative
        attempted = []
        if matching:
            selected = max(matching, key=lambda item: item[0])
            skipped = []
            if not authoritative:
                # Implicit dependency contexts are a supplied-package lookup
                # policy, not literal solc contexts. A child package may depend
                # on an ancestor's hoisted dependency. Within each config scope
                # honor its best prefix; if that inferred target is absent,
                # record it before trying an explicitly configured ancestor.
                scoped = {}
                for entry in matching:
                    directory = entry[1]["directory"]
                    if directory not in scoped or entry[0] > scoped[directory][0]:
                        scoped[directory] = entry
                for entry in sorted(scoped.values(), key=lambda item: item[0], reverse=True):
                    _, candidate_rule, candidate_unit = entry
                    replaced = candidate_rule["target"] + candidate_unit[len(candidate_rule["prefix"]):]
                    target_path = (candidate_rule["directory"] / replaced).resolve()
                    attempted.append(target_path)
                    if target_path in valid_set:
                        selected = entry
                        break
                    skipped.append({"config": str(candidate_rule["config"].relative_to(ROOT)),
                                    "remapping": candidate_rule["declaration"], "reason": "inferred_target_not_supplied"})
                if skipped:
                    info["unavailable_inferred_remappings"] = skipped
            _, rule, unit = selected
            # Solidity does literal prefix replacement; it does not insert '/'.
            replaced = rule["target"] + unit[len(rule["prefix"]):]
            candidate = (rule["directory"] / replaced).resolve()
            attempted.append(candidate)
            info.update({"method": "explicit_remapping" if authoritative else "inferred_dependency_remapping",
                         "config": str(rule["config"].relative_to(ROOT)),
                         "remapping": rule["declaration"], "effective_remapping": rule["effective_declaration"],
                         "configuration_dialect": "foundry_directory_remapping"})
            choices = pick([candidate])
            # A genuinely explicit mapping is authoritative even if unavailable.
        elif imported.startswith(("./", "../")):
            candidate = (origin.parent / imported).resolve()
            attempted.append(candidate)
            choices = pick([candidate])
            info["method"] = "relative"
        else:
            auto = [rule for rule in auto_remappings if imported.startswith(rule["prefix"])]
            scoped_auto = [rule for rule in auto if origin.is_relative_to(rule["scope"])]
            if scoped_auto:
                longest_scope = max(len(rule["scope"].parts) for rule in scoped_auto)
                auto = [rule for rule in scoped_auto if len(rule["scope"].parts) == longest_scope]
            if auto:
                longest_prefix = max(len(rule["prefix"]) for rule in auto)
                auto = [rule for rule in auto if len(rule["prefix"]) == longest_prefix]
                candidates = [(rule["directory"] / imported[len(rule["prefix"]):]).resolve() for rule in auto]
                attempted.extend(candidates)
                choices = pick(candidates)
                info["method"] = "foundry_auto_supplied_library"
                info["auto_remappings"] = [{"prefix": rule["prefix"], "target_directory": str(rule["directory"].relative_to(ROOT)),
                                            "scope": str(rule["scope"].relative_to(ROOT)), "library_root": str(rule["library_root"].relative_to(ROOT))} for rule in auto]
            else:
                choices = []
                for parent in origin.parents:
                    if not parent.is_relative_to(boundary):
                        break
                    local = [(parent / imported).resolve(), (parent / "node_modules" / imported).resolve()]
                    attempted.extend(local)
                    choices = pick(local)
                    if choices:
                        break
                info["method"] = "nearest_supplied_namespace"
                if not choices:
                    choices = sorted(aliases.get(imported, set()))
                    info["method"] = "unique_supplied_alias"
        if len(choices) == 1:
            info["target"] = describe(choices[0])
            resolution_records.append(info)
            return choices[0], info
        info["reason"] = "ambiguous" if choices else "exact_path_unavailable"
        if choices:
            info["candidates"] = [describe(path) for path in choices]
        folded = {str(path).casefold() for path in attempted}
        casefold_candidates = [path for path in valid if str(path).casefold() in folded]
        if not casefold_candidates and info["method"] == "unique_supplied_alias":
            casefold_candidates = sorted({path for alias, paths in aliases.items() if alias.casefold() == imported.casefold() for path in paths})
        if casefold_candidates:
            info["casefold_candidates"] = [describe(path) for path in casefold_candidates]
            info["casefold_note"] = "Spelling differs; source is supplied but exact import is unresolved. No rename, compiler success or target equivalence is assumed."
        resolution_records.append(info)
        return None, info

    included = set(primary)
    pending = list(primary)
    edges = []
    unresolved = []
    while pending:
        path = pending.pop()
        content = path.read_text(encoding="utf-8")
        for imported in solidity_imports(content):
            resolved, resolution = resolve(path, imported)
            if resolved is None:
                unresolved.append(resolution)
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
        if item.get("casefold_candidates"):
            supplied_ids = [ids[ROOT / candidate["path"]] for candidate in item["casefold_candidates"]
                            if ROOT / candidate["path"] in ids]
            note = f"; spelling candidates already supplied: {', '.join(supplied_ids)}" if supplied_ids else ""
            lines.append(f"{ids[ROOT / item['file']]} imports {item['import']!r} -> EXACT IMPORT UNRESOLVED{note}; do not assume compiler resolution")
        else:
            lines.append(f"{ids[ROOT / item['file']]} imports {item['import']!r} -> IMPORT UNRESOLVED; do not invent implementation")
    lines.append("END IMPORT RESOLUTION")
    mapping = []
    for path in ordered:
        raw = path.read_bytes()
        content = raw.decode("utf-8")
        lines.append(f"BEGIN SOURCE {ids[path]}")
        lines.extend(f"{number:05d} | {line}" for number, line in enumerate(content.splitlines(), 1))
        lines.append(f"END SOURCE {ids[path]}")
        qualified_role = qualified_roles.get(path)
        mapping.append({"neutral_file": ids[path], "source_path": str(path.relative_to(ROOT)),
                        "sha256": digest(raw), "bytes": len(raw), "line_count": len(content.splitlines()),
                        "role": "production" if path in primary else ("imported_test_support" if path in qualified_exclusions or any(path.is_relative_to(package) for package in test_support) else ("imported_nonproduction_support" if nonproduction_directories(path) else "imported_dependency")),
                        **({"qualified_source_role": qualified_role["role"],
                            "source_role_decision": "retained_real_import_support" if path in qualified_exclusions else "retained_qualified_deployment_candidate"}
                           if qualified_role else {})})
    prompt = "\n".join(lines) + "\n"
    input_id = "input-" + digest(prompt.encode())[:20]
    configs = [config_records[path] for path in sorted(config_records)]
    configuration_sha256 = digest(json.dumps(configs, sort_keys=True).encode())
    supplied_manifest = [{**describe(path), "primary": path in primary} for path in valid]
    supplied_solidity_sha256 = digest(json.dumps(supplied_manifest, sort_keys=True).encode())
    snapshot_provenance = [{"path": str((root / "snapshot.provenance.json").relative_to(ROOT)),
                            "sha256": digest((root / "snapshot.provenance.json").read_bytes())}
                           for root in roots if (root / "snapshot.provenance.json").is_file()]
    builder_sha256 = digest(Path(__file__).read_bytes())
    origin_identity = {"source_root": str(source_root.relative_to(ROOT)),
                       "dependency_roots": [str(root.relative_to(ROOT)) for root in dependency_roots],
                       "builder_sha256": builder_sha256, "configuration_sha256": configuration_sha256,
                       "source_role_qualification_manifest": role_manifest,
                       "supplied_solidity_sha256": supplied_solidity_sha256,
                       "snapshot_provenance": snapshot_provenance}
    metadata = {
        "input_id": input_id, "source_root": str(source_root.relative_to(ROOT)),
        "construction_rule": "v7: Unchanged v6 whole-production-source rules, plus frozen, exact-path-and-SHA256 source-role qualification. Only independently evidenced test_support_only files with exclude_primary=true are import-only; deployment_candidate files remain primary candidates. Real production imports retain the complete qualified support file. No filename-prefix deletion, target/patch filtering or source-line slicing. Qualification manifest hash is part of origin identity.",
        "builder_version": "v7", **origin_identity,
        "source_role_decisions": [{**entry, "resolved_path": str(path.relative_to(ROOT)),
                                   "included": path in included, "primary": path in primary,
                                   "decision": ("retained_real_import_support" if path in included else "omitted_unimported_qualified_test_support") if path in qualified_exclusions else "retained_qualified_deployment_candidate"}
                                  for path, entry in sorted(qualified_roles.items()) if path in valid_set],
        "primary_excluded_external_test_packages": list(test_support.values()),
        "primary_excluded_nonproduction_directories": [str(path.relative_to(ROOT)) for path in sorted({directory for path in valid for directory in nonproduction_directories(path)})],
        "foundry_auto_remapping_enabled": auto_enabled,
        "scope_inventory": {"supplied_solidity_count": len(valid), "primary_count": len(primary),
                            "primary_excluded_directory_names": sorted(EXCLUDED),
                            "dependency_directory_names": sorted(DEPENDENCY_DIRS),
                            "top_level_dependency_package_names": ["lib", "libs"]},
        "configuration_files": configs, "configuration_errors": config_errors,
        "import_resolution": resolution_records,
        "remapping_configuration_policy": "Foundry configuration directory prefixes/targets get a trailing slash unless already slash-terminated or ending .sol; both supplied/effective declarations are recorded. Root declarations and explicit contexts precede inferred dependency contexts. Missing explicit targets never fall back. Missing inferred child targets are recorded before configured ancestors. With no configured matching remapping, auto-detection uses only physically supplied library source windows and refuses ambiguous same-context targets. remappings.txt overrides profile.default.remappings. External CLI/env/profiles are not inferred.",
        "source_files": mapping, "unresolved_imports": unresolved,
        "omitted_supplied_solidity": [{**describe(path), "reason": ("unimported_qualified_test_support_only" if path in qualified_exclusions else ("unimported_declared_external_test_support_package" if any(path.is_relative_to(package) for package in test_support) else ("unimported_nonproduction_directory" if nonproduction_directories(path) else "unimported_external_package_or_excluded_primary_directory_or_test_suffix"))),
                                       **({"qualified_source_role": qualified_roles[path]["role"], "source_role_qualification_sha256": role_manifest["sha256"]} if path in qualified_roles else {})}
                                      for path in valid if path not in included],
        "source_file_count": len(mapping), "prompt_chars": len(prompt), "prompt_sha256": digest(prompt.encode()),
        "maximum_prompt_chars": MAX_CHARS, "within_size_limit": len(prompt) <= MAX_CHARS,
        "static_imports_resolved": not unresolved and not config_errors,
        "limitations": ["Imports and transitive code availability are statically checked; deployment-specific external callees and semantic completeness still require case review.",
                        "This supplied-files resolver is not a compiler or an exact reconstruction of absent build CLI/env/profile settings; fallback namespace/package aliases and nested-config contextualization are recorded policies.",
                        "Casefold candidates are provenance hints only. They are never silently renamed or treated as resolved imports.",
                        "Foundry configuration normalization and automatic library discovery follow the recorded source-level policy; no exact historical Foundry binary, compiler success, or deployment equivalence is claimed.",
                        "No compiler or historical exploit execution is claimed.",
                        "The source itself can contain recognizable identifiers, comments or historical code; pretraining familiarity is not excluded."],
    }
    output_root = (output_root or RUN / "inputs").resolve()
    if not output_root.is_relative_to(RUN):
        raise ValueError("Input output must live inside the independent run directory")
    destination = output_root / input_id
    destination.mkdir(parents=True, exist_ok=True)
    origin_name = "origin-v7-" + digest(json.dumps(origin_identity, sort_keys=True).encode())[:20] + ".json"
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
    parser.add_argument("--output-root", type=Path, default=None)
    args = parser.parse_args()
    result = build(args.source_root, args.dependency_root, output_root=args.output_root)
    print(json.dumps({key: result[key] for key in ("input_id", "source_file_count", "prompt_chars", "within_size_limit", "unresolved_imports")}, indent=2))
