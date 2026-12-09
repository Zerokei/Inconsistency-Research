"""Build the work-list for the 2026-05-29 per-case FN/FP deep-review workflow.

Scope: LENIENT rubric, all 3 models (claude-opus-4.7, gpt-codex-5.3, glm-5.1).
Lenient is the canonical recall/precision; strict-only deltas are handled
separately (judge-reliability) via src/analysis/delta_labels.py.

Two work-unit kinds:
  FN unit  = one unique (audit_id, vuln_id) that >=1 model missed (lenient FN).
             Carries every model's report path + judge reasoning, plus which
             models DID detect it (lenient TP), plus any prior coarse label.
  FP unit  = one audit_id, batching ALL its lenient FP findings across models
             (so the agent reads GT+source once and triages many findings).

Outputs (under experiments/01-baseline/docs/failure-analysis/deep-review-2026-05-29/):
  work_list.json   full payload (on disk; agents may read for detail)
  args.json        compact payload to pass as Workflow `args`
  stats.json       summary counts
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent / "datasets").is_dir() and (parent / "experiments").is_dir())
EVAL = ROOT / "experiments/01-baseline/results/eval"
OUT = ROOT / "experiments/01-baseline/docs/failure-analysis/deep-review-2026-05-29"
CARDS = ROOT / "experiments/01-baseline/docs/failure-analysis/cards_enriched.json"

MODEL_FILE = {
    "claude-opus-4.7": "claude-opus-4.7.txt",
    "gpt-codex-5.3": "gpt-codex-5.3.txt",
    "glm-5.1": "glm-5.1.txt",
}
LENIENT = {
    "claude-opus-4.7": EVAL / "claude-opus-4.7_lenient.json",
    "gpt-codex-5.3": EVAL / "gpt-codex-5.3_lenient.json",
    "glm-5.1": EVAL / "glm-5.1_lenient.json",
}


def report_path(audit_id: str, model: str) -> str:
    return f"experiments/01-baseline/results/raw/{audit_id}/{MODEL_FILE[model]}"


def gt_path(audit_id: str) -> str:
    return f"datasets/{audit_id}/ground_truth/ground_truth.md"


def source_dir(audit_id: str) -> str:
    return f"datasets/{audit_id}/source_code"


def clip(s: str | None, n: int) -> str:
    s = (s or "").strip().replace("\n", " ")
    return s if len(s) <= n else s[: n - 1] + "…"


def load_prior_labels():
    """Join coarse labels (fn_labels/fp_labels) onto (audit,vuln)/(audit,fid,model)."""
    from src.analysis import fn_labels, fp_labels

    cards = json.loads(CARDS.read_text())
    cell_model = {
        "claude-lenient": "claude-opus-4.7", "claude-strict": "claude-opus-4.7",
        "codex-lenient": "gpt-codex-5.3", "codex-strict": "gpt-codex-5.3",
    }
    fn_prior: dict[tuple, list] = defaultdict(list)
    for i, card in enumerate(cards["fn"]):
        if i in fn_labels.LABELS:
            code, note = fn_labels.LABELS[i]
            fn_prior[(card["audit_id"], card["vuln_id"])].append(
                {"cell": card["cell"], "code": code, "note": note}
            )
    fp_prior: dict[tuple, list] = defaultdict(list)
    for i, card in enumerate(cards["fp"]):
        if i in fp_labels.LABELS:
            code, note = fp_labels.LABELS[i]
            m = cell_model.get(card["cell"])
            fp_prior[(card["audit_id"], card["finding_id"], m)].append(
                {"cell": card["cell"], "code": code, "note": note}
            )
    return fn_prior, fp_prior


def main() -> None:
    fn_prior, fp_prior = load_prior_labels()

    data = {m: json.loads(p.read_text()) for m, p in LENIENT.items()}

    # ---- FN units: unique (audit, vuln) missed by >=1 model under lenient ----
    fn_missed: dict[tuple, dict] = {}
    fn_detected: dict[tuple, list] = defaultdict(list)
    fn_gt_hint: dict[tuple, dict] = {}
    for model, d in data.items():
        for e in d["entries"]:
            aid = e["audit_id"]
            for f in e.get("fn", []):
                key = (aid, f["vuln_id"])
                fn_missed.setdefault(key, {"miss": []})
                fn_missed[key]["miss"].append(
                    {"model": model, "report_path": report_path(aid, model),
                     "judge_reason": clip(f.get("reasoning"), 320)}
                )
            for t in e.get("tp", []):
                fn_detected[(aid, t["vuln_id"])].append(model)

    # gt hints from sampled cards
    cards = json.loads(CARDS.read_text())
    for card in cards["fn"]:
        key = (card["audit_id"], card["vuln_id"])
        fn_gt_hint.setdefault(key, {
            "gt_function": card.get("gt_function"),
            "gt_vuln_type": card.get("gt_vuln_type"),
            "gt_severity": card.get("gt_severity"),
        })

    fn_units = []
    for i, (key, info) in enumerate(sorted(fn_missed.items())):
        aid, vid = key
        hint = fn_gt_hint.get(key, {})
        fn_units.append({
            "idx": i, "audit_id": aid, "dataset": aid.split("/", 1)[0],
            "vuln_id": vid,
            "gt_function": hint.get("gt_function"),
            "gt_vuln_type": hint.get("gt_vuln_type"),
            "gt_severity": hint.get("gt_severity"),
            "gt_path": gt_path(aid), "source_dir": source_dir(aid),
            "missed_by": info["miss"],
            "detected_by": sorted(set(fn_detected.get(key, []))),
            "prior_label": fn_prior.get(key, []),
        })

    # ---- FP units: per audit, batch all lenient FP findings across models ----
    fp_by_audit: dict[str, list] = defaultdict(list)
    for model, d in data.items():
        for e in d["entries"]:
            aid = e["audit_id"]
            for f in e.get("fp", []):
                fid = f["finding_id"]
                fp_by_audit[aid].append({
                    "model": model, "finding_id": fid,
                    "summary": clip(f.get("summary"), 400),
                    "report_path": report_path(aid, model),
                    "prior_label": fp_prior.get((aid, fid, model), []),
                })

    fp_units = []
    for i, (aid, findings) in enumerate(sorted(fp_by_audit.items())):
        fp_units.append({
            "idx": i, "audit_id": aid, "dataset": aid.split("/", 1)[0],
            "gt_path": gt_path(aid), "source_dir": source_dir(aid),
            "n_findings": len(findings),
            "findings": findings,
        })

    OUT.mkdir(parents=True, exist_ok=True)
    work = {"fn_units": fn_units, "fp_units": fp_units}
    (OUT / "work_list.json").write_text(json.dumps(work, ensure_ascii=False, indent=2))

    # per-unit files (each agent reads only its own small file) + slim index
    fn_dir = OUT / "fn"; fp_dir = OUT / "fp"
    fn_dir.mkdir(exist_ok=True); fp_dir.mkdir(exist_ok=True)
    rel = lambda p: str(p.relative_to(ROOT))
    fn_index, fp_index = [], []
    for u in fn_units:
        p = fn_dir / f"{u['idx']:02d}.json"
        p.write_text(json.dumps(u, ensure_ascii=False, indent=2))
        fn_index.append({"idx": u["idx"], "audit_id": u["audit_id"],
                         "vuln_id": u["vuln_id"], "unit_path": rel(p)})
    for u in fp_units:
        p = fp_dir / f"{u['idx']:02d}.json"
        p.write_text(json.dumps(u, ensure_ascii=False, indent=2))
        fp_index.append({"idx": u["idx"], "audit_id": u["audit_id"],
                         "n_findings": u["n_findings"], "unit_path": rel(p)})
    slim = {"fn": fn_index, "fp": fp_index}
    (OUT / "args.json").write_text(json.dumps(slim, ensure_ascii=False))

    stats = {
        "fn_units": len(fn_units),
        "fp_audit_units": len(fp_units),
        "fp_findings_total": sum(u["n_findings"] for u in fp_units),
        "fn_with_prior_label": sum(1 for u in fn_units if u["prior_label"]),
        "fp_findings_with_prior_label": sum(
            1 for u in fp_units for f in u["findings"] if f["prior_label"]),
        "args_bytes": (OUT / "args.json").stat().st_size,
    }
    (OUT / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2))
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
