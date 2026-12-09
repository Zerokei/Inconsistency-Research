# Astra High vs Medium — paired common-judge evaluation

Evaluated 11/11 audits. Complete: True. Judge: Astra Medium.

Both rows below use the new uniform judgments on the same evaluated audits.

| Model | Rubric | Outputs | Recall | Precision | Unmatched findings |
|---|---|---:|---:|---:|---:|
| gpt-6-astra-high | lenient | 11/11 | 10/15 | 12/20 | 8 |
| gpt-6-astra-high | strict | 11/11 | 7/15 | 7/20 | 13 |
| gpt-6-astra-medium | lenient | 11/11 | 10/15 | 12/22 | 10 |
| gpt-6-astra-medium | strict | 11/11 | 7/15 | 7/22 | 15 |

## High minus Medium

- lenient: recall +0.00 percentage points; detected +0.
- strict: recall +0.00 percentage points; detected +0.

## Medium judge drift (same evaluated cohort)

These historical comparisons are separate from the primary High/Medium comparison.

| Rubric | Previous recall | New recall | Previous precision | New precision |
|---|---:|---:|---:|---:|
| lenient | 10/15 | 10/15 | 12/22 | 12/22 |
| strict | 7/15 | 7/15 | 7/22 | 7/22 |

## Interpretation limits

- Exploratory paired comparison on 11 successful Medium pilot audits; the earlier safeguard-refused audit is excluded before High execution and must not be retried.
- Primary scores rejudge both reports together with Astra Medium under the unchanged pilot extraction and matching rubrics; old Medium scores are not the primary comparator.
- A single judge session jointly sees both anonymous reports, both rubrics and GT. Anonymization does not eliminate correlated errors or same-family preferences.
- Historical outcome-balanced selection and conditioning on Medium completion limit generalization to the full benchmark.
- All-output recall counts terminal High failures as FN on the same evaluated audit cohort for both models; pending detection or judgment is excluded until completed and reported explicitly.
- Completed-pair scores restrict both models to the same jointly completed audits; findings unmatched to the finite GT are not necessarily false vulnerabilities.
- Medium judge drift is a separate count-level comparison on identical reports and GT; context changes from four reports to two and judge variability can both affect it.
