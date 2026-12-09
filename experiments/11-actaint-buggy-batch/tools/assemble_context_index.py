"""Freeze verified import contexts for every predeclared registered source root.

This is a host-only assembly step. The index contains provenance; containers
receive only the source tree and the runner's minimal runtime manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import tomllib

from batch_runner import tree_sha256
from build_dependency_contexts import imports

BASE = Path(__file__).resolve().parents[1]
REPO = BASE.parents[1]


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def physical(value):
    path = Path(value)
    if path.is_absolute():
        resolved = path
    elif str(path).startswith("experiments/"):
        resolved = REPO / path
    else:
        resolved = BASE / path
    resolved = resolved.resolve(strict=True)
    if not resolved.is_relative_to(REPO):
        raise ValueError("Source context escapes repository")
    return resolved


def safe_relative(value):
    p = PurePosixPath(value)
    if p.is_absolute() or p.as_posix() != value or ".." in p.parts or "\\" in value:
        raise ValueError("Unsafe source path")
    return value


def foundry(path):
    """Use only explicit profile.default settings, not alternate CI profiles."""
    if not path.is_file():
        return {}, {}
    profile = tomllib.loads(path.read_text()).get("profile", {}).get("default", {})
    compiler = profile.get("solc_version", profile.get("solc"))
    pin = ({"candidate": compiler, "status": "repo-pinned-not-compiled",
            "basis": str(path.relative_to(REPO)) + " profile.default"} if compiler else {})
    settings = {}
    if "optimizer" in profile:
        settings["optimizer"] = {"enabled": profile["optimizer"]}
    if "optimizer_runs" in profile:
        settings.setdefault("optimizer", {})["runs"] = profile["optimizer_runs"]
    for aliases, new in [(("via_ir", "via-ir"), "viaIR"), (("evm_version", "evm-version"), "evmVersion")]:
        present = [profile[key] for key in aliases if key in profile]
        if len(set(present)) > 1:
            raise ValueError("Conflicting compiler setting aliases")
        if present:
            settings[new] = present[0]
    return pin, settings


def descriptors():
    result = {}

    def add(key, source, entry, files, remaps, compiler=None, settings=None, evidence=None):
        if key in result:
            raise ValueError("Duplicate registered source descriptor")
        result[key] = {"source": physical(source), "entrypoint": safe_relative(entry),
                       "files": files, "remappings": remaps, "compiler": compiler or {},
                       "compiler_settings": settings or {}, "evidence": evidence}

    report = "provenance/dependency-contexts-c4-a.json"
    repo_names = {"benddao-h7": "benddao", "decent-bridge-m2": "decent",
                  "gondi-m10": "gondi", "wildcat-h3": "wildcat", "mimo-h2": "mimo", "mimo-m6": "mimo"}
    for row in read(BASE / report)["contexts"]:
        if row["closure_missing"] or row["closure_conflicts"]:
            raise ValueError("Incomplete C4-A descriptor")
        key = Path(row["registered_source_path_host_only"]).relative_to(REPO).as_posix()
        pin, settings = foundry(BASE / ".runtime/dependencies/c4-a" / repo_names[row["case_id_host_only"]] / "foundry.toml")
        # A standalone flattened root is not byte-bound to the upstream source tree.
        if not row.get("upstream_commit"):
            pin, settings = {}, {}
        if not pin:
            pin = row["compiler"]
        remaps = [m["prefix"] + "=" + m["target"].removeprefix("src/") for m in row["remappings"]]
        add(key, row["source_dir"], row["entrypoint_relative_to_source_dir"], row["files"], remaps, pin, settings, report)

    report = "provenance/dependency-contexts-c4-b-base-v1.json"
    repo_names = {"centrifuge-m4": "centrifuge", "lybra-h3": "lybra", "malt-m5": "malt", "unlock-m8": "unlock", "yaxis-m13": "yaxis"}
    for row in read(BASE / report)["contexts"]:
        if not row["closure_complete"] or row["missing"]:
            raise ValueError("Incomplete C4-B base descriptor")
        case = row["registered_path"].split("/")[2]
        pin, settings = foundry(BASE / ".runtime/dependencies/c4-b" / repo_names[case] / "tree/foundry.toml")
        if not row.get("upstream_path"):
            pin, settings = {}, {}
        add(row["registered_path"], row["source_dir"], row["entrypoint"],
            [{"path": p, "sha256": h} for p, h in row["files_sha256"].items()], row["remappings"], pin, settings, report)

    report = "provenance/dependency-research-c4-b-libs.json"
    repo_names = {"lens-m3": "lens", "lens-m4": "lens", "maia-2023-05-h24": "maia-may", "maia-2023-09-h2": "maia-sep", "pooltogether-draw-h2": "pt-draw", "pooltogether-prize-m6": "pt-prize"}
    for row in read(BASE / report)["contexts"]:
        if not row["closure_complete"] or row["unresolved_imports"]:
            raise ValueError("Incomplete C4-B library descriptor")
        pin, settings = foundry(BASE / ".runtime/dependencies/c4-b" / repo_names[row["case_id"]] / "tree/foundry.toml")
        add(row["registered_path"], row["source_dir"], row["entrypoint"],
            [{"path": p, "sha256": d["sha256"]} for p, d in row["source_files"].items()],
            [m.strip() for m in row["remappings"].splitlines() if m.strip()], pin, settings, report)

    report = "provenance/dependency-research-verified.json"
    data = read(BASE / report)
    if data["paused"]:
        raise ValueError("Verified context recovery remains paused")
    for row in data["resolved"]:
        source = BASE / ".runtime/dependencies/verified" / row["context_id"] / "src"
        files = [{"path": physical(s["context_path"]).relative_to(source).as_posix(), "sha256": s["sha256"]} for s in row["sources"]]
        compiler = {"candidate": row["compiler_version"].split("+")[0], "status": "repo-pinned-not-compiled", "basis": report + " verified compiler metadata / exact source binding"}
        original_settings = row["compiler_settings"].get("settings", {})
        settings = {k: original_settings[k] for k in ("optimizer", "viaIR", "evmVersion") if k in original_settings}
        for match in row["registered_source_matches"]:
            entry = physical(match["source_context_path"]).relative_to(source).as_posix()
            add(match["registered_path"], source, entry, files, row["compiler_settings"].get("remappings", []), compiler, settings, report)
    return result


def assemble(output, index):
    if output.exists() or index.exists():
        raise FileExistsError("Use a new frozen context directory and index")
    source_map = read(BASE / "prepared/20261030-v1/provenance/source-map.json")
    restored = descriptors()
    rows = []
    for case in source_map["cases"]:
        alias = case["opaque_alias"]
        for registered in case["sources"]:
            key = registered["original_path"]
            root_id = "root-" + hashlib.sha256((alias + "/" + registered["relative_path"]).encode()).hexdigest()[:20]
            item = restored.pop(key, None)
            if item is None:
                source = BASE / "prepared/20261030-v1/inputs" / alias / "src"
                entry = registered["relative_path"]
                if imports((source / entry).read_text()):
                    raise ValueError("Actual imports remain without a verified context: " + key)
                item = {"source": source, "entrypoint": entry, "files": [{"path": entry, "sha256": registered["sha256"]}],
                        "remappings": [], "compiler": {}, "compiler_settings": {}, "evidence": "prepared neutral registered source; no effective imports"}
            if digest(item["source"] / item["entrypoint"]) != registered["sha256"]:
                raise ValueError("Restored root differs from registered protocol bytes")
            target = output / root_id / "src"
            target.mkdir(parents=True, exist_ok=False)
            for f in item["files"]:
                relative = safe_relative(f["path"])
                origin = item["source"] / relative
                if origin.is_symlink() or digest(origin) != f["sha256"]:
                    raise ValueError("Dependency hash mismatch / symlink")
                dest = target / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(origin, dest)
            rows.append({"neutral_key": root_id, "sample_id": alias, "registered_path_host_only": key,
                         "registered_sha256": registered["sha256"], "entrypoint": item["entrypoint"],
                         "source_dir": target.relative_to(REPO).as_posix(), "source_tree_sha256": tree_sha256(target),
                         "files": item["files"], "remappings": item["remappings"], "compiler": item["compiler"],
                         "compiler_settings": item["compiler_settings"], "dependency_evidence": item["evidence"],
                         "closure_status": "complete_by_import_resolution_only", "provisional_root_only": False})
    if restored:
        raise ValueError("Dependency descriptors not present in frozen selected source map")
    result = {"schema_version": 1, "dataset_manifest_sha256": source_map["dataset_manifest_sha256"], "contexts": rows,
              "summary": {"cases": len(source_map["cases"]), "roots": len(rows), "file_instances": sum(len(r["files"]) for r in rows), "registered_bytes_preserved": True, "model_calls": 0}}
    index.parent.mkdir(parents=True, exist_ok=True)
    index.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return result["summary"]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--index", type=Path, required=True)
    args = p.parse_args()
    print(json.dumps(assemble(args.output.resolve(), args.index.resolve()), ensure_ascii=False))
