# Experiment 04 — Astra Ultra versus High and Medium

Completed 2026-10-05. **11 paired projects, 15 frozen GT vulnerabilities.**

**结论：本轮 Ultra 没有增加标注漏洞命中，反而比 Medium/High 少一个严格命中。宽松精度有所上升，但检测输出 token 为 Medium 的 2.18 倍、累计检测耗时为 2.65 倍。在这个小样本上，继续用 Medium 作主 baseline；High 和 Ultra 可作为配置对照，尚无证据支持全面升级到 Ultra。**

## Paired results

The Astra Medium judge anonymously re-evaluated the preserved Medium and High
reports alongside the new Ultra report for each project. All rows below use
these new common judgments on the same 11 projects.

| Metric | Medium | High | Ultra |
|---|---:|---:|---:|
| Valid detector reports | 11/11 | 11/11 | 11/11 |
| Lenient recall | 10/15 (66.67%) | 10/15 (66.67%) | 10/15 (66.67%) |
| Strict recall | 7/15 (46.67%) | 7/15 (46.67%) | 6/15 (40.00%) |
| Lenient GT-match precision | 12/22 (54.55%) | 12/20 (60.00%) | 13/20 (65.00%) |
| Strict GT-match precision | 7/22 (31.82%) | 7/20 (35.00%) | 6/20 (30.00%) |
| Extracted findings | 22 | 20 | 20 |

Ultra has **zero lenient GT gains/losses and zero strict gains / one strict loss**
against both comparators. Medium and High retain their previous per-GT decisions
and aggregate precision from experiment 03; the observed regression is not a
change in their rejudged scores.

The strict loss is **TraitForge M17**. Medium and High identify a payout sent to
the caller instead of the NFT owner, allowing an approved operator to receive
someone else's redemption proceeds. Ultra instead reports an incorrect
`isApprovedForAll` lookup and rejection of authorized redemptions. It does not
identify the wrong payout recipient. The shared function and access-control
category still satisfy the lenient rubric, but the concrete mechanism differs.

Ultra adds a WalletLibrary finding about the wallet constructor ignoring failed
initialization. The judge matches it leniently to the existing initialization
GT but excludes it strictly: the new finding concerns a residual uninitialized
proxy, while GT concerns the shared library itself. Ultra also omits the fixed
address authority-design finding in CoinToken that Medium/High reported. This
combination improves lenient precision without recovering another GT. It does
not establish that the additional claim is independently verified or that the
omitted claim was a real false positive.

The earlier mechanism gaps remain: Salty H1 and Stader M1 are lenient-only;
TraitForge H6 and M8 are missed. The DeFi subset keeps the same 3/5 lenient and
2/5 strict recall across efforts. Aditus and landNFT remain successful reports
with no findings, not execution failures; the landNFT GT depends on an external
Minter implementation absent from the frozen input.

- [Scores and paired deltas](results/eval/pilot_summary.md)
- [Per-GT transitions and historical judge drift](results/eval/verdict_transitions.md)
- [Code4rena source/GT review](results/eval/review_code4rena.md)
- [DeFi source/GT review](results/eval/review_defi.md)

The reviews are assistant checks with effort labels visible, not external human
validation or an independent blind judge. Original outputs, automatic scores
and frozen GT are preserved unchanged. Precision measures matches to finite
annotations, not independently verified vulnerability truth.

## Runtime and subscription usage

Detector-only counters on the same 11 successful projects:

| Runtime counter | Medium | High | Ultra |
|---|---:|---:|---:|
| Input tokens, including cached | 790,610 | 812,359 | 2,565,121 |
| Cached input tokens | 374,400 | 381,056 | 2,099,840 |
| Output tokens, including reasoning | 35,069 | 50,991 | 76,487 |
| Reasoning output tokens | 10,487 | 19,094 | 47,479 |
| Sum of request durations | 1,174.94 s | 1,563.17 s | 3,113.26 s |
| Median request duration | 97.92 s | 160.07 s | 287.72 s |
| Saved final report characters | 31,068 | 29,650 | 25,451 |

Ultra uses **2.181× Medium's output tokens and 2.650× its cumulative detection
time**; versus High these ratios are **1.500× and 1.992×**. These are CLI runtime
counters, not prices. Cached input is a subset of input and reasoning output is
a subset of output; neither should be added a second time. Output tokens also
do not measure final report length: Ultra's saved final reports are shorter in
aggregate. Latency and usage can vary with sampling, cache and service state.

The 11 new Medium judge calls used 100,375 input and 29,403 output tokens. All
11 detection and 11 evaluation calls succeeded without retries. From the first
Ultra request to the final evaluation, elapsed time was **33.4 minutes**
(14:02:39–14:36:00 Asia/Shanghai). The initial Lybra capability probe ran first;
the remaining detection used concurrency two and evaluation overlapped. This
elapsed interval includes orchestration gaps, unlike summed request durations.

Shared weekly subscription usage moved from **30% to 46%** in the same reset
window. This includes this chat and concurrent activity, not an isolated
experiment charge. **No API key, purchased API calls, or quota reset was used.**
The backend was official `codex exec` **0.160.0** with the existing ChatGPT login,
not a direct invocation of the TypeScript SDK.

See [runtime integrity checks and counters](results/runtime_summary.json),
[before quota](results/usage-before.json) and [after quota](results/usage-after.json).

## Ultra configuration and controls

- The local model catalogue advertised `gpt-6-astra` with `ultra`, described as
  maximum reasoning with automatic task delegation; the sanitized evidence is
  in [model availability](results/model_availability.json).
- Ultra permits delegation with up to three simultaneously spawned threads;
  the prior Medium/High detectors disabled it. Thus **both effort and delegation
  permission change**. This is a configuration comparison, not an isolated
  change to reasoning budget. Child model/effort use runtime inheritance.
- All saved Ultra logs contain **zero explicit collaboration events**, and all
  detectors/judges record zero external tool events. Zero visible events do not
  independently establish the backend's internal behavior or whether reported
  usage would include delegated children. No generated PoC was executed.
- The same 11-project cohort was frozen before inference, using the successful
  reports from experiment 02 and the paired cohort from experiment 03. The prior
  safeguard-refused audit remains excluded without retry.
- Source bundles, baseline instructions, model ID, CLI version and output-budget
  defaults are unchanged. Argument checks permit only the declared detector
  effort/delegation differences. The timeout remains 900 seconds.
- Fresh ephemeral sessions use empty directories, disabled external tools and
  project skills, and no parent-chat history, previous findings or GT in detector
  inputs. Saved metadata confirms requested settings, not independently attested
  server model identity.
- The judge remains tool-free Astra Medium with unchanged extraction, lenient
  and strict prompts. It sees three anonymous reports and GT. Historical drift
  from the previous two-report judging context is recorded separately.
- Same-family judging and shared report context can produce correlated errors.
  This is one draw per configuration on an outcome-balanced development subset,
  conditioned on Medium completion. It does not demonstrate that Ultra is worse
  in general, nor establish population performance or statistical significance.
- **125 offline tests passed.** All 11 paired artifact checks and all 11 semantic
  evaluation-response validations passed. Tests made no model calls.

Experiments 01–03 are unchanged. See [manifest](manifest.json),
[frozen sample](sample.json), and [test record](results/validation.json).

## Reproduce

Run from the repository root using `uv run` and an existing ChatGPT subscription
login. Successful matching requests are hash-verified and skipped on resume;
saved platform-safeguard failures are not automatically retried.

```sh
uv run python experiments/04-astra-ultra-pilot/tools/run_codex.py --prepare-only
uv run python experiments/04-astra-ultra-pilot/tools/run_codex.py --concurrency 2
uv run python experiments/04-astra-ultra-pilot/tools/evaluate_ultra.py prepare
uv run python experiments/04-astra-ultra-pilot/tools/run_codex.py --request-json experiments/04-astra-ultra-pilot/requests/eval/Code4rena__*.json experiments/04-astra-ultra-pilot/requests/eval/DeFiHackLabsCVEs__*.json --concurrency 2
uv run python experiments/04-astra-ultra-pilot/tools/evaluate_ultra.py ingest
uv run python experiments/04-astra-ultra-pilot/tools/compare_verdicts.py
uv run python experiments/04-astra-ultra-pilot/tools/summarize_runtime.py
uv run pytest -q tests experiments/02-astra-medium-pilot/tools/test_evaluate_pilot.py experiments/03-astra-high-pilot/tools/test_run_codex.py experiments/03-astra-high-pilot/tools/test_evaluate_high.py experiments/04-astra-ultra-pilot/tools/test_run_ultra.py experiments/04-astra-ultra-pilot/tools/test_evaluate_ultra.py
```

Evaluation may overlap detection: `prepare` creates only ready requests, and
`ingest --allow-partial` / `compare_verdicts.py --allow-partial` explicitly mark
incomplete summaries. Final runtime summarization requires completed inference
and validated scores. Requests contain absolute output paths for this checkout;
preserve the original artifacts before reproducing at another location.
