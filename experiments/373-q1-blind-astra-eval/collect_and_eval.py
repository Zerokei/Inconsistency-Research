"""Losslessly collect all 48 blind-extracted Q1GraphBuilder scripts, run q1_graph, and evaluate."""

from __future__ import annotations

import hashlib
import importlib.util
import inspect
import json
import re
from pathlib import Path

import q1_graph
from q1_graph import Q1GraphBuilder
from q1_graph.loader import run_case_dict
from q1_graph.schema import Constraint, NodeKind

REPO = Path(__file__).resolve().parents[2]
EXP_DIR = Path(__file__).resolve().parent
REGISTRY_PATH = EXP_DIR / "benchmark_registry.json"
OUT_SUITE_PATH = EXP_DIR / "results" / "blind_suite.json"
OUT_SUMMARY_PATH = EXP_DIR / "results" / "eval_summary.json"

_FACT_METHODS = (
    "balance_deduct", "burn", "custody_deduct", "transfer_from", "nft_transfer_from",
    "eth_payable_in", "contract_transfer", "contract_eth_send", "mint", "balance_credit",
    "allowance_spend", "nft_approval", "external_permit", "signature", "onchain_commitment",
)


def _rewrite_source_ref(ref: str | None, file_map: dict[str, str]) -> str | None:
    if not ref or not isinstance(ref, str):
        return ref
    ref = ref.strip()
    m = re.match(r"^(.+?\.sol)(:\d+(?:-\d+)?)$", ref)
    if not m:
        return ref
    fname_part, lines_part = m.group(1), m.group(2)
    base = Path(fname_part).name
    if base in file_map:
        return f"{file_map[base]}{lines_part}"
    return ref


def _extract_entry_line_ref(entry_desc: str, primary_repo_file: str) -> str | None:
    m = re.search(r"第\s*(\d+)(?:\s*[–-]\s*(\d+))?\s*行", entry_desc)
    if not m:
        return None
    if m.group(2):
        return f"{primary_repo_file}:{m.group(1)}-{m.group(2)}"
    return f"{primary_repo_file}:{m.group(1)}"


def _serialize_val(val):
    if isinstance(val, Constraint):
        return val.to_dict()
    if isinstance(val, (tuple, list)):
        return [_serialize_val(x) for x in val]
    return val


def load_and_record(py_path: Path, entry: dict) -> tuple[dict, tuple]:
    """Run extracted script directly AND capture lossless JSON case dict."""
    file_map = entry["file_map"]
    recorded_facts: list[dict] = []
    recorded_constraints: list[dict] = []
    init_meta: dict = {}

    class RecordingBuilder(Q1GraphBuilder):
        def __init__(self, name="", *, caller="U", contracts=("S",), users=()):
            init_meta["name"] = name
            init_meta["caller"] = caller
            super().__init__(name, caller=caller, contracts=contracts, users=users)

        def add_path_constraint(self, c):
            recorded_constraints.append(c.to_dict())
            return super().add_path_constraint(c)

    def _make_wrapper(suffix: str):
        orig = getattr(Q1GraphBuilder, f"add_{suffix}")
        sig = inspect.signature(orig)

        def wrapped(self, *args, **kwargs):
            bound = sig.bind(self, *args, **kwargs)
            bound.apply_defaults()
            fact = {"kind": suffix}
            for k, v in bound.arguments.items():
                if k == "self":
                    continue
                if k == "source_ref":
                    v = _rewrite_source_ref(v, file_map)
                elif k == "guard":
                    v = [_serialize_val(x) for x in v]
                    if not v:
                        continue
                elif k in ("signed_assets", "committed_assets"):
                    v = list(v)
                else:
                    v = _serialize_val(v)
                if k in ("edge_id", "evidence_id") and v is None:
                    continue
                fact[k] = v
            recorded_facts.append(fact)
            return orig(self, *args, **kwargs)

        return wrapped

    for suffix in _FACT_METHODS:
        setattr(RecordingBuilder, f"add_{suffix}", _make_wrapper(suffix))

    # Temporarily patch q1_graph.Q1GraphBuilder and q1_graph.builder.Q1GraphBuilder
    orig_top = q1_graph.Q1GraphBuilder
    orig_mod = q1_graph.builder.Q1GraphBuilder
    q1_graph.Q1GraphBuilder = RecordingBuilder
    q1_graph.builder.Q1GraphBuilder = RecordingBuilder
    try:
        spec = importlib.util.spec_from_file_location(f"exp373_{entry['case_id']}", str(py_path))
        mod = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(mod)
        builder = mod.build_case()
        direct_graph, direct_report = builder.analyze()
    finally:
        q1_graph.Q1GraphBuilder = orig_top
        q1_graph.builder.Q1GraphBuilder = orig_mod

    users = [nid for nid, node in direct_graph.nodes.items() if node.kind == NodeKind.USER]
    contracts = [nid for nid, node in direct_graph.nodes.items() if node.kind == NodeKind.CONTRACT]

    src_refs: list[str] = []
    entry_ref = _extract_entry_line_ref(entry["entry_desc"], entry["source_files"][0])
    if entry_ref:
        src_refs.append(entry_ref)
    for f in recorded_facts:
        sr = f.get("source_ref")
        if sr and sr not in src_refs:
            src_refs.append(sr)

    case_dict = {
        "case_id": entry["case_id"],
        "title": f"{entry['case_id']} · {entry['project']} · {entry['entry_desc'].split('(')[0].strip()}",
        "category": entry["group"],
        "project": entry["project"],
        "ref_id": entry["ref_id"],
        "entry": entry["entry_desc"],
        "branch": entry["branch_desc"],
        "extraction_status": "completed",
        "extracted_script": entry["extracted_py"],
        "caller": init_meta.get("caller", "U"),
        "users": users,
        "contracts": contracts,
        "path_constraints": recorded_constraints,
        "facts": recorded_facts,
        "source_refs": src_refs,
        "expected_verdict": entry["expected_verdict"],
    }
    return case_dict, (direct_graph, direct_report)


def main() -> None:
    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    suite_cases: list[dict] = []
    rows: list[dict] = []

    for entry in registry["cases"]:
        cid = entry["case_id"]
        py_path = REPO / entry["extracted_py"]
        if not py_path.exists():
            entry_ref = _extract_entry_line_ref(entry["entry_desc"], entry["source_files"][0])
            suite_cases.append({
                "case_id": cid,
                "title": f"{cid} · {entry['project']} · {entry['entry_desc'].split('(')[0].strip()}",
                "category": entry["group"],
                "project": entry["project"],
                "ref_id": entry["ref_id"],
                "entry": entry["entry_desc"],
                "branch": entry["branch_desc"],
                "extraction_status": "incomplete",
                "caller": "U",
                "users": [],
                "contracts": ["S"],
                "path_constraints": [],
                "facts": [],
                "source_refs": [entry_ref] if entry_ref else [],
                "expected_verdict": entry["expected_verdict"],
            })
            rows.append({
                "case_id": cid, "group": entry["group"], "project": entry["project"],
                "ref_id": entry["ref_id"], "status": "incomplete",
                "expected": entry["expected_verdict"], "actual": "INCOMPLETE", "match": False,
            })
            continue

        case_dict, (direct_g, direct_r) = load_and_record(py_path, entry)
        direct_errors = direct_g.validate()
        assert not direct_errors, f"{cid}: direct validate errors {direct_errors}"

        # Round-trip check through loader.run_case_dict
        rt = run_case_dict(case_dict)
        rt_errors = rt.graph.validate()
        assert not rt_errors, f"{cid}: round-trip validate errors {rt_errors}"
        assert rt.report.verdict == direct_r.verdict, (
            f"{cid}: round-trip verdict mismatch {rt.report.verdict} != {direct_r.verdict}"
        )
        direct_edges = {e.edge_id: e.status for e in (*direct_r.checked_edges, *direct_r.non_q1_edges)}
        rt_edges = {e.edge_id: e.status for e in (*rt.report.checked_edges, *rt.report.non_q1_edges)}
        assert rt_edges == direct_edges, f"{cid}: edge status mismatch {rt_edges} != {direct_edges}"

        actual = direct_r.verdict
        expected = entry["expected_verdict"]
        match = actual == expected
        suite_cases.append(case_dict)
        rows.append({
            "case_id": cid,
            "group": entry["group"],
            "project": entry["project"],
            "ref_id": entry["ref_id"],
            "entry": entry["entry_desc"].split("(")[0].strip(),
            "status": "completed",
            "expected": expected,
            "actual": actual,
            "match": match,
            "money_edges": len(direct_g.money_edges),
            "auth_edges": len(direct_g.auth_edges),
            "shields": len(direct_g.edge_shields),
            "rejected": [r.code.value for r in direct_g.rejected_evidence],
            "checked_edges": [
                {
                    "id": e.edge_id,
                    "src": direct_g.money_edges[e.edge_id].src,
                    "dst": direct_g.money_edges[e.edge_id].dst,
                    "asset": direct_g.money_edges[e.edge_id].asset,
                    "status": e.status,
                }
                for e in direct_r.checked_edges
            ],
            "script_sha256": hashlib.sha256(py_path.read_bytes()).hexdigest(),
        })

    # Compute summary metrics
    by_group = {}
    for gname in ("q1_gt_buggy", "q1_gt_fixed", "standard_protocol"):
        grows = [r for r in rows if r["group"] == gname]
        completed = [r for r in grows if r["status"] == "completed"]
        matched = [r for r in completed if r["match"]]
        mismatches = [r for r in completed if not r["match"]]
        by_group[gname] = {
            "total": len(grows),
            "completed": len(completed),
            "incomplete": len(grows) - len(completed),
            "matched": len(matched),
            "mismatched": len(mismatches),
            "mismatch_ids": [r["case_id"] for r in mismatches],
        }

    tp = sum(1 for r in rows if r["group"] == "q1_gt_buggy" and r["actual"] == "SUSPICIOUS")
    fn = sum(1 for r in rows if r["group"] == "q1_gt_buggy" and r["actual"] != "SUSPICIOUS")
    tn_fixed = sum(1 for r in rows if r["group"] == "q1_gt_fixed" and r["actual"] == "SAFE")
    fp_fixed = sum(1 for r in rows if r["group"] == "q1_gt_fixed" and r["actual"] != "SAFE")
    tn_std = sum(1 for r in rows if r["group"] == "standard_protocol" and r["actual"] == "SAFE")
    fp_std = sum(1 for r in rows if r["group"] == "standard_protocol" and r["actual"] != "SAFE")

    summary = {
        "experiment_id": 373,
        "registry_version": 412,
        "cohort_revision": 4,
        "total_cases": len(rows),
        "completed": sum(1 for r in rows if r["status"] == "completed"),
        "incomplete": sum(1 for r in rows if r["status"] != "completed"),
        "overall_matched": sum(1 for r in rows if r["match"]),
        "metrics": {
            "gt_recall": f"{tp}/{tp + fn} ({tp / (tp + fn) * 100:.1f}%)",
            "fixed_specificity": f"{tn_fixed}/{tn_fixed + fp_fixed} ({tn_fixed / (tn_fixed + fp_fixed) * 100:.1f}%)",
            "standard_specificity": f"{tn_std}/{tn_std + fp_std} ({tn_std / (tn_std + fp_std) * 100:.1f}%)",
            "combined_negative_fpr": f"{fp_fixed + fp_std}/{tn_fixed + fp_fixed + tn_std + fp_std} ({(fp_fixed + fp_std) / (tn_fixed + fp_fixed + tn_std + fp_std) * 100:.1f}%)",
            "tp": tp, "fn": fn, "tn_fixed": tn_fixed, "fp_fixed": fp_fixed, "tn_std": tn_std, "fp_std": fp_std,
        },
        "by_group": by_group,
        "cases": rows,
    }

    suite_obj = {
        "suite_id": "exp373-q1-blind-astra-eval",
        "title": "实验 373 · Q1 全盲抽评测（gpt-6.2-astra × q1_graph）",
        "registry_version": 412,
        "cohort_revision": 4,
        "summary": summary["metrics"],
        "by_group": by_group,
        "cases": suite_cases,
    }
    OUT_SUITE_PATH.write_text(json.dumps(suite_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    OUT_SUMMARY_PATH.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Print full diagnostic table
    print(f"{'ID':4s} {'GROUP':17s} {'PROJECT':24s} {'EXP':10s} {'ACT':10s} {'OK':4s} {'M/A/S':7s} {'REJECTED'}")
    print("-" * 100)
    for r in rows:
        ok = "PASS" if r["match"] else "MISS"
        mas = f"{r['money_edges']}/{r['auth_edges']}/{r['shields']}" if r["status"] == "completed" else "-"
        rej = ",".join(r.get("rejected", [])) or "-"
        print(f"{r['case_id']:4s} {r['group']:17s} {r['project'][:24]:24s} {r['expected']:10s} {r['actual']:10s} {ok:4s} {mas:7s} {rej}")
    print("\n=== SUMMARY ===")
    print(json.dumps(summary["metrics"], indent=2, ensure_ascii=False))
    print(json.dumps(by_group, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
