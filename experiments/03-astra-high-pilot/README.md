# Experiment 03 — Astra High versus Medium

Completed 2026-10-05. **11 paired projects, 15 frozen GT vulnerabilities.**

**结论：这轮 High 没有增加或丢失任何标注漏洞的命中。它少报两条未匹配 GT 的发现，使精度略升，但检测输出 token 增加 45.4%、累计检测耗时增加 33.0%。在当前小样本证据下，继续采用 Medium 主 baseline 更合适；High 保留为思考强度对照。**

## Paired results

The same Astra Medium judge re-evaluated the original Medium reports and new High
reports together under anonymous labels. These are new common-judge scores on the
same 11 projects, not a comparison against the previous 12-project denominator.

| Metric | Medium | High |
|---|---:|---:|
| Valid detector reports | 11/11 | 11/11 |
| Lenient recall | 10/15 (66.67%) | 10/15 (66.67%) |
| Strict recall | 7/15 (46.67%) | 7/15 (46.67%) |
| Lenient GT-match precision | 12/22 (54.55%) | 12/20 (60.00%) |
| Strict GT-match precision | 7/22 (31.82%) | 7/20 (35.00%) |
| Extracted findings | 22 | 20 |

Per-GT comparison found **zero gains and zero losses** under either rubric.
Medium's new judgments also agree with its previous judgments on these same
15 GT items; no compensating gain/loss was hidden by the aggregate totals.

The two omitted findings are a conditional configuration-proxy initialization
issue in Stader and an idle-assets deposit/mint issue in PoolTogether Vault.
Neither is in the frozen GT. Their omission does not establish that High corrected
two actual false positives. Salty H1 and Stader M1 still match only leniently:
both efforts identify a related access-control issue but a different mechanism
from the frozen annotation. High also still misses TraitForge H6 and M8.

- [Scores and paired deltas](results/eval/pilot_summary.md)
- [Per-GT transitions and judge drift](results/eval/verdict_transitions.md)
- [Code4rena review](results/eval/manual_review_code4rena.md)
- [DeFiHackLabs review](results/eval/manual_review_defi.md)

The reviews are assistant checks of the original materials, with effort labels
visible; they are not external human validation or a blind independent judge.
Raw model responses and automatic scores are preserved unchanged.

## Runtime and quota

Detector-only comparison, restricted to the same 11 successful projects:

| Runtime counter | Medium | High | High / Medium |
|---|---:|---:|---:|
| Input tokens, including cached | 790,610 | 812,359 | 1.028× |
| Cached input tokens | 374,400 | 381,056 | — |
| Output tokens, including reasoning | 35,069 | 50,991 | 1.454× |
| Reasoning output tokens | 10,487 | 19,094 | 1.821× |
| Sum of request durations | 1,174.94 s | 1,563.17 s | 1.330× |
| Median request duration | 97.92 s | 160.07 s | 1.635× |

The new 11 judge calls used 94,029 input and 20,586 output tokens. High detection
and evaluation overlapped and took **16.5 minutes** elapsed, from 09:41:03 to
09:57:34 Asia/Shanghai. Summed detector duration is not wall time.

Shared weekly usage moved from **18% to 28%** in the same reset window. That delta
includes this chat and concurrent activity, not just these inference calls.
**No API key, purchased API usage, or quota reset was used.** The backend is the
official `codex exec` CLI with an existing ChatGPT login, not a direct invocation
of the TypeScript SDK. Token counters are not a subscription-price formula.
Cached input is included in input; reasoning is included in output. Do not add
either a second time. Single-run latency is also affected by service and cache
variability.

See [runtime audit and usage](results/runtime_summary.json),
[before quota snapshot](results/usage-before.json), and
[after quota snapshot](results/usage-after.json).

## Controls and limitations

- The cohort was fixed before High inference: all 11 successful Medium reports
  from experiment 02 (six Code4rena and five DeFiHackLabs projects). Its prior
  platform-safeguard-blocked project was excluded without retry.
- Model remains `gpt-6-astra`; only requested detector reasoning effort changes
  from `medium` to `high`. Both use CLI **0.160.0**, identical source/instruction
  hashes, and identical CLI arguments after normalizing the effort value.
- Fresh ephemeral sessions, empty working directories, disabled external tools
  and skills, no parent-chat history or GT in detector inputs. No tool activity
  was recorded. No generated PoCs were executed.
- Same runtime-default output budget, unavailable temperature control, 900-second
  timeout and concurrency two. All 11 High calls and 11 judge calls succeeded.
- Judge effort remains **Medium**. Detection, extraction, lenient and strict
  prompts are unchanged. Original Medium reports were reused, not regenerated.
  Model/effort mappings remain outside model-visible judge inputs.
- Judge context changes from four reports in experiment 02 to two reports here;
  Medium drift is therefore measured separately. Same-family judging and shared
  context can still produce correlated errors despite anonymous labels.
- This is one run per effort on a deliberately balanced development subset,
  conditioned on Medium completion. It does not prove equivalent population
  performance or isolate effort from all sampling/server variation.
- Frozen GT has known limitations. Precision means matching finite annotations,
  not independently verified vulnerability truth. GT was not changed.
- CLI metadata confirms requested configuration, not independently attested
  server implementation. **71 offline tests passed**; all paired artifact checks
  and all 11 semantic response validations passed.

Experiments 01 and 02 are unchanged. See [manifest](manifest.json),
[sample](sample.json), and [test record](results/validation.json).

## Reproduce

Run from the repository root with `uv run` and an existing ChatGPT subscription
login. Successful matching requests are hash-verified and skipped on resume;
saved platform-safeguard failures are not automatically retried.

```sh
uv run python experiments/03-astra-high-pilot/tools/run_codex.py --prepare-only
uv run python experiments/03-astra-high-pilot/tools/run_codex.py --concurrency 2
uv run python experiments/03-astra-high-pilot/tools/evaluate_high.py prepare
uv run python experiments/03-astra-high-pilot/tools/run_codex.py --request-json experiments/03-astra-high-pilot/requests/eval/Code4rena__*.json experiments/03-astra-high-pilot/requests/eval/DeFiHackLabsCVEs__*.json --concurrency 2
uv run python experiments/03-astra-high-pilot/tools/evaluate_high.py ingest
uv run python experiments/03-astra-high-pilot/tools/compare_verdicts.py
uv run python experiments/03-astra-high-pilot/tools/summarize_runtime.py
uv run pytest -q tests experiments/02-astra-medium-pilot/tools/test_evaluate_pilot.py experiments/03-astra-high-pilot/tools/test_run_codex.py experiments/03-astra-high-pilot/tools/test_evaluate_high.py
```

Evaluation can overlap detection: `prepare` creates only ready requests;
`ingest --allow-partial` and `compare_verdicts.py --allow-partial` mark incomplete
summaries explicitly. Final runtime summarization requires every judge response
to be validated and every inference call complete. Generated requests contain
absolute output paths for this checkout; preserve original artifacts before
preparing a reproduction at a different location.
