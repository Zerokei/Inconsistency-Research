"""Assemble an outcome-independent registry from source reviews and input manifests.

Offline: reads acquisition/protocol metadata only, never detector or judge output.
Outputs are append-only draft artifacts, not an executable/frozen request plan.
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
VERSION = "study-registry.draft.v1"


def rel(path: Path) -> str:
    return str(path.relative_to(REPO))


def read(path: Path):
    return json.loads(path.read_text())


def ref(path: Path, pointer: str | None = None) -> dict:
    item = {"path": rel(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    if pointer is not None:
        item["json_pointer"] = pointer
    return item


def dump_new(path: Path, value) -> None:
    with path.open("x") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main() -> None:
    outputs = [OUT / f"{VERSION}.json", OUT / "study-registry.selection.draft.v1.json",
               OUT / "study-registry.validation.draft.v1.json"]
    if any(path.exists() for path in outputs):
        raise FileExistsError("Draft v1 already exists; preserve it and use a new version.")
    paths = {
        "split": RUN / "protocol/family-split.v1.json",
        "dev_dc": RUN / "protocol/development-dc.freeze.json",
        "dev_pilot": RUN / "protocol/development-pilot.freeze.json",
        "qual": RUN / "evaluation/input-qualification.edge-cases.v1.json",
        "dc_inputs": RUN / "acquisition/shared/final-inputs-dc.v1.json",
        "c4_inputs": RUN / "acquisition/shared/final-inputs-c4.v1.json",
        "goal": RUN / "protocol/goal-objective.md",
        "context": RUN / "protocol/context-policy-v1.md",
        "scoring": RUN / "protocol/scoring-v1.md",
    }
    split = {x["case_id"]: x for x in read(paths["split"])["cases"]}
    dev_dc_ids = {x["case_id"] for x in read(paths["dev_dc"])["cases"]}
    assert len(dev_dc_ids) == 4
    qualification = {x["case_id"]: x for x in read(paths["qual"])["cases"]}
    records: dict[str, dict] = {}
    histories: dict[str, list] = defaultdict(list)
    origins: dict[str, str] = {}

    def put(record: dict, path: Path, pointer: str, corpus: str) -> None:
        case_id = record["case_id"]
        frozen = split[case_id]
        assert (record["family"], record["split"]) == (frozen["family"], frozen["split"]), case_id
        histories[case_id].append(ref(path, pointer))
        records[case_id] = copy.deepcopy(record)
        origins[case_id] = corpus

    # Buggy-only reviews are loaded before pair upgrades, preserving the original
    # stable ID and history while replacing the active source/target review.
    for version in range(1, 4):
        index = RUN / f"acquisition/dc/buggy-reviews.v{version}.json"
        for entry in read(index)["cases"]:
            review = REPO / entry["review"]
            put(read(review), review, "", "DeFiHackLabsCVEs")
            histories[entry["case_id"]].append(ref(index))
    for corpus, name in [("Code4rena", "c4-m-z/pairs.json"),
                         ("Code4rena", "c4-a-l/pairs.json"),
                         ("DeFiHackLabsCVEs", "dc/pairs.v3.json")]:
        index = RUN / "acquisition" / name
        for number, entry in enumerate(read(index)["pairs"]):
            put(entry, index, f"/pairs/{number}", corpus)
            if corpus == "Code4rena":
                review = index.parent / f"pair.review.{entry['case_id']}.v1.json"
            else:
                slug = {"gym-network": "gym", "bancornetwork": "bancor",
                        "dodo-vendingmachine": "dodo"}[entry["family"]]
                review = index.parent / f"{slug}.pair.review.v1.json"
            if review.exists():
                histories[entry["case_id"]].append(ref(review))
    prize = RUN / "acquisition/shared/pt-prize/pair.review.v1.json"
    put(read(prize), prize, "", "Code4rena")
    histories["pooltogether-prize-m6"].append(ref(paths["dev_pilot"], "/cases/0"))

    bindings: dict[tuple[str, str], tuple[dict, Path]] = {}
    dc_inputs = read(paths["dc_inputs"])
    for entry in dc_inputs["bindings"]:
        key = (entry["case_id"], entry["version"])
        assert key not in bindings
        bindings[key] = (entry, paths["dc_inputs"])
    for case in read(paths["c4_inputs"])["cases"]:
        for version, entry in case["sources"].items():
            key = (case["case_id"], version)
            assert key not in bindings
            bindings[key] = (entry, paths["c4_inputs"])

    decisions = []
    cases = []
    pair_upgrades = {"bancornetwork", "dodo-vendingmachine"}
    source_fields_to_drop = {"input_id", "mapping_path", "source_path", "origin_manifest"}
    for case_id in sorted(records):
        original = records[case_id]
        corpus = origins[case_id]
        family, split_name = original["family"], original["split"]
        original_eligibility = original["eligibility"]
        q = qualification.get(case_id)
        if corpus == "DeFiHackLabsCVEs":
            if split_name == "development" and case_id not in dev_dc_ids:
                cohort, code = "excluded", "DC_DEVELOPMENT_OUTSIDE_FROZEN_FIRST_FOUR"
                reason = "按先前已冻结的开发集四 family 额度排除其余开发候选；与检测结果无关。"
            elif original_eligibility not in {"verified_pair", "verified_buggy_only"}:
                cohort, code = "excluded", "DC_UNCONFIRMED_ISSUER_POLICY"
                reason = "存在公开发行入口，但未确认规范要求该入口必须受限；不能据此冻结 AC 正例。"
            else:
                cohort = "primary"
                if family == "gym-network":
                    code, reason = "DC_GYM_VERIFIED_PAIR", "保留 GYM 真实部署修复配对。"
                elif family in pair_upgrades:
                    code, reason = "DC_EXISTING_CASE_UPGRADED_TO_PAIR", "同一稳定案例由 buggy-only 升级真实配对，不增加案例数或 family。"
                elif split_name == "development":
                    code, reason = "DC_FROZEN_FIRST_FOUR_DEVELOPMENT", "属于先前冻结的四个开发 family。"
                else:
                    code, reason = "DC_ELIGIBLE_VALIDATION_BUGGY_CENSUS", "纳入 v1/v3 全部二十个有已核实 buggy 目标的验证案例，不按结果抽样。"
        elif family == "maia":
            cohort, code = "excluded", "C4_PREDECLARED_INPUT_CHARACTER_LIMIT"
            reason = "完整中性输入超过预设 1,500,000 字符上限；完整保存而不截断，不进入检测。"
        elif case_id in {"mimo-m6", "superposition-h2"}:
            cohort, code = "secondary", "C4_PREQUALIFIED_SECONDARY_SCOPE"
            reason = q["rationale"]
        elif case_id == "asymmetry-m7":
            cohort, code = "excluded", "C4_CONFIGURATION_AND_POLICY_UNRESOLVED"
            reason = q["rationale"]
        elif case_id == "insure-h1-review":
            cohort, code = "excluded", "C4_REFUTED_CLAIM_EVIDENCE_ONLY"
            reason = q["rationale"]
        else:
            assert original_eligibility == "verified_pair", case_id
            cohort, code = "primary", "C4_VERIFIED_PAIR_FULL_COHORT"
            reason = "纳入所有已核实真实修复的合格配对；同 family 的不同目标保留，不能当成独立项目。"

        case = {k: copy.deepcopy(original[k]) for k in ["case_id", "project", "audit", "family", "split", "scope",
                "target_rule", "buggy_witness", "fix_reason", "preconditions", "limitations", "verification_method"] if k in original}
        case.update({"corpus": corpus, "cohort": cohort,
                     "eligibility": original_eligibility if cohort == "primary" else cohort,
                     "source_review_eligibility": original_eligibility,
                     "primary_metric_eligible": cohort == "primary",
                     "detection_selected": cohort != "excluded",
                     "input_review_eligibility_at_acquisition": original.get("input_eligibility"),
                     "selection_reason_code": code, "selection_reason": reason,
                     "review_sources": histories[case_id],
                     "split_reference": ref(paths["split"]),
                     "sources": {}})
        if q:
            case["scope_qualification"] = {k: copy.deepcopy(q[k]) for k in ["decision", "scope_status", "primary_positive_eligible", "target", "rationale", "necessary_preconditions", "fixed_negative"] if k in q}
            case["scope_qualification"]["reference"] = ref(paths["qual"])
        if family == "stader":
            case["shared_environment_requirement"] = {"policy": ref(paths["context"]),
                "context_path": rel(RUN / "protocol/contexts/legacy-evm.txt"),
                "same_for_all_arms_and_versions": True}
        for version, source in original.get("sources", {}).items():
            if not source:
                case["sources"][version] = None
                continue
            item = {k: copy.deepcopy(v) for k, v in source.items() if k not in source_fields_to_drop}
            item["source_version_id"] = "source-" + hashlib.sha256(
                json.dumps([item.get("repository"), item["revision"], item["source_root"]], separators=(",", ":")).encode()).hexdigest()[:20]
            item["input_binding_status"] = "not_scheduled" if cohort == "excluded" else "pending"
            if (case_id, version) in bindings:
                binding, manifest_path = bindings[(case_id, version)]
                assert binding["source_root"] == item["source_root"], (case_id, version)
                if binding.get("revision") is not None:
                    assert binding["revision"] == item["revision"], (case_id, version)
                item["input_construction_reference"] = ref(manifest_path)
                item["input_diagnostics"] = {k: copy.deepcopy(binding[k]) for k in ["prompt_chars", "source_file_count", "within_size_limit", "static_imports_resolved", "unresolved_import_count", "unresolved_imports", "configuration_errors", "input_status", "diagnostic_note", "exclusion_reason", "qualified_source_root"] if k in binding}
                if cohort != "excluded":
                    assert binding["within_size_limit"], case_id
                    for k in ["input_id", "origin_manifest", "origin_sha256", "prompt_sha256", "prompt_chars", "source_file_count", "source_path", "mapping_path", "qualified_source_root", "context_path", "context_sha256", "context_parent_origin_manifest", "context_parent_origin_sha256"]:
                        if k in binding:
                            item[k] = copy.deepcopy(binding[k])
                    if "unresolved_import_count" not in item["input_diagnostics"]:
                        item["input_diagnostics"]["unresolved_import_count"] = len(binding.get("unresolved_imports", []))
                    origin = REPO / item["origin_manifest"]
                    item["origin_sha256"] = hashlib.sha256(origin.read_bytes()).hexdigest()
                    item["input_binding_status"] = "bound_explicit_origin_manifest"
                elif family == "maia":
                    assert binding["within_size_limit"] is False
            case["sources"][version] = item
        if cohort != "excluded":
            assert all(s is None or s["input_binding_status"] == "bound_explicit_origin_manifest" for s in case["sources"].values()), case_id
        cases.append(case)
        decisions.append({"case_id": case_id, "family": family, "split": split_name, "corpus": corpus,
                          "source_review_eligibility": original_eligibility, "cohort": cohort,
                          "reason_code": code, "reason": reason, "review_sources": histories[case_id]})

    def counts(group: list[dict]) -> dict:
        sources = [s for c in group for s in c["sources"].values() if s]
        bound = [s for s in sources if s.get("input_id")]
        return {"cases": len(group), "families": len({c["family"] for c in group}),
                "case_version_records": len(sources),
                "unique_source_roots": len({s["source_root"] for s in sources}),
                "unique_provenance_versions": len({(s.get("repository"), s["revision"], s["source_root"]) for s in sources}),
                "unique_bound_input_ids": len({s["input_id"] for s in bound}),
                "unique_bound_prompt_sha256": len({s["prompt_sha256"] for s in bound}),
                "by_split": {split_name: {"cases": sum(c["split"] == split_name for c in group),
                    "families": len({c["family"] for c in group if c["split"] == split_name})}
                    for split_name in ["development", "validation"]},
                "by_corpus": dict(Counter(c["corpus"] for c in group)),
                "by_source_review_eligibility": dict(Counter(c["source_review_eligibility"] for c in group))}

    primary = [c for c in cases if c["cohort"] == "primary"]
    selected = [c for c in cases if c["detection_selected"]]
    summary = {"all_reviewed": counts(cases), "primary": counts(primary),
               "secondary": counts([c for c in cases if c["cohort"] == "secondary"]),
               "excluded": counts([c for c in cases if c["cohort"] == "excluded"]),
               "selected_primary_and_secondary": counts(selected)}
    assert len(cases) == len({c["case_id"] for c in cases}) == 58
    assert summary["primary"]["cases"] == 44
    assert summary["primary"]["families"] == 41
    assert summary["secondary"]["cases"] == 2
    assert summary["excluded"]["cases"] == 12
    assert len([c for c in primary if c["corpus"] == "DeFiHackLabsCVEs" and c["split"] == "validation"]) == 21
    assert {c["case_id"] for c in primary if c["corpus"] == "DeFiHackLabsCVEs" and c["split"] == "development"} == dev_dc_ids
    input_splits = defaultdict(set)
    for c in selected:
        for s in c["sources"].values():
            if s:
                input_splits[s["input_id"]].add(c["split"])
    assert all(len(splits) == 1 for splits in input_splits.values())
    missing = []
    for c in cases:
        for s in c["sources"].values():
            if not s:
                continue
            for key in ["source_root", "source_provenance", "origin_manifest"]:
                if s.get(key) and not (REPO / s[key]).exists():
                    missing.append({"case_id": c["case_id"], "key": key, "path": s[key]})
    assert not missing, missing
    registry = {"schema_version": VERSION, "status": "draft_pending_root_freeze",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "detector_outputs_accessed": False, "validation_outputs_accessed": False,
                "network_accessed": False, "model_invoked": False,
                "selection_basis": "Parent-specified cohort; frozen family split and prior four-DC-development selection; source review and size/scope qualification only. No detector outcome used.",
                "review_scope": "Only the specified C4 pair indexes, DC buggy-review indexes v1-v3, DC pairs v3, and additional PoolTogether Prize pair; not a census of the full vulnerability database.",
                "source_version_counting": "Snapshot roots/provenance versions are counted before neutral-input content deduplication. Reused inputs remain one detector call per arm, while target-level cases remain distinct.",
                "primary_eligibility_guard": "Only primary cases use verified_pair/verified_buggy_only eligibility. Secondary/excluded cases must never enter main AC recall or paired-target-negative tables.",
                "fixed_label_scope": "A fixed version is negative only for its reviewed target under stated preconditions, never a clean-project label.",
                "reference_inputs": {name: ref(path) for name, path in paths.items()},
                "generator": ref(Path(__file__).resolve()), "summary": summary,
                "cases": cases, "final_requests": [],
                "freeze_blockers": ["Root must freeze this registry, request reuse identities and final prompt/model configuration before validation detection.",
                    "Input construction preserves unresolved imports and source qualification limitations; construction success is not proof of project-wide semantic or compiler completeness.",
                    "C4 final v4 unresolved-import diagnostics require explicit root qualification or recorded limitations; this draft does not silently reclassify those targets."]}
    selection = {"schema_version": "study-registry.selection.draft.v1", "status": "draft",
                 "registry": rel(outputs[0]), "detector_outputs_accessed": False,
                 "rules": ["Keep the four pre-frozen DC development cases only.",
                           "Keep all twenty eligible DC validation buggy cases, plus GYM.",
                           "Bancor and DODO pair upgrades replace active versions under the same case ID.",
                           "Keep all C4 verified pairs except the predeclared full-input size exclusion for Maia.",
                           "MIMO M6 and Superposition H2 are secondary; Asymmetry and Insure are non-primary evidence only.",
                           "PoolTogether Prize and Draw remain two targets in the same family.",
                           "No selection rule references model success, failure, abstention or measured improvement."],
                 "decisions": decisions, "summary": summary,
                 "additional_unenrolled_scope_note": "Insure H7 appears only in the independent edge-case qualification note, has no acquired pair in these indexes, and is not a separately enrolled case. Insure H1 refutation does not prove H7 false."}
    validation = {"schema_version": "study-registry.validation.draft.v1", "detector_outputs_accessed": False,
                  "passed": True, "checks": {"stable_case_ids_unique": True, "frozen_family_split_matches_all_cases": True,
                      "dc_development_exact_frozen_four": True, "dc_validation_twenty_plus_gym": True,
                      "bancor_dodo_same_case_upgrade": True, "pool_prize_draw_same_family": True,
                      "maia_full_input_over_limit": True, "primary_eligibility_excludes_secondary": True,
                      "selected_sources_explicit_origin_binding": True, "no_bound_input_crosses_split": True,
                      "source_and_provenance_paths_exist": True, "no_detector_results_read": True},
                  "missing_paths": missing, "summary": summary,
                  "not_checked": ["No detector/judge outcome reviewed.", "No network, compiler, EVM or exploit replay.",
                                  "No claim of dependency-semantic completeness from import resolution.",
                                  "Origin manifests are explicitly bound and hashed; neutral mapping.json is not treated as canonical provenance."]}
    for path, data in zip(outputs, [registry, selection, validation]):
        dump_new(path, data)
    print(json.dumps({"outputs": [rel(p) for p in outputs], "summary": summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
