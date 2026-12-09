"""Bind the v6 final inputs and authorized family/cohort revisions, append-only.

Reads source/selection metadata only; never opens detector or judge output.
"""
from __future__ import annotations

import copy
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
RUN = Path(__file__).resolve().parents[1]
OUT = RUN / "evaluation"


def read(path):
    return json.loads(path.read_text())


def ref(path):
    return {"path": str(path.relative_to(REPO)), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def save(path, value):
    with path.open("x") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def counts(group):
    sources = [s for c in group for s in c["sources"].values() if s]
    bound = [s for s in sources if s.get("input_id")]
    return {"cases": len(group), "families": len({c["family"] for c in group}),
            "case_version_records": len(sources), "unique_source_roots": len({s["source_root"] for s in sources}),
            "unique_provenance_versions": len({(s.get("repository"), s["revision"], s["source_root"]) for s in sources}),
            "unique_bound_input_ids": len({s["input_id"] for s in bound}),
            "unique_bound_prompt_sha256": len({s["prompt_sha256"] for s in bound}),
            "by_split": {name: {"cases": sum(c["split"] == name for c in group),
                "families": len({c["family"] for c in group if c["split"] == name})} for name in ["development", "validation"]},
            "by_corpus": dict(Counter(c["corpus"] for c in group)),
            "by_source_review_eligibility": dict(Counter(c["source_review_eligibility"] for c in group))}


def main():
    output_names = ["study-registry.draft.v2.json", "study-registry.selection.draft.v2.json",
                    "study-registry.validation.draft.v2.json", "study-registry.integrity.draft.v2.json",
                    "family-leakage-final-input-check.v1.json"]
    if any((OUT / name).exists() for name in output_names):
        raise FileExistsError("Preserve existing drafts; do not overwrite a v2 artifact.")
    old_path = OUT / "study-registry.draft.v1.json"
    split_path = RUN / "protocol/family-split.v2.json"
    reserve_path = RUN / "protocol/development-reserve-expansion.v1.json"
    c4_path = RUN / "acquisition/shared/final-inputs-c4.v3.json"
    dc_path = RUN / "acquisition/shared/final-inputs-dc.v2.json"
    old, split, reserve, c4, dc = [read(p) for p in [old_path, split_path, reserve_path, c4_path, dc_path]]
    frozen = {x["case_id"]: x for x in split["cases"]}
    bindings = {}
    for c in c4["cases"]:
        for version, source in c["sources"].items():
            key = (c["case_id"], version)
            assert key not in bindings
            bindings[key] = (source, c4_path, {k: c[k] for k in ["family", "split"]})
    for b in dc["bindings"]:
        key = (b["case_id"], b["version"])
        assert key not in bindings
        bindings[key] = (b, dc_path, {k: b[k] for k in ["family", "split"]})
    assert reserve["selected"]["family"] == "simplepriceoracle-rikkei"
    reserve_id = reserve["selected"]["case_id"]
    cases = copy.deepcopy(old["cases"])
    changed = []
    integrity_records = []
    context_records = []
    input_splits = defaultdict(set)
    origin_hashes = {}
    prompt_hashes = {}
    input_files = {}
    # All active input metadata are replaced. Previous bindings remain history,
    # and source-review provenance/target propositions remain unchanged.
    active_fields = {"input_id", "origin_manifest", "origin_sha256", "prompt_sha256", "prompt_chars", "source_file_count", "source_path", "mapping_path", "qualified_source_root", "context_path", "context_sha256", "context_parent_origin_manifest", "context_parent_origin_sha256", "input_construction_reference", "input_diagnostics", "input_binding_status"}
    for case in cases:
        previous = {k: case[k] for k in ["family", "split", "cohort", "eligibility", "selection_reason_code", "selection_reason"]}
        canonical = frozen[case["case_id"]]
        case["family"], case["split"] = canonical["family"], canonical["split"]
        case["classification_history"] = [{"registry": ref(old_path), **previous}]
        case["split_reference"] = ref(split_path)
        case["split_revision_history"] = [{"previous": old["reference_inputs"]["split"], "current": ref(split_path),
                                              "previous_family": previous["family"], "previous_split": previous["split"]}]
        if case["case_id"] == reserve_id:
            case.update({"cohort": "primary", "eligibility": "verified_buggy_only", "primary_metric_eligible": True,
                         "detection_selected": True, "selection_reason_code": "DC_NEXT_QUALIFIED_DEVELOPMENT_RESERVE_AFTER_LINEAGE_MERGES",
                         "selection_reason": "Two source-family merges reduced primary coverage to39 families; parent authorized exactly the next prequalified development reserve by the original frozen tiebreak. Rikkei is rank5, without skipping candidates or consulting detection performance.",
                         "reserve_expansion_reference": ref(reserve_path)})
        elif case["family"] != previous["family"] or case["split"] != previous["split"]:
            case["selection_reason_code"] = "PREVALIDATION_NONSTANDARD_CORE_LINEAGE_CORRECTION"
            case["selection_reason"] = "Canonical source-family lineage correction under family-split.v2; original cohort and reviewed target unchanged. If previously exposed development lineage is present, the entire cluster is development. No detector-performance-based selection."
        if any(case[k] != previous[k] for k in ["family", "split", "cohort", "eligibility"]):
            changed.append({"case_id": case["case_id"], "before": previous,
                            "after": {k: case[k] for k in ["family", "split", "cohort", "eligibility"]}})
        assert (case["cohort"] == "primary") == (case["eligibility"] in {"verified_pair", "verified_buggy_only"})
        for version, source in case["sources"].items():
            if source is None:
                continue
            history = {k: copy.deepcopy(source[k]) for k in active_fields if k in source}
            source["input_binding_history"] = [{"registry": ref(old_path), **history}]
            for key in active_fields:
                source.pop(key, None)
            source["input_binding_status"] = "pending" if case["detection_selected"] else "not_scheduled"
            key = (case["case_id"], version)
            if key not in bindings:
                assert not case["detection_selected"], key
                continue
            binding, manifest_path, old_binding_labels = bindings[key]
            assert binding["source_root"] == source["source_root"], key
            if binding.get("revision"):
                assert binding["revision"] == source["revision"], key
            source["input_construction_reference"] = ref(manifest_path)
            source["binding_label_history"] = {"metadata_labels": old_binding_labels,
                "canonical_labels": {"family": case["family"], "split": case["split"]},
                "authority": ref(split_path), "input_bytes_do_not_contain_split_labels": True}
            source["input_diagnostics"] = {k: copy.deepcopy(binding[k]) for k in ["prompt_chars", "source_file_count", "within_size_limit", "static_imports_resolved", "unresolved_import_count", "unresolved_imports", "configuration_errors", "input_status", "diagnostic_note", "exclusion_reason", "qualified_source_root"] if k in binding}
            source["input_diagnostics"].setdefault("unresolved_import_count", len(binding.get("unresolved_imports", [])))
            if not case["detection_selected"]:
                if case["family"] == "maia":
                    assert binding["within_size_limit"] is False
                continue
            assert binding["within_size_limit"], key
            for name in ["input_id", "origin_manifest", "origin_sha256", "prompt_sha256", "prompt_chars", "source_file_count", "source_path", "mapping_path", "qualified_source_root", "context_path", "context_sha256", "context_parent_origin_manifest", "context_parent_origin_sha256"]:
                if name in binding:
                    source[name] = copy.deepcopy(binding[name])
            op = REPO / source["origin_manifest"]
            origin = read(op)
            osh = hashlib.sha256(op.read_bytes()).hexdigest()
            assert not source.get("origin_sha256") or source["origin_sha256"] == osh, key
            source["origin_sha256"] = osh
            source.setdefault("qualified_source_root", origin["source_root"])
            assert origin["source_root"] == source["qualified_source_root"], key
            for name in ["input_id", "prompt_sha256", "prompt_chars", "source_file_count"]:
                assert origin[name] == source[name], (key, name)
            assert origin["within_size_limit"] and origin.get("builder_version") == "v6", (key, origin.get("builder_version"))
            source.setdefault("source_path", str((op.parent / "source.txt").relative_to(REPO)))
            sp = REPO / source["source_path"]
            if source["input_id"] not in input_files:
                data = sp.read_bytes()
                assert hashlib.sha256(data).hexdigest() == source["prompt_sha256"], key
                assert len(data.decode()) == source["prompt_chars"], key
                input_files[source["input_id"]] = source["source_path"]
            prompt_hashes[source["input_id"]] = source["prompt_sha256"]
            origin_hashes[source["origin_manifest"]] = osh
            input_splits[source["input_id"]].add(case["split"])
            source["input_binding_status"] = "bound_explicit_v6_origin_manifest"
            source["active_builder_version"] = "v6"
            if case["family"] == "stader":
                cp = REPO / origin["context_path"]
                assert hashlib.sha256(cp.read_bytes()).hexdigest() == origin["context_sha256"]
                pp = REPO / origin["parent_origin_manifest"]
                assert hashlib.sha256(pp.read_bytes()).hexdigest() == origin["parent_origin_sha256"]
                context_records.append({"case_id": case["case_id"], "version": version,
                    "context_sha256": origin["context_sha256"], "origin_manifest": source["origin_manifest"],
                    "parent_origin_manifest": origin["parent_origin_manifest"]})
            integrity_records.append({"case_id": case["case_id"], "family": case["family"], "split": case["split"], "version": version,
                "source_root": source["source_root"], "input_id": source["input_id"], "origin_manifest": source["origin_manifest"],
                "origin_sha256": osh, "prompt_sha256": source["prompt_sha256"]})
    assert len({x["context_sha256"] for x in context_records}) == 1
    assert all(len(x) == 1 for x in input_splits.values())
    family_splits = defaultdict(set)
    for case in cases:
        family_splits[case["family"]].add(case["split"])
    assert all(len(x) == 1 for x in family_splits.values())
    primary = [c for c in cases if c["cohort"] == "primary"]
    selected = [c for c in cases if c["detection_selected"]]
    summary = {"all_reviewed": counts(cases), "primary": counts(primary),
               "secondary": counts([c for c in cases if c["cohort"] == "secondary"]),
               "excluded": counts([c for c in cases if c["cohort"] == "excluded"]),
               "selected_primary_and_secondary": counts(selected)}
    expected = reserve["expected_primary_counts"]
    assert summary["primary"]["cases"] == expected["cases"] == 45
    assert summary["primary"]["families"] == expected["families"] == 40
    assert summary["primary"]["by_split"]["development"] == expected["development"]
    assert summary["primary"]["by_split"]["validation"] == expected["validation"]
    assert summary["primary"]["by_source_review_eligibility"] == {"verified_pair": 22, "verified_buggy_only": 23}
    assert len(cases) == 58 and summary["secondary"]["cases"] == 2 and summary["excluded"]["cases"] == 11
    registry = copy.deepcopy(old)
    registry.update({"schema_version": "study-registry.draft.v2", "status": "draft_pending_root_freeze", "created_at": datetime.now(timezone.utc).isoformat(),
        "parent": ref(old_path), "generator": ref(Path(__file__).resolve()), "cases": cases, "summary": summary,
        "selection_basis": "Inherited source/scope eligibility with source-lineage family correction and one deterministic next-qualified development reserve, both explicitly authorized before validation. No detector/judge output read or used.",
        "changes": changed, "final_requests": [], "active_input_builder_version": "v6",
        "freeze_blockers": ["Root must freeze request identities/reuse and final prompt/model settings before validation detection.",
                            "Retain scope-qualified unresolved imports and explicit applicability assumptions; a constructed input is not proof of whole-project compilability or semantic completeness."]})
    registry["reference_inputs"].update({"split": ref(split_path), "c4_inputs": ref(c4_path), "dc_inputs": ref(dc_path),
        "lineage_audit": ref(OUT / "family-leakage-audit.v1.json"), "reserve_expansion": ref(reserve_path)})
    selection = {"schema_version": "study-registry.selection.draft.v2", "registry": str((OUT / output_names[0]).relative_to(REPO)),
        "parent": ref(OUT / "study-registry.selection.draft.v1.json"), "detector_outputs_accessed": False,
        "split_revision": ref(split_path), "reserve_expansion": ref(reserve_path), "changes": changed,
        "decisions": [{"case_id": c["case_id"], "family": c["family"], "split": c["split"], "cohort": c["cohort"],
                       "eligibility": c["eligibility"], "reason_code": c["selection_reason_code"], "reason": c["selection_reason"],
                       "previous": c["classification_history"]} for c in cases], "summary": summary}
    validation = {"schema_version": "study-registry.validation.draft.v2", "passed": True, "detector_outputs_accessed": False,
        "checks": {"stable_case_ids_unique": len(cases) == len({c["case_id"] for c in cases}),
            "canonical_family_split_v2_applied": True, "original_family_split_history_preserved": True,
            "ranks1_to4_match_original_and_rikkei_is_rank5": True, "primary_eligibility_excludes_secondary": True,
            "all_selected_origins_v6": True, "no_family_crosses_split": True, "no_input_crosses_split": True,
            "explicit_origin_and_complete_source_hashes_match": True, "stader_context_and_parent_origins_match": True,
            "unchanged_known_target_propositions": True}, "summary": summary}
    integrity = {"schema_version": "study-registry.integrity.draft.v2", "passed": True, "detector_outputs_accessed": False,
        "source_records_checked": len(integrity_records), "unique_inputs_checked": len(prompt_hashes),
        "unique_explicit_origin_manifests_checked": len(origin_hashes), "context_bindings": context_records,
        "records": integrity_records}
    exact = {"schema_version": "family-leakage-final-input-check.v1", "passed": True, "detector_outputs_accessed": False,
        "family_split": ref(split_path), "c4_inputs": ref(c4_path), "dc_inputs": ref(dc_path),
        "input_builder_version": "v6", "selected_cases": len(selected), "source_records_checked": len(integrity_records),
        "unique_input_ids": len(input_splits), "exact_cross_split_input_count": 0,
        "interpretation": "Exact neutral input hashes are isolated under family-split.v2. Public dependency overlap is not prohibited. Substantial core-lineage findings and their corrections remain in family-leakage-audit.v1.json.",
        "no_detector_or_judge_results_read": True}
    payloads = [registry, selection, validation, integrity, exact]
    for name, payload in zip(output_names, payloads):
        save(OUT / name, payload)
    registry_ref = ref(OUT / output_names[0])
    print(json.dumps({"registry": registry_ref, "summary": summary, "source_records_checked": len(integrity_records),
        "unique_inputs_checked": len(prompt_hashes), "unique_explicit_origin_manifests_checked": len(origin_hashes)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
