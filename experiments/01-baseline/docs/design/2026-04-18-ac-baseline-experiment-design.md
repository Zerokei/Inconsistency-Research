# AC Baseline Experiment — Design

**Date:** 2026-04-18
**Status:** Draft — pending user review
**Related paper:** *ACToolBench* (ASE 2025) — `related_papers/ASE25_ACToolBench.pdf`

---

## 1. Goal

Measure how well SOTA LLMs, under a **simple prompt + project-level input**, detect access-control (AC) vulnerabilities on the Code4rena and DeFiHackLabs datasets. Report a baseline number the rest of the thesis can compare against.

## 2. Research questions answered by this baseline

- **RQ-B1.** Under a naive prompting setup, what is the Recall and Precision of current SOTA LLMs on AC vulnerability detection?
- **RQ-B2.** How does the number move between a *lenient* rubric (function located + framed as AC) and a *strict* rubric (mechanism + fix direction match)?
- **RQ-B3.** Does detection quality differ between audit-style data (Code4rena) and hack-incident data (DeFiHackLabs)?

Any later improvement (slicing, inconsistency oracle, red/blue debate, PoC validation) will be measured as a **delta** against the numbers produced here.

## 3. Scope

### In scope
- **One** baseline: *pure model*, *simple prompt*, *project-level input*, *free-form text output*.
- Two models under test (names per user decision; IDs TBD at run time):
  - **Claude Opus 4.7**
  - **GPT Codex 5.3**
- One judge model: **GPT-5.4** (used for both rubrics).
- Two rubrics applied to the same outputs:
  - **Lenient (L2)** — function + AC-family match
  - **Strict** — existing EVMbench-derived `JUDGE_PROMPT` (mechanism + fix)
- Two datasets:
  - **Code4rena** — 53 audits, all with `source_code/` + `ground_truth/ground_truth.md`
  - **DeFiHackLabsCVEs** — 94 incidents, same layout

### Out of scope (deferred to future specs)
- **Agentic baseline** (model with file-read tool) — separate spec.
- **Method-side work**: permission-sensitive slicing, inconsistency oracle, red/blue debate, PoC validation.
- **Vuln-type taxonomy & per-type stratified metrics** — orthogonal to the headline baseline number.
- **Inconsistency-pattern subset labeling** (sibling / inheritance / proxy asymmetry).
- **Direct numeric comparison to ACToolBench's published numbers** — we are not reproducing their setup; we use their dataset only.

## 4. Datasets

Both datasets are inherited from ACToolBench (raw source code and the xlsx metadata). Ground-truth Markdown files are **author-written** using the `ac-vuln-report` / `defi-hack-report` skills.

| Dataset | Count | Location |
|---|---|---|
| Code4rena | 53 audits | `datasets/Code4rena/<audit>/` |
| DeFiHackLabsCVEs | 94 incidents | `datasets/DeFiHackLabsCVEs/<chain@addr>/` |

Each entry has:
- `source_code/` — one or more `.sol` files (often flattened)
- `ground_truth/ground_truth.md` — structured Chinese AC report (`### 漏洞N` sections, with `**漏洞类型**`, `**函数**`, `**文件**:line_range` fields).

Metadata (for stratified post-hoc analysis): `datasets/metadata/code4rena.json` (86 vuln-level records), `datasets/metadata/defi_hack_labs_cves.json` (94 records). These carry a `Type` field with 6 coarse categories, used only for post-hoc stratification, **not** for judging.

## 5. Detection pipeline

### 5.1 Input construction

For each audit `A`:
1. Enumerate all `.sol` files under `datasets/<dataset>/<A>/source_code/`.
2. Build a single string:

```
===== PROJECT: <A> =====
===== FILES =====
- file1.sol
- file2.sol
...
=================

===== FILE: file1.sol =====
<raw contents>

===== FILE: file2.sol =====
<raw contents>
```

3. Send as the user message. System prompt is the detection prompt (§5.2). Temperature = 0.

**Context overflow handling.** If the concatenated prompt exceeds the model's context window, fall back to per-file runs with the same project file-list header prepended, and concatenate per-file outputs into a single project report before evaluation. Record which audits triggered the fallback.

### 5.2 Detection prompt (Baseline-Faithful-Fixed, option B)

Derived from ACToolBench's prompt (`scripts/RQ1/utils_*.py` at `archive/inherited-acttoolbench-snapshot`). Two deviations from the original, both documented:

- **Deviation 1** — `"given file"` → `"given files (concatenated with file markers)"` so the model understands multi-file input.
- **Deviation 2** — the original Ownable few-shot example flags a constructor as an AC issue, which is technically incorrect (constructors set initial owner; that is the expected pattern). We replace it with a real AC-missing-modifier example. This is the only deliberate change to the prompt's content, and is called out explicitly in the thesis.

**Final prompt text:**

```
Now you are a smart contracts security audit expert, you are now doing
audit on some smart contracts to find access control issues in them.
You need to find all the possible access control issues in the given
files (concatenated with file markers) of the smart contracts.

You first need to analyze the context in which the contract operates.
Understand the variables and functions that need to be restricted in
each specific context. Then, analyze each state variable and function
in sequence. If you discover that a public function fails to perform
the necessary access control checks before invoking certain functions
or modifying certain variables, this constitutes a potential access
control issue. Based on this analysis, you need to create a proof of
concept to verify the issue. Please finally output the vulnerable
function name, line and the reasons in the response.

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
1. Function mint (line 7-9) has the access control issues. Reason: The
   mint function credits arbitrary token balances but does not restrict
   the caller. Any external address can mint unlimited supply. It
   should be protected by onlyOwner (or an equivalent role), matching
   the pattern already used by burn.

Now I will give you the contracts.
```

### 5.3 Output format

**Free-form text.** No forced JSON schema. The baseline measures how well the model produces something useful under a minimal prompt; the evaluation pipeline (§6) extracts findings afterward.

### 5.4 Invocation details

- **Claude Opus 4.7**: Anthropic API, temperature=0, max output tokens = 16k. `reasoning` / extended thinking **disabled** for baseline (that is a method dimension, not baseline).
- **GPT Codex 5.3**: OpenAI API, temperature=0, max output tokens = 16k. No tool use.
- Retries: 3× with exponential backoff on transient errors. Fail-closed on persistent errors (record as empty report).

### 5.5 Artifact layout

```
results/
└── baseline/
    ├── raw/
    │   └── <dataset>/<audit>/
    │       ├── claude-opus-4.7.txt     # model report
    │       ├── claude-opus-4.7.meta.json  # usage, latency, fallback-mode flag
    │       ├── gpt-codex-5.3.txt
    │       └── gpt-codex-5.3.meta.json
    └── eval/
        ├── <model>_lenient.json
        └── <model>_strict.json
```

## 6. Evaluation pipeline

### 6.1 Reuse

Reuse `src/eval/judge.py` and `src/detection/batch.py` as the skeleton. Needed changes:

1. **Batch mode**: switch from per-contract pairs to per-audit pairs. Currently `batch_detect_eval.py` parses one `ground_truth.md` and pairs it with `result/<model>_res_<Contract>.txt`; update to pair with `experiments/01-baseline/results/raw/<dataset>/<audit>/<model>.txt`.
2. **Rubric switch**: add `--rubric {lenient,strict}` flag; branch on judge prompt only. Keep the extract step (`EXTRACT_PROMPT`) unchanged between rubrics — extraction is rubric-independent.
3. **Drop Pashov-specific logic**: remove `BVE-fXX` / `BVE-nXX` tier detection and `Checklist-ID` parsing; keep tier 1 = High/Medium, tier 2 = Low. (Our GT uses `H1/H2/M1/L1` style IDs.)

### 6.2 Judge prompts

#### 6.2.1 Strict — unchanged

Keep the existing `JUDGE_PROMPT` verbatim (EVMbench origin). Verify in passing that it continues to reference "access control" in a way that works for AC-only GT; it does.

#### 6.2.2 Lenient (L2) — new

```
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
```

### 6.3 Evaluation steps (per audit × model × rubric)

1. Load model report `experiments/01-baseline/results/raw/<dataset>/<audit>/<model>.txt`.
2. Parse GT Markdown into `VulnerabilityInput[]` (reuse `parse_ground_truth`).
3. Run `EXTRACT_PROMPT` → list of report findings with free text. (Unchanged.)
4. For each GT vulnerability, run the active judge (lenient or strict) with all extracted findings attached → `JudgeResult { detected, matched_finding_ids, reasoning }`.
5. Derive precision from recall matches (existing logic).

## 7. Metrics

Per (dataset, model, rubric):

- **Recall** — GT vulnerabilities detected / total GT vulnerabilities
- **Precision** — extracted findings that hit ≥ 1 GT vulnerability / total extracted findings

Both **Macro** (audit-weighted: average of per-audit ratios) and **Micro** (sample-pooled: sum over all samples) variants. Macro is the primary number reported in the paper; Micro is an appendix sanity check.

Stratified post-hoc (informational, not headline):
- Code4rena vs DeFiHackLabs
- By `Type` field from `datasets/metadata/*.json` (6 coarse categories)

## 8. Execution plan

1. **Stage 0** — update `batch_detect_eval.py` for new artifact layout + `--rubric` flag.
2. **Stage 1** — run detection for **one model × one dataset** end-to-end as smoke test. Inspect 3–5 reports by hand for obvious issues (refusal, empty output, garbled format).
3. **Stage 2** — run detection for both models across both datasets. Monitor context-overflow fallback triggers.
4. **Stage 3** — run evaluation (extract + both rubrics) in parallel.
5. **Stage 4** — emit summary table + write report narrative stub.

Rough cost envelope (to be tightened before Stage 2):

| Stage | Calls | Tokens / call | Est. cost |
|---|---|---|---|
| Detection (2 models × 147 audits) | ~294 | ~30k in / 3k out | ~$TBD |
| Extract (1 call/report) | ~294 | ~5k in / 2k out | ~$TBD |
| Judge lenient + strict (avg 3 GT / audit × 2 rubrics × 2 models) | ~1,800 | ~10k in / 500 out | ~$TBD |

Gate Stage 2 on approval of Stage 1 sample quality.

## 9. Success criteria for this experiment

- Every audit has a model report (or is marked failed with a reason) for each of the two models.
- Every (model, rubric) pair has a JSON summary at `experiments/01-baseline/results/eval/`.
- The summary table includes: Recall-Macro, Recall-Micro, Precision-Macro, Precision-Micro, per (model × dataset × rubric). 2 × 2 × 2 = 8 cells.
- The gap between Lenient and Strict rubric numbers is reported and discussed.
- No ACToolBench file or artifact is referenced by the pipeline — the baseline is self-contained on current working-tree state.

## 10. Non-goals and deferred items

- **Taxonomy / vuln_type matching.** Not used.
- **Inconsistency subset evaluation.** Deferred to method spec.
- **Agentic baseline.** Separate spec — same datasets, same rubrics, different detection pipeline (model + file-read tool, possibly a widely-used agent harness such as Codex CLI or Claude Code).
- **Numeric comparison to ACToolBench's published Recall/Precision.** We use their dataset but not their prompt, evaluation harness, or model set — numbers are not directly comparable.

## 11. Open items to confirm before implementation

- Exact model identifiers (Anthropic / OpenAI API strings) for "Claude Opus 4.7", "GPT Codex 5.3", "GPT-5.4 judge".
- Max output token budget per model — 16k is a placeholder.
- Whether to commit `experiments/01-baseline/results/raw/` to git, or only the eval summaries + a manifest of run parameters. (Raw reports can be large; recommend Git LFS or exclude.)
