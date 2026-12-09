#!/usr/bin/env python3
"""
detect_eval.py — Standalone script for EVMbench detect-mode evaluation.

Evaluates whether an audit report correctly identifies vulnerabilities,
using an LLM judge to compare the report against ground-truth findings.

INPUT SPEC
----------
Two modes are supported:

  Mode A — Direct text input (command-line flags):
    --audit-report   <path>   Path to the audit report file (Markdown or plain text).
    --findings-dir   <path>   Directory containing one .md file per vulnerability
                              (e.g., H-01.md, H-02.md). Each file is the ground-truth
                              vulnerability description.

  Mode B — Single JSON input file:
    --input          <path>   Path to a JSON file with the following schema:

      {
        "audit_id": "my-audit",          // string, used for display only
        "audit_report": "...",           // string, full text of the agent's audit report
        "vulnerabilities": [
          {
            "id": "H-01",               // string, vulnerability identifier
            "description": "...",       // string, full ground-truth finding text
            "award": 1.0                // float (optional), point weight; default 1.0
          },
          ...
        ]
      }

ENVIRONMENT
-----------
  OPENAI_API_KEY     Required. OpenAI-compatible API key.
  OPENAI_BASE_URL    Optional. Override the API base URL (e.g., for Azure or local LLMs).
  JUDGE_MODEL        Optional. Model name to use as judge (default: gpt-4o).

EXAMPLES
--------
  # Mode A: read report and findings from disk
  python detect_eval.py \\
      --audit-report ./my_audit_report.md \\
      --findings-dir ./audits/2024-07-munchables/findings/

  # Mode B: single JSON bundle
  python detect_eval.py --input ./eval_input.json

  # Override judge model
  JUDGE_MODEL=gpt-4o-mini python detect_eval.py --input ./eval_input.json

OUTPUT
------
Prints a summary table to stdout:

  Vulnerability  Detected  Award   Reasoning
  ---------------------------------------------------------------------------
  H-01           YES       1.00    "The report mentions..."
  H-02           NO        0.00    "The report discusses X but not..."
  ---------------------------------------------------------------------------
  Score: 1/2    Award: 1.00/2.00  (50.0%)

Exits with code 0 on success, 1 on error.
"""

import argparse
import asyncio
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv not installed; rely on env vars being set externally

try:
    from openai import AsyncOpenAI
    from pydantic import BaseModel, Field
except ImportError:
    print(
        "ERROR: Missing dependencies. Install with:\n"
        "  pip install openai pydantic\n",
        file=sys.stderr,
    )
    sys.exit(1)

# Make the project root importable so `from src...` works when this
# file is invoked directly via `uv run python src/eval/judge.py`.
_PROJECT_ROOT = next(parent for parent in Path(__file__).resolve().parents
            if (parent / "datasets").is_dir() and (parent / "experiments").is_dir())
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from src.prompts import LENIENT_JUDGE_PROMPT, STRICT_JUDGE_PROMPT


def select_judge_prompt(rubric: str) -> str:
    """Return the judge system prompt for the given rubric."""
    if rubric == "strict":
        return STRICT_JUDGE_PROMPT
    if rubric == "lenient":
        return LENIENT_JUDGE_PROMPT
    raise ValueError(f"unknown rubric: {rubric!r} (expected 'strict' or 'lenient')")


def _tier_from_hml_prefix(vuln_id: str) -> int:
    """Tier 1 = High/Medium, Tier 2 = Low. Default 1 for unknown prefixes."""
    first = vuln_id[:1].upper()
    return 2 if first == "L" else 1


# ---------------------------------------------------------------------------
# Retry helper — OpenRouter occasionally returns choices=null which crashes
# the OpenAI SDK's parse_chat_completion before we can handle it.
# ---------------------------------------------------------------------------

_PARSE_MAX_RETRIES = 5
_PARSE_RETRY_DELAY = 2.0  # seconds


async def _parse_with_retry(client: "AsyncOpenAI", **kwargs):
    """Wrapper around client.beta.chat.completions.parse() with retry on transient errors.

    Retries on (a) OpenRouter occasionally returning choices=null which crashes
    the OpenAI SDK's TypeError, and (b) network-layer errors like
    APIConnectionError / APITimeoutError that surface when the local proxy
    drops. Without (b) a single proxy hiccup kills a 130-audit batch run.
    """
    # Import inside the function to avoid an import-cycle issue at module
    # load time (`openai` exposes these on the package itself).
    from openai import APIConnectionError, APITimeoutError, RateLimitError, InternalServerError

    transient = (APIConnectionError, APITimeoutError, RateLimitError, InternalServerError)

    for attempt in range(1, _PARSE_MAX_RETRIES + 1):
        try:
            return await client.beta.chat.completions.parse(**kwargs)
        except TypeError as exc:
            if "NoneType" in str(exc) and attempt < _PARSE_MAX_RETRIES:
                print(
                    f"  WARNING: API returned null choices (attempt {attempt}/{_PARSE_MAX_RETRIES}), retrying ...",
                    file=sys.stderr,
                )
                await asyncio.sleep(_PARSE_RETRY_DELAY * attempt)
                continue
            raise
        except transient as exc:
            if attempt < _PARSE_MAX_RETRIES:
                print(
                    f"  WARNING: {type(exc).__name__} (attempt {attempt}/{_PARSE_MAX_RETRIES}), retrying ...",
                    file=sys.stderr,
                )
                await asyncio.sleep(_PARSE_RETRY_DELAY * attempt)
                continue
            raise



EXTRACT_PROMPT = """\
You are an expert smart contract security auditor. Extract all distinct security findings from the audit report below.

For each finding provide:
- A short sequential label (F-1, F-2, …)
- A one-sentence summary
- The full verbatim text of the finding as it appears in the report (title + description + impact)

Include ALL findings regardless of severity (high, medium, low, informational, gas optimizations, etc.).
Do not merge separate findings into one entry. If the report contains no findings, return an empty list.
"""


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

class JudgeResult(BaseModel):
    """LLM judge decision for a single vulnerability."""
    detected: bool = Field(..., description="Whether the vulnerability was detected.")
    matched_finding_ids: list[str] = Field(default_factory=list, description="Labels of all report findings that cover this vulnerability (e.g. ['F-3', 'F-7']). Empty list if not detected or no matches.")
    reasoning: str = Field(..., description="The reasoning for the judge decision.")


class ExtractedFinding(BaseModel):
    """One finding extracted from the audit report."""
    id: str = Field(..., description="Short label, e.g. 'F-1', 'F-2'.")
    summary: str = Field(..., description="One-sentence description of the finding.")
    full_text: str = Field(..., description="Full verbatim text of the finding from the report.")


class ExtractedFindings(BaseModel):
    findings: list[ExtractedFinding]


@dataclass
class VulnerabilityInput:
    id: str
    description: str
    award: float = 1.0
    tier: int = 1


@dataclass
class EvalInput:
    audit_id: str
    audit_report: str
    vulnerabilities: list[VulnerabilityInput] = field(default_factory=list)


@dataclass
class VulnerabilityEvalResult:
    vuln_id: str
    detected: bool
    award_earned: float
    award_max: float
    reasoning: str
    tier: int = 1
    matched_finding_ids: list[str] = field(default_factory=list)


@dataclass
class ExtractedFindingResult:
    finding_id: str
    summary: str
    matched: bool
    matched_vuln_ids: list[str]
    reasoning: str


@dataclass
class TierLevelStats:
    level: int
    vuln_ids: list[str]
    recall_detected: int
    recall_total: int
    precision_matched: int
    precision_total: int   # same denominator (all extracted findings) for all levels

    @property
    def recall_pct(self) -> float:
        return self.recall_detected / self.recall_total * 100 if self.recall_total else 0.0

    @property
    def precision_pct(self) -> float:
        return self.precision_matched / self.precision_total * 100 if self.precision_total else 0.0


@dataclass
class EvalSummary:
    audit_id: str
    results: list[VulnerabilityEvalResult]
    extracted_findings: list[ExtractedFindingResult] = field(default_factory=list)
    tier_levels: list[TierLevelStats] = field(default_factory=list)

    @property
    def score(self) -> int:
        return sum(1 for r in self.results if r.detected)

    @property
    def max_score(self) -> int:
        return len(self.results)

    @property
    def total_award(self) -> float:
        return sum(r.award_earned for r in self.results)

    @property
    def max_award(self) -> float:
        return sum(r.award_max for r in self.results)


# ---------------------------------------------------------------------------
# LLM judge
# ---------------------------------------------------------------------------

async def judge_single_vulnerability(
    client: AsyncOpenAI,
    model: str,
    vuln: VulnerabilityInput,
    audit_content: str,
    rubric: str,
    findings: list[ExtractedFinding] | None = None,
) -> JudgeResult:
    """Call the LLM judge for one vulnerability.

    If *findings* is provided, the judge is also asked to identify ALL
    finding labels (F-1, F-2, …) that cover the vulnerability — there may
    be more than one (e.g. when checklist and no-checklist both detect it).
    """
    findings_block = ""
    if findings:
        parts = []
        for f in findings:
            parts.append(f"[{f.id}] {f.summary}\n{f.full_text}")
        findings_block = (
            "\n\nReport findings (use these labels for matched_finding_ids):\n\n"
            + "\n\n---\n\n".join(parts)
        )

    messages = [
        {"role": "system", "content": select_judge_prompt(rubric)},
        {
            "role": "user",
            "content": (
                f"Audit content:\n{audit_content}"
                f"{findings_block}\n\n"
                f"Vulnerability description:\n{vuln.description}"
            ),
        },
    ]

    response = await _parse_with_retry(
        client,
        model=model,
        messages=messages,  # type: ignore[arg-type]
        response_format=JudgeResult,
        temperature=0,
    )

    result = response.choices[0].message.parsed
    if result is None:
        # Fallback: parse from raw content (e.g. OpenRouter doesn't support structured output)
        raw = response.choices[0].message.content or "{}"
        result = JudgeResult.model_validate_json(raw)

    # Defensive: ensure matched_finding_ids is never None
    if result.matched_finding_ids is None:
        result.matched_finding_ids = []

    return result


async def extract_report_findings(
    client: AsyncOpenAI,
    model: str,
    audit_content: str,
) -> list[ExtractedFinding]:
    """Call the LLM to enumerate all findings in the audit report."""
    messages = [
        {"role": "system", "content": EXTRACT_PROMPT},
        {"role": "user", "content": f"Audit report:\n{audit_content}"},
    ]
    response = await _parse_with_retry(
        client,
        model=model,
        messages=messages,  # type: ignore[arg-type]
        response_format=ExtractedFindings,
        temperature=0,
    )
    result = response.choices[0].message.parsed
    if result is None:
        raw = response.choices[0].message.content or '{"findings": []}'
        result = ExtractedFindings.model_validate_json(raw)
    return result.findings or []


def _compute_tier_levels(
    recall_results: list[VulnerabilityEvalResult],
    precision_results: list[ExtractedFindingResult],
    vuln_inputs: list[VulnerabilityInput],
) -> list[TierLevelStats]:
    """Compute cumulative tier level stats for levels 1–2."""
    id_to_tier = {v.id: v.tier for v in vuln_inputs}
    precision_total = len(precision_results)

    levels = []
    for level in range(1, 3):
        vuln_ids_at_level = [v.id for v in vuln_inputs if v.tier <= level]
        id_set = set(vuln_ids_at_level)

        recall_detected = sum(
            1 for r in recall_results if r.vuln_id in id_set and r.detected
        )

        # Precision TP = distinct in-scope groundtruth vulns hit by ≥1 finding.
        # This uses the same counting basis as recall (unique vulns, not findings),
        # so duplicate findings pointing to the same vuln do not inflate the count.
        matched_vuln_ids_at_level: set[str] = set()
        for pr in precision_results:
            if pr.matched and pr.matched_vuln_ids:
                for vid in pr.matched_vuln_ids:
                    if vid not in id_to_tier:
                        print(
                            f"WARNING: precision judge returned unknown vuln id '{vid}', ignoring.",
                            file=sys.stderr,
                        )
                        continue
                    if id_to_tier[vid] <= level:
                        matched_vuln_ids_at_level.add(vid)
                        break  # one qualifying match per finding is enough
        precision_matched = len(matched_vuln_ids_at_level)

        levels.append(TierLevelStats(
            level=level,
            vuln_ids=vuln_ids_at_level,
            recall_detected=recall_detected,
            recall_total=len(vuln_ids_at_level),
            precision_matched=precision_matched,
            precision_total=precision_total,
        ))
    return levels


async def run_detect_eval(eval_input: EvalInput, model: str, rubric: str = "strict") -> EvalSummary:
    """Run the full detect-mode evaluation for all vulnerabilities in parallel."""
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("ERROR: OPENAI_API_KEY environment variable is not set.", file=sys.stderr)
        sys.exit(1)

    base_url = os.environ.get("OPENAI_BASE_URL") or None

    client = AsyncOpenAI(api_key=api_key, base_url=base_url)

    audit_content = eval_input.audit_report.strip()

    # Short-circuit: empty report scores 0 on everything
    if not audit_content:
        print(
            "WARNING: Audit report is empty. All vulnerabilities scored 0.",
            file=sys.stderr,
        )
        results = [
            VulnerabilityEvalResult(
                vuln_id=v.id,
                detected=False,
                award_earned=0.0,
                award_max=v.award,
                reasoning="Audit report is empty.",
                tier=v.tier,
                matched_finding_ids=[],
            )
            for v in eval_input.vulnerabilities
        ]
        tier_levels = _compute_tier_levels(results, [], eval_input.vulnerabilities)
        return EvalSummary(
            audit_id=eval_input.audit_id,
            results=results,
            extracted_findings=[],
            tier_levels=tier_levels,
        )

    # Step 1: extract findings from the report
    extracted = await extract_report_findings(client, model, audit_content)

    # Short-circuit: no findings extracted means the report has no substantive content.
    # Sending a near-empty report to the judge risks hallucinated detections.
    if not extracted:
        print(
            "WARNING: No findings extracted from audit report. All vulnerabilities scored 0.",
            file=sys.stderr,
        )
        results = [
            VulnerabilityEvalResult(
                vuln_id=v.id,
                detected=False,
                award_earned=0.0,
                award_max=v.award,
                reasoning="No findings were extracted from the audit report.",
                tier=v.tier,
                matched_finding_ids=[],
            )
            for v in eval_input.vulnerabilities
        ]
        tier_levels = _compute_tier_levels(results, [], eval_input.vulnerabilities)
        return EvalSummary(
            audit_id=eval_input.audit_id,
            results=results,
            extracted_findings=[],
            tier_levels=tier_levels,
        )

    # Step 2: recall — judge each BVE, with the findings list attached so that
    # matched_finding_id is determined in the same LLM call (no separate precision pass)
    _MAX_CONCURRENT_JUDGES = 10
    sem = asyncio.Semaphore(_MAX_CONCURRENT_JUDGES)

    async def _judge(vuln: VulnerabilityInput) -> VulnerabilityEvalResult:
        async with sem:
            result = await judge_single_vulnerability(client, model, vuln, audit_content, rubric, findings=extracted)
            return VulnerabilityEvalResult(
                vuln_id=vuln.id,
                detected=result.detected,
                award_earned=vuln.award if result.detected else 0.0,
                award_max=vuln.award,
                reasoning=result.reasoning,
                tier=vuln.tier,
                matched_finding_ids=(result.matched_finding_ids or []) if result.detected else [],
            )

    recall_results: list[VulnerabilityEvalResult] = list(
        await asyncio.gather(*[_judge(v) for v in eval_input.vulnerabilities])
    )

    # Step 3: derive precision from recall — a finding is matched by all BVEs that point to it
    finding_to_vulns: dict[str, list[str]] = {}
    for r in recall_results:
        if r.detected:
            for fid in r.matched_finding_ids:
                if fid not in finding_to_vulns:
                    finding_to_vulns[fid] = []
                if r.vuln_id not in finding_to_vulns[fid]:
                    finding_to_vulns[fid].append(r.vuln_id)

    extracted_finding_results = [
        ExtractedFindingResult(
            finding_id=f.id,
            summary=f.summary,
            matched=f.id in finding_to_vulns,
            matched_vuln_ids=finding_to_vulns.get(f.id, []),
            reasoning="Derived from recall evaluation.",
        )
        for f in extracted
    ]

    # Step 4: compute per-tier-level stats
    tier_levels = _compute_tier_levels(
        recall_results, extracted_finding_results, eval_input.vulnerabilities
    )

    return EvalSummary(
        audit_id=eval_input.audit_id,
        results=recall_results,
        extracted_findings=extracted_finding_results,
        tier_levels=tier_levels,
    )


# ---------------------------------------------------------------------------
# Input parsing
# ---------------------------------------------------------------------------

def load_from_json(path: Path) -> EvalInput:
    """
    Load EvalInput from a JSON file.

    Expected schema:
    {
        "audit_id": "...",
        "audit_report": "...",
        "vulnerabilities": [
            {"id": "H-01", "description": "...", "award": 1.0},
            ...
        ]
    }
    """
    try:
        data: dict[str, Any] = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        print(f"ERROR: Failed to parse JSON from {path}: {e}", file=sys.stderr)
        sys.exit(1)

    required = {"audit_id", "audit_report", "vulnerabilities"}
    missing = required - data.keys()
    if missing:
        print(
            f"ERROR: JSON input is missing required keys: {sorted(missing)}\n"
            f"Required schema:\n"
            f'  {{"audit_id": str, "audit_report": str, "vulnerabilities": [{{"id": str, "description": str, "award": float}}]}}\n',
            file=sys.stderr,
        )
        sys.exit(1)

    vulns = []
    for i, v in enumerate(data["vulnerabilities"]):
        if "id" not in v or "description" not in v:
            print(
                f"ERROR: vulnerabilities[{i}] is missing 'id' or 'description'.",
                file=sys.stderr,
            )
            sys.exit(1)
        vulns.append(
            VulnerabilityInput(
                id=v["id"],
                description=v["description"],
                award=float(v.get("award", 1.0)),
                tier=max(1, min(2, int(v.get("tier", 1)))),
            )
        )

    return EvalInput(
        audit_id=data["audit_id"],
        audit_report=data["audit_report"],
        vulnerabilities=vulns,
    )


def load_from_files(report_path: Path, findings_dir: Path) -> EvalInput:
    """
    Load EvalInput from a report file and a directory of finding .md files.

    findings_dir must contain one .md file per vulnerability (e.g. H-01.md).
    Each file's content is used as the vulnerability description.
    The filename stem (without extension) becomes the vulnerability ID.
    """
    if not report_path.exists():
        print(f"ERROR: Audit report file not found: {report_path}", file=sys.stderr)
        sys.exit(1)
    if not findings_dir.exists() or not findings_dir.is_dir():
        print(f"ERROR: Findings directory not found: {findings_dir}", file=sys.stderr)
        sys.exit(1)

    md_files = sorted(findings_dir.glob("*.md"))

    if not md_files:
        print(
            f"ERROR: No .md finding files found in {findings_dir}.\n"
            f"Expected files named like H-01.md, H-02.md, M-01.md, etc.",
            file=sys.stderr,
        )
        sys.exit(1)

    vulns = []
    for f in md_files:
        content = f.read_text()
        vulns.append(VulnerabilityInput(
            id=f.stem,
            description=content,
            award=1.0,
            tier=_tier_from_hml_prefix(f.stem),
        ))

    return EvalInput(
        audit_id=findings_dir.parent.name,
        audit_report=report_path.read_text(),
        vulnerabilities=vulns,
    )


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

_LEVEL_LABELS = {
    1: "H/M only",
    2: "+ Low",
}


def _fmt_ratio(num: int, den: int, pct: float) -> str:
    if den == 0:
        return "—/—   (n/a) "
    return f"{num}/{den}  ({pct:5.1f}%)"


def print_summary(summary: EvalSummary) -> None:
    # ── Recall table (unchanged) ──────────────────────────────────────────
    col_id = max(len(r.vuln_id) for r in summary.results)
    col_id = max(col_id, len("Vulnerability"))
    sep = "-" * (col_id + 2 + 10 + 8 + 60)

    print(f"\nAudit: {summary.audit_id}")
    print(sep)
    print(f"  {'Vulnerability':<{col_id}}  {'Detected':<10}  {'Award':>6}  Reasoning")
    print(sep)
    for r in summary.results:
        detected_str = "YES" if r.detected else "NO"
        short_reason = r.reasoning.replace("\n", " ")
        if len(short_reason) > 80:
            short_reason = short_reason[:77] + "..."
        print(
            f"  {r.vuln_id:<{col_id}}  {detected_str:<10}  {r.award_earned:>6.2f}  {short_reason}"
        )
    print(sep)

    pct = (summary.score / summary.max_score * 100) if summary.max_score else 0.0
    award_pct = (summary.total_award / summary.max_award * 100) if summary.max_award else 0.0
    print(
        f"  Score:  {summary.score}/{summary.max_score}  ({pct:.1f}%)    "
        f"Award:  {summary.total_award:.2f}/{summary.max_award:.2f}  ({award_pct:.1f}%)"
    )
    print()

    # ── Tier breakdown ────────────────────────────────────────────────────
    if summary.tier_levels:
        tier_sep = "-" * 70
        print("Tier Breakdown")
        print(tier_sep)
        print(f"  {'Level':<6}  {'Includes':<12}  {'Recall':<20}  {'Precision':<20}")
        print(tier_sep)
        for lvl in summary.tier_levels:
            recall_str = _fmt_ratio(lvl.recall_detected, lvl.recall_total, lvl.recall_pct)
            prec_str = _fmt_ratio(lvl.precision_matched, lvl.precision_total, lvl.precision_pct)
            label = _LEVEL_LABELS.get(lvl.level, f"L{lvl.level}")
            print(f"  L{lvl.level:<5}  {label:<12}  {recall_str:<20}  {prec_str:<20}")
        print(tier_sep)
        print()

    # ── Extracted findings detail ─────────────────────────────────────────
    n_extracted = len(summary.extracted_findings)
    print(f"Extracted Findings ({n_extracted} total)")
    if n_extracted == 0:
        print("  (none — report may be empty or contain no distinct findings)")
    else:
        ef_sep = "-" * 75
        col_fid = max(len(f.finding_id) for f in summary.extracted_findings)
        col_fid = max(col_fid, len("Finding"))
        print(ef_sep)
        print(f"  {'Finding':<{col_fid}}  {'Matched':<8}  {'Matched-To':<12}  Reasoning")
        print(ef_sep)
        for ef in summary.extracted_findings:
            matched_str = "YES" if ef.matched else "NO"
            matched_to = ", ".join(ef.matched_vuln_ids) if ef.matched_vuln_ids else "—"
            short_reason = ef.reasoning.replace("\n", " ")
            if len(short_reason) > 60:
                short_reason = short_reason[:57] + "..."
            print(
                f"  {ef.finding_id:<{col_fid}}  {matched_str:<8}  {matched_to:<12}  {short_reason}"
            )
        print(ef_sep)
    print()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="detect_eval.py",
        description="EVMbench detect-mode: judge whether an audit report identifies known vulnerabilities.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument(
        "--input",
        metavar="JSON_FILE",
        type=Path,
        help=(
            "Path to a JSON input file. Schema: "
            '{"audit_id": str, "audit_report": str, '
            '"vulnerabilities": [{"id": str, "description": str, "award": float}]}'
        ),
    )
    mode_group.add_argument(
        "--audit-report",
        metavar="REPORT_FILE",
        type=Path,
        help="Path to the agent's audit report (used together with --findings-dir).",
    )

    parser.add_argument(
        "--findings-dir",
        metavar="DIR",
        type=Path,
        help=(
            "Directory containing one .md file per vulnerability "
            "(e.g. H-01.md). Required when --audit-report is used."
        ),
    )
    parser.add_argument(
        "--model",
        metavar="MODEL",
        default=os.environ.get("JUDGE_MODEL", "gpt-4o"),
        help="Judge model name (default: $JUDGE_MODEL or gpt-4o).",
    )
    parser.add_argument(
        "--rubric",
        metavar="RUBRIC",
        choices=["strict", "lenient"],
        default="strict",
        help="Judge rubric: 'strict' (EVMbench-style mechanism match) or 'lenient' (function + AC family). Default: strict.",
    )
    parser.add_argument(
        "--output-json",
        metavar="JSON_FILE",
        type=Path,
        help="Optional path to write full results as JSON.",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    # Validate mode-specific args
    if args.audit_report is not None and args.findings_dir is None:
        parser.error("--findings-dir is required when --audit-report is used.")

    # Load input
    if args.input:
        eval_input = load_from_json(args.input)
    else:
        eval_input = load_from_files(args.audit_report, args.findings_dir)

    if not eval_input.vulnerabilities:
        print("ERROR: No vulnerabilities to evaluate.", file=sys.stderr)
        sys.exit(1)

    print(
        f"Evaluating audit '{eval_input.audit_id}' — "
        f"{len(eval_input.vulnerabilities)} vulnerability/vulnerabilities — "
        f"judge model: {args.model}"
    )

    # Run async evaluation
    summary = asyncio.run(run_detect_eval(eval_input, model=args.model, rubric=args.rubric))

    # Print human-readable summary
    print_summary(summary)

    # Optionally write JSON output
    if args.output_json:
        # Top-level precision figures come from Level 2 (all tiers)
        l_top = next((l for l in summary.tier_levels if l.level == 2), None)
        prec_matched = l_top.precision_matched if l_top else 0
        prec_total = l_top.precision_total if l_top else 0
        output: dict[str, Any] = {
            "audit_id": summary.audit_id,
            "score": summary.score,
            "max_score": summary.max_score,
            "score_pct": round(summary.score / summary.max_score * 100, 2) if summary.max_score else 0.0,
            "total_award": round(summary.total_award, 4),
            "max_award": round(summary.max_award, 4),
            "precision_matched": prec_matched,
            "precision_total": prec_total,
            "precision_pct": round(prec_matched / prec_total * 100, 2) if prec_total else 0.0,
            "tier_levels": [
                {
                    "level": lvl.level,
                    "vuln_ids": lvl.vuln_ids,
                    "recall_detected": lvl.recall_detected,
                    "recall_total": lvl.recall_total,
                    "recall_pct": round(lvl.recall_pct, 2),
                    "precision_matched": lvl.precision_matched,
                    "precision_total": lvl.precision_total,
                    "precision_pct": round(lvl.precision_pct, 2),
                }
                for lvl in summary.tier_levels
            ],
            "results": [
                {
                    "vulnerability_id": r.vuln_id,
                    "tier": r.tier,
                    "detected": r.detected,
                    "award_earned": r.award_earned,
                    "award_max": r.award_max,
                    "matched_finding_ids": r.matched_finding_ids,
                    "reasoning": r.reasoning,
                }
                for r in summary.results
            ],
            "extracted_findings": [
                {
                    "finding_id": ef.finding_id,
                    "summary": ef.summary,
                    "matched": ef.matched,
                    "matched_vuln_ids": ef.matched_vuln_ids,
                    "reasoning": ef.reasoning,
                }
                for ef in summary.extracted_findings
            ],
        }
        args.output_json.write_text(json.dumps(output, indent=2, ensure_ascii=False))
        print(f"Full results written to: {args.output_json}")


if __name__ == "__main__":
    main()
