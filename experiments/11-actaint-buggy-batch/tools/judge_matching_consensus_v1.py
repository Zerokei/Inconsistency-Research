"""Finalize cited positive consensus in a new result; never dispatch inference.

The frozen v9 matcher remains unchanged. This explicitly user-authorized policy
adapter uses its existing digest-bound resolution API and preserves both votes.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path

import judge_binary_screen_v1 as binary

v9 = binary.v9
PROTOCOL_ID = "actaint-matching-evidence-consensus-v1"
DEFAULT_POLICY = Path(__file__).resolve().parents[1] / "evaluation/protocol-matching-consensus-v1.json"


def apply_consensus(result: dict, policy: dict) -> tuple[dict, dict]:
    """Apply only verified positive consensus; leave all other work pending."""
    binary.legacy.require(policy.get("protocol_id") == PROTOCOL_ID
                          and policy.get("authorized_by") == "user"
                          and isinstance(policy.get("user_statement"), str)
                          and bool(policy["user_statement"].strip()),
                          "Consensus requires the explicit user-authorized policy")
    binary.legacy.require(result.get("protocol_id") == binary.PROTOCOL_ID,
                          "Consensus requires a frozen binary-v1 result")
    binary._checked_sources(result)
    binary.legacy.require(result.get("gt_readiness_status") == "ready",
                          "Consensus requires ready GT")
    strict = binary.legacy.unique_ids(result["references"], "reference_id")
    lenient = binary.legacy.unique_ids(result["lenient_references"], "reference_id")
    refs = binary.legacy.unique_ids(result["reference_context"], "id")
    raw_s = binary.legacy.unique_ids(result["raw_matching"]["strict"], "reference_id")
    raw_l = binary.legacy.unique_ids(result["raw_matching"]["lenient"], "reference_id")
    binary.legacy.require(set(strict) == set(lenient) == set(refs) == set(raw_s) == set(raw_l),
                          "Consensus reference identities disagree")
    decisions = []
    evidence_audit = []
    for difference in result.get("disagreements", []):
        if (difference.get("kind") != "evidence_set_difference"
                or difference.get("review_status") == "reviewed"):
            continue
        rid = difference["reference_id"]
        binary.legacy.require(rid in strict, "Unknown disagreement reference")
        votes = [strict[rid], lenient[rid], raw_s[rid], raw_l[rid]]
        # A prior genuine disagreement cannot be erased by changing its label.
        if not all(vote.get("decision") == "matched" for vote in votes):
            continue
        for vote in votes:
            v9.v6.validate_raw_matching(vote, refs[rid], result["report_blocks"])
        current_digest = v9.v6.disagreement_digest(strict[rid], lenient[rid])
        binary.legacy.require(difference.get("digest") == current_digest,
                              "Consensus disagreement digest is stale")
        decisions.append({"reference_id": rid, "digest": current_digest,
                          "category": "equivalent_analysis",
                          "reason": "用户授权按同一 GT 的双尺度命中共识计数。两边均 matched，逐字引文有效；引文集合不同仅作为追溯信息保留，不再阻止该 GT 命中定稿。程序执行通用规则，不表示逐条人工重新审计。"})
        evidence_audit.append({"reference_id": rid, "digest": current_digest,
                               "strict": deepcopy(strict[rid]["report_evidence"]),
                               "lenient": deepcopy(lenient[rid]["report_evidence"])})
    audit = {"protocol_id": PROTOCOL_ID, "authorized_by": "user",
             "execution_mode": "offline_policy_application",
             "user_statement": policy["user_statement"],
             "resolved_references": evidence_audit, "new_model_calls": 0}
    if not decisions:
        return deepcopy(result), audit
    review = {"review_type": "human", "reviewer": "user-policy (applied by program)",
              "decisions": decisions}
    compatible = deepcopy(result)
    compatible["protocol_id"] = v9.PROTOCOL_ID
    updated = v9.resolve_disagreements(compatible, review)
    updated["protocol_id"] = binary.PROTOCOL_ID
    updated["summary"] = binary.summarize(updated)
    updated.setdefault("matching_consensus_policy_history", []).append(deepcopy(audit))
    for field in ("raw_matching", "references", "lenient_references", "matching_metrics",
                  "findings", "alignment", "extraction", "errors", "sources", "report_blocks"):
        binary.legacy.require(updated.get(field) == result.get(field),
                              "Consensus changed a protected result field: " + field)
    return updated, audit


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--policy", type=Path, default=DEFAULT_POLICY)
    args = parser.parse_args()
    binary.legacy.require(not args.output.exists(), "Consensus output must be a new directory")
    result, audit = apply_consensus(json.loads(args.input.read_text()),
                                    json.loads(args.policy.read_text()))
    args.output.mkdir(parents=True)
    binary.write_json(args.output / "result.json", result)
    binary.write_json(args.output / "policy-application.json", audit)
    binary.write_json(args.output / "parent.json", {"path": str(args.input.resolve()),
                                                   "sha256": binary.digest(args.input)})
    binary.write_queues(args.output, result)


if __name__ == "__main__":
    main()
