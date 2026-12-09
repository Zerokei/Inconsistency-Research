"""Freeze pending Code4rena contest paths and sources before Scanner runs."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha1
import io
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
EXPERIMENT = HERE.parent
INTAKE = EXPERIMENT.parent / "282-scanner-source-intake"
FROZEN_PENDING = EXPERIMENT.parent / "281-scanner-source-readiness" / "pending-r405.json.gz"
UNION_SCOPE = "https://code4rena.com/reports/2021-10-union#scope"
SOLIDITY = re.compile(r"(?m)^\s*(?:\|\s*)?(?:-\s*)?\[?((?:[\w.-]+/)*[\w.-]+\.sol)(?=\s|\]|$)")
CONFIG_NAMES = ("foundry.toml", "hardhat.config.ts", "hardhat.config.js", "hardhat.config.cjs",
                "remappings.txt", ".gitmodules", "package.json", "package-lock.json",
                "pnpm-lock.yaml", "yarn.lock", "bun.lock")
sys.path.insert(0, str(INTAKE))
from c4 import Archive, key, sha  # noqa: E402
from scanner.source import auxiliary_source, load_audit_scope, read_project  # noqa: E402


def read_json(path):
    return json.loads(path.read_text())


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    temp.replace(path)


def relative(path):
    return path.relative_to(EXPERIMENT).as_posix()


def registry_groups():
    with gzip.open(FROZEN_PENDING, "rt") as stream:
        pending = json.load(stream)
    expected = {case["case_id"] for case in pending["cases"] if any(
        source_id.startswith("c4/") for finding in case["findings"] for source_id in finding["source_ids"]
    )}
    groups = defaultdict(set)
    source_roles = read_json(INTAKE / "c4-result.json")
    if source_roles.keys() != expected:
        raise ValueError("Experiment 282 revision inventory disagrees with the pending manifest")
    for case, declarations in source_roles.items():
        for declaration in declarations:
            groups[declaration["pin"]].add("pending_review/" + case)
    olas_pins = [pin for pin in groups if pin.startswith("valory-xyz/autonolas-")]
    olas_cases = set().union(*(groups[pin] for pin in olas_pins))
    for pin in olas_pins:
        groups[pin] = olas_cases
    return groups


def blob_record(tree, path, raw):
    return {
        "pin": tree.pin,
        "blob": tree.object(path),
        "sha256": sha(raw),
        "url": f"https://github.com/{tree.repo}/blob/{tree.commit}/{path}",
    }


def readme_scope(tree):
    lines = tree.read("README.md").decode().splitlines()
    start = lines.index("# Scope")
    end = lines.index("## Out of scope", start)
    return SOLIDITY.findall("\n".join(lines[start:end])), [start + 1, end]


def olas_scope(tree, slug):
    raw_path = HERE / "scope-evidence/olas-contest-README.md"
    raw = raw_path.read_bytes()
    expected_blob = read_json(HERE / "scope-evidence/olas-contest.json")["blob"]
    if sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() != expected_blob:
        raise ValueError("Olas README does not match the contest Git blob")
    lines = raw.decode().splitlines()
    start, end = lines.index("### Files in scope"), lines.index("### Files out of scope")
    full_paths = SOLIDITY.findall("\n".join(lines[start:end]))
    if len(set(full_paths)) != 40:
        raise ValueError("Olas contest scope must contain 40 distinct files")
    prefix = slug + "/"
    paths = [p.removeprefix(prefix) for p in full_paths if p.startswith(prefix)]
    evidence = read_json(HERE / "scope-evidence/olas-contest.json")
    if evidence["project_pins"][slug] != tree.pin:
        raise ValueError(f"Contest revision mismatch for {slug}")
    return paths, raw, {**evidence, "sha256": sha(raw), "lines": [start + 1, end]}


def declared_scope(tree):
    slug = tree.repo.rsplit("/", 1)[1]
    if tree.regular("scope.txt"):
        raw = tree.read("scope.txt")
        entries = [line.strip().removeprefix("./") for line in raw.decode("utf-8-sig").splitlines()
                   if line.strip() and not line.lstrip().startswith("#")]
        return entries, raw, blob_record(tree, "scope.txt", raw)
    if slug == "2021-10-union":
        raw = tree.read("README.md")
        paths = [name for name in tree.entries if name.startswith("contracts/") and name.endswith(".sol")
                 and not auxiliary_source(PurePosixPath(name))]
        proof = {
            **blob_record(tree, "README.md", raw),
            "official_scope": UNION_SCOPE,
            "basis": "The report scope identifies the contest repository. Use all production Solidity under contracts/.",
            "auxiliary_paths": [name for name in tree.entries if name.endswith(".sol") and
                                auxiliary_source(PurePosixPath(name))],
        }
        return paths, raw, proof
    if slug == "2023-04-rubicon":
        raw = tree.read("README.md")
        paths, lines = readme_scope(tree)
        return paths, raw, {**blob_record(tree, "README.md", raw), "lines": lines}
    if slug.startswith("autonolas-"):
        return olas_scope(tree, slug)
    raise ValueError(f"{tree.pin} has no verified contest scope")


def compiler_wrapper(version):
    path = HERE / "solc" / f"{version}.cjs"
    path.parent.mkdir(exist_ok=True)
    path.write_text(
        f"module.exports = require('../../../282-scanner-source-intake/compiler.cjs').load({json.dumps(version)});\n"
    )
    return path


def snapshot(path, sources):
    with path.open("wb") as destination:
        with gzip.GzipFile(fileobj=destination, filename="", mode="wb", mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w|") as tar:
                for name, raw in sorted(sources.items()):
                    member = tarfile.TarInfo(name)
                    member.size = len(raw)
                    member.mode = 0o644
                    tar.addfile(member, io.BytesIO(raw))


def materialize(project, sources):
    for unit, raw in sources.items():
        path = project / unit
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)


def build_roots(archive, pin, rows):
    roots = defaultdict(list)
    partitions = archive.options.get(pin, {}).get("build_partitions", [])
    for row in rows:
        unit = row[1]
        partition = next((rule for rule in partitions if re.fullmatch(rule["path"], unit)), {})
        root = partition.get("root", archive.project_root(pin, unit))
        roots[(root, partition.get("id", ""))].append(row)
    return roots


def make_build(archive, pin, root, partition, rows, project_dir, cases):
    sources, targets, provenance, remappings, missing = archive.closure(pin, root, rows)
    options = archive.options.get(pin, {})
    settings, compiler, compiler_proof = archive.settings(pin, root)
    profile = options.get("build_profiles", {}).get(partition or root)
    if profile:
        settings = profile["settings"]
        compiler = profile["version"]
        raw, proof = archive.git_file(pin, profile["path"])
        compiler_proof = {**profile, **proof, "sha256": sha(raw)}
    info = {
        "build_root": root,
        "targets": sorted(targets),
        "configured_compiler": compiler,
        "compiler_profile": compiler_proof,
        "missing_imports": missing,
    }
    folder = project_dir
    project, scope, build = (folder / name for name in ("project", "scope.txt", "build.json"))
    folder.mkdir(parents=True, exist_ok=True)
    scope.write_text("\n".join(sorted(targets)) + "\n")
    configuration = {"remappings": remappings, "compiler_settings": settings}
    roles = {path: record for path, record in options.get("scope_roles", {}).items() if path in targets}
    if roles:
        configuration["dependency_only_sections"] = {
            path: [{key: value for key, value in record.items() if key != "basis"}]
            for path, record in roles.items()
        }
        info["scope_role_evidence"] = roles
    dump(build, configuration)
    info["scope_sha256"] = sha(scope.read_bytes())
    info["build_sha256"] = sha(build.read_bytes())
    info["sources"] = {unit: {**proof, "sha256": sha(sources[unit]),
                              "role": "production" if unit in targets else "dependency"}
                       for unit, proof in sorted(provenance.items())}
    snap = folder / "sources.tar.gz"
    snapshot(snap, sources)
    info["archive_sha256"] = sha(snap.read_bytes())
    materialize(project, sources)
    _, actual, compiler_settings, fingerprint = read_project(project, build, load_audit_scope(scope))
    actual_files = {s["path"]: s["sha256"] for s in actual}
    if actual_files != {name: sha(raw) for name, raw in sources.items()}:
        raise ValueError("Scanner's read-only closure differs from the archived closure")
    info["input_configuration_sha256"] = fingerprint
    check = check_compiler(actual, compiler_settings, compiler, sorted(targets), bool(missing))
    info["compiler_check"] = check
    if check.get("errors") or (not missing and set(check["production_compiled"]) != targets.keys()):
        return None, info
    module = compiler_wrapper(check["version"])
    job = {
        "id": folder.name,
        "cases": sorted(cases),
        "project": relative(project),
        "scope": relative(scope),
        "build": relative(build),
        "solc": relative(module),
        "scope_kind": "contest",
        "complete": True,
    }
    if missing:
        job["imports_complete"] = False
    return job, info


def check_compiler(sources, settings, compiler, targets, missing_imports):
    request = {
        "sources": sources,
        "settings": settings,
        "compiler": compiler,
        "production": targets,
        "compiler_identity_only": missing_imports,
    }
    result = subprocess.run(["node", str(HERE / "compile.cjs")], input=json.dumps(request),
                            text=True, check=True, capture_output=True)
    return json.loads(result.stdout)


def prepare_pin(archive, pin, cases):
    tree = archive.tree(pin)
    slug = tree.repo.rsplit("/", 1)[1]
    job_id = f"pending-c4-{slug}-{tree.commit[:12]}"
    evidence_path = HERE / "projects" / job_id
    evidence_path.mkdir(parents=True, exist_ok=True)
    report = {"pin": pin, "cases": sorted(cases), "builds": {}}
    try:
        entries, raw, evidence = declared_scope(tree)
        (evidence_path / "original-scope").write_bytes(raw)
        report["scope_evidence"] = evidence
        report["original_paths"] = entries
        if len(set(entries)) != len(entries):
            raise ValueError("Duplicate original scope entries")
        rows = []
        report["excluded_non_solidity"] = []
        report["auxiliary_in_audit_scope"] = []
        for unit in entries:
            if key(unit) != unit or not archive.git_file(pin, unit):
                raise ValueError(f"Original scope path unavailable at the registered revision: {unit}")
            if not unit.endswith(".sol"):
                report["excluded_non_solidity"].append(unit)
                continue
            if auxiliary_source(PurePosixPath(unit)):
                report["auxiliary_in_audit_scope"].append(unit)
            raw, provenance = archive.git_file(pin, unit)
            rows.append((pin, unit, unit, raw, {**provenance, "origin": provenance["url"]}))
        if not rows:
            raise ValueError("No Solidity paths in the contest scope")
        if report["auxiliary_in_audit_scope"]:
            raise ValueError("Contest lists auxiliary Solidity that requires explicit role handling: " +
                             ", ".join(report["auxiliary_in_audit_scope"]))
        roots = build_roots(archive, pin, rows)
        jobs = []
        gaps = []
        for index, ((root, partition), items) in enumerate(sorted(roots.items()), 1):
            folder = evidence_path if len(roots) == 1 else evidence_path / f"{job_id}-part-{index}"
            checked, info = make_build(archive, pin, root, partition, items, folder, cases)
            info["build_metadata"] = {}
            for name in CONFIG_NAMES:
                path = posixpath.join(root, name)
                if found := archive.git_file(pin, path):
                    data, proof = found
                    info["build_metadata"][path] = {**proof, "sha256": sha(data)}
                    stored = evidence_path / "build-source" / path
                    stored.parent.mkdir(parents=True, exist_ok=True)
                    stored.write_bytes(data)
            report["builds"][partition or root] = info
            if checked:
                proof_url = evidence.get("official_scope", evidence["url"])
                checked["basis"] = f"{proof_url}; source {pin}; evidence {relative(evidence_path / 'evidence.json')}"
                jobs.append(checked)
            if not checked or not checked.get("imports_complete", True):
                diagnostic = info.get("compiler_check", {}).get("errors", ())
                missing = sorted({m["import"] for m in info["missing_imports"]})
                gaps.append(f"{partition or root or '.'}: " + (
                    f"历史导入未闭合 ({len(missing)}): {', '.join(missing[:5])}" if missing else
                    f"历史编译验收未通过: {str(diagnostic[0])[:300] if diagnostic else 'production AST incomplete'}"
                ))
        if gaps:
            return jobs, f"{job_id}: " + " / ".join(gaps)
        return jobs, None
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        return [], f"{job_id}: {error}"
    finally:
        dump(evidence_path / "evidence.json", report)


def export(args):
    groups = registry_groups()
    options = read_json(INTAKE / "c4/resolution.json")
    extra = HERE / "resolution.json"
    if extra.exists():
        for pin, mapping in read_json(extra).items():
            options.setdefault(pin, {}).update(mapping)
    for pin, roles in read_json(HERE / "scope-roles.json").items():
        options.setdefault(pin, {})["scope_roles"] = roles
    archive = Archive(args.git, args.npm, options)
    index_path = HERE / "index.json"
    try:
        checks = {}
        if args.match and index_path.exists():
            checks = read_json(HERE / "versions.json")
        for pin, cases in groups.items():
            if args.match and not any(part in pin for part in args.match):
                continue
            jobs, gap = prepare_pin(archive, pin, cases)
            checks[pin] = {"jobs": jobs, "gap": gap, "cases": sorted(cases)}
            print(pin, len(cases), gap or f"{len(jobs)} build(s) ready", flush=True)
            gaps = defaultdict(list)
            for check in checks.values():
                if check["gap"]:
                    for case in check["cases"]:
                        gaps[case].append(check["gap"])
            all_jobs = [job for c in checks.values() for job in c["jobs"]]
            dump(HERE / "versions.json", checks)
            dump(index_path, {"jobs": all_jobs, "gaps": {case: " | ".join(items) for case, items in gaps.items()}})
        dump(HERE / "missing-dependencies.json", {"git": sorted(archive.want_git), "npm": [
            {"name": p.name, "version": p.version, "integrity": p.integrity}
            for p in sorted(archive.want_npm, key=lambda value: (value.key, value.integrity or ""))
        ]})
        print(Counter("gap" if row["gap"] else "ready" for row in checks.values()))
    finally:
        archive.close()


def verify(restore=False):
    index = read_json(HERE / "index.json")
    all_cases = set().union(*registry_groups().values())
    jobs = index["jobs"]
    registered = set(index["gaps"]).union(*(set(job["cases"]) for job in jobs))
    if registered != all_cases:
        raise ValueError(f"Unaccounted Code4rena cases: {sorted(all_cases - registered)}")
    versions = read_json(HERE / "versions.json")
    if set(versions) != registry_groups().keys():
        raise ValueError("Contest versions disagree with the pending registry")
    if len({job["id"] for job in jobs}) != len(jobs):
        raise ValueError("Repeated build identifier")
    project_scopes = {}
    for job in jobs:
        project = EXPERIMENT / job["project"]
        folder = project.parent
        evidence = folder / "evidence.json"
        if not evidence.is_file():
            evidence = folder.parent / "evidence.json"
        provenance = read_json(evidence)
        project_scopes[evidence] = provenance
        source_scope = evidence.parent / "original-scope"
        if sha(source_scope.read_bytes()) != provenance["scope_evidence"]["sha256"]:
            raise ValueError(f"Changed original contest scope: {job['id']}")
        scope = EXPERIMENT / job["scope"]
        build = EXPERIMENT / job["build"]
        scope_digest, build_digest = sha(scope.read_bytes()), sha(build.read_bytes())
        record = next(record for record in provenance["builds"].values() if
                      record.get("scope_sha256") == scope_digest and record.get("build_sha256") == build_digest)
        archived = folder / "sources.tar.gz"
        if sha(archived.read_bytes()) != record["archive_sha256"]:
            raise ValueError(f"Changed source archive: {job['id']}")
        with tarfile.open(archived) as tar:
            if set(tar.getnames()) != record["sources"].keys():
                raise ValueError(f"Sources disagree with archive: {job['id']}")
            for member in tar.getmembers():
                if not member.isfile() or key(member.name) != member.name:
                    raise ValueError(f"Invalid archive member: {member.name}")
                raw = tar.extractfile(member).read()
                if sha(raw) != record["sources"][member.name]["sha256"]:
                    raise ValueError(f"Changed archival source: {member.name}")
                if restore and not (project / member.name).is_file():
                    materialize(project, {member.name: raw})
                if sha((project / member.name).read_bytes()) != sha(raw):
                    raise ValueError(f"Changed project source: {member.name}")
        _, actual, _, config_hash = read_project(project, build, load_audit_scope(scope))
        if config_hash != record["input_configuration_sha256"]:
            raise ValueError(f"Changed input configuration: {job['id']}")
        if {row["path"]: row["sha256"] for row in actual} != {
            unit: row["sha256"] for unit, row in record["sources"].items()
        }:
            raise ValueError(f"Current closure disagrees with archived sources: {job['id']}")
        if {row["path"] for row in actual if row["role"] == "production"} != set(record["targets"]):
            raise ValueError(f"Target paths disagree with the compiled scope: {job['id']}")
    for provenance in project_scopes.values():
        declared = {path for path in provenance["original_paths"] if path.endswith(".sol")}
        targets = [path for record in provenance["builds"].values() for path in record["targets"]]
        if set(targets) != declared or len(targets) != len(declared):
            raise ValueError(f"Incomplete or overlapping Solidity scope: {provenance['pin']}")
    print(f"{len(all_cases)} cases, {len(jobs)} builds, {len(index['gaps'])} cases with gaps")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["build", "verify", "restore"])
    parser.add_argument("--git", type=Path, default=Path("/tmp/exp282-c4-git"))
    parser.add_argument("--npm", type=Path, default=Path("/tmp/exp282-c4-npm"))
    parser.add_argument("--match", action="append")
    args = parser.parse_args()
    if args.command == "build":
        export(args)
    else:
        verify(restore=args.command == "restore")
