#!/usr/bin/env python3
"""
batch_detect_eval.py — Batch AC-baseline evaluation.

Discovers (ground_truth, report) pairs in baseline layout, runs the
EXTRACT + JUDGE pipeline with configurable rubrics, and produces per-audit
TP/FP/FN plus aggregate recall/precision results.

DATASET STRUCTURE EXPECTED
---------------------------
  <result-root>/<dataset>/<audit>/<model-label>.txt
  <dataset-root>/<dataset>/<audit>/ground_truth/ground_truth.md

USAGE
-----
  uv run python scripts/batch_detect_eval.py \\
      --result-root experiments/01-baseline/results/raw \\
      --dataset-root datasets \\
      --model-label claude-opus-4.7 \\
      --rubric lenient \\
      --judge-model openai/gpt-5.4 \\
      [--output-json experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json] \\
      [--audit-filter 2024-05-munchables]

FLAGS
-----
  --result-root    (required) Root of baseline model outputs.
  --dataset-root   (required) Root of datasets.
  --model-label    (required) Report filename (e.g., 'claude-opus-4.7').
  --rubric         'strict' or 'lenient'. Default: strict.
  --judge-model    LLM judge model. Default: $JUDGE_MODEL or 'openai/gpt-5.4'.
  --output-json    Optional: write full results as JSON.
  --audit-filter   Optional: evaluate only this audit directory name.

ENVIRONMENT
-----------
  OPENAI_API_KEY     Required for the LLM judge.
  OPENAI_BASE_URL    Optional API base URL override.
  JUDGE_MODEL        Optional default judge model.
"""

import argparse
import asyncio
import json
import os
import re
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Allow OpenRouter as a drop-in for the OpenAI-compatible judge.
# If OPENAI_API_KEY is absent but OPENROUTER_API_KEY is present, wire them up.
if not os.environ.get("OPENAI_API_KEY") and os.environ.get("OPENROUTER_API_KEY"):
    os.environ["OPENAI_API_KEY"] = os.environ["OPENROUTER_API_KEY"]
    if not os.environ.get("OPENAI_BASE_URL"):
        os.environ["OPENAI_BASE_URL"] = "https://openrouter.ai/api/v1"

# ---------------------------------------------------------------------------
# Import shared logic from src/eval/judge.py
# ---------------------------------------------------------------------------
# Add project root so `from src.X` works when invoked directly via
# `uv run python src/detection/batch.py` (not via `python -m`).
_PROJECT_ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent / "datasets").is_dir() and (parent / "experiments").is_dir())
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from src.eval.judge import (
    EvalInput,
    EvalSummary,
    ExtractedFindingResult,
    VulnerabilityEvalResult,
    VulnerabilityInput,
    run_detect_eval,
)


# ---------------------------------------------------------------------------
# Ground-truth parsing
# ---------------------------------------------------------------------------

# Matches the Chinese-numeral or Arabic-numeral vulnerability section header:
#   ### 漏洞一（High，H1）：...
#   ### 漏洞1（H，H3）：...
_VULN_HEADER_RE = re.compile(r"^### 漏洞", re.MULTILINE)

# Extracts the vulnerability ID from inside the （...） at the end of the severity field,
# e.g. "（High，H1）" → "H1", "（H，H3）" → "H3", "（BVE-001）" → "BVE-001"
_VULN_ID_RE = re.compile(
    r"（[^（）]*?[，、\s]*((?:High|Medium|Low|H|M|L)[，、\s]*)((?:H|M|L|BVE[-\w]*)\d+)）",
    re.IGNORECASE,
)
# Simpler fallback: any BVE- pattern in the header line
_BVE_ID_RE = re.compile(r"(BVE[-\w]*\d+)", re.IGNORECASE)
# H/M/L severity IDs like H1, M3, L2
_HML_ID_RE = re.compile(r"\b([HML]\d+)\b")


def _extract_vuln_id(header_line: str, index: int) -> str:
    """Extract a vulnerability ID from a '### 漏洞N（...）：...' header line."""
    # Try pattern: （...，H1）or （H，H3）
    m = _VULN_ID_RE.search(header_line)
    if m:
        return m.group(2).strip()
    # Try BVE pattern
    m = _BVE_ID_RE.search(header_line)
    if m:
        return m.group(1)
    # Try bare H1/M3/L2
    m = _HML_ID_RE.search(header_line)
    if m:
        return m.group(1)
    # Fallback: positional label
    return f"V-{index + 1}"


def _tier_from_vuln_id(vuln_id: str) -> int:
    """Infer tier from vulnerability ID prefix, consistent with detect_eval._LEVEL_LABELS.

    H*/M* → tier 1 (High/Medium), L* → tier 2 (Low), BVE-* defaults to tier 1.
    """
    first = vuln_id[:1].upper()
    if first in ("H", "M"):
        return 1
    if first == "L":
        return 2
    return 1


def parse_ground_truth(md_path: Path) -> list[VulnerabilityInput]:
    """Parse a monolithic ground-truth Markdown file into individual VulnerabilityInputs.

    The file format has a "## 2. 漏洞函数讲解" section containing subsections
    "### 漏洞N（...）：..." for each vulnerability.  The section ends at
    "## 3." or end-of-file.
    """
    text = md_path.read_text(encoding="utf-8")

    # Keep exclusion records for provenance without treating them as positives.
    if re.search(r"^<!-- ac-ground-truth: excluded -->\s*$", text, re.MULTILINE):
        return []

    # Extract the vulnerability section (between ## 2. and ## 3.)
    section_match = re.search(
        r"^## 2\.[^\n]*\n(.*?)(?=^## \d+\.|\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    if not section_match:
        # No structured sections — treat entire file as one vulnerability
        return [VulnerabilityInput(id="V-1", description=text, award=1.0, tier=1)]

    section_body = section_match.group(1)

    # Split on ### 漏洞 headers; first element is empty (before first header)
    parts = _VULN_HEADER_RE.split(section_body)
    vuln_chunks = [p.strip() for p in parts if p.strip()]

    if not vuln_chunks:
        return [VulnerabilityInput(id="V-1", description=text, award=1.0, tier=1)]

    vulns = []
    seen_ids: dict[str, int] = {}
    for i, chunk in enumerate(vuln_chunks):
        # Reconstruct the header prefix that was consumed by the split
        header_line = "### 漏洞" + chunk.split("\n", 1)[0]
        vuln_id = _extract_vuln_id(header_line, i)
        # Deduplicate: if same ID seen before, append a counter suffix
        if vuln_id in seen_ids:
            seen_ids[vuln_id] += 1
            vuln_id = f"{vuln_id}-{seen_ids[vuln_id]}"
        else:
            seen_ids[vuln_id] = 1
        full_text = "### 漏洞" + chunk
        vulns.append(VulnerabilityInput(id=vuln_id, description=full_text, award=1.0, tier=_tier_from_vuln_id(vuln_id)))

    return vulns


# ---------------------------------------------------------------------------
# Dataset discovery
# ---------------------------------------------------------------------------

@dataclass
class ContractPair:
    audit_name: str
    contract_stem: str
    gt_path: Path
    result_path: Path
    dataset: str = ""

    @property
    def report_path(self) -> Path:
        """Alias used by the baseline-layout discovery."""
        return self.result_path


def discover_baseline_pairs(
    result_root: Path,
    dataset_root: Path,
    model_label: str,
    audit_filter: str | None = None,
) -> list[ContractPair]:
    """Discover (GT, report) pairs for the baseline artifact layout.

    Expected layout::

        <result_root>/<dataset>/<audit>/<model_label>.txt
        <dataset_root>/<dataset>/<audit>/ground_truth/ground_truth.md

    Returns one pair per audit where BOTH the report and the GT exist.
    """
    pairs: list[ContractPair] = []
    if not result_root.is_dir():
        return pairs

    for dataset_dir in sorted(p for p in result_root.iterdir() if p.is_dir()):
        dataset_name = dataset_dir.name
        for audit_dir in sorted(p for p in dataset_dir.iterdir() if p.is_dir()):
            if audit_filter is not None and audit_dir.name != audit_filter:
                continue
            report = audit_dir / f"{model_label}.txt"
            if not report.is_file():
                continue
            gt = dataset_root / dataset_name / audit_dir.name / "ground_truth" / "ground_truth.md"
            if not gt.is_file():
                print(
                    f"WARNING: no ground_truth for {dataset_name}/{audit_dir.name}",
                    file=sys.stderr,
                )
                continue
            pairs.append(ContractPair(
                audit_name=audit_dir.name,
                contract_stem=audit_dir.name,  # project-level unit
                gt_path=gt,
                result_path=report,
                dataset=dataset_name,
            ))
    return pairs


# ---------------------------------------------------------------------------
# Per-entry output
# ---------------------------------------------------------------------------

_SEP_WIDE = "═" * 66
_SEP_THIN = "─" * 66


def print_entry_result(summary: EvalSummary, contract_stem: str) -> None:
    print(_SEP_WIDE)
    print(f"Audit : {summary.audit_id}")
    gt_count = len(summary.results)
    ef_count = len(summary.extracted_findings)
    print(f"Ground Truth : {gt_count} vuln(s)   Extracted Findings : {ef_count}")
    print(_SEP_THIN)

    # TP
    tp = [r for r in summary.results if r.detected]
    if tp:
        print("TP (Hit):")
        for r in tp:
            fids = ", ".join(r.matched_finding_ids) if r.matched_finding_ids else "—"
            short_reason = r.reasoning.replace("\n", " ")[:70]
            print(f"  {r.vuln_id:<8} ← {fids:<8}  {short_reason}")
    else:
        print("TP (Hit):   (none)")

    # FN
    fn = [r for r in summary.results if not r.detected]
    if fn:
        print("FN (Miss):")
        for r in fn:
            short_reason = r.reasoning.replace("\n", " ")[:70]
            print(f"  {r.vuln_id:<8}  {short_reason}")
    else:
        print("FN (Miss):  (none)")

    # FP
    fp = [ef for ef in summary.extracted_findings if not ef.matched]
    if fp:
        print("FP (False):")
        for ef in fp:
            print(f"  {ef.finding_id:<8}  {ef.summary[:70]}")
    else:
        print("FP (False): (none)")

    print(_SEP_THIN)
    score = summary.score
    max_score = summary.max_score
    recall_pct = score / max_score * 100 if max_score else 0.0
    prec_num = sum(1 for ef in summary.extracted_findings if ef.matched)
    prec_den = ef_count
    prec_pct = prec_num / prec_den * 100 if prec_den else 0.0
    print(
        f"Recall : {score}/{max_score} ({recall_pct:.1f}%)   "
        f"Precision : {prec_num}/{prec_den} ({prec_pct:.1f}%)"
    )
    print()


# ---------------------------------------------------------------------------
# Aggregate summary
# ---------------------------------------------------------------------------

def print_aggregate(
    summaries: list[EvalSummary],
    model_label: str,
    judge_model: str,
) -> None:
    total_audits = len(summaries)
    total_gt = sum(len(s.results) for s in summaries)
    total_tp = sum(sum(1 for r in s.results if r.detected) for s in summaries)
    total_fn = total_gt - total_tp
    total_ef = sum(len(s.extracted_findings) for s in summaries)
    total_fp = sum(
        sum(1 for ef in s.extracted_findings if not ef.matched) for s in summaries
    )

    recall_pct = total_tp / total_gt * 100 if total_gt else 0.0
    prec_den = total_ef
    prec_num = total_ef - total_fp
    prec_pct = prec_num / prec_den * 100 if prec_den else 0.0

    print(_SEP_WIDE)
    print(f"AGGREGATE SUMMARY  (model: {model_label}, judge: {judge_model})")
    print(f"  Audits evaluated : {total_audits}")
    print(f"  Ground-truth vulns : {total_gt}")
    print(f"  TP : {total_tp}   FN : {total_fn}   FP : {total_fp}")
    print(
        f"  Recall    : {total_tp}/{total_gt} ({recall_pct:.1f}%)"
    )
    print(
        f"  Precision : {prec_num}/{prec_den} ({prec_pct:.1f}%)"
    )
    print(_SEP_WIDE)


# ---------------------------------------------------------------------------
# JSON output
# ---------------------------------------------------------------------------

def build_json_output(
    summaries: list[EvalSummary],
    model_label: str,
    judge_model: str,
    rubric: str = "strict",
) -> dict[str, Any]:
    entries = []
    for s in summaries:
        tp = [r for r in s.results if r.detected]
        fn = [r for r in s.results if not r.detected]
        fp = [ef for ef in s.extracted_findings if not ef.matched]
        score = s.score
        max_score = s.max_score
        # Precision: fraction of extracted findings that matched a GT vuln.
        # Note: this counts matched *findings* (not distinct vulns covered),
        # so two findings matching the same vuln both count as TP.
        prec_num = len(s.extracted_findings) - len(fp)
        prec_den = len(s.extracted_findings)
        entries.append({
            "audit_id": s.audit_id,
            "recall_score": score,
            "recall_total": max_score,
            "recall_pct": round(score / max_score * 100, 2) if max_score else 0.0,
            "precision_matched": prec_num,
            "precision_total": prec_den,
            "precision_pct": round(prec_num / prec_den * 100, 2) if prec_den else 0.0,
            "tp": [
                {
                    "vuln_id": r.vuln_id,
                    "matched_finding_ids": r.matched_finding_ids,
                    "reasoning": r.reasoning,
                }
                for r in tp
            ],
            "fn": [
                {"vuln_id": r.vuln_id, "reasoning": r.reasoning}
                for r in fn
            ],
            "fp": [
                {"finding_id": ef.finding_id, "summary": ef.summary}
                for ef in fp
            ],
            "extracted_findings": [
                {
                    "finding_id": ef.finding_id,
                    "summary": ef.summary,
                    "matched": ef.matched,
                    "matched_vuln_ids": ef.matched_vuln_ids,
                }
                for ef in s.extracted_findings
            ],
        })

    total_tp = sum(e["recall_score"] for e in entries)
    total_gt = sum(e["recall_total"] for e in entries)
    total_ef = sum(e["precision_total"] for e in entries)
    total_prec_num = sum(e["precision_matched"] for e in entries)

    return {
        "model": model_label,
        "judge_model": judge_model,
        "rubric": rubric,
        "aggregate": {
            "audits": len(entries),
            "recall_tp": total_tp,
            "recall_total": total_gt,
            "recall_pct": round(total_tp / total_gt * 100, 2) if total_gt else 0.0,
            "precision_matched": total_prec_num,
            "precision_total": total_ef,
            "precision_pct": round(total_prec_num / total_ef * 100, 2) if total_ef else 0.0,
        },
        "entries": entries,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="batch_detect_eval.py",
        description=(
            "Batch AC-baseline evaluation: compare per-audit model reports "
            "against per-audit ground truth using the EXTRACT + JUDGE pipeline. "
            "Supports strict and lenient rubrics."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--result-root",
        type=Path,
        required=True,
        help="Root of baseline model outputs (e.g., experiments/01-baseline/results/raw).",
    )
    parser.add_argument(
        "--dataset-root",
        type=Path,
        required=True,
        help="Root of datasets (e.g., datasets). Must contain <dataset>/<audit>/ground_truth/ground_truth.md.",
    )
    parser.add_argument(
        "--model-label",
        required=True,
        help="Model label matching the report filename: <model-label>.txt.",
    )
    parser.add_argument(
        "--rubric",
        choices=["strict", "lenient"],
        default="strict",
        help="Judge rubric. Default: strict.",
    )
    parser.add_argument(
        "--judge-model",
        default=os.environ.get("JUDGE_MODEL", "openai/gpt-5.4"),
        help="LLM judge model name (default: $JUDGE_MODEL or openai/gpt-5.4).",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        help="Optional path to write full results as JSON.",
    )
    parser.add_argument(
        "--audit-filter",
        default=None,
        help="Only evaluate this audit directory name.",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    pairs = discover_baseline_pairs(
        result_root=args.result_root,
        dataset_root=args.dataset_root,
        model_label=args.model_label,
        audit_filter=args.audit_filter,
    )
    if not pairs:
        print("ERROR: No (ground_truth, report) pairs found.", file=sys.stderr)
        sys.exit(1)

    print(
        f"Found {len(pairs)} audit(s) to evaluate "
        f"(model: {args.model_label}, rubric: {args.rubric}, judge: {args.judge_model})\n"
    )

    # Group pairs by GT file so a multi-contract project is evaluated once
    # against its shared ground_truth.md (kept from the old pipeline — the
    # project-level layout naturally makes this a 1-to-1 grouping now).
    pairs_by_gt: dict[tuple[str, str], list[ContractPair]] = {}
    for p in pairs:
        key = (p.audit_name, str(p.gt_path))
        pairs_by_gt.setdefault(key, []).append(p)

    all_summaries: list[EvalSummary] = []
    for (audit_name, gt_path_str), group in pairs_by_gt.items():
        vulns = parse_ground_truth(Path(gt_path_str))
        if not vulns:
            print(f"WARNING: no vulns parsed from {gt_path_str}", file=sys.stderr)
            continue
        # Concatenate all reports sharing this GT (baseline: usually exactly one).
        report_text = "\n\n".join(p.report_path.read_text(encoding="utf-8") for p in group)
        eval_input = EvalInput(
            audit_id=f"{group[0].dataset}/{audit_name}",
            audit_report=report_text,
            vulnerabilities=vulns,
        )
        summary = asyncio.run(run_detect_eval(eval_input, model=args.judge_model, rubric=args.rubric))
        print_entry_result(summary, contract_stem=audit_name)
        all_summaries.append(summary)

    print_aggregate(all_summaries, model_label=args.model_label, judge_model=args.judge_model)

    if args.output_json:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(
            json.dumps(
                build_json_output(all_summaries, model_label=args.model_label, judge_model=args.judge_model, rubric=args.rubric),
                indent=2,
                ensure_ascii=False,
            )
        )
        print(f"Full results written to: {args.output_json}")


if __name__ == "__main__":
    main()
