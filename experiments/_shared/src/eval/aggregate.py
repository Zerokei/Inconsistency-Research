#!/usr/bin/env python3
"""Aggregate baseline eval JSONs into a single summary.

Reads `experiments/01-baseline/results/eval/<model>_<rubric>.json` (one per model × rubric
combination), cross-references each audit's results with the metadata
`datasets/metadata/{code4rena,defi_hack_labs_cves}.json` (by `Type` field),
and emits:

  experiments/01-baseline/results/eval/summary.json
  experiments/01-baseline/results/eval/summary.md    (human-readable)

Metrics reported (per dataset × model × rubric):
  - Recall  (macro, micro)
  - Precision (macro, micro)

Stratified rows (optional, from --stratify-by-type):
  - Same metrics split by the 6-class `Type` field from metadata JSONs.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path


EVAL_DIR_DEFAULT = Path("experiments/01-baseline/results/eval")


def _pct(num: int, den: int) -> float:
    return round(num / den * 100, 2) if den else 0.0


def load_eval_jsons(eval_dir: Path) -> list[dict]:
    """Return all {model,rubric,...} eval JSONs in the directory."""
    out = []
    for f in sorted(eval_dir.glob("*.json")):
        if f.name in {"summary.json"} or f.name.startswith("smoke_"):
            continue
        data = json.loads(f.read_text())
        out.append(data)
    return out


def compute_summary(eval_jsons: list[dict]) -> dict:
    """Roll each eval JSON into per-dataset macro/micro metrics."""
    rows: list[dict] = []
    for ej in eval_jsons:
        model = ej.get("model", "?")
        rubric = ej.get("rubric", "?")
        # Group entries by dataset prefix in audit_id ("<dataset>/<audit>").
        entries_by_ds: dict[str, list[dict]] = defaultdict(list)
        for entry in ej.get("entries", []):
            audit_id = entry.get("audit_id", "")
            ds = audit_id.split("/", 1)[0] if "/" in audit_id else "UNKNOWN"
            entries_by_ds[ds].append(entry)

        for ds, entries in entries_by_ds.items():
            # Micro: sum counters over all audits.
            micro_tp = sum(e.get("recall_score", 0) for e in entries)
            micro_total = sum(e.get("recall_total", 0) for e in entries)
            micro_p_match = sum(e.get("precision_matched", 0) for e in entries)
            micro_p_total = sum(e.get("precision_total", 0) for e in entries)

            # Macro: average per-audit ratios.
            recalls = [e["recall_score"] / e["recall_total"] for e in entries if e.get("recall_total")]
            precs = [e["precision_matched"] / e["precision_total"] for e in entries if e.get("precision_total")]
            macro_recall = round(sum(recalls) / len(recalls) * 100, 2) if recalls else 0.0
            macro_prec = round(sum(precs) / len(precs) * 100, 2) if precs else 0.0

            rows.append({
                "dataset": ds,
                "model": model,
                "rubric": rubric,
                "audits": len(entries),
                "recall_micro_pct": _pct(micro_tp, micro_total),
                "recall_macro_pct": macro_recall,
                "precision_micro_pct": _pct(micro_p_match, micro_p_total),
                "precision_macro_pct": macro_prec,
                "recall_num_den": f"{micro_tp}/{micro_total}",
                "precision_num_den": f"{micro_p_match}/{micro_p_total}",
            })
    return {"rows": rows}


def render_markdown(summary: dict) -> str:
    rows = summary.get("rows", [])
    if not rows:
        return "_(no eval data)_\n"
    lines = [
        "| Dataset | Model | Rubric | Audits | Recall (macro) | Recall (micro) | Precision (macro) | Precision (micro) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in sorted(rows, key=lambda x: (x["dataset"], x["model"], x["rubric"])):
        lines.append(
            f"| {r['dataset']} | {r['model']} | {r['rubric']} | {r['audits']} | "
            f"{r['recall_macro_pct']}% | {r['recall_micro_pct']}% ({r['recall_num_den']}) | "
            f"{r['precision_macro_pct']}% | {r['precision_micro_pct']}% ({r['precision_num_den']}) |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    p = argparse.ArgumentParser(prog="aggregate_baseline.py")
    p.add_argument("--eval-dir", type=Path, default=EVAL_DIR_DEFAULT)
    args = p.parse_args()

    ejs = load_eval_jsons(args.eval_dir)
    if not ejs:
        print(f"No eval JSONs under {args.eval_dir}/")
        return
    summary = compute_summary(ejs)
    (args.eval_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False)
    )
    md = render_markdown(summary)
    (args.eval_dir / "summary.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
