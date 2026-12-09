"""Offline immutable-origin and whole-source integrity verification, without models."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = HERE.parents[1]
ROOT = RUN.parents[3]
manifest_path = RUN / "acquisition/shared/final-inputs-c4.v4.json"
manifest = json.loads(manifest_path.read_text())
errors = []
source_chunks = 0
contextual_versions = 0
for row in manifest["unique_versions"]:
    label = row["qualified_source_root"]
    try:
        origin_path = ROOT / row["origin_manifest"]
        origin_raw = origin_path.read_bytes()
        assert hashlib.sha256(origin_raw).hexdigest() == row["origin_sha256"], "origin hash"
        origin = json.loads(origin_raw)
        assert origin["source_root"] == label, "selected origin source root"
        assert origin["builder_sha256"] == manifest["builder_sha256"], "builder identity"
        assert origin["builder_version"] == "v7", "builder version"
        role_manifest = origin["source_role_qualification_manifest"]
        assert role_manifest["sha256"] == manifest["source_role_qualification_manifest"]["sha256"], "qualification origin hash"
        assert hashlib.sha256((ROOT / role_manifest["path"]).read_bytes()).hexdigest() == role_manifest["sha256"], "qualification artifact hash"
        for decision in origin["source_role_decisions"]:
            assert hashlib.sha256((ROOT / decision["resolved_path"]).read_bytes()).hexdigest() == decision["sha256"], "qualified source hash"
        body_raw = (ROOT / row["source_path"]).read_bytes()
        assert hashlib.sha256(body_raw).hexdigest() == origin["prompt_sha256"] == row["prompt_sha256"], "body hash"
        body = body_raw.decode("utf-8")
        assert len(body) == row["prompt_chars"], "body character count"
        assert row["input_id"] == "input-" + row["prompt_sha256"][:20], "neutral id"
        for source in origin["source_files"]:
            raw = (ROOT / source["source_path"]).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == source["sha256"], source["source_path"]
            expected = "\n".join([f"BEGIN SOURCE {source['neutral_file']}",
                *(f"{number:05d} | {line}" for number, line in enumerate(raw.decode().splitlines(), 1)),
                f"END SOURCE {source['neutral_file']}"])
            assert expected in body, f"whole source lines {source['neutral_file']}"
            source_chunks += 1
        if row["legacy_evm_context"]:
            parent = ROOT / origin["parent_origin_manifest"]
            assert hashlib.sha256(parent.read_bytes()).hexdigest() == origin["parent_origin_sha256"], "context parent origin"
            assert hashlib.sha256((ROOT / origin["context_path"]).read_bytes()).hexdigest() == origin["context_sha256"], "context file hash"
            contextual_versions += 1
    except Exception as exc:
        errors.append({"source_root": label, "error": str(exc), "type": type(exc).__name__})

previous = json.loads((RUN / "acquisition/shared/final-inputs-c4.v3.json").read_text())
previous_versions = {row["qualified_source_root"]: row for row in previous["unique_versions"]}
scope_comparison = []
for row in manifest["unique_versions"]:
    old = previous_versions[row["qualified_source_root"]]
    old_sources = {source["source_path"]: source for source in json.loads((ROOT / old["origin_manifest"]).read_text())["source_files"]}
    new_sources = {source["source_path"]: source for source in json.loads((ROOT / row["origin_manifest"]).read_text())["source_files"]}
    scope_comparison.append({"source_root": row["qualified_source_root"],
        "previous_input_id": old["input_id"], "input_id": row["input_id"],
        "body_identical": old["prompt_sha256"] == row["prompt_sha256"],
        "removed_source_files": sorted(old_sources.keys() - new_sources.keys()),
        "added_source_files": sorted(new_sources.keys() - old_sources.keys()),
        "omitted_scenario_source_files": row["omitted_scenario_source_files"],
        "all_nonproduction_directory_boundaries": row["primary_excluded_nonproduction_directories"]})
report = {"manifest": str(manifest_path.relative_to(ROOT)), "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
          "builder_sha256": manifest["builder_sha256"], "unique_source_versions_verified": len(manifest["unique_versions"]),
          "whole_source_chunks_verified": source_chunks, "contextual_stader_versions_verified": contextual_versions,
          "errors": errors, "all_source_versions_reviewed_for_scope_comparison": len(scope_comparison),
          "scope_comparison": scope_comparison, "no_detector_or_validation_output_access": True}
(HERE / "c4-v4-integrity-and-scope.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps({key: report[key] for key in ("unique_source_versions_verified", "whole_source_chunks_verified", "contextual_stader_versions_verified", "errors")}))
if errors:
    raise SystemExit(1)
