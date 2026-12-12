"""Read declarative Q1 facts and compare a completed analysis with optional expectations."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from .execution_context import prepare
from .builder import Q1GraphBuilder
from .graph import AuthorizationGraph
from .schema import Constraint
from .solver import AnalysisReport


_FACT_KINDS = {
    "balance_deduct", "burn", "custody_deduct", "transfer_from", "nft_transfer_from",
    "eth_payable_in", "contract_transfer", "contract_eth_send", "mint", "balance_credit",
    "allowance_spend", "nft_approval", "delegation", "external_permit", "signature", "onchain_commitment",
}


def parse_constraint(data: dict) -> Constraint:
    return Constraint.from_dict(data)


def case_fingerprint(case):
    """Pin the submitted IR including all scope, path and origin bindings."""
    raw = json.dumps(case, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def build_from_case_dict(case: dict, *, verified_uses=None) -> Q1GraphBuilder:
    prepared, context = prepare(case)
    return _build_prepared(prepared, context, _verified_ids(case, verified_uses))


def _caller_domain(case, context):
    if "caller_code_domain" in case:
        return case["caller_code_domain"]
    if "use_proofs" in case or any(isinstance(f, dict) and f.get("kind") == "delegation"
                                  for f in case.get("facts", [])):
        return "either"
    # Legacy files assumed an external individual unless the encoded execution
    # itself identifies the caller as a callee at the very same source occurrence.
    if context:
        caller = case.get("caller", "U")
        calls = {(frame["parent"], frame["source_ref"], frame["code"])
                 for frame in context.ctx["frames"] if frame["kind"] == "CALL"}
        origins = context.ctx["origins"]["constraints"]
        for condition, origin in zip(case.get("path_constraints", []), origins):
            if condition["op"] == "eq":
                lhs, rhs = condition["lhs"], condition["rhs"]
                if any(a == caller and (origin["frame"], origin["source_ref"], b) in calls
                       for a, b in ((lhs, rhs), (rhs, lhs))):
                    return "code"
    return "no_code"


def _verified_ids(case, index):
    # The reporting party cannot endorse its own receipt by adding JSON fields.
    # The caller supplies the narrow receipt decisions for this sealed scene.
    if index is None:
        return frozenset()
    if not isinstance(index, dict):
        raise ValueError("verified use index must be a map")
    ids = index.get(case_fingerprint(case), [])
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        raise ValueError("verified uses must list receipt IDs")
    return frozenset(ids)


def _build_prepared(case, context, verified_ids=frozenset()):
    for field in ("facts", "path_constraints", "users", "contracts"):
        if field in case and not isinstance(case[field], list):
            raise ValueError(f"{field} must be a JSON array")
    builder = Q1GraphBuilder(case.get("case_id", ""), caller=case.get("caller", "U"),
                             contracts=case.get("contracts", ["S"]), users=case.get("users", []),
                             caller_code_domain=_caller_domain(case, context))
    builder.verified_use_ids = verified_ids
    builder.use_proofs = case.get("use_proofs", {})
    builder.custody_receipts = case.get("custody_receipts", {})
    if context:
        builder.execution_context = context.ctx
    for condition in case.get("path_constraints", []):
        builder.add_path_constraint(parse_constraint(condition))
    used = [fact.get("use_proof") for fact in case["facts"] if isinstance(fact, dict) and fact.get("kind") == "delegation"]
    if (not isinstance(builder.use_proofs, dict) or any(not isinstance(k, str) for k in used)
            or len(set(used)) != len(used) or builder.use_proofs.keys() - set(used)):
        raise ValueError("invalid, unbound or reused use_proofs entry")
    for index, fact in enumerate(case["facts"]):
        try:
            options = dict(fact)
            kind = options.pop("kind")
            if kind not in _FACT_KINDS:
                raise ValueError(f"unknown fact kind {kind!r}")
            if "guard" in options:
                if not isinstance(options["guard"], list):
                    raise ValueError("guard must be a JSON array")
                options["guard"] = tuple(parse_constraint(c) for c in options["guard"])
            for flag in ("enforced", "consumed", "is_for_all", "non_zero_signer",
                         "creator_authentic", "active_checked"):
                if flag in options and not isinstance(options[flag], bool):
                    raise ValueError(f"{flag} must be boolean")
            for assets_key in ("signed_assets", "committed_assets"):
                if assets_key in options and not (
                    isinstance(options[assets_key], list) and all(isinstance(asset, str)
                                                                 for asset in options[assets_key])
                ):
                    raise ValueError(f"{assets_key} must be a list of asset names")
            getattr(builder, f"add_{kind}")(**options)
        except (KeyError, ValueError, TypeError) as exc:
            raise ValueError(f"{builder.name} facts[{index}]: {exc}") from exc
    return builder


def load_case_file(path: str | Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return data


def _suite_cases(data: dict) -> list[dict]:
    cases = data.get("cases")
    if not isinstance(cases, list) or not all(isinstance(case, dict) for case in cases):
        raise ValueError("expected a suite with a cases array")
    ids = [c.get("case_id") for c in cases]
    if not all(isinstance(key, str) and key for key in ids) or len(set(ids)) != len(ids):
        raise ValueError("case IDs must be nonempty and unique")
    return cases


def load_suite(path: str | Path) -> list[dict]:
    return _suite_cases(load_case_file(path))


@dataclass
class CaseRunResult:
    case_id: str
    graph: AuthorizationGraph
    report: AnalysisReport
    passed_expectations: bool
    mismatches: list[str]

    def to_dict(self) -> dict:
        return {"case_id": self.case_id, "graph": self.graph.to_dict(), "report": self.report.to_dict(),
                "passed_expectations": self.passed_expectations, "mismatches": self.mismatches}


def run_case_dict(case: dict, *, verified_uses=None) -> CaseRunResult:
    prepared, context = prepare(case)
    return run_prepared(prepared, context, verified_ids=_verified_ids(case, verified_uses))


def run_prepared(case, context, *, verified_ids=frozenset()):
    graph, report = _build_prepared(case, context, verified_ids).analyze()
    mismatches = []
    if "expected_verdict" in case and case["expected_verdict"] != report.verdict:
        mismatches.append(f"verdict: expected {case['expected_verdict']}, got {report.verdict}")
    statuses = {edge.edge_id: edge.status for edge in (*report.checked_edges, *report.non_q1_edges)}
    for key, expected in case.get("expected_edge_statuses", {}).items():
        if statuses.get(key) != expected:
            mismatches.append(f"{key}: expected {expected}, got {statuses.get(key, 'missing edge')}")
    codes = {item.code.value for item in graph.rejected_evidence}
    for code in case.get("expected_rejection_codes", []):
        if code not in codes:
            mismatches.append(f"missing rejection code: {code}")
    return CaseRunResult(case["case_id"], graph, report, not mismatches, mismatches)
