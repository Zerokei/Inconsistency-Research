"""Rebind the unchanged v2 cohort/families to final v7 origins, append-only."""
import copy
import hashlib
import importlib.util
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
RUN = Path(__file__).resolve().parents[1]
OUT = RUN / "evaluation"
sys.path.insert(0, str(RUN / "tools"))
EXPECTED_BUILDER = "b7372339a09f990200ffd782f67bb48a56ab632b38e0232c154ced04c0f36fe0"
EXPECTED_ROLES = "35d7d0d7e1067bf0da300df60f2062bacf25b7b8f928df862abee4d14ef0f030"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prior_tools = load("registry_v2_helpers", OUT / "build-study-registry-draft-v2.py")
stage = load("stage_source_checks", RUN / "tools/prepare_study_stage_v1.py")
read, ref, save, counts = prior_tools.read, prior_tools.ref, prior_tools.save, prior_tools.counts


def main():
    names = ["study-registry.draft.v3.json", "study-registry.selection.draft.v3.json",
             "study-registry.validation.draft.v3.json", "study-registry.integrity.draft.v3.json",
             "family-leakage-final-input-check.v2.json"]
    if any((OUT / name).exists() for name in names):
        raise FileExistsError("Existing v3 artifacts are immutable")
    parent_path = OUT / "study-registry.draft.v2.json"
    c4_path = RUN / "acquisition/shared/final-inputs-c4.v4.json"
    dc_path = RUN / "acquisition/shared/final-inputs-dc.v3.json"
    split_path = RUN / "protocol/family-split.v2.json"
    roles_path = RUN / "protocol/source-roles.v1.json"
    builder_path = RUN / "tools/build_input_v7.py"
    assert ref(builder_path)["sha256"] == EXPECTED_BUILDER
    assert ref(roles_path)["sha256"] == EXPECTED_ROLES
    roles = read(roles_path)
    assert roles["schema_version"] == "source-roles.v1" and roles["status"] == "frozen"
    for entry in roles["entries"]:
        assert ref(REPO / entry["path"])["sha256"] == entry["sha256"]
    c4, dc, parent = read(c4_path), read(dc_path), read(parent_path)
    assert c4["status"] == "complete"
    bindings = {}
    for case in c4["cases"]:
        for version, source in case["sources"].items():
            bindings[(case["case_id"], version)] = (source, c4_path)
    for source in dc["bindings"]:
        key = (source["case_id"], source["version"])
        assert key not in bindings
        bindings[key] = (source, dc_path)
    cases = copy.deepcopy(parent["cases"])
    records, role_origins, context_records = [], {}, []
    input_splits = defaultdict(set)
    changed_inputs = []
    active = {"input_id", "origin_manifest", "origin_sha256", "prompt_sha256", "prompt_chars", "source_file_count", "source_path", "mapping_path", "qualified_source_root", "context_path", "context_sha256", "context_parent_origin_manifest", "context_parent_origin_sha256", "input_construction_reference", "input_diagnostics", "input_binding_status", "active_builder_version"}
    for case in cases:
        for version, source in case["sources"].items():
            if source is None:
                continue
            previous = {k: copy.deepcopy(source[k]) for k in active if k in source}
            source.setdefault("input_binding_history", []).append({"registry": ref(parent_path), **previous})
            for key in active:
                source.pop(key, None)
            source["input_binding_status"] = "pending" if case["detection_selected"] else "not_scheduled"
            key = (case["case_id"], version)
            if key not in bindings:
                assert not case["detection_selected"], key
                continue
            binding, manifest_path = bindings[key]
            assert binding["source_root"] == source["source_root"], key
            if binding.get("revision"):
                assert binding["revision"] == source["revision"], key
            source["input_construction_reference"] = ref(manifest_path)
            source["input_diagnostics"] = {k: copy.deepcopy(binding[k]) for k in ["prompt_chars", "source_file_count", "within_size_limit", "static_imports_resolved", "unresolved_import_count", "unresolved_imports", "configuration_errors", "input_status", "diagnostic_note", "exclusion_reason", "qualified_source_root"] if k in binding}
            source["input_diagnostics"].setdefault("unresolved_import_count", len(binding.get("unresolved_imports", [])))
            op = REPO / binding["origin_manifest"]
            origin, _ = stage.validate_origin_chain(op, "v7", EXPECTED_BUILDER)
            qualification = origin.get("source_role_qualification_manifest")
            assert qualification and qualification["path"] == str(roles_path.relative_to(REPO)) and qualification["sha256"] == EXPECTED_ROLES, key
            role_origins[binding["origin_manifest"]] = {"origin_sha256": ref(op)["sha256"], "source_role_qualification_manifest": qualification}
            source["source_role_qualification_manifest"] = copy.deepcopy(qualification)
            source["source_role_decisions"] = copy.deepcopy(origin.get("source_role_decisions", []))
            if not case["detection_selected"]:
                if case["family"] == "maia":
                    assert binding["within_size_limit"] is False
                continue
            for field in ["input_id", "origin_manifest", "origin_sha256", "prompt_sha256", "prompt_chars", "source_file_count", "source_path", "mapping_path", "qualified_source_root", "context_path", "context_sha256", "context_parent_origin_manifest", "context_parent_origin_sha256"]:
                if field in binding:
                    source[field] = copy.deepcopy(binding[field])
            source["origin_sha256"] = ref(op)["sha256"]
            source.setdefault("qualified_source_root", origin["source_root"])
            source.setdefault("source_path", str((op.parent / "source.txt").relative_to(REPO)))
            stage.validate_source(source, "v7", EXPECTED_BUILDER)
            source["input_binding_status"], source["active_builder_version"] = "bound_explicit_v7_origin_manifest", "v7"
            input_splits[source["input_id"]].add(case["split"])
            records.append({"case_id": case["case_id"], "family": case["family"], "split": case["split"], "version": version,
                "source_root": source["source_root"], "input_id": source["input_id"], "origin_manifest": source["origin_manifest"],
                "origin_sha256": source["origin_sha256"], "prompt_sha256": source["prompt_sha256"], "source_role_manifest_sha256": EXPECTED_ROLES})
            changed_inputs.append({"case_id": case["case_id"], "version": version,
                "previous_input_id": previous.get("input_id"), "input_id": source["input_id"],
                "same_input_body": previous.get("prompt_sha256") == source["prompt_sha256"],
                "previous_origin_manifest": previous.get("origin_manifest"), "origin_manifest": source["origin_manifest"]})
            if case["family"] == "stader":
                context_records.append({"case_id": case["case_id"], "version": version,
                    "context_sha256": origin["context_sha256"], "parent_origin_manifest": origin["parent_origin_manifest"],
                    "parent_origin_sha256": origin["parent_origin_sha256"], "origin_manifest": source["origin_manifest"]})
    stage.validate_registry({"cases": cases}, read(split_path))
    assert all(len(splits) == 1 for splits in input_splits.values())
    assert len({x["context_sha256"] for x in context_records}) == 1
    # This revision cannot silently change enrollment, lineage or target claims.
    for old_case, case in zip(parent["cases"], cases):
        for field in ["case_id", "family", "split", "cohort", "eligibility", "source_review_eligibility", "selection_reason_code", "target_rule", "detection_selected"]:
            assert case[field] == old_case[field], (case["case_id"], field)
    primary = [c for c in cases if c["cohort"] == "primary"]
    selected = [c for c in cases if c["detection_selected"]]
    summary = {"all_reviewed": counts(cases), "primary": counts(primary),
               "secondary": counts([c for c in cases if c["cohort"] == "secondary"]),
               "excluded": counts([c for c in cases if c["cohort"] == "excluded"]),
               "selected_primary_and_secondary": counts(selected)}
    assert summary["primary"]["cases"] == 45 and summary["primary"]["families"] == 40
    assert summary["primary"]["by_split"] == parent["summary"]["primary"]["by_split"]
    registry = copy.deepcopy(parent)
    registry.update({"schema_version": "study-registry.draft.v3", "created_at": datetime.now(timezone.utc).isoformat(),
        "parent": ref(parent_path), "generator": ref(Path(__file__).resolve()), "cases": cases, "summary": summary,
        "active_input_builder_version": "v7", "changes": {"cohort_or_target_changes": [], "input_rebindings": changed_inputs},
        "source_role_qualification_manifest": ref(roles_path), "final_requests": [],
        "reviewer": "assistant; no human review performed"})
    registry["reference_inputs"].update({"c4_inputs": ref(c4_path), "dc_inputs": ref(dc_path),
        "source_roles": ref(roles_path), "source_builder": ref(builder_path),
        "reviewer_wording_errata": ref(OUT / "family-leakage-audit.errata.v1.md")})
    selection = {"schema_version": "study-registry.selection.draft.v3", "parent": ref(OUT / "study-registry.selection.draft.v2.json"),
        "unchanged_selection": True, "family_split": ref(split_path), "reserve_expansion": registry["reference_inputs"]["reserve_expansion"],
        "detector_outputs_accessed": False, "decisions": [{k: c[k] for k in ["case_id", "family", "split", "cohort", "eligibility", "selection_reason_code", "selection_reason"]} for c in cases], "summary": summary}
    validation = {"schema_version": "study-registry.validation.draft.v3", "passed": True, "detector_outputs_accessed": False,
        "checks": {"unchanged_v2_enrollment_and_target_propositions": True, "canonical_family_split_v2_matches": True,
            "all_bound_source_builder_chains_v7_hash_match": True, "all_origin_source_role_manifests_match_frozen_hash": True,
            "qualified_source_role_file_hashes_match": True, "actual_source_identity_size_and_origin_hashes_match": True,
            "stader_context_base_builder_and_parent_chain_match": True, "cross_split_input_count_zero": True},
        "builder": ref(builder_path), "source_roles": ref(roles_path), "summary": summary}
    integrity = {"schema_version": "study-registry.integrity.draft.v3", "passed": True, "detector_outputs_accessed": False,
        "source_records_checked": len(records), "unique_input_ids": len(input_splits),
        "unique_selected_origin_manifests": len({r["origin_manifest"] for r in records}),
        "all_origins_including_size_exclusions": role_origins, "context_bindings": context_records,
        "records": records, "changes_from_v6": changed_inputs}
    leakage = {"schema_version": "family-leakage-final-input-check.v2", "passed": True, "detector_outputs_accessed": False,
        "family_split": ref(split_path), "c4_inputs": ref(c4_path), "dc_inputs": ref(dc_path),
        "builder": ref(builder_path), "source_roles": ref(roles_path), "input_builder_version": "v7",
        "selected_cases": len(selected), "source_records_checked": len(records), "unique_input_ids": len(input_splits),
        "exact_cross_split_input_count": 0,
        "interpretation": "Same source-lineage cohort and family split as v2; only independently frozen exact-file source-role construction rules change. Shared standard dependencies remain allowed.",
        "reviewer": "assistant; no human review performed"}
    for name, payload in zip(names, [registry, selection, validation, integrity, leakage]):
        save(OUT / name, payload)
    print(json.dumps({"registry": ref(OUT / names[0]), "summary": summary,
        "source_records_checked": len(records), "unique_selected_origins": len({r["origin_manifest"] for r in records}),
        "unchanged_input_body_records": sum(r["same_input_body"] for r in changed_inputs),
        "builder": ref(builder_path), "source_roles": ref(roles_path)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
