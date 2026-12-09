# Experiment 02 — Astra Medium subscription pilot

Completed 2026-10-04: **12 projects / 16 annotated vulnerabilities**, using
`gpt-6-astra` with `medium` reasoning. Astra returned 11 valid reports; one request
was blocked by the platform's cybersecurity safeguard. All 12 projects' available
old/new reports were evaluated. See [manifest.json](manifest.json) and [sample.json](sample.json).

**结论：订阅额度可以完成这类回测。在本次样本中，Astra Medium 相比旧 Codex 5.3
的召回有所提高，但严格召回仍低于 Claude Opus 4.7；仅更换模型没有消除“找到相关
风险、却没有说对漏洞机制”的问题。这是小样本试跑，尚不能替代完整 130 项目的基线。**

## Paired results

All four models were re-scored by the same new Astra Medium evaluator on the same
12 projects. Recall includes unavailable detector outputs as full FN.

| Model | Valid reports | Lenient recall | Strict recall | Lenient precision | Strict precision |
|---|---:|---:|---:|---:|---:|
| GPT-6 Astra Medium | 11/12 | 10/16 (62.50%) | 7/16 (43.75%) | 12/22 (54.55%) | 7/22 (31.82%) |
| Claude Opus 4.7 | 12/12 | 10/16 (62.50%) | 10/16 (62.50%) | 13/33 (39.39%) | 12/33 (36.36%) |
| GPT Codex 5.3 | 12/12 | 7/16 (43.75%) | 6/16 (37.50%) | 9/23 (39.13%) | 6/23 (26.09%) |
| GLM 5.1 | 10/12 | 6/16 (37.50%) | 6/16 (37.50%) | 6/13 (46.15%) | 6/13 (46.15%) |

On Astra's 11 successful outputs alone, recall is 10/15 (66.67%) lenient and
7/15 (46.67%) strict. Those denominators differ from other models' completed-output
subsets; the table above is the shared all-selected comparison.

Three Astra matches disappear under the strict mechanism requirement: salty H1,
stader M1, and DeFiHackLabs `bsc@0x0FDf…` V-1. Of five selected vulnerabilities
missed by all three historical models under the old lenient judge, Astra recovers
two under the new lenient judge, but only one strictly (traitforge M17). This
comparison changes the judge and does not validate the underlying GT. See the
[common FN follow-up](results/eval/common_fn_followup.json).

Precision means agreement with finite frozen GT, not verified false-positive rate.
Manual spot-checking found one safe-code observation counted as a Claude finding
in NFTX. Removing only that observation changes aggregate precision to 13/32
(40.63%) lenient and 12/32 (37.50%) strict; recall is unchanged. The saved automatic
results are unmodified. See [manual review](results/eval/manual_review.md), which
covers six projects rather than every judgment. No strict-true / lenient-false
inconsistency was returned across the full evaluation.

- [Full scores](results/eval/pilot_summary.json) and [detailed table](results/eval/pilot_summary.md)
- [Historical subset scores with the old GPT-5.4 judge](results/eval/historical_subset.json)

## Runtime and quota

The actual backend is the official **`codex exec` CLI**, driven from Python using
an existing ChatGPT subscription login. The TypeScript SDK was not installed or
directly used for this pilot; no OpenAI API key was passed to child processes.
ChatGPT.app's bundled CLI 0.160.0 was used because the Homebrew 0.144.1 runtime was
rejected by Astra's server compatibility check. The global CLI installation and
account settings were not modified.

- 12 detector calls: 11 successful, 1 platform safeguard failure.
- 12 evaluator calls: all successful and structurally validated.
- Calls overlapped; elapsed inference time was **16.4 minutes**, from 16:32:32 to
  16:48:59 Asia/Shanghai on 2026-10-04.
- Shared weekly usage increased from **5% to 13%** across the saved snapshots.
  This includes the main chat and other concurrent activity, so the eight-point
  change is not an isolated experiment bill. **No quota reset was used.**
- Successful calls reported 912,128 input tokens (374,400 cached) and 73,176
  output tokens. These are runtime counters; do not add cache to input or reasoning
  to output. The failed call reported no usage, so any consumption there is unknown.
- **37 offline tests passed**. Source/prompt/output hashes matched; no model tool
  activity was recorded. Generated PoCs were not executed.

The failed detector request was
`DeFiHackLabsCVEs/eth@0xa9f08c2df8e09b32eefa85f5ec459c040248b06c`.
Its original failure metadata and events are preserved. It was not retried or
rephrased to bypass the safeguard. The runner skips a saved safeguard failure
instead of automatically retrying it. The evaluator's missing-report status for
this case is explained by that metadata.

See [runtime summary](results/runtime_summary.json), [detector artifact audit](results/runtime_audit.json),
and [before](results/usage-before.json) / [after](results/usage-after.json) quota snapshots.
The audit's runner hash predates the final automatic-retry guard; final source
hashes are in the runtime summary. CLI arguments and metadata confirm the requested
model/effort/authentication, but do not independently attest server implementation.

## Scope and controls

- Six Code4rena projects / ten GT vulnerabilities, and six DeFiHackLabsCVEs
  projects / six GT vulnerabilities.
- Each dataset has two projects per source-size third and two per historical
  outcome group: all three fully detected, mixed, and common false negative.
- Fixed selection seed: 20261004. No selection used new Astra outputs.
- Empty Solidity inputs and bundles larger than 700,000 characters were excluded.
  The large stratum includes an example from its upper half in each dataset.
- This deliberately balanced sample **does not estimate population accuracy**.

The detector receives the exact original baseline prompt and full source bundle.
Each call uses a fresh ephemeral Codex session in an empty temporary directory.
Shell, browsing, apps, plugins, computer use and subagents are disabled; project
instructions and skill descriptions are excluded. No GT, old report, analysis,
selection outcome or parent-chat history enters the detector prompt. Event logs
must show no tool activity for a run to count as valid.

Reasoning, the Codex harness, default output budget and unavailable temperature
control differ from the old API runs: this is not a model-only causal comparison.

## Evaluation limits

A separate fresh Astra Medium session per project receives frozen GT and the
available anonymously labelled reports. It extracts findings once, then applies
the original lenient and strict rubric definitions. Every GT ID, finding reference,
verbatim excerpt and source hash is validated before aggregation. Completion failures
contribute full FN to all-selected recall and no finding trials to precision.

This judge differs from the historical GPT-5.4 judge and sees several reports,
both rubrics and GT in one context. Same-model self-evaluation, style recognition
and shared context can cause correlated judgments. Anonymous labels do not remove
these limitations. Use this pilot as exploratory evidence; it does not establish
overall model ranking.

## Reproduce

Run from the repository root with `uv run`. An existing ChatGPT login is required;
API authentication is rejected. Quota is shared with other Codex use.

```bash
uv run python experiments/02-astra-medium-pilot/tools/select_sample.py
uv run python experiments/02-astra-medium-pilot/tools/run_codex.py --concurrency 2
uv run python experiments/02-astra-medium-pilot/tools/evaluate_pilot.py prepare
uv run python experiments/02-astra-medium-pilot/tools/run_codex.py --request-json experiments/02-astra-medium-pilot/requests/eval/Code4rena__*.json experiments/02-astra-medium-pilot/requests/eval/DeFiHackLabsCVEs__*.json --concurrency 2
uv run python experiments/02-astra-medium-pilot/tools/evaluate_pilot.py ingest
uv run pytest -q tests experiments/02-astra-medium-pilot/tools/test_evaluate_pilot.py
```

The detector command returns nonzero while the preserved safeguard failure exists;
this is intentional. Evaluation can still score all available reports. Identical
successful calls resume only after hash verification. Transient failed calls are
archived before retry. See [evaluation adapter details](tools/EVALUATION.md).

The new evaluator constants are versioned in `src/prompts/astra_medium_pilot_v1.py`;
`prompts/eval_batch_v1.txt` is an exact template snapshot. The unchanged original
detector/rubric definitions remain in `src/prompts/baseline_v1.py`. Exact requests,
anonymous mappings, responses, metadata and JSONL logs are retained here.
Experiment 01 is unchanged.
