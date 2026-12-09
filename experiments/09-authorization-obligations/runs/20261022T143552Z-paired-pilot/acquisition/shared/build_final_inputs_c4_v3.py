"""Build C4 inputs from acquired source identities and downloaded dependency bindings.

No detector output is read; target text, reports and patch locations are not used
to construct the body. Eligibility remains the independent registry's decision.
"""
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import time

sys.dont_write_bytecode = True
RUN = Path(__file__).resolve().parents[2]
ROOT = RUN.parents[3]
SHARED = RUN / "acquisition/shared"
EXPECTED_BUILDER = "e93319f6a86f37b1b674b9ca2c5b3bdd02008f3ec9892308ba199ba7f8e9a670"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rel(path):
    return str(path.relative_to(ROOT))


def absolute(value):
    value = Path(value)
    if value.is_absolute():
        return value.resolve()
    if value.parts[0] == "experiments":
        return (ROOT / value).resolve()
    return (RUN / value).resolve()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder_path = RUN / "tools/build_input_v6.py"
if sha(builder_path) != EXPECTED_BUILDER:
    raise ValueError("Final v6 builder fingerprint changed; stop before constructing inputs")
builder = load("final_builder_v6", builder_path)
context_path = RUN / "tools/with_context_v2.py"
context_builder = load("context_builder_v2", context_path)
context_file = RUN / "protocol/contexts/legacy-evm.txt"
dependency_records = []
batch_manifests = []
for number in range(1, 5):
    manifest = SHARED / f"npm-batch-{number:03d}.json"
    batch_manifests.append({"path": rel(manifest), "sha256": sha(manifest)})
    for row in json.loads(manifest.read_text()):
        dependency_records.append({**row, "batch_manifest": rel(manifest)})

qualification_path = RUN / "evaluation/input-qualification.edge-cases.v1.json"
qualification = {row["case_id"]: row for row in json.loads(qualification_path.read_text())["cases"]}
cases = []
pair_manifests = []
for half in ("c4-m-z", "c4-a-l"):
    manifest = RUN / "acquisition" / half / "pairs.json"
    pair_manifests.append({"path": rel(manifest), "sha256": sha(manifest)})
    for case in json.loads(manifest.read_text())["pairs"]:
        if case["eligibility"] == "verified_pair":
            cases.append((case, rel(manifest)))
pool_manifest = RUN / "protocol/development-pilot.freeze.json"
pair_manifests.append({"path": rel(pool_manifest), "sha256": sha(pool_manifest)})
cases.extend((case, rel(pool_manifest)) for case in json.loads(pool_manifest.read_text())["cases"]
             if case["case_id"] == "pooltogether-prize-m6")

previous_path = SHARED / "final-inputs-c4.v2.json"
previous = json.loads(previous_path.read_text())
previous_sources = {(case["case_id"], version): source for case in previous["cases"] for version, source in case["sources"].items()}
materialization_manifests = [{"path": rel(path), "sha256": sha(path)} for path in sorted(SHARED.glob("submodule-batch-*.json"))]
output = {"schema_version": "final-inputs-c4.v3", "status": "building",
          "started_at": datetime.now(timezone.utc).isoformat(), "builder_path": rel(builder_path),
          "builder_sha256": EXPECTED_BUILDER, "context_builder_path": rel(context_path),
          "context_builder_sha256": sha(context_path), "pair_manifests": pair_manifests,
          "dependency_binding_manifests": batch_manifests,
          "materialized_submodule_manifests": materialization_manifests,
          "previous_input_manifest": {"path": rel(previous_path), "sha256": sha(previous_path)},
          "qualification_reference": {"path": rel(qualification_path), "sha256": sha(qualification_path)},
          "construction_policy": "V6 whole-production-source policy: declared external test packages and case-insensitive attacker/attackers/attack/exploit/exploits/poc/pocs directories are import-only, alongside existing test exclusions. Real production imports include complete support files. Supplied-tree Foundry normalization/automatic aliases preserve provenance. Npm bindings remain exact-source-root only; no target/patch filtering or truncation. Olas buggy uses prequalified tokenomics root; Stader all three revisions use identical historical EVM context.",
          "no_detector_calls": True, "no_detector_output_access": True,
          "cases": [], "unique_versions": []}
progress_path = SHARED / "final-inputs-c4.v3.progress.json"
final_path = SHARED / "final-inputs-c4.v3.json"
if final_path.exists():
    raise ValueError("Final input manifest already exists; preserve it and create a new version")
cache = {}


def save_progress():
    progress_path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")


def construct(case, version, source):
    original_root = absolute(source["source_root"])
    qualified_root = original_root / "tokenomics" if case["case_id"] == "olas-h2" and version == "buggy" else original_root
    bindings = [row for row in dependency_records if row["status"] == "downloaded" and absolute(row["source_root"]) == original_root]
    roots = list(dict.fromkeys(absolute(row["dependency_root"]) for row in bindings))
    use_context = case["family"] == "stader"
    key = json.dumps({"qualified_root": str(qualified_root), "dependency_roots": list(map(str, roots)), "legacy_context": use_context}, sort_keys=True)
    if key in cache:
        return dict(cache[key])
    row = {"source_root": rel(original_root), "qualified_source_root": rel(qualified_root),
           "revision": source.get("revision"), "source_provenance": source.get("source_provenance"),
           "dependency_roots": [rel(root) for root in roots],
           "dependency_bindings": bindings, "legacy_evm_context": use_context}
    try:
        if case["case_id"] == "lens-m3":
            # Root is materializing these five already pinned source packages.
            # Wait for complete per-package provenance instead of racing writes.
            deadline = time.monotonic() + 90
            required = [qualified_root / "lib/seadrop/lib" / name / "snapshot.provenance.json"
                        for name in ("openzeppelin-contracts", "openzeppelin-contracts-upgradeable", "operator-filter-registry", "ERC721A", "utility-contracts")]
            while not all(path.is_file() for path in required):
                if time.monotonic() >= deadline:
                    raise ValueError("Lens pinned nested source materialization not yet complete; preserve previous manifests and retry in a new version")
                print(json.dumps({"waiting_for_complete_lens_packages": [rel(path.parent) for path in required if not path.is_file()]}), flush=True)
                time.sleep(5)
        metadata = builder.build(qualified_root, roots)
        row["base_input_id"] = metadata["input_id"]
        row["base_origin_manifest"] = metadata["origin_manifest"]
        if use_context:
            metadata = context_builder.add_context(metadata["input_id"], context_file, ROOT / metadata["origin_manifest"])
        identifier = metadata["input_id"]
        origin = ROOT / metadata["origin_manifest"]
        body = RUN / "inputs" / identifier / "source.txt"
        if sha(body) != metadata["prompt_sha256"]:
            raise ValueError("Written input body fingerprint differs from builder return")
        row.update({"input_id": identifier, "prompt_sha256": metadata["prompt_sha256"],
                    "prompt_chars": metadata["prompt_chars"], "source_file_count": metadata["source_file_count"],
                    "origin_manifest": metadata["origin_manifest"], "origin_sha256": sha(origin),
                    "source_path": rel(body), "mapping_path": rel(body.parent / "mapping.json"),
                    "within_size_limit": metadata["within_size_limit"],
                    "static_imports_resolved": metadata["static_imports_resolved"],
                    "unresolved_import_count": len(metadata["unresolved_imports"]),
                    "unresolved_imports": metadata["unresolved_imports"],
                    "configuration_errors": metadata.get("configuration_errors", []),
                    "primary_excluded_external_test_packages": metadata.get("primary_excluded_external_test_packages", []),
                    "primary_excluded_nonproduction_directories": metadata.get("primary_excluded_nonproduction_directories", []),
                    "omitted_scenario_source_files": [item for item in metadata.get("omitted_supplied_solidity", []) if any(part.lower() in builder.SCENARIO_DIRS for part in Path(item["path"]).parts)],
                    "foundry_auto_resolution_count": sum(item.get("method") == "foundry_auto_supplied_library" for item in metadata.get("import_resolution", [])),
                    "inferred_dependency_fallbacks": [item for item in metadata.get("import_resolution", []) if item.get("unavailable_inferred_remappings")],
                    "context_path": metadata.get("context_path"), "context_sha256": metadata.get("context_sha256"),
                    "context_parent_origin_manifest": metadata.get("parent_origin_manifest"),
                    "context_parent_origin_sha256": metadata.get("parent_origin_sha256"),
                    "input_status": "excluded_size_limit" if not metadata["within_size_limit"] else (
                        "built_with_unresolved_imports" if metadata["unresolved_imports"] else "built"),
                    "diagnostic_note": "No compiler or EVM execution; exact spelling mismatches remain unresolved even when complete candidate source bodies are supplied."})
        if not metadata["within_size_limit"]:
            row["exclusion_reason"] = "Complete neutral input exceeds the predeclared 1,500,000-character limit; stored in full and not truncated."
    except Exception as exc:
        row.update(input_status="build_failed", error_type=type(exc).__name__, error=str(exc))
    cache[key] = dict(row)
    output["unique_versions"].append(row)
    print(json.dumps({"qualified_root": rel(qualified_root), "status": row["input_status"],
                      "input_id": row.get("input_id"), "chars": row.get("prompt_chars"),
                      "unresolved": row.get("unresolved_import_count"), "error": row.get("error")}), flush=True)
    return row


for case, manifest in cases:
    decision = qualification.get(case["case_id"], {})
    item = {"case_id": case["case_id"], "project": case["project"], "audit": case["audit"],
            "family": case["family"], "split": case["split"], "source_pair_manifest": manifest,
            "acquisition_eligibility": case["eligibility"],
            "qualification_decision": decision.get("decision"),
            "qualification_scope_status": decision.get("scope_status"),
            "primary_positive_eligible": decision.get("primary_positive_eligible"), "sources": {}}
    output["cases"].append(item)
    for version, source in case["sources"].items():
        if source:
            item["sources"][version] = construct(case, version, source)
            old = previous_sources.get((case["case_id"], version), {})
            current = item["sources"][version]
            current["comparison_to_v2"] = {"previous_input_id": old.get("input_id"),
                "previous_prompt_sha256": old.get("prompt_sha256"),
                "body_identical": bool(current.get("prompt_sha256")) and current.get("prompt_sha256") == old.get("prompt_sha256"),
                "previous_source_file_count": old.get("source_file_count"),
                "previous_prompt_chars": old.get("prompt_chars"),
                "previous_unresolved_import_count": old.get("unresolved_import_count")}
            save_progress()

counts = {}
for row in output["unique_versions"]:
    counts[row["input_status"]] = counts.get(row["input_status"], 0) + 1
output.update(status="complete", completed_at=datetime.now(timezone.utc).isoformat(),
              summary={"case_count": len(output["cases"]), "source_version_records": sum(len(case["sources"]) for case in output["cases"]),
                       "unique_source_versions": len(cache), "unique_neutral_input_ids": len({row.get("input_id") for row in cache.values() if row.get("input_id")}),
                       "unique_version_statuses": counts})
output["summary"]["source_records_with_identical_v2_body"] = sum(source["comparison_to_v2"]["body_identical"] for case in output["cases"] for source in case["sources"].values())
output["materialized_submodule_manifests"] = [{"path": rel(path), "sha256": sha(path)} for path in sorted(SHARED.glob("submodule-batch-*.json"))]
with final_path.open("x") as handle:
    handle.write(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
save_progress()
print(json.dumps({"manifest": rel(final_path), **output["summary"]}), flush=True)
