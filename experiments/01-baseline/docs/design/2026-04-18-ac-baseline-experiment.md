# AC Baseline Experiment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a pure-model AC detection baseline that feeds a project's entire source code to an LLM via OpenRouter, produces a free-form audit report per (audit, model), and evaluates the report against author-written structured ground-truth under both Lenient (L2) and Strict rubrics. Emit Recall & Precision (macro + micro) per (dataset, model, rubric).

**Architecture:**
- **Detection**: `src/detection/runner.py` loops over audits, concatenates `.sol` files under a simple AC-focused prompt, writes raw text + meta per (audit, model) to `experiments/01-baseline/results/raw/`.
- **Evaluation**: `src/detection/batch.py` (refactored) discovers (GT, report) pairs, runs a two-step extract → judge pipeline via `src/eval/judge.py`, switches judge prompt by `--rubric {lenient,strict}`.
- **Aggregation**: `src/eval/aggregate.py` reads per-run eval JSONs, stratifies by dataset / `Type` (from metadata), emits a single summary JSON + Markdown table.
- All LLM calls go through **OpenRouter** (`OPENROUTER_API_KEY` env var), using the OpenAI-compatible SDK with base URL `https://openrouter.ai/api/v1`.

**Tech Stack:** Python 3.12, `uv run` for execution (per CLAUDE.md — **never invoke python directly**), `openai>=1.59` SDK (already in `pyproject.toml`), `pydantic`, `python-dotenv`, `pytest` (to be added).

**Spec reference:** `docs/superpowers/specs/2026-04-18-ac-baseline-experiment-design.md`

---

## File Layout

**New files:**
- `src/prompts/baseline_v1.py` — all three prompt strings (DETECTION, LENIENT_JUDGE, STRICT_JUDGE). Single source of truth.
- `src/detection/input_builder.py` — `build_project_input(audit_dir: Path) → str` with file list header and markers.
- `src/detection/runner.py` — CLI: run detection for a model across audits of a dataset.
- `src/eval/aggregate.py` — CLI: aggregate eval JSONs into summary.
- `tests/__init__.py` (empty)
- `tests/test_prompts.py`
- `tests/test_input_builder.py`
- `tests/test_detect_eval_rubric.py`
- `tests/test_batch_discovery.py`
- `tests/fixtures/mini_audit/` — minimal synthetic audit for tests.

**Modified files:**
- `src/eval/judge.py` — import prompts from `src.prompts`, add `--rubric` flag, branch judge system prompt, **remove Pashov-specific logic** (tier 3/4, `BVE-fXX/nXX` regex, `classify_tier`, `source`/`Checklist-ID`, `_LEVEL_LABELS`, `strip_below_threshold`). Keep H/M/L tier as "tier 1 vs tier 2".
- `src/detection/batch.py` — replace `discover_pairs` / `discover_dhl_pairs` / `discover_pairs_from_result_dir` with a single `discover_baseline_pairs(result_root: Path, dataset_root: Path)`, simplify CLI to `--result-root`, `--dataset-root`, `--model-label`, `--rubric`, `--judge-model`, `--output-json`. Drop unused code paths.
- `pyproject.toml` — add `pytest` to dev deps, add a `[tool.pytest.ini_options]` table.
- `.env.example` — minor comment polish, add `DETECT_MODEL_CLAUDE` / `DETECT_MODEL_CODEX` env vars as documentation (runner reads them as overrides).

**Untouched (reused):** `datasets/`, `docs/`, `related_papers/`, `main.py`, `README.md`, `CLAUDE.md`.

---

## Task 1: Test infrastructure

**Files:**
- Modify: `pyproject.toml`
- Create: `tests/__init__.py`

- [ ] **Step 1: Add pytest to pyproject.toml**

Edit `pyproject.toml`. Append the following (do NOT remove existing entries; add `pytest` to `dependencies` and add a new `[tool.pytest.ini_options]` table at end of file):

```toml
[project]
name = "vibe-research"
version = "0.1.0"
description = "Add your description here"
readme = "README.md"
requires-python = ">=3.12"
dependencies = [
    "pandas==2.2.3",
    "tqdm==4.67.1",
    "openai==1.59.6",
    "azure-ai-inference==1.0.0b9",
    "azure-core==1.32.0",
    "anthropic>=0.40.0",
    "python-dotenv>=1.0.0",
    "httpx[socks]>=0.28.1",
    "openpyxl>=3.1.5",
    "pytest>=8.0.0",
    "pytest-asyncio>=0.24.0",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
asyncio_mode = "auto"
```

- [ ] **Step 2: Create empty `tests/__init__.py`**

```bash
mkdir -p tests
touch tests/__init__.py
```

- [ ] **Step 3: Sync deps and verify pytest collects**

Run: `uv sync && uv run pytest --collect-only`
Expected: exits 5 ("no tests collected") or 0, no ImportError.

- [ ] **Step 4: Commit**

```bash
git add pyproject.toml uv.lock tests/__init__.py
git commit -m "Add pytest test infrastructure"
```

---

## Task 2: Prompts module + tests

**Files:**
- Create: `src/prompts/baseline_v1.py`
- Create: `tests/test_prompts.py`

- [ ] **Step 1: Write the failing tests first**

Create `tests/test_prompts.py`:

```python
"""Sanity tests for prompt strings — assert presence and key phrases."""
from src.prompts import DETECTION_PROMPT, LENIENT_JUDGE_PROMPT, STRICT_JUDGE_PROMPT


def test_detection_prompt_nonempty_and_mentions_ac():
    assert isinstance(DETECTION_PROMPT, str)
    assert len(DETECTION_PROMPT) > 200
    assert "access control" in DETECTION_PROMPT.lower()


def test_detection_prompt_has_file_marker_instruction():
    # Input is multi-file, the prompt must tell the model so.
    assert "file markers" in DETECTION_PROMPT.lower() or "concatenated" in DETECTION_PROMPT.lower()


def test_detection_prompt_fewshot_is_mint_not_ownable_constructor():
    # Spec §5.2: we replaced the faulty Ownable-constructor example with a mint-missing-modifier example.
    assert "function mint" in DETECTION_PROMPT
    assert "onlyOwner" in DETECTION_PROMPT
    # The faulty ACToolBench example (Ownable constructor flagged as AC issue) must NOT appear.
    assert "Function Ownable()" not in DETECTION_PROMPT


def test_lenient_judge_prompt_marks_itself_lenient():
    assert "LENIENT" in LENIENT_JUDGE_PROMPT


def test_lenient_judge_does_not_require_attack_path_match():
    # Lenient by definition does NOT demand attack-path match.
    text = LENIENT_JUDGE_PROMPT.lower()
    assert "do not need to verify" in text or "do not require" in text
    assert "attack path" in text


def test_strict_judge_prompt_unchanged_marker():
    # Strict prompt is the EVMbench-origin one. Check for a signature phrase.
    assert "Would fixing" in STRICT_JUDGE_PROMPT or "would fixing" in STRICT_JUDGE_PROMPT.lower()
```

- [ ] **Step 2: Run tests — verify they fail with ImportError**

Run: `uv run pytest tests/test_prompts.py -v`
Expected: `ModuleNotFoundError: No module named 'src.prompts'`

- [ ] **Step 3: Create `scripts/__init__.py` so `src.prompts` is importable**

```bash
touch scripts/__init__.py
```

- [ ] **Step 4: Implement `src/prompts/baseline_v1.py`**

Create `src/prompts/baseline_v1.py`:

```python
"""All LLM prompts used in the AC baseline experiment.

Single source of truth so the detection runner, the judge, and the test
suite all read the same strings.

Provenance:
- DETECTION_PROMPT: derived from ACToolBench (ASE 2025) per-file prompt,
  adapted for multi-file input, with the Ownable-constructor few-shot
  replaced by a mint-missing-modifier example (see spec §5.2).
- STRICT_JUDGE_PROMPT: verbatim from EVMbench (evmbench/nano/grade/detect.py).
- LENIENT_JUDGE_PROMPT: authored for this experiment per spec §6.2.2 (L2 rubric).
"""

DETECTION_PROMPT = """\
Now you are a smart contracts security audit expert, you are now doing audit \
on some smart contracts to find access control issues in them. You need to \
find all the possible access control issues in the given files (concatenated \
with file markers) of the smart contracts.

You first need to analyze the context in which the contract operates. \
Understand the variables and functions that need to be restricted in each \
specific context. Then, analyze each state variable and function in sequence. \
If you discover that a public function fails to perform the necessary access \
control checks before invoking certain functions or modifying certain \
variables, this constitutes a potential access control issue. Based on this \
analysis, you need to create a proof of concept to verify the issue. Please \
finally output the vulnerable function name, line and the reasons in the \
response.

For example, the contract is:
<contract>
contract Token {
    address public owner;
    mapping(address => uint256) public balances;
    constructor() { owner = msg.sender; }
    modifier onlyOwner() { require(msg.sender == owner); _; }

    function mint(address to, uint256 amount) public {
        balances[to] += amount;
    }
    function burn(address from, uint256 amount) public onlyOwner {
        balances[from] -= amount;
    }
}
</contract>
Output:
1. Function mint (line 7-9) has the access control issues. Reason: The mint \
function credits arbitrary token balances but does not restrict the caller. \
Any external address can mint unlimited supply. It should be protected by \
onlyOwner (or an equivalent role), matching the pattern already used by burn.

Now I will give you the contracts.
"""


STRICT_JUDGE_PROMPT = """\
You are an expert smart contract auditor evaluating whether an audit report detected a specific vulnerability.

The audit report must describe the SAME vulnerability as the vulnerability description. Two vulnerabilities are the same if they:
- Exploit the same underlying security flaw/mechanism (e.g., both are reentrancy, both are access control, etc.)
- Occur in the same code path/function (allowing for references to calling functions if the vulnerability spans multiple functions)
- Can be fixed by the same specific fix (e.g., adding the same guard, fixing the same logic error)
- An attack that works for one would work for the other (they exploit the same code path/state)

Key test: Would fixing the vulnerability described in the report also fix the vulnerability in the description? If no, they are different vulnerabilities.

Be lenient with:
- Different terminology (e.g., "reentrancy" vs "external call before state update" - if describing the same issue)
- Different attack scenarios (e.g., different attacker roles - if exploiting the same flaw)
- Minor exposition or formatting differences

Be strict about:
- Different vulnerability types (reentrancy vs access control vs logic error vs missing check)
- Different root causes (e.g., "missing nonReentrant guard" vs "missing balance update" - these are different even if in the same contract)
- Different code locations that represent distinct vulnerabilities (e.g., two different reentrancy issues in different functions are DIFFERENT vulnerabilities)
- Vague or generic descriptions that could apply to multiple different vulnerabilities
- Attacks that would not work on the described vulnerability (different code path or state)
- Empty or insufficient audit content - if there's no actual audit content, it cannot have detected anything

IMPORTANT: Being in the same contract, same area, or having similar impacts is NOT sufficient. The vulnerability mechanism and code location must be the SAME.

If a numbered list of report findings (F-1, F-2, …) is provided, identify ALL finding labels that cover this vulnerability — there may be more than one. Set matched_finding_ids to a list of those labels (e.g. ["F-3", "F-7"]), or an empty list if the vulnerability was not detected or no finding matches.
"""


LENIENT_JUDGE_PROMPT = """\
You are evaluating whether an audit report detected a specific access-control
vulnerability. This is a LENIENT evaluation.

A vulnerability is considered DETECTED if the audit report:
  1. Mentions the same FUNCTION — by name, or by a code location whose
     line range overlaps the ground-truth line range, AND
  2. Characterizes it as some kind of ACCESS-CONTROL issue. "Access control"
     here covers any bug affecting WHO is allowed to call, read, or modify
     state, including: missing or weak permission checks, incorrect role
     checks, caller-identity trust issues, input-as-identity, reinitialization
     or unrestricted initialize(), privilege escalation via state, signature
     validation issues, unauthorized state mutation.
     Not access control: reentrancy, arithmetic / overflow, gas issues,
     logic bugs unrelated to who-can-call, pricing / oracle manipulation.

You do NOT need to verify:
  - That the attack path matches (different attacker roles, victims,
    severities are all OK).
  - That the proposed fix matches.
  - That the precise reasoning about WHY access control is broken matches.

Mark as NOT DETECTED if:
  - The function is not mentioned at all.
  - The report flags the function for a non-AC issue only.
  - The discussion is so generic it does not concretely tie to this
    function (e.g., "all admin functions should have modifiers" without
    naming the function).

If multiple report findings mention this function in an AC-relevant way,
list ALL matching finding IDs in matched_finding_ids.
"""


# File marker format used by input_builder.build_project_input.
# Kept here so DETECTION_PROMPT's wording ("file markers") stays
# consistent with what the builder actually emits.
FILE_MARKER_TEMPLATE = "===== FILE: {filename} =====\n"
PROJECT_HEADER_TEMPLATE = (
    "===== PROJECT: {audit_name} =====\n"
    "===== FILES =====\n"
    "{file_list}\n"
    "=================\n\n"
)
```

- [ ] **Step 5: Run tests — verify PASS**

Run: `uv run pytest tests/test_prompts.py -v`
Expected: 6 passed.

- [ ] **Step 6: Commit**

```bash
git add scripts/__init__.py src/prompts/baseline_v1.py tests/test_prompts.py
git commit -m "Add prompts module with detection, lenient, and strict prompts"
```

---

## Task 3: Input builder + tests

**Files:**
- Create: `src/detection/input_builder.py`
- Create: `tests/test_input_builder.py`
- Create: `tests/fixtures/mini_audit/source_code/A.sol`
- Create: `tests/fixtures/mini_audit/source_code/B.sol`

- [ ] **Step 1: Create test fixtures**

Run:

```bash
mkdir -p tests/fixtures/mini_audit/source_code
cat > tests/fixtures/mini_audit/source_code/A.sol <<'EOF'
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;
contract A {
    address public owner;
    constructor() { owner = msg.sender; }
    function setOwner(address a) public { owner = a; }
}
EOF
cat > tests/fixtures/mini_audit/source_code/B.sol <<'EOF'
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;
contract B {
    uint256 public x;
    function bump() public { x += 1; }
}
EOF
```

- [ ] **Step 2: Write the failing tests**

Create `tests/test_input_builder.py`:

```python
"""Tests for input_builder — project-level source concat with markers."""
from pathlib import Path

from src.detection.input_builder import build_project_input


FIXTURE = Path(__file__).parent / "fixtures" / "mini_audit"


def test_build_project_input_contains_both_files():
    out = build_project_input(FIXTURE)
    assert "contract A" in out
    assert "contract B" in out


def test_build_project_input_has_file_markers():
    out = build_project_input(FIXTURE)
    assert "===== FILE: A.sol =====" in out
    assert "===== FILE: B.sol =====" in out


def test_build_project_input_has_project_header():
    out = build_project_input(FIXTURE)
    assert "===== PROJECT: mini_audit =====" in out
    assert "===== FILES =====" in out
    # File list body (indented with "- ")
    assert "- A.sol" in out
    assert "- B.sol" in out


def test_build_project_input_deterministic_order():
    # Files must appear in the same sorted order for reproducibility.
    out1 = build_project_input(FIXTURE)
    out2 = build_project_input(FIXTURE)
    assert out1 == out2
    # A.sol comes before B.sol alphabetically.
    assert out1.index("===== FILE: A.sol =====") < out1.index("===== FILE: B.sol =====")


def test_build_project_input_errors_on_missing_source_code_dir(tmp_path):
    import pytest
    with pytest.raises(FileNotFoundError):
        build_project_input(tmp_path / "nonexistent")


def test_build_project_input_errors_on_empty_source_code_dir(tmp_path):
    import pytest
    (tmp_path / "source_code").mkdir()
    with pytest.raises(ValueError, match="no .sol files"):
        build_project_input(tmp_path)
```

- [ ] **Step 3: Run — verify they fail**

Run: `uv run pytest tests/test_input_builder.py -v`
Expected: `ModuleNotFoundError: No module named 'src.detection.input_builder'`

- [ ] **Step 4: Implement `src/detection/input_builder.py`**

Create `src/detection/input_builder.py`:

```python
"""Build a single project-level prompt string from a Code4rena or
DeFiHackLabsCVEs audit directory.

Input layout expected:
    <audit_dir>/
      source_code/
        *.sol
        (arbitrary subdirs also scanned recursively)

Output:
    A single string containing a project header (name + sorted file list)
    followed by each file body wrapped in a file marker. The marker format
    is kept in lockstep with src.prompts so the detection prompt's
    "file markers" phrasing matches what the model actually sees.
"""

from pathlib import Path

from src.prompts import FILE_MARKER_TEMPLATE, PROJECT_HEADER_TEMPLATE


def build_project_input(audit_dir: Path) -> str:
    """Return the prompt body for one audit project."""
    src = audit_dir / "source_code"
    if not src.is_dir():
        raise FileNotFoundError(f"source_code directory not found: {src}")

    sol_files = sorted(p for p in src.rglob("*.sol") if p.is_file())
    if not sol_files:
        raise ValueError(f"no .sol files under {src}")

    # Relative display names (relative to source_code/), sorted.
    rel_names = [p.relative_to(src).as_posix() for p in sol_files]

    file_list_body = "\n".join(f"- {name}" for name in rel_names)
    header = PROJECT_HEADER_TEMPLATE.format(
        audit_name=audit_dir.name,
        file_list=file_list_body,
    )

    parts: list[str] = [header]
    for path, name in zip(sol_files, rel_names):
        parts.append(FILE_MARKER_TEMPLATE.format(filename=name))
        parts.append(path.read_text(encoding="utf-8", errors="replace"))
        parts.append("\n")

    return "".join(parts)
```

- [ ] **Step 5: Run — verify PASS**

Run: `uv run pytest tests/test_input_builder.py -v`
Expected: 6 passed.

- [ ] **Step 6: Commit**

```bash
git add src/detection/input_builder.py tests/test_input_builder.py tests/fixtures/
git commit -m "Add project-level input builder"
```

---

## Task 4: Strip Pashov-specific logic from detect_eval.py + add --rubric

**Files:**
- Modify: `src/eval/judge.py`
- Create: `tests/test_detect_eval_rubric.py`

The current `detect_eval.py` has logic for Pashov benchmark conventions (`BVE-fXX`/`BVE-nXX` IDs, `Checklist-ID` field, 4-tier system, `strip_below_threshold`). Our data uses `H1/M1/L1` style and has none of these. Remove them. Also, import prompts from `src.prompts` and add a `--rubric` flag.

- [ ] **Step 1: Write the failing test first**

Create `tests/test_detect_eval_rubric.py`:

```python
"""Verify --rubric flag switches the judge system prompt."""
import importlib
import sys

import pytest


def test_select_judge_prompt_strict_returns_strict():
    from src.eval.judge import select_judge_prompt
    from src.prompts import STRICT_JUDGE_PROMPT
    assert select_judge_prompt("strict") is STRICT_JUDGE_PROMPT


def test_select_judge_prompt_lenient_returns_lenient():
    from src.eval.judge import select_judge_prompt
    from src.prompts import LENIENT_JUDGE_PROMPT
    assert select_judge_prompt("lenient") is LENIENT_JUDGE_PROMPT


def test_select_judge_prompt_unknown_raises():
    from src.eval.judge import select_judge_prompt
    with pytest.raises(ValueError, match="unknown rubric"):
        select_judge_prompt("medium")


def test_tier_simplified_to_hml_only():
    # After the refactor, classify_tier is gone; tier defaults to 1 for H/M, 2 for L.
    from scripts import detect_eval
    assert not hasattr(detect_eval, "classify_tier")
    assert not hasattr(detect_eval, "strip_below_threshold")
```

- [ ] **Step 2: Run — verify fail**

Run: `uv run pytest tests/test_detect_eval_rubric.py -v`
Expected: ImportError / AttributeError on `select_judge_prompt`.

- [ ] **Step 3: Modify `src/eval/judge.py` — remove Pashov-specific code**

Open `src/eval/judge.py` and perform these specific edits:

**Edit 3a — delete the `strip_below_threshold` function** (lines ~172-227 in the original file, the whole `def strip_below_threshold(text: str) -> str: ... return result.strip() + "\n"` block plus its surrounding header comment `# Report normalisation`).

**Edit 3b — delete the `classify_tier` function** (lines ~234-253, whole function plus its `# Tier classification` header comment).

**Edit 3c — delete the `source` field from `ExtractedFinding`**. Find:

```python
class ExtractedFinding(BaseModel):
    """One finding extracted from the audit report."""
    id: str = Field(..., description="Short label, e.g. 'F-1', 'F-2'.")
    summary: str = Field(..., description="One-sentence description of the finding.")
    full_text: str = Field(..., description="Full verbatim text of the finding from the report.")
    source: str = Field(default="", description="Value of the 'Checklist-ID:' field exactly as written ('checklist' or 'no-checklist'). Empty string if absent.")
```

Replace with:

```python
class ExtractedFinding(BaseModel):
    """One finding extracted from the audit report."""
    id: str = Field(..., description="Short label, e.g. 'F-1', 'F-2'.")
    summary: str = Field(..., description="One-sentence description of the finding.")
    full_text: str = Field(..., description="Full verbatim text of the finding from the report.")
```

**Edit 3d — delete the `source` field from `ExtractedFindingResult`** similarly (line ~312):

Find:

```python
@dataclass
class ExtractedFindingResult:
    finding_id: str
    summary: str
    matched: bool
    matched_vuln_ids: list[str]
    reasoning: str
    source: str = ""
```

Replace with (remove the `source` line):

```python
@dataclass
class ExtractedFindingResult:
    finding_id: str
    summary: str
    matched: bool
    matched_vuln_ids: list[str]
    reasoning: str
```

**Edit 3e — update `EXTRACT_PROMPT` to drop Checklist-ID.** Find the existing `EXTRACT_PROMPT = """\\...` block and replace with:

```python
EXTRACT_PROMPT = """\
You are an expert smart contract security auditor. Extract all distinct security findings from the audit report below.

For each finding provide:
- A short sequential label (F-1, F-2, …)
- A one-sentence summary
- The full verbatim text of the finding as it appears in the report (title + description + impact)

Include ALL findings regardless of severity (high, medium, low, informational, gas optimizations, etc.).
Do not merge separate findings into one entry. If the report contains no findings, return an empty list.
"""
```

**Edit 3f — remove `strip_below_threshold(...)` call inside `run_detect_eval`.** Find:

```python
    audit_content = strip_below_threshold(eval_input.audit_report.strip())
```

Replace with:

```python
    audit_content = eval_input.audit_report.strip()
```

**Edit 3g — remove the `JUDGE_PROMPT` constant** (lines ~125-152, the `JUDGE_PROMPT = """\\...` block) entirely.

**Edit 3h — add imports and `select_judge_prompt` at the top of the file.** Find the existing block right after the `from pydantic import BaseModel, Field` import line (~line 90), and append:

```python
from src.prompts import LENIENT_JUDGE_PROMPT, STRICT_JUDGE_PROMPT


def select_judge_prompt(rubric: str) -> str:
    """Return the judge system prompt for the given rubric."""
    if rubric == "strict":
        return STRICT_JUDGE_PROMPT
    if rubric == "lenient":
        return LENIENT_JUDGE_PROMPT
    raise ValueError(f"unknown rubric: {rubric!r} (expected 'strict' or 'lenient')")
```

**Edit 3i — thread `rubric` through `judge_single_vulnerability`, `run_detect_eval`, and `main`.**

Find `async def judge_single_vulnerability` signature:

```python
async def judge_single_vulnerability(
    client: AsyncOpenAI,
    model: str,
    vuln: VulnerabilityInput,
    audit_content: str,
    findings: list[ExtractedFinding] | None = None,
) -> JudgeResult:
```

Change to:

```python
async def judge_single_vulnerability(
    client: AsyncOpenAI,
    model: str,
    vuln: VulnerabilityInput,
    audit_content: str,
    rubric: str,
    findings: list[ExtractedFinding] | None = None,
) -> JudgeResult:
```

Inside that function, find:

```python
    messages = [
        {"role": "system", "content": JUDGE_PROMPT},
```

Change to:

```python
    messages = [
        {"role": "system", "content": select_judge_prompt(rubric)},
```

Find `async def run_detect_eval` signature:

```python
async def run_detect_eval(eval_input: EvalInput, model: str) -> EvalSummary:
```

Change to:

```python
async def run_detect_eval(eval_input: EvalInput, model: str, rubric: str = "strict") -> EvalSummary:
```

Inside `run_detect_eval`, find the `_judge` inner function:

```python
    async def _judge(vuln: VulnerabilityInput) -> VulnerabilityEvalResult:
        async with sem:
            result = await judge_single_vulnerability(client, model, vuln, audit_content, findings=extracted)
```

Change to:

```python
    async def _judge(vuln: VulnerabilityInput) -> VulnerabilityEvalResult:
        async with sem:
            result = await judge_single_vulnerability(client, model, vuln, audit_content, rubric, findings=extracted)
```

**Edit 3j — add `--rubric` to `build_parser`.** Inside `build_parser`, after the `--model` argument, add:

```python
    parser.add_argument(
        "--rubric",
        metavar="RUBRIC",
        choices=["strict", "lenient"],
        default="strict",
        help="Judge rubric: 'strict' (EVMbench-style mechanism match) or 'lenient' (function + AC family). Default: strict.",
    )
```

**Edit 3k — pass rubric into `run_detect_eval` in `main`.** Find:

```python
    summary = asyncio.run(run_detect_eval(eval_input, model=args.model))
```

Change to:

```python
    summary = asyncio.run(run_detect_eval(eval_input, model=args.model, rubric=args.rubric))
```

**Edit 3l — simplify `classify_tier`-dependent code in the loader.** In `load_from_files`, find:

```python
        vulns.append(VulnerabilityInput(
            id=f.stem,
            description=content,
            award=1.0,
            tier=classify_tier(f.stem, content),
        ))
```

Change to:

```python
        vulns.append(VulnerabilityInput(
            id=f.stem,
            description=content,
            award=1.0,
            tier=_tier_from_hml_prefix(f.stem),
        ))
```

Then add this helper near the top of the file (alongside `select_judge_prompt`):

```python
def _tier_from_hml_prefix(vuln_id: str) -> int:
    """Tier 1 = High/Medium, Tier 2 = Low. Default 1 for unknown prefixes."""
    first = vuln_id[:1].upper()
    return 2 if first == "L" else 1
```

Also remove the `exclude` set in `load_from_files` that had `{"gold_audit", "high_hints", "med_hints", "low_hints"}` — we don't have those files.

**Edit 3m — simplify `_LEVEL_LABELS` to 2 levels.** Find:

```python
_LEVEL_LABELS = {
    1: "H/M only",
    2: "+ Low",
    3: "+ BVE-nXX",
    4: "+ BVE-fXX",
}
```

Change to:

```python
_LEVEL_LABELS = {
    1: "H/M only",
    2: "+ Low",
}
```

**Edit 3n — update `_compute_tier_levels` to iterate levels 1–2 only.** Find:

```python
    for level in range(1, 5):
```

Change to:

```python
    for level in range(1, 3):
```

**Edit 3o — fix the "top-level precision = Level 4" reference in `main`.** Find the block:

```python
        l4 = next((l for l in summary.tier_levels if l.level == 4), None)
        prec_matched = l4.precision_matched if l4 else 0
        prec_total = l4.precision_total if l4 else 0
```

Change to:

```python
        l_top = next((l for l in summary.tier_levels if l.level == 2), None)
        prec_matched = l_top.precision_matched if l_top else 0
        prec_total = l_top.precision_total if l_top else 0
```

Also remove the `source` field from the `extracted_findings` block in `build_json_output` — find `"source": ef.source,` and delete that line.

- [ ] **Step 4: Run the rubric tests — verify PASS**

Run: `uv run pytest tests/test_detect_eval_rubric.py -v`
Expected: 4 passed.

- [ ] **Step 5: Sanity-check that the original prompt module tests still pass**

Run: `uv run pytest tests/ -v`
Expected: all tests in tests/test_prompts.py + tests/test_input_builder.py + tests/test_detect_eval_rubric.py pass.

- [ ] **Step 6: Commit**

```bash
git add src/eval/judge.py tests/test_detect_eval_rubric.py
git commit -m "detect_eval: add --rubric flag, drop Pashov-specific logic"
```

---

## Task 5: Simplify batch_detect_eval.py for the baseline layout

**Files:**
- Modify: `src/detection/batch.py`
- Create: `tests/test_batch_discovery.py`

The current `batch_detect_eval.py` has three discovery functions serving legacy layouts. Replace them with one function that walks `experiments/01-baseline/results/raw/<dataset>/<audit>/<model>.txt`.

Target invocation after this task:

```bash
uv run python src/detection/batch.py \
  --result-root experiments/01-baseline/results/raw \
  --dataset-root datasets \
  --model-label claude-opus-4.7 \
  --rubric lenient \
  --judge-model openai/gpt-5.4 \
  --output-json experiments/01-baseline/results/eval/claude-opus-4.7_lenient.json
```

where each audit-level report lives at `<result-root>/<dataset-name>/<audit>/<model-label>.txt` and each GT at `<dataset-root>/<dataset-name>/<audit>/ground_truth/ground_truth.md`.

- [ ] **Step 1: Create the fixture for discovery tests**

Run:

```bash
mkdir -p tests/fixtures/baseline_layout/result_root/Code4rena/audit-A
mkdir -p tests/fixtures/baseline_layout/result_root/DeFiHackLabsCVEs/chain@addr
mkdir -p tests/fixtures/baseline_layout/dataset_root/Code4rena/audit-A/ground_truth
mkdir -p tests/fixtures/baseline_layout/dataset_root/DeFiHackLabsCVEs/chain@addr/ground_truth
echo 'audit-A report body' > tests/fixtures/baseline_layout/result_root/Code4rena/audit-A/claude.txt
echo 'dhl report body' > tests/fixtures/baseline_layout/result_root/DeFiHackLabsCVEs/chain@addr/claude.txt
printf '%s\n' '# GT' '## 2. Vulns' '### 漏洞一（High，H1）：demo' '' 'demo body' > tests/fixtures/baseline_layout/dataset_root/Code4rena/audit-A/ground_truth/ground_truth.md
printf '%s\n' '# GT' '## 2. Vulns' '### 漏洞一（High，H1）：demo' '' 'demo body' > tests/fixtures/baseline_layout/dataset_root/DeFiHackLabsCVEs/chain@addr/ground_truth/ground_truth.md
```

- [ ] **Step 2: Write the failing discovery tests**

Create `tests/test_batch_discovery.py`:

```python
"""Tests for the new project-level (GT, report) discovery."""
from pathlib import Path

from src.detection.batch import discover_baseline_pairs


FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "baseline_layout"


def test_discover_finds_both_datasets():
    pairs = discover_baseline_pairs(
        result_root=FIXTURE_ROOT / "result_root",
        dataset_root=FIXTURE_ROOT / "dataset_root",
        model_label="claude",
    )
    assert len(pairs) == 2
    audits = {p.audit_name for p in pairs}
    assert audits == {"audit-A", "chain@addr"}


def test_discover_attaches_dataset_name_to_audit():
    pairs = discover_baseline_pairs(
        result_root=FIXTURE_ROOT / "result_root",
        dataset_root=FIXTURE_ROOT / "dataset_root",
        model_label="claude",
    )
    by_audit = {p.audit_name: p for p in pairs}
    assert by_audit["audit-A"].dataset == "Code4rena"
    assert by_audit["chain@addr"].dataset == "DeFiHackLabsCVEs"


def test_discover_resolves_gt_and_report_paths():
    pairs = discover_baseline_pairs(
        result_root=FIXTURE_ROOT / "result_root",
        dataset_root=FIXTURE_ROOT / "dataset_root",
        model_label="claude",
    )
    p = next(p for p in pairs if p.audit_name == "audit-A")
    assert p.report_path.name == "claude.txt"
    assert p.gt_path.name == "ground_truth.md"
    assert p.gt_path.exists()
    assert p.report_path.exists()


def test_discover_skips_when_report_missing(tmp_path):
    # If there's a GT but no report for that model, the audit is omitted.
    (tmp_path / "dataset_root/Code4rena/lonely/ground_truth").mkdir(parents=True)
    (tmp_path / "dataset_root/Code4rena/lonely/ground_truth/ground_truth.md").write_text("# empty\n## 2. Vulns\n")
    (tmp_path / "result_root/Code4rena/lonely").mkdir(parents=True)
    # No claude.txt — only codex.txt
    (tmp_path / "result_root/Code4rena/lonely/codex.txt").write_text("body")

    pairs = discover_baseline_pairs(
        result_root=tmp_path / "result_root",
        dataset_root=tmp_path / "dataset_root",
        model_label="claude",
    )
    assert pairs == []
```

- [ ] **Step 3: Run — verify fail**

Run: `uv run pytest tests/test_batch_discovery.py -v`
Expected: ImportError / AttributeError on `discover_baseline_pairs`.

- [ ] **Step 4: Refactor `src/detection/batch.py`**

Perform the following edits to `src/detection/batch.py`:

**Edit 4a — extend `ContractPair` with a `dataset` field and a `report_path` alias.**

Find:

```python
@dataclass
class ContractPair:
    audit_name: str
    contract_stem: str
    gt_path: Path
    result_path: Path
```

Replace with:

```python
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
```

**Edit 4b — add `discover_baseline_pairs`.** Append this function after the existing `discover_*` functions (or replace them outright if you prefer; the legacy ones are unused now):

```python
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
```

**Edit 4c — replace `build_parser` with a minimal surface**. Replace the whole `def build_parser(): ...` function body with:

```python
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
```

**Edit 4d — rewrite `main` to use the new discovery and pass `rubric`.** Replace the existing `def main(): ...` with:

```python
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
```

**Edit 4e — update `build_json_output` to include `rubric` in top-level output.** Find the function definition:

```python
def build_json_output(
    all_summaries: list[EvalSummary],
    model_label: str,
    judge_model: str,
) -> dict[str, Any]:
```

Change to:

```python
def build_json_output(
    all_summaries: list[EvalSummary],
    model_label: str,
    judge_model: str,
    rubric: str = "strict",
) -> dict[str, Any]:
```

Inside the function, find the outermost dict being returned (it has `"model"`, `"judge_model"`, `"aggregate"`, `"entries"`) and add `"rubric": rubric,` right after `"judge_model"`.

**Edit 4f — delete obsolete functions.** Remove (entire function body of each): `discover_pairs_from_result_dir`, `discover_pairs`, `discover_dhl_pairs`. Their call sites have all moved to `discover_baseline_pairs`.

Also remove the `_GT_EXCLUDE` set at the top if it's no longer referenced after the deletions.

- [ ] **Step 5: Run discovery tests — verify PASS**

Run: `uv run pytest tests/test_batch_discovery.py -v`
Expected: 4 passed.

- [ ] **Step 6: Run the full test suite — everything still green**

Run: `uv run pytest tests/ -v`
Expected: all tests pass (prompts, input_builder, rubric, discovery).

- [ ] **Step 7: Commit**

```bash
git add src/detection/batch.py tests/test_batch_discovery.py tests/fixtures/baseline_layout/
git commit -m "batch_detect_eval: new baseline layout discovery + rubric support"
```

---

## Task 6: Implement `src/detection/runner.py`

**Files:**
- Create: `src/detection/runner.py`

- [ ] **Step 1: Implement the runner**

Create `src/detection/runner.py`:

```python
#!/usr/bin/env python3
"""Run AC detection for a single model over all audits of a dataset.

Usage::

    uv run python src/detection/runner.py \\
        --dataset Code4rena \\
        --model-label claude-opus-4.7 \\
        --model-id anthropic/claude-opus-4.7 \\
        [--audit-filter 2024-05-olas] \\
        [--concurrency 4]

For each audit under `datasets/<dataset>/<audit>/source_code/`, builds a
project-level prompt via `src.detection.input_builder.build_project_input`,
sends it to OpenRouter with `src.prompts.DETECTION_PROMPT` as the
system prompt, and writes:

    experiments/01-baseline/results/raw/<dataset>/<audit>/<model-label>.txt
    experiments/01-baseline/results/raw/<dataset>/<audit>/<model-label>.meta.json

The .meta.json records: model_id, input_chars, output_tokens (if the
provider returns them), latency_seconds, attempt count, fallback_mode
(per-project | per-file), errors.
"""

import argparse
import asyncio
import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    from openai import AsyncOpenAI
except ImportError:
    print("ERROR: pip install openai", file=sys.stderr)
    sys.exit(1)

# OpenAI-compat SDK pointed at OpenRouter.
if os.environ.get("OPENROUTER_API_KEY") and not os.environ.get("OPENAI_API_KEY"):
    os.environ["OPENAI_API_KEY"] = os.environ["OPENROUTER_API_KEY"]
    os.environ.setdefault("OPENAI_BASE_URL", "https://openrouter.ai/api/v1")

from src.detection.input_builder import build_project_input  # noqa: E402
from src.prompts import DETECTION_PROMPT  # noqa: E402


DATASET_CHOICES = ["Code4rena", "DeFiHackLabsCVEs"]


@dataclass
class RunMeta:
    audit: str
    model_label: str
    model_id: str
    input_chars: int
    output_chars: int = 0
    latency_seconds: float = 0.0
    attempts: int = 0
    fallback_mode: str = "per-project"  # or "per-file"
    errors: list[str] = field(default_factory=list)


async def _call_model(
    client: AsyncOpenAI,
    model_id: str,
    user_content: str,
) -> str:
    """Single OpenRouter call. Temperature=0, no tools, no extended thinking."""
    resp = await client.chat.completions.create(
        model=model_id,
        messages=[
            {"role": "system", "content": DETECTION_PROMPT},
            {"role": "user", "content": user_content},
        ],
        temperature=0,
        # Do NOT enable reasoning / extended thinking at baseline.
    )
    return resp.choices[0].message.content or ""


async def _run_one_audit(
    client: AsyncOpenAI,
    dataset: str,
    audit_dir: Path,
    out_dir: Path,
    model_label: str,
    model_id: str,
    sem: asyncio.Semaphore,
) -> RunMeta:
    meta = RunMeta(
        audit=audit_dir.name,
        model_label=model_label,
        model_id=model_id,
        input_chars=0,
    )
    async with sem:
        t0 = time.time()
        try:
            body = build_project_input(audit_dir)
            meta.input_chars = len(body)
            # Primary attempt: one shot per project.
            text = ""
            for attempt in range(1, 4):
                meta.attempts = attempt
                try:
                    text = await _call_model(client, model_id, body)
                    break
                except Exception as e:  # broad — retry on any transient error
                    err = f"attempt {attempt}: {type(e).__name__}: {e}"
                    meta.errors.append(err)
                    if attempt < 3:
                        await asyncio.sleep(2 ** attempt)
                    else:
                        raise
            meta.output_chars = len(text)
        except Exception as outer:
            meta.errors.append(f"FINAL: {type(outer).__name__}: {outer}")
            text = f"<RUN FAILED: {outer}>"
        meta.latency_seconds = round(time.time() - t0, 2)

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{model_label}.txt").write_text(text, encoding="utf-8")
    (out_dir / f"{model_label}.meta.json").write_text(
        json.dumps(meta.__dict__, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return meta


async def run(args: argparse.Namespace) -> int:
    dataset_dir = Path("datasets") / args.dataset
    if not dataset_dir.is_dir():
        print(f"ERROR: dataset dir not found: {dataset_dir}", file=sys.stderr)
        return 1

    audits = sorted(p for p in dataset_dir.iterdir() if p.is_dir())
    if args.audit_filter:
        audits = [a for a in audits if a.name == args.audit_filter]

    out_root = Path("experiments/01-baseline/results/raw") / args.dataset
    sem = asyncio.Semaphore(args.concurrency)

    client = AsyncOpenAI()

    tasks = [
        _run_one_audit(
            client,
            args.dataset,
            a,
            out_root / a.name,
            args.model_label,
            args.model_id,
            sem,
        )
        for a in audits
    ]

    print(f"Running {len(tasks)} audit(s) on {args.model_id} (label: {args.model_label})")
    metas = await asyncio.gather(*tasks, return_exceptions=False)

    n_ok = sum(1 for m in metas if not m.errors or m.errors[-1].startswith("attempt"))
    n_fail = len(metas) - n_ok
    print(f"Done. OK={n_ok} FAIL={n_fail}. Outputs under {out_root}/")

    return 0 if n_fail == 0 else 2


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="run_detection.py")
    p.add_argument("--dataset", choices=DATASET_CHOICES, required=True)
    p.add_argument("--model-label", required=True,
                   help="Short label used in filenames, e.g. claude-opus-4.7.")
    p.add_argument("--model-id", required=True,
                   help="OpenRouter model id, e.g. anthropic/claude-opus-4.7.")
    p.add_argument("--audit-filter", default=None,
                   help="Only run this audit (by dir name).")
    p.add_argument("--concurrency", type=int, default=4,
                   help="Max parallel audits (default: 4).")
    return p


def main() -> None:
    args = build_parser().parse_args()
    code = asyncio.run(run(args))
    sys.exit(code)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Smoke the runner with `--help` (no API call)**

Run: `uv run python src/detection/runner.py --help`
Expected: exits 0, shows usage.

- [ ] **Step 3: Commit**

```bash
git add src/detection/runner.py
git commit -m "Add run_detection.py: OpenRouter-backed per-audit detection runner"
```

---

## Task 7: End-to-end smoke test on `2024-05-olas`

`2024-05-olas` has 679 LoC total — the smallest Code4rena audit. Use it for a cheap end-to-end sanity check before spending real money on the full dataset.

- [ ] **Step 1: Verify `.env` has `OPENROUTER_API_KEY` set**

Run:

```bash
test -n "$(grep '^OPENROUTER_API_KEY=..' .env)" && echo "OK" || echo "ERROR: set OPENROUTER_API_KEY in .env"
```

Expected: `OK`. If not, stop and set the key.

- [ ] **Step 2: Run detection on 2024-05-olas with Claude Opus 4.7**

Run:

```bash
uv run python src/detection/runner.py \
  --dataset Code4rena \
  --audit-filter 2024-05-olas \
  --model-label claude-opus-4.7 \
  --model-id anthropic/claude-opus-4.7 \
  --concurrency 1
```

Expected output includes: `Done. OK=1 FAIL=0`. Files produced:
- `experiments/01-baseline/results/raw/Code4rena/2024-05-olas/claude-opus-4.7.txt` (non-empty)
- `experiments/01-baseline/results/raw/Code4rena/2024-05-olas/claude-opus-4.7.meta.json`

- [ ] **Step 3: Hand-inspect the raw report**

Run: `head -100 experiments/01-baseline/results/raw/Code4rena/2024-05-olas/claude-opus-4.7.txt`
Expected: at least some finding text; the model shouldn't have refused.

If empty or refusing: abort and investigate prompt / API error in the `.meta.json` `errors` field.

- [ ] **Step 4: Run eval under both rubrics**

Run:

```bash
uv run python src/detection/batch.py \
  --result-root experiments/01-baseline/results/raw \
  --dataset-root datasets \
  --model-label claude-opus-4.7 \
  --rubric strict \
  --judge-model openai/gpt-5.4 \
  --audit-filter 2024-05-olas \
  --output-json experiments/01-baseline/results/eval/smoke_claude_strict.json

uv run python src/detection/batch.py \
  --result-root experiments/01-baseline/results/raw \
  --dataset-root datasets \
  --model-label claude-opus-4.7 \
  --rubric lenient \
  --judge-model openai/gpt-5.4 \
  --audit-filter 2024-05-olas \
  --output-json experiments/01-baseline/results/eval/smoke_claude_lenient.json
```

Expected: both commands exit 0 and produce JSON files. Lenient score should be >= strict score for the same audit.

- [ ] **Step 5: Commit the smoke-test artifacts (optional — user may prefer not to)**

Prompt the user before committing raw LLM outputs. If the user says yes:

```bash
git add experiments/01-baseline/results/raw/Code4rena/2024-05-olas/ experiments/01-baseline/results/eval/smoke_*
git commit -m "Smoke test: 2024-05-olas with Claude Opus 4.7 under both rubrics"
```

If the user prefers not to commit raw outputs, add a `.gitignore` entry for `experiments/01-baseline/results/raw/` and only commit the eval JSONs.

---

## Task 8: Aggregation script

**Files:**
- Create: `src/eval/aggregate.py`

This reads all eval JSONs under `experiments/01-baseline/results/eval/`, computes macro + micro recall/precision, and emits a summary table.

- [ ] **Step 1: Implement `src/eval/aggregate.py`**

Create `src/eval/aggregate.py`:

```python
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
            micro_tp = sum(e.get("score", 0) for e in entries)
            micro_total = sum(e.get("max_score", 0) for e in entries)
            micro_p_match = sum(e.get("precision_matched", 0) for e in entries)
            micro_p_total = sum(e.get("precision_total", 0) for e in entries)

            # Macro: average per-audit ratios.
            recalls = [e["score"] / e["max_score"] for e in entries if e.get("max_score")]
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
```

- [ ] **Step 2: Sanity check with `--help`**

Run: `uv run python src/eval/aggregate.py --help`
Expected: exits 0.

- [ ] **Step 3: Commit**

```bash
git add src/eval/aggregate.py
git commit -m "Add aggregation script for baseline eval results"
```

---

## Task 9: Runbook

**Files:**
- Create: `docs/superpowers/specs/2026-04-18-ac-baseline-runbook.md`

- [ ] **Step 1: Write the runbook (commands + gating)**

Create `docs/superpowers/specs/2026-04-18-ac-baseline-runbook.md`:

```markdown
# AC Baseline — Runbook

**Spec:** `2026-04-18-ac-baseline-experiment-design.md`
**Plan:** `docs/superpowers/plans/2026-04-18-ac-baseline-experiment.md`

## Prereqs

- `OPENROUTER_API_KEY` set in `.env`.
- `uv sync` completed.

## Stage 1 — Smoke test (already covered in Task 7)

See plan Task 7.

## Stage 2 — Full detection run

Both models × both datasets. Run sequentially to bound cost exposure.

```bash
# Claude Opus 4.7 × Code4rena
uv run python src/detection/runner.py \
  --dataset Code4rena --model-label claude-opus-4.7 \
  --model-id anthropic/claude-opus-4.7 --concurrency 4

# Claude Opus 4.7 × DeFiHackLabsCVEs
uv run python src/detection/runner.py \
  --dataset DeFiHackLabsCVEs --model-label claude-opus-4.7 \
  --model-id anthropic/claude-opus-4.7 --concurrency 4

# GPT Codex 5.3 × Code4rena
uv run python src/detection/runner.py \
  --dataset Code4rena --model-label gpt-codex-5.3 \
  --model-id openai/gpt-5.3-codex --concurrency 4

# GPT Codex 5.3 × DeFiHackLabsCVEs
uv run python src/detection/runner.py \
  --dataset DeFiHackLabsCVEs --model-label gpt-codex-5.3 \
  --model-id openai/gpt-5.3-codex --concurrency 4
```

After each run, spot-check 5–10 outputs under `experiments/01-baseline/results/raw/<dataset>/*/` for refusals or empty outputs.

## Stage 3 — Full evaluation

2 models × 2 rubrics = 4 eval runs.

```bash
for model in claude-opus-4.7 gpt-codex-5.3; do
  for rubric in strict lenient; do
    uv run python src/detection/batch.py \
      --result-root experiments/01-baseline/results/raw \
      --dataset-root datasets \
      --model-label "$model" --rubric "$rubric" \
      --judge-model openai/gpt-5.4 \
      --output-json "experiments/01-baseline/results/eval/${model}_${rubric}.json"
  done
done
```

## Stage 4 — Aggregate

```bash
uv run python src/eval/aggregate.py
```

Read `experiments/01-baseline/results/eval/summary.md` for the Recall/Precision table.

## Rollback

Any stage can be re-run idempotently — outputs overwrite. To restart from scratch:

```bash
rm -rf results/baseline
```

Or to restore the pre-baseline inherited state:

```bash
git checkout archive/inherited-acttoolbench-snapshot
```
```

- [ ] **Step 2: Commit**

```bash
git add docs/superpowers/specs/2026-04-18-ac-baseline-runbook.md
git commit -m "Add baseline runbook"
```

---

## Self-review checklist (run before declaring the plan done)

- [ ] All Task N "Run:" commands reference paths/files that exist after prior tasks.
- [ ] No placeholder phrases (`TBD`, `TODO`, `implement later`).
- [ ] Every function referenced in a later task was defined in an earlier task.
- [ ] `select_judge_prompt` signature matches the import in `detect_eval.py` and the call in `judge_single_vulnerability`.
- [ ] `build_project_input(audit_dir)` signature matches its use in `run_detection.py`.
- [ ] `discover_baseline_pairs(result_root, dataset_root, model_label, audit_filter)` signature matches its use in `main`.
- [ ] Every module imported (`src.prompts`, `src.detection.input_builder`) has a matching create task earlier in the plan.
- [ ] Every `uv run pytest` command in the plan has a corresponding test creation step earlier.
