"""Enrich sampled cards with GT-derived function names and full finding text.

Reads experiments/01-baseline/docs/failure-analysis/2026-04-20-baseline-failure-sampling.json.
Writes experiments/01-baseline/docs/failure-analysis/cards_enriched.json — a single JSON blob with one entry
per card containing everything needed to classify without further file reads.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent / "datasets").is_dir() and (parent / "experiments").is_dir())
sys.path.insert(0, str(ROOT))

from src.detection.batch import parse_ground_truth  # noqa: E402

MANIFEST = ROOT / "experiments/01-baseline/docs/failure-analysis" / "2026-04-20-baseline-failure-sampling.json"
OUT = ROOT / "experiments/01-baseline/docs/failure-analysis" / "cards_enriched.json"


def extract_function_name(vuln_description: str) -> str | None:
    m = re.search(r"\*\*函数\*\*[:：]\s*`?([^\n`]+)`?", vuln_description)
    if m:
        return m.group(1).strip().strip("`").strip()
    return None


def extract_severity(vuln_description: str) -> str | None:
    m = re.search(r"\*\*严重级别\*\*[:：]\s*([^\n（(]+)", vuln_description)
    if m:
        return m.group(1).strip()
    return None


def extract_vuln_type(vuln_description: str) -> str | None:
    m = re.search(r"\*\*漏洞类型\*\*[:：]\s*([^\n]+)", vuln_description)
    if m:
        return m.group(1).strip()
    return None


def load_gt_by_audit(audit_id: str) -> dict[str, dict]:
    gt_path = ROOT / "datasets" / audit_id / "ground_truth" / "ground_truth.md"
    if not gt_path.exists():
        return {}
    vulns = parse_ground_truth(gt_path)
    out = {}
    for v in vulns:
        out[v.id] = {
            "function": extract_function_name(v.description),
            "severity": extract_severity(v.description),
            "vuln_type": extract_vuln_type(v.description),
            "description_head": v.description[:800],
        }
    return out


def load_raw_report_body(audit_id: str, model: str) -> str:
    p = ROOT / "experiments/01-baseline/results/raw" / audit_id / f"{model}.txt"
    return p.read_text(encoding="utf-8") if p.exists() else ""


def function_mentioned_in_report(report: str, fn_name: str | None) -> bool | None:
    if not fn_name:
        return None
    # be liberal: match the bare function name as a word
    bare = fn_name.split("(")[0].strip()
    if not bare:
        return None
    pattern = rf"\b{re.escape(bare)}\b"
    return bool(re.search(pattern, report))


def main() -> None:
    manifest = json.loads(MANIFEST.read_text())

    gt_cache: dict[str, dict] = {}
    raw_cache: dict[tuple[str, str], str] = {}

    def get_gt(audit_id: str) -> dict:
        if audit_id not in gt_cache:
            gt_cache[audit_id] = load_gt_by_audit(audit_id)
        return gt_cache[audit_id]

    def get_raw(audit_id: str, model: str) -> str:
        key = (audit_id, model)
        if key not in raw_cache:
            raw_cache[key] = load_raw_report_body(audit_id, model)
        return raw_cache[key]

    enriched: dict[str, list] = {"fn": [], "fp": [], "delta": []}

    # FN + FP cards
    for cell_name, cell_data in manifest["cells"].items():
        model = cell_name.split("-")[0]
        model_full = "claude-opus-4.7" if model == "claude" else "gpt-codex-5.3"

        for card in cell_data["fn"]:
            vuln_id = card["payload"]["vuln_id"]
            gt = get_gt(card["audit_id"])
            gt_entry = gt.get(vuln_id, {})
            fn_name = gt_entry.get("function")
            report = get_raw(card["audit_id"], model_full)
            enriched["fn"].append({
                "cell": cell_name,
                "audit_id": card["audit_id"],
                "dataset": card["dataset"],
                "rank": card["rank"],
                "pool_size": card["pool_size"],
                "vuln_id": vuln_id,
                "gt_function": fn_name,
                "gt_severity": gt_entry.get("severity"),
                "gt_vuln_type": gt_entry.get("vuln_type"),
                "gt_description_head": gt_entry.get("description_head"),
                "judge_reasoning": card["payload"].get("reasoning", ""),
                "fn_name_in_report": function_mentioned_in_report(report, fn_name),
                "report_length": len(report),
                "report_empty": len(report) < 80,
                "eval_json": card["eval_json"],
                "raw_report": card["raw_report"],
            })

        for card in cell_data["fp"]:
            enriched["fp"].append({
                "cell": cell_name,
                "audit_id": card["audit_id"],
                "dataset": card["dataset"],
                "rank": card["rank"],
                "pool_size": card["pool_size"],
                "finding_id": card["payload"]["finding_id"],
                "finding_summary": card["payload"]["summary"],
                "eval_json": card["eval_json"],
                "raw_report": card["raw_report"],
            })

    # Delta cards
    for model_key, delta_list in manifest["delta"].items():
        for card in delta_list:
            gt = get_gt(card["audit_id"])
            gt_entry = gt.get(card["vuln_id"], {})
            enriched["delta"].append({
                "model": card["model"],
                "audit_id": card["audit_id"],
                "dataset": card["dataset"],
                "vuln_id": card["vuln_id"],
                "rank": card["rank"],
                "pool_size": card["pool_size"],
                "gt_function": gt_entry.get("function"),
                "gt_severity": gt_entry.get("severity"),
                "lenient_tp_reasoning": card["lenient_tp_reasoning"],
                "strict_fn_reasoning": card["strict_fn_reasoning"],
                "lenient_matched_ids": card["lenient_matched_ids"],
                "raw_report": card["raw_report"],
            })

    OUT.write_text(json.dumps(enriched, indent=2, ensure_ascii=False))
    print(f"Wrote {OUT.relative_to(ROOT)}")
    print(f"FN cards: {len(enriched['fn'])}")
    print(f"FP cards: {len(enriched['fp'])}")
    print(f"Delta cards: {len(enriched['delta'])}")
    # sanity: how many FN have function name resolved?
    resolved = sum(1 for c in enriched["fn"] if c["gt_function"])
    print(f"FN with gt_function resolved: {resolved}/{len(enriched['fn'])}")


if __name__ == "__main__":
    main()
