# Astra Ultra vs High vs Medium — common-judge evaluation

Evaluated 11/11 audits. Complete: True. Judge: Astra Medium.

All three rows use newly generated uniform judgments on the same evaluated cohort.

| Model | Rubric | Outputs | Recall | Precision | Unmatched findings |
|---|---|---:|---:|---:|---:|
| gpt-6-astra-high | lenient | 11/11 | 10/15 | 12/20 | 8 |
| gpt-6-astra-high | strict | 11/11 | 7/15 | 7/20 | 13 |
| gpt-6-astra-medium | lenient | 11/11 | 10/15 | 12/22 | 10 |
| gpt-6-astra-medium | strict | 11/11 | 7/15 | 7/22 | 15 |
| gpt-6-astra-ultra | lenient | 11/11 | 10/15 | 13/20 | 7 |
| gpt-6-astra-ultra | strict | 11/11 | 6/15 | 6/20 | 14 |

## Ultra minus comparator

- gpt-6-astra-medium / lenient: recall +0.00 percentage points; detected +0.
- gpt-6-astra-medium / strict: recall -6.67 percentage points; detected -1.
- gpt-6-astra-high / lenient: recall +0.00 percentage points; detected +0.
- gpt-6-astra-high / strict: recall -6.67 percentage points; detected -1.

## Previous judge drift (same cohort)

Historical experiment 03 scores are separate from the primary comparison.

| Model | Rubric | Previous recall | New recall | Previous precision | New precision |
|---|---|---:|---:|---:|---:|
| gpt-6-astra-high | lenient | 10/15 | 10/15 | 12/20 | 12/20 |
| gpt-6-astra-high | strict | 7/15 | 7/15 | 7/20 | 7/20 |
| gpt-6-astra-medium | lenient | 10/15 | 10/15 | 12/22 | 12/22 |
| gpt-6-astra-medium | strict | 7/15 | 7/15 | 7/22 | 7/22 |

## Interpretation limits

- Exploratory three-way comparison on the same 11 successful Medium/High audits; the earlier safeguard-refused audit remains excluded and must not be retried.
- Primary scores jointly rejudge all three original reports with Astra Medium under unchanged pilot prompts. Historical scores are used only for separate judge-drift analysis.
- One judge sees three anonymous reports, both rubrics and GT. Anonymization does not remove correlated errors, cross-report influence or same-family preferences.
- Historical outcome-balanced selection and conditioning on successful prior outputs limit generalization to the full benchmark.
- All-output recall counts terminal Ultra failures as FN on the same evaluated cohort for every model. Pending detection or judgment remains explicitly pending.
- Completed-triplet scores restrict all models to the same jointly completed audits; unmatched findings are not necessarily false vulnerabilities.
- Medium and High judge drift compares the identical reports and GT against experiment 03, separately from primary Ultra comparisons. Judge context changes from two reports to three.
- Ultra detection enables automatic delegation in addition to the requested effort level; any observed difference is not a pure change in thought intensity. The judge remains tool-free Astra Medium.
