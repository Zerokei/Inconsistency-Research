"""Save locally reviewed lineage evidence and parent-authorized split correction.

Append-only, offline, and independent of detector/judge output.
"""
import copy
import hashlib
import importlib.util
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
RUN = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text())


def ref(path):
    return {"path": str(path.relative_to(REPO)), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def save(path, value):
    with path.open("x") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main():
    at = datetime.now(timezone.utc).isoformat()
    screen_path = RUN / "evaluation/family-leakage-audit/screen.v2.json"
    screen = read(screen_path)
    functions_path = RUN / "evaluation/family-leakage-audit/function-screen.v1.json"
    marker_path = RUN / "evaluation/family-leakage-audit/airdrop-marker-screen.v1.json"
    rikkei_path = RUN / "evaluation/family-leakage-audit/rikkei-reserve-screen.v1.json"
    old_split_path = RUN / "protocol/family-split.v1.json"
    old = read(old_split_path)
    spec = importlib.util.spec_from_file_location("audit", RUN / "evaluation/audit-family-leakage-v1.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    netm = RUN / "acquisition/dc/snapshots/netm/buggy/source/NewIntelTechMedia.sol"
    crypt = RUN / "acquisition/dc/snapshots/cryptbond/buggy/source/Cryptbond.sol"
    novo = RUN / "acquisition/dc/snapshots/novo/buggy/source/MainContractFlattened.sol"
    safemoon = RUN / "acquisition/dc/snapshots/safemoon/buggy/source/MainContractFlattened.sol"

    def compare(path_a, name_a, path_b, name_b):
        a = next(x for x in mod.declarations(mod.tokens(path_a.read_text())) if x[1] == name_a)
        b = next(x for x in mod.declarations(mod.tokens(path_b.read_text())) if x[1] == name_b)
        ar, br = [t[0] for t in a[3]], [t[0] for t in b[3]]
        sa, sb = mod.shingles(ar), mod.shingles(br)
        ca, cb = mod.shingles(mod.canonical(ar)), mod.shingles(mod.canonical(br))
        return {"left": {**ref(path_a), "contract": name_a, "line_start": a[2][0][1], "line_end": a[2][-1][1], "body_tokens": len(ar)},
                "right": {**ref(path_b), "contract": name_b, "line_start": b[2][0][1], "line_end": b[2][-1][1], "body_tokens": len(br)},
                "shared_named_9grams": len(sa & sb), "named_containment": len(sa & sb) / min(len(sa), len(sb)),
                "named_jaccard": len(sa & sb) / len(sa | sb), "structural_jaccard": len(ca & cb) / len(ca | cb),
                "shared_nonstandard_function_names": sorted(set(mod.function_names(a[3])) & set(mod.function_names(b[3])) - mod.STANDARD_FUNCTIONS)}

    airdrop = {"canonical_family": "erc20-airdrop-owner-reset-template", "previous_families": ["newinteltechmedia", "cryptbond"],
               "case_ids": ["netm-cve-2018-19832", "dc-eth-0x8e9f6181371013194d48bc031adf7fe179fb37e3-01-report"],
               "split": "development", "comparison": compare(netm, "NewIntelTechMedia", crypt, "Cryptbond"),
               "manual_evidence": [
                   {"left_lines": [72, 75], "right_lines": [64, 69], "observation": "Custom totalDistributed/totalRemaining/value state, in addition to ordinary ERC20 accounting."},
                   {"left_lines": [88, 101], "right_lines": [81, 94], "observation": "Matching canDistr and onlyWhitelist authorization/state gates."},
                   {"left_lines": [120, 131], "right_lines": [137, 150], "observation": "Same private distr updates distributed/remaining balances and emits mint/distribution events, including unreachable post-return completion condition."},
                   {"left_lines": [137, 158], "right_lines": [203, 227], "observation": "Custom getTokens flow distributes value, blacklists successful claimant and checks distribution completion; versions add different rate/payment conditions."},
                   {"left_lines": [103, 106], "right_lines": [95, 106], "observation": "Ordinary public reset methods assign owner; shared nonstandard distribution implementation makes this a lineage concern beyond the common flaw mechanism."}],
               "exact_custom_function_matches": read(functions_path)["cross_split_nonstandard_function_groups"],
               "decision": "Parent-authorized pre-validation lineage merge; development wins because NETM development output has already been exposed. No validation outcome was consulted."}
    reflection = {"canonical_family": "safemoon-reflection-tier-template", "previous_families": ["novo", "safemoon"],
                  "case_ids": ["dc-bsc-0xa0787daad6062349f63b7c228cbfd5d8a3db08f1-01-report", "dc-bsc-0xeb11a0a0bef1ac028b8c2d4cd64138dd5938ca7a-01-report"],
                  "split": "validation", "comparison": compare(novo, "NOVO", safemoon, "Safemoon"),
                  "manual_evidence": [
                      {"left_lines": [2655, 2712], "right_lines": [687, 742], "observation": "Matching custom FeeTier, reflection balances and per-account tier bookkeeping."},
                      {"left_lines": [3381, 3460], "right_lines": [1219, 1287], "observation": "Same fee/reflection pipeline _getValues -> _getTValues/_getRValues; NOVO replaces ownerFee/tOwner with stakingFee/tStaking."},
                      {"left_lines": [3799, 3820], "right_lines": [1641, 1666], "observation": "Matching custom migration-address, migration and fee-tier enumeration flows."}],
                  "decision": "Parent-authorized same-split lineage merge, preserving validation for both. It reduces independent-family coverage even though it creates no development/validation crossing."}
    exact_files = []
    for group in screen["exact_cross_split_source_files_including_dependencies"]:
        refs = [r for f in group["files"] for r in f["references"]]
        exact_files.append({"comment_stripped_body_sha256": group["comment_stripped_body_sha256"],
                            "filenames": sorted({Path(f["path"]).name for f in group["files"]}),
                            "families": sorted({r["family"] for r in refs}),
                            "classification": "shared_dependency_only" if all(r["role"] == "imported_dependency" for r in refs) else "shared_standard_library_or_interface",
                            "evidence": "Complete file paths and individual source hashes are retained in screen.v2.json. Names and paths reviewed as OZ/ERC interfaces, PRB math, or shared console dependency; no custom project-core whole-file duplicate found."})
    audit_path = RUN / "evaluation/family-leakage-audit.v1.json"
    audit = {"schema_version": "family-leakage-audit.v1", "created_at": at, "detector_outputs_accessed": False,
             "validation_outputs_accessed": False, "network_accessed": False, "model_invoked": False,
             "registry": ref(RUN / "evaluation/study-registry.draft.v1.json"), "original_family_split": ref(old_split_path),
             "scope": {k: screen[k] for k in ["source_records", "unique_origins", "unique_supplied_files", "unique_production_file_versions", "production_contract_units_after_intrafamily_dedup"]},
             "method": screen["method"], "thresholds": screen["candidate_thresholds"],
             "screening_references": [ref(screen_path), ref(functions_path), ref(marker_path), ref(rikkei_path)],
             "exact_cross_split_inputs": screen["exact_cross_split_inputs"],
             "exact_cross_split_input_count": len(screen["exact_cross_split_inputs"]),
             "shared_standard_file_groups": exact_files, "shared_standard_file_group_count": len(exact_files),
             "confirmed_nonstandard_core_clusters": [airdrop, reflection],
             "other_owner_reset_checks": [
                 {"family": "morphtoken", "source": ref(RUN / "acquisition/dc/snapshots/morph/buggy/source/MorphToken.sol"), "lines": [9, 29], "decision": "Do not merge with airdrop template: short Owned.owned setter matches a generic mechanism, while blacklist/mint token core lacks the custom distribution state/flows."},
                 {"family": "ercddatoken-ddq", "source": ref(RUN / "acquisition/dc/snapshots/ercdda/buggy/source/ERCDDAToken.sol"), "lines": [15, 21], "decision": "Do not merge: ordinary owned setter is too short/generic; freeze/mint/burn implementation is not NETM distribution template."},
                 {"family": "aurora-idxm", "source": ref(RUN / "acquisition/dc/snapshots/aurora-idxm/buggy/source/IDXM.sol"), "lines": [27, 40], "decision": "Do not merge: public setOwner flaw is shared at mechanism level, but fee/holding-period membership implementation differs; no custom airdrop-copy evidence."},
                 {"family": "bombba", "source": ref(RUN / "acquisition/dc/snapshots/bombba/buggy/source/BOMBBA.sol"), "lines": [102, 124], "decision": "Do not merge: quaker reset plus ownerWallet/mint/pullBack model lacks airdrop distribution template; ordinary ERC20 transfer/allowance code is not sufficient lineage evidence."},
                 {"family": "flix-linearvesting", "decision": "Keep separate: repeatable init/owner assignment is an analogous flaw in vesting schedule/handler logic, not evidence of this token-distribution implementation being copied."}],
             "prospective_reserve_check": read(rikkei_path),
             "post_authorized_relabel_cross_split_custom_candidates": 0,
             "limitations": [
                 "Source lineage is inferred from substantial nonstandard implementation overlap; this offline pass does not establish which project originally authored the template.",
                 "Token shingles are a screening heuristic, not a completeness proof for renamed, semantically rewritten or short copied fragments. Small owner-reset helpers were manually reviewed instead of treated as whole families.",
                 "Public OZ/ERC interfaces and math/console dependencies remain cross-split by design; they do not merge all token projects into one family.",
                 "The screen uses draft-v1 explicit origins, a broad superset of the later v6 production policy. Final v6 input hashes and newly constructed reserve input need an append-only exact-input audit before freezing.",
                 "Historical intermediate screen.v1 is preserved. screen.v2 narrows a broad interface-name heuristic and recognizes SafeMathUpgradeable as a standard library; no detector result was involved."],
             "authorized_actions": "Parent explicitly approved both source-family merges and deterministic next-qualified-development reserve expansion before validation detection; this file records evidence, not measured performance."}
    save(audit_path, audit)

    changes = []
    cases = copy.deepcopy(old["cases"])
    by_old_family = {family: cluster for cluster in [airdrop, reflection] for family in cluster["previous_families"]}
    for case in cases:
        if case["family"] not in by_old_family:
            continue
        cluster = by_old_family[case["family"]]
        before = copy.deepcopy(case)
        case["family"], case["split"] = cluster["canonical_family"], cluster["split"]
        changes.append({"case_id": case["case_id"], "before": before, "after": copy.deepcopy(case), "basis_family": cluster["canonical_family"]})
    assert len(changes) == 4
    assert len(cases) == 153
    families = {}
    for case in cases:
        assert case["family"] not in families or families[case["family"]] == case["split"]
        families[case["family"]] = case["split"]
    split_path = RUN / "protocol/family-split.v2.json"
    split = {"version": 2, "created_at": at, "parent": ref(old_split_path),
             "frozen_before_database_detection": False, "frozen_before_validation_detection": True,
             "method": "Keep v1 assignments except confirmed substantial nonstandard core-source lineage clusters. Union each confirmed cluster; development prevails if any member's development output was already exposed. A same-validation cluster remains validation. Do not merge on common OZ/ERC dependencies or flaw mechanism alone.",
             "revision_basis": ref(audit_path), "detector_outputs_accessed_by_reviewer": False,
             "change_reason": "Pre-validation source-family leakage and independent-family-count correction, explicitly authorized by parent; no performance-based sample selection.",
             "family_aliases": [{"canonical_family": c["canonical_family"], "previous_families": c["previous_families"], "split": c["split"]} for c in [airdrop, reflection]],
             "changes": changes, "cases": cases,
             "summary": {"cases": len(cases), "families_before": len({c["family"] for c in old["cases"]}), "families_after": len(families), "changed_case_labels": len(changes), "moved_validation_to_development": 1}}
    save(split_path, split)

    inv_path = RUN / "reference/database-inventory.json"
    inv = {x["case_id"]: x for x in read(inv_path)["cases"]}
    idx_path = RUN / "acquisition/dc/buggy-reviews.v2.json"
    ranked = []
    for entry in read(idx_path)["cases"]:
        review_path = REPO / entry["review"]
        review = read(review_path)
        assert review["split"] == "development" and review["eligibility"] == "verified_buggy_only"
        ranked.append({"case_id": entry["case_id"], "family": entry["family"], "selection_tiebreak": inv[entry["case_id"]]["selection_tiebreak"], "review": ref(review_path)})
    ranked.sort(key=lambda x: x["selection_tiebreak"])
    old_dev_path = RUN / "protocol/development-dc.freeze.json"
    original_four = [x["case_id"] for x in read(old_dev_path)["cases"]]
    assert [x["case_id"] for x in ranked[:4]] == original_four
    reserve = ranked[4]
    assert reserve["family"] == "simplepriceoracle-rikkei"
    expansion_path = RUN / "protocol/development-reserve-expansion.v1.json"
    expansion = {"schema_version": "development-reserve-expansion.v1", "created_at": at,
                 "status": "selection_frozen_before_any_new_reserve_model_call", "detector_outputs_accessed": False,
                 "authorization": "Parent explicitly requested one next-qualified development reserve after two independently evidenced family merges reduced primary coverage to39 families; use original frozen tiebreak order and do not skip candidates.",
                 "original_freeze": ref(old_dev_path), "database_inventory": ref(inv_path), "qualified_development_index": ref(idx_path),
                 "family_split": ref(split_path), "rule": "Take exactly rank5 among the previously source-qualified development DC cases, sorted by the pre-existing database selection_tiebreak, after verifying ranks1-4 equal the original frozen four.",
                 "ranking": [{"rank": i, **x} for i, x in enumerate(ranked, 1)], "selected": reserve,
                 "change": {"cohort_before": "excluded_development_reserve", "cohort_after": "primary", "eligibility": "verified_buggy_only", "split": "development", "target_rule": read(REPO / reserve["review"]["path"])["target_rule"]},
                 "expected_primary_counts": {"cases": 45, "families": 40, "development": {"cases": 12, "families": 10}, "validation": {"cases": 33, "families": 30}, "verified_pairs": 22, "verified_buggy_only": 23},
                 "input_binding": "Pending final v6/DC-v2 input manifest; no input or model request synthesized by this selection record.",
                 "rationale": "Coverage and source-family deduplication adjustment before validation, not measured detection success. Cryptbond's move adds a development case within an existing merged family; it is not an independent-family gain."}
    save(expansion_path, expansion)
    print(json.dumps({"audit": ref(audit_path), "split": ref(split_path), "reserve": ref(expansion_path), "split_summary": split["summary"], "selected_reserve": reserve}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
