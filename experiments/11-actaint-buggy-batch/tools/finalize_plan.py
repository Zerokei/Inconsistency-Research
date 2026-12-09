"""Bind a frozen context index to verified installed compiler binaries."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from batch_runner import ACTAINT, EXPERIMENT, REPOSITORY, load_plan, sha256


def finalize(index_path, selection_path, output):
    if output.exists():
        raise FileExistsError("Use a new batch plan version")
    index = json.loads(index_path.read_text())
    selection = json.loads(selection_path.read_text())
    selections = {r["neutral_key"]: r for r in selection["results"]}
    artifact_plan = ACTAINT / "environment/compiler-download-plan.v2.json"
    artifacts = {r["version"]: r for r in json.loads(artifact_plan.read_text())["artifacts"]}
    entries = []
    for context in index["contexts"]:
        compiler = selections.pop(context["neutral_key"])
        if compiler.get("selected") is None or compiler.get("preferred_conflicts") or compiler.get("errors"):
            raise ValueError("Compiler remains unresolved or conflicts with verified evidence")
        if compiler["source_dir"] != context["source_dir"] or compiler["entrypoint"] != context["entrypoint"]:
            raise ValueError("Compiler selection is bound to a different source context")
        version = compiler["selected"]
        artifact = ACTAINT / ".runtime/solc-select/artifacts" / f"solc-{version}" / f"solc-{version}"
        binary_sha = sha256(artifact)
        if binary_sha != artifacts[version]["sha256"].removeprefix("0x") or binary_sha != compiler["compiler_artifact_sha256"]:
            raise ValueError("Installed binary differs from official compiler inventory")
        source_dir = REPOSITORY / context["source_dir"]
        entries.append({"sample_id": context["sample_id"], "root_id": context["neutral_key"],
                        "source_dir": source_dir.relative_to(EXPERIMENT).as_posix(),
                        "entrypoint": context["entrypoint"], "entrypoint_sha256": context["registered_sha256"],
                        "source_tree_sha256": context["source_tree_sha256"], "compiler_version": version,
                        "compiler_sha256": binary_sha, "remappings": context["remappings"],
                        "compiler_settings": context.get("compiler_settings", {})})
    if selections:
        raise ValueError("Extra compiler selections not bound to the context index")
    plan = {"schema_version": 1, "bundle_root": ".", "source_map": "prepared/20261030-v1/provenance/source-map.json",
            "context_index": {"path": str(index_path), "sha256": sha256(index_path)},
            "compiler_selection": {"path": str(selection_path), "sha256": sha256(selection_path)},
            "official_compiler_inventory": {"path": str(artifact_plan), "sha256": sha256(artifact_plan)},
            "entries": entries}
    output.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n")
    load_plan(output)
    return {"plan": str(output), "entries": len(entries), "sha256": sha256(output), "model_calls": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(finalize(args.index, args.selection, args.output)))
