"""Recover historical Code4rena Solidity audit scopes and their pinned imports."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
EXPERIMENT = HERE.parent
ROOT = EXPERIMENT.parents[1]
PRIOR = ROOT / "experiments/282-scanner-source-intake"
sys.path.insert(0, str(PRIOR))
from c4 import Archive, Tree
from scanner.source import auxiliary_source, imports

GIT_CACHES = (Path("/tmp/exp284-formal-c4-git"), Path("/tmp/exp282-c4-git"))
TARS = Path("/tmp/exp284-formal-c4-tars")
NPM = Path("/tmp/exp282-c4-npm")
OLD_RUNTIME = ROOT / "experiments/17-generic-expansion-validation/environment"
SOLC_RELEASES = ROOT / "misc/.cache/scanner-source-intake/solc"
VERSION = re.compile(r"\d+\.\d+\.\d+")
REGISTRY = ROOT / "datasets/manifest.json"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def write_json(path, data):
    raw = (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    write_atomic(path, raw)


def write_atomic(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_bytes(raw)
    temp.replace(path)


class PinnedTree(Tree):
    """Read the official commit archive when a shallow Git object fetch is unavailable."""

    def __init__(self, pin):
        repo, commit = pin.split("@")
        candidates = [
            directory for cache in GIT_CACHES
            for organization in (cache / repo.split("/")[0], *cache.glob("*"))
            if organization.name.casefold() == repo.split("/")[0].casefold()
            for directory in (organization / (repo.split("/")[1] + "@" + commit), *organization.glob("*@" + commit))
            if (directory / "FETCH_HEAD").is_file()
            and directory.name.casefold() == (repo.split("/")[1] + "@" + commit).casefold()
            and (directory / "FETCH_HEAD").read_text().split()[:1] == [commit]
        ]
        super().__init__(GIT_CACHES[0], pin)
        self.directory = candidates[0] if candidates else self.directory
        self.tar_path = TARS / (pin + ".tar.gz")
        self.from_archive = not candidates and self.tar_path.is_file()
        if self.from_archive:
            self.tar = tarfile.open(self.tar_path)
            self.members = {
                item.name.partition("/")[2]: item
                for item in self.tar.getmembers()
                if item.isreg() and "/" in item.name
            }
            self.entries = {path: ("100644", "") for path in self.members}
            gitlinks = self.tar_path.with_name(self.tar_path.name.removesuffix(".tar.gz") + ".gitlinks.json")
            if gitlinks.is_file():
                self.entries.update({path: ("160000", oid) for path, oid in json.loads(gitlinks.read_text()).items()})

    def read(self, path):
        if not self.from_archive:
            return super().read(path)
        return self.tar.extractfile(self.members[path]).read()

    def object(self, path):
        if not self.from_archive or self.entries[path][0] == "160000":
            return super().object(path)
        raw = self.read(path)
        return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()

    def close(self):
        super().close()
        if self.from_archive:
            self.tar.close()


class HistoricalArchive(Archive):
    def tree(self, pin):
        if pin not in self.trees:
            self.trees[pin] = PinnedTree(pin)
        return self.trees[pin]

    def settings(self, pin, root):
        settings, version, proof = super().settings(pin, root)
        if version:
            return settings, version, proof
        tree = self.tree(pin)
        candidates = []
        for folder in dict.fromkeys((root, "")):
            for name in ("hardhat.config.js", "hardhat.config.ts", "hardhat.config.cjs", "truffle-config.js"):
                path = posixpath.join(folder, name)
                if not tree.regular(path):
                    continue
                text = tree.read(path).decode()
                versions = sorted(set(re.findall(
                    r"""(?:version|solidity)\s*:\s*["'](\d+\.\d+\.\d+)["']""", text)))
                if len(versions) == 1:
                    candidates.append((versions[0], {"path": path, "blob": tree.object(path)}))
        return (settings, *candidates[0]) if candidates else (settings, None, proof)


def paths_for(tree, spec):
    if "paths" in spec:
        source, paths = spec.get("source", "README.md"), spec["paths"]
    else:
        source = spec.get("source", "scope.txt")
        if not tree.regular(source):
            return source, [], [], []
        lines = tree.read(source).decode("utf-8-sig").splitlines()
        paths = [line.strip().strip("`").removeprefix("./") for line in lines
                 if line.strip() and not line.lstrip().startswith("#")]
    clean = []
    omitted = []
    missing = []
    for path in paths:
        path = posixpath.normpath(path.removeprefix("./"))
        if path.endswith((".rs", ".vy", ".go", ".ts", ".fc")):
            omitted.append(path)
            continue
        path_id = PurePosixPath(path)
        if path_id.is_absolute() or ".." in path_id.parts:
            raise ValueError(f"invalid scope path {path}")
        if path.endswith(".sol"):
            if auxiliary_source(path_id):
                omitted.append(path)
                continue
            clean.append(path)
        else:
            expanded = [p for p in tree.entries if p.startswith(path.rstrip("/") + "/")
                        and p.endswith(".sol") and tree.regular(p)]
            if not expanded:
                missing.append(path)
            for member in expanded:
                if auxiliary_source(PurePosixPath(member)) or any(
                    member == excluded.rstrip("/") or member.startswith(excluded.rstrip("/") + "/")
                    for excluded in spec.get("exclude", [])
                ):
                    omitted.append(member)
                else:
                    clean.append(member)
    return source, sorted(set(clean)), sorted(set(omitted)), missing


def closure(archive, pin, tree, roots, spec, project_sources):
    sources = dict(project_sources)
    queue = [(path, archive.project_root(pin, path)) for path in roots if path in sources]
    settings_map = {}
    missing = []
    visited = set()
    while queue:
        unit, build_root = queue.pop()
        if unit in visited:
            continue
        visited.add(unit)
        raw, _ = sources[unit]
        for original, request in imports(unit, raw.decode(), []):
            if request == "hardhat/console.sol" and spec.get("hardhat_console_root"):
                choices = [spec["hardhat_console_root"], request]
            else:
                choices = archive.resolution(pin, build_root, request)
            for path in choices:
                found = sources.get(path) or archive.find_file(pin, build_root, path, {})
                if found:
                    if request != path:
                        earlier = settings_map.setdefault(request, path)
                        if earlier != path:
                            missing.append({"importer": unit, "name": original, "conflicts": [earlier, path]})
                            break
                    sources[path] = found
                    queue.append((path, build_root))
                    break
            else:
                missing.append({"importer": unit, "name": original, "candidates": choices})
    return sources, [f"{a}={b}" for a,b in sorted(settings_map.items())], sorted(missing,key=lambda r:(r["importer"],r["name"]))


def solc_path(version, release_map):
    if version == "0.8.1":
        return OLD_RUNTIME / "solcjs-exact/0.8.1"
    if version == "0.8.25":
        return ROOT / "Scanner/node_modules/solc"
    for env in (OLD_RUNTIME, *[ROOT / "experiments" / name / "environment"
                              for name in ("16-gt-evidence-sufficiency-audit", "15-authorization-path-representation-v2")]):
        p = env / "solcjs/node_modules" / ("solc-" + version.replace(".", "-"))
        if p.exists():
            return p
    release = release_map.get(version)
    if release:
        binary = SOLC_RELEASES / release["path"]
        if binary.is_file() and digest(binary.read_bytes()) == release["sha256"].removeprefix("0x"):
            adapter = HERE / "compiler-modules" / (version + ".cjs")
            write_atomic(adapter, (
                "const wrap = require(" + json.dumps(str(ROOT / "Scanner/node_modules/solc/wrapper")) + ");\n"
                "module.exports = wrap(require(" + json.dumps(str(binary)) + "));\n").encode())
            return adapter
    return None


def compiler_choice(sources, version, override, release_map):
    if override:
        return override, solc_path(override, release_map)
    ranges = []
    for raw, _ in sources.values():
        code = re.sub(rb"/\*[\s\S]*?\*/|//[^\n]*", b" ", raw)
        ranges.extend(x.decode("ascii") for x in re.findall(rb"\bpragma\s+solidity\s+([^;]+);", code))
    process = subprocess.run(
        ["node", "-e", """const semver=require(process.argv[1]);const [ranges,version]=JSON.parse(process.argv[2]);
        const versions=version?[version,'0.8.25']:['0.8.25'];
        for (const [minor,lastPatch] of [[8,30],[7,6],[6,12],[5,17],[4,26]])
          for(let patch=lastPatch;patch>=0;patch--) versions.push('0.'+minor+'.'+patch);
        console.log(JSON.stringify(versions.filter(v => ranges.every(r=>semver.satisfies(v,r)))));""",
         str(ROOT / "Scanner/node_modules/semver"), json.dumps([ranges, version])], capture_output=True, check=True)
    versions = json.loads(process.stdout)
    for option in versions:
        if binary := solc_path(option, release_map):
            return option, binary
    return (versions[0], None) if versions else (None, None)


def scope_specs():
    return json.loads((HERE / "scope-specifications.json").read_text())


def prepare(spec, options, groups, release_map, runtime):
    pin = spec["pin"]
    archive = HistoricalArchive(GIT_CACHES[0], NPM, options)
    tree = archive.tree(pin)
    ids = sorted(case for obj in spec["audits"] for case in groups[obj])
    evidence_dir = HERE / "evidence" / spec["id"]
    out = runtime / spec["id"]
    scope_file = evidence_dir / "scope.solidity.txt"
    build_file = evidence_dir / "build.json"
    if not tree.entries:
        return None, dict.fromkeys(ids, f"历史提交尚无可用源码归档 ({pin})"), archive
    source, roots, omitted, unresolved = paths_for(tree, spec)
    if not roots:
        return None, dict.fromkeys(ids, f"尚未确认原审 Solidity 范围 ({pin}:{source})"), archive
    if spec.get("source_pin"):
        evidence_tree = archive.tree(spec["source_pin"])
    else:
        evidence_tree = tree
    if not evidence_tree.regular(source):
        return None, dict.fromkeys(ids, f"缺原审范围证据 ({evidence_tree.pin}:{source})"), archive
    origin = f"https://github.com/{evidence_tree.repo}/blob/{evidence_tree.commit}/{source}"
    proof_name = "original." + Path(source).name
    proof_raw = evidence_tree.read(source)
    write_atomic(evidence_dir / proof_name, proof_raw)
    source_proof = {"url": origin, "archive": proof_name, "sha256": digest(proof_raw),
                    "git_blob": evidence_tree.object(source)}
    missing_roots = []
    project_sources = {}
    for path in roots:
        build_root = archive.project_root(pin, path)
        if found := archive.find_file(pin, build_root, path, {}):
            project_sources[path] = found
        else:
            missing_roots.append(path)
    sources, remaps, missing_imports = closure(archive, pin, tree, roots, spec, project_sources)
    verified_roots = sorted(project_sources)
    if not verified_roots:
        write_json(evidence_dir / "unavailable.json", {
            "id": spec["id"], "audit_commit": pin, "cases": ids, "scope_source": source_proof,
            "unavailable_targets": sorted(missing_roots + unresolved),
            "gitlinks": sorted(archive.want_git), "reason": spec.get("unavailable"),
        })
        return None, dict.fromkeys(ids, spec.get("unavailable", f"范围已确认，所列历史生产源码尚未找齐 ({pin}:{source})")), archive
    compiler_settings, version, profile = archive.settings(pin, spec.get("root", ""))
    selected, solc = compiler_choice(sources, version, spec.get("solc"), release_map)
    adjustment = None
    evm = compiler_settings.get("evmVersion")
    supported = {"shanghai": (0, 8, 20, "paris"), "cancun": (0, 8, 24, "shanghai"),
                 "prague": (0, 8, 27, "cancun")}
    if selected and evm in supported:
        solc_number = tuple(map(int, selected.split(".")))
        closest = evm
        while closest in supported and solc_number < supported[closest][:3]:
            closest = supported[closest][3]
        if closest != evm:
            compiler_settings["evmVersion"] = closest
            adjustment = {"configured": evm, "used": closest, "reason": "historical pragma prevents a newer solc"}
    complete = not (missing_roots or unresolved or spec.get("partial"))
    for path, (raw, _) in sorted(sources.items()):
        write_atomic(out / path, raw)
    inputs = {path: {"sha256": digest(raw), "role": "production" if path in verified_roots else "dependency",
                     "provenance": proof} for path, (raw, proof) in sorted(sources.items())}
    mirror_name = spec.get("source_archive_evidence")
    mirror = None
    if mirror_name and (mirror_file := evidence_dir / mirror_name).is_file():
        mirror_bytes = mirror_file.read_bytes()
        mirror = {"archive": mirror_name, "sha256": digest(mirror_bytes)}
        recovered = json.loads(mirror_bytes)
        for path, unit in inputs.items():
            links = unit["provenance"].get("gitlinks", [])
            if not links or (recovery := recovered.get(links[0]["pin"])) is None:
                continue
            subpath = path.removeprefix(links[0]["gitlink"] + "/")
            file = recovery["files"].get(subpath)
            if not file or file["git_blob"] != unit["provenance"]["blob"] or file["sha256"] != unit["sha256"]:
                raise ValueError(f"{pin}: archive mirror fingerprint differs for {path}")
            unit["provenance"]["archived_revision"] = recovery["revision"]
            unit["provenance"]["archived_directory_git_sha1"] = recovery["directory_git_sha1"]
    equivalent = spec.get("equivalent_solidity_pin")
    if equivalent:
        comparison = archive.tree(equivalent)
        code = lambda repo: {path: repo.object(path) for path in repo.entries
                             if path.endswith(".sol") and repo.regular(path)}
        if code(comparison) != code(tree):
            raise ValueError(f"{pin}: Solidity bytes differ from stated equivalent {equivalent}")
    write_atomic(scope_file, ("\n".join(verified_roots) + "\n").encode())
    write_json(build_file, {"compiler_settings": compiler_settings, "remappings": remaps})
    write_json(evidence_dir / "provenance.json", {
        "id": spec["id"], "audit_commit": pin, "cases": ids, "scope_reason": spec["reason"],
        "scope_source": source_proof, "equivalent_solidity_pin": equivalent, "secondary_source_archive": mirror,
        "normalized_scope_sha256": digest(scope_file.read_bytes()),
        "build_config_sha256": digest(build_file.read_bytes()),
        "omitted_non_solidity_or_auxiliary": omitted, "unavailable_targets": sorted(missing_roots + unresolved),
        "omitted_targets": spec.get("omitted_targets", []),
        "missing_imports": missing_imports, "compiler": {"requested": version, "selected": selected, "profile": profile,
                                                        "historical_compiler_version_matched": bool(version and selected == version),
                                                        "evm_version_adjustment": adjustment},
        "scope_complete": complete, "sources": inputs,
    })
    contents = (json.dumps({name: raw.decode() for name, (raw, _) in sorted(sources.items())},
                           ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    write_atomic(evidence_dir / "sources.json.gz", gzip.compress(contents, mtime=0))
    job = {"id": "formal-c4-" + spec["id"], "cases": ids, "project": str(out),
           "scope": str(scope_file.relative_to(EXPERIMENT)), "build": str(build_file.relative_to(EXPERIMENT)),
           "evidence": str((evidence_dir / "provenance.json").relative_to(EXPERIMENT)),
           "basis": f"{origin} · {pin} · {spec['reason']}", "scope_kind": spec.get("scope_kind", "contest"),
           "complete": complete, "imports_complete": not (missing_imports or missing_roots),
           "production_files": len(verified_roots)}
    if supersedes := spec.get("supersedes"):
        job["supersedes"] = supersedes
    if solc:
        job["solc"] = str(solc)
    gaps = dict.fromkeys(ids, spec.get("partial", f"历史原审范围缺少 {len(missing_roots + unresolved)} 个目标")) if not complete else {}
    return job, gaps, archive


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--runtime", type=Path, default=Path("/tmp/exp284-formal-c4-projects"))
    args = ap.parse_args()
    metadata = json.loads(REGISTRY.read_bytes())
    groups = {}
    for case in metadata["cases"]:
        if case["dataset"] == "Code4rena" and case["directory"].startswith("datasets/test_cases/"):
            groups.setdefault(case["audit"].split("/", 1)[1], []).append(case["directory"].removeprefix("datasets/"))
    specs = scope_specs()
    releases = json.loads((PRIOR / "compilers.json").read_text())["releases"]
    options = json.loads((HERE / "resolution.json").read_text()) if (HERE / "resolution.json").exists() else {}
    gaps = {case: specs.get("gaps", {}).get(audit, "等待确认历史范围") for audit, cases in groups.items() for case in cases}
    jobs = {}
    prior = HERE / "index.json"
    if args.only and prior.exists():
        old = json.loads(prior.read_text())
        jobs = {j["id"]: j for j in old["jobs"]}
        gaps.update(old["gaps"])
        for j in jobs.values():
            if j["complete"]:
                for case in j["cases"]:
                    gaps.pop(case, None)
    wants = {"git": set(), "npm": {}}
    for spec in specs["jobs"]:
        if args.only and spec["id"] not in args.only:
            continue
        try:
            job, failures, archive = prepare(spec, options, groups, releases, args.runtime)
            wants["git"].update(archive.want_git)
            for package in archive.want_npm:
                wants["npm"][package.key] = {"name": package.name, "version": package.version, "integrity": package.integrity}
            archive.close()
            if job:
                if supersedes := job.get("supersedes"):
                    jobs.pop(supersedes, None)
                jobs[job["id"]] = job
                for case in job["cases"]:
                    gaps.pop(case, None)
            gaps.update(failures)
            print(spec["id"], job and (job["production_files"], job["complete"], job["imports_complete"], job.get("solc")),
                  next(iter(failures.values()), ""), flush=True)
        except (ValueError, KeyError, subprocess.SubprocessError) as e:
            failures = {case: str(e) for audit in spec["audits"] for case in groups[audit]}
            gaps.update(failures)
            print(spec["id"], str(e), flush=True)
    write_json(prior, {"jobs": sorted(jobs.values(), key=lambda row: row["id"]), "gaps": gaps,
                      "registry_version": metadata["registry_version"], "registry_sha256": digest(REGISTRY.read_bytes())})
    write_json(HERE / "wanted-gitlinks.json", sorted(wants["git"]))
    write_json(HERE / "wanted-npm.json", list(wants["npm"].values()))


if __name__ == "__main__":
    main()
