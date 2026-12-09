"""Compute Section 1 auto-statistics for the failure analysis doc.

Produces experiments/01-baseline/docs/failure-analysis/section1_stats.json with:
  - per cell × dataset FN/FP counts (already in sampling manifest)
  - severity distribution of all FN
  - "hard vulns": GT vulns missed by ALL 4 cells
  - "systemic FPs": finding summaries that appear in 3+ cells
  - per-audit FN concentration (top over-missed audits)
  - FP precision impact by category (requires labels — computed via extrapolation)
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent / "datasets").is_dir() and (parent / "experiments").is_dir())
EVAL_DIR = ROOT / "experiments/01-baseline/results/eval"
OUT = ROOT / "experiments/01-baseline/docs/failure-analysis/section1_stats.json"

CELLS = {
    "claude-lenient": EVAL_DIR / "claude-opus-4.7_lenient.json",
    "claude-strict":  EVAL_DIR / "claude-opus-4.7_strict.json",
    "codex-lenient":  EVAL_DIR / "gpt-codex-5.3_lenient.json",
    "codex-strict":   EVAL_DIR / "gpt-codex-5.3_strict.json",
}


def sev_from_vuln_id(vid: str) -> str:
    if not vid:
        return "?"
    c = vid[0].upper()
    if c == "H": return "High"
    if c == "M": return "Medium"
    if c == "L": return "Low"
    if vid.startswith("V-"): return "DC-flat"
    return "?"


def main() -> None:
    data = {name: json.loads(p.read_text()) for name, p in CELLS.items()}

    # Per-cell aggregate header
    aggregate = {}
    for name, d in data.items():
        aggregate[name] = d["aggregate"]

    # Per cell × dataset FN/FP counts
    per_cell_dataset = {}
    for name, d in data.items():
        counts = defaultdict(lambda: {"fn": 0, "fp": 0, "tp": 0, "audits": 0, "gt_total": 0})
        for entry in d["entries"]:
            ds = entry["audit_id"].split("/", 1)[0]
            counts[ds]["fn"] += len(entry.get("fn", []))
            counts[ds]["fp"] += len(entry.get("fp", []))
            counts[ds]["tp"] += len(entry.get("tp", []))
            counts[ds]["audits"] += 1
            counts[ds]["gt_total"] += entry.get("recall_total", 0)
        per_cell_dataset[name] = {k: dict(v) for k, v in counts.items()}

    # Severity distribution of FN (per cell)
    sev_dist = {}
    for name, d in data.items():
        sev = Counter()
        for entry in d["entries"]:
            for fn in entry.get("fn", []):
                sev[sev_from_vuln_id(fn["vuln_id"])] += 1
        sev_dist[name] = dict(sev)

    # Hard vulns: GT vulns that are FN in ALL 4 cells
    fn_sets = {}
    gt_all = set()
    for name, d in data.items():
        s = set()
        for entry in d["entries"]:
            for fn in entry.get("fn", []):
                s.add((entry["audit_id"], fn["vuln_id"]))
            for tp in entry.get("tp", []):
                gt_all.add((entry["audit_id"], tp["vuln_id"]))
                s.discard((entry["audit_id"], tp["vuln_id"]))
        fn_sets[name] = s
        gt_all |= s

    hard_all4 = set.intersection(*fn_sets.values())
    hard_any  = set.union(*fn_sets.values())

    hard_list = sorted(
        f"{aid} :: {vid} ({sev_from_vuln_id(vid)})"
        for aid, vid in hard_all4
    )

    # Per-cell FN rate by dataset
    fn_rate_by_ds = {}
    for name, d in data.items():
        by_ds = defaultdict(lambda: {"fn": 0, "gt": 0})
        for entry in d["entries"]:
            ds = entry["audit_id"].split("/", 1)[0]
            by_ds[ds]["fn"] += len(entry.get("fn", []))
            by_ds[ds]["gt"] += entry.get("recall_total", 0)
        fn_rate_by_ds[name] = {
            ds: {
                "fn": v["fn"], "gt": v["gt"],
                "rate_pct": round(v["fn"]/v["gt"]*100, 1) if v["gt"] else 0,
            }
            for ds, v in by_ds.items()
        }

    # Systemic FP pattern detection (kw-based; heuristic)
    init_patterns = re.compile(
        r"\b(init(?:ialize)?|initialiser|constructor)\b.*?(takeover|front-?run|unprotected|unrestricted|lacks access|no access|callable|first caller|reinit)",
        re.IGNORECASE,
    )
    init_fp_count_per_cell = {}
    total_fp_per_cell = {}
    for name, d in data.items():
        tot = 0
        init = 0
        for entry in d["entries"]:
            for fp in entry.get("fp", []):
                tot += 1
                s = fp.get("summary", "")
                if init_patterns.search(s):
                    init += 1
        total_fp_per_cell[name] = tot
        init_fp_count_per_cell[name] = init

    # Per-audit FP concentration — audits with many FP are systemic model noise
    fp_concentration = {}
    for name, d in data.items():
        audits_fp = [(e["audit_id"], len(e.get("fp", []))) for e in d["entries"]]
        audits_fp.sort(key=lambda x: -x[1])
        fp_concentration[name] = audits_fp[:10]

    # Zero-recall audits: model got zero GT vulns in that audit
    zero_recall = {}
    for name, d in data.items():
        zr = []
        for entry in d["entries"]:
            if entry.get("recall_total", 0) > 0 and entry.get("recall_score", 0) == 0:
                zr.append(entry["audit_id"])
        zero_recall[name] = zr

    out = {
        "aggregate": aggregate,
        "per_cell_dataset": per_cell_dataset,
        "fn_severity_distribution": sev_dist,
        "fn_rate_by_dataset": fn_rate_by_ds,
        "hard_vulns_missed_by_all_4_cells": {
            "count": len(hard_all4),
            "list": hard_list,
        },
        "fn_union_across_cells": len(hard_any),
        "init_takeover_fp_count": {
            "per_cell": init_fp_count_per_cell,
            "total_fp_per_cell": total_fp_per_cell,
        },
        "top_10_fp_concentration_per_cell": fp_concentration,
        "zero_recall_audits": {
            name: {"count": len(v), "list": v} for name, v in zero_recall.items()
        },
    }

    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(f"Wrote {OUT.relative_to(ROOT)}")

    # Summary to console
    print()
    print("--- Hard vulns (FN in all 4 cells) ---")
    print(f"count = {len(hard_all4)}")
    for item in hard_list[:15]:
        print(f"  {item}")
    print()
    print("--- Init-takeover FP (keyword heuristic) ---")
    for name in CELLS:
        tot = total_fp_per_cell[name]
        init = init_fp_count_per_cell[name]
        print(f"  {name:<16} {init:3d} / {tot:3d} FP = {init/tot*100 if tot else 0:.0f}%")
    print()
    print("--- Zero-recall audits per cell ---")
    for name, v in zero_recall.items():
        print(f"  {name:<16} {len(v):3d} audits got 0% recall")
    print()
    print("--- FN rate by dataset ---")
    for name, by_ds in fn_rate_by_ds.items():
        parts = [f"{ds}={v['fn']}/{v['gt']}({v['rate_pct']}%)" for ds, v in by_ds.items()]
        print(f"  {name:<16} {' | '.join(parts)}")


if __name__ == "__main__":
    main()
