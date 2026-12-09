# Astra medium pilot — common-judge evaluation

Evaluated 12/12 audits. Complete: True.

| Model | Rubric | Outputs | Recall (all) | Recall (completed outputs) | Precision | Unmatched findings |
|---|---|---:|---:|---:|---:|---:|
| claude-opus-4.7 | lenient | 12/12 | 10/16 (62.50%) | 10/16 (62.50%) | 13/33 (39.39%) | 20 |
| claude-opus-4.7 | strict | 12/12 | 10/16 (62.50%) | 10/16 (62.50%) | 12/33 (36.36%) | 21 |
| glm-5.1 | lenient | 10/12 | 6/16 (37.50%) | 6/14 (42.86%) | 6/13 (46.15%) | 7 |
| glm-5.1 | strict | 10/12 | 6/16 (37.50%) | 6/14 (42.86%) | 6/13 (46.15%) | 7 |
| gpt-6-astra-medium | lenient | 11/12 | 10/16 (62.50%) | 10/15 (66.67%) | 12/22 (54.55%) | 10 |
| gpt-6-astra-medium | strict | 11/12 | 7/16 (43.75%) | 7/15 (46.67%) | 7/22 (31.82%) | 15 |
| gpt-codex-5.3 | lenient | 12/12 | 7/16 (43.75%) | 7/16 (43.75%) | 9/23 (39.13%) | 14 |
| gpt-codex-5.3 | strict | 12/12 | 6/16 (37.50%) | 6/16 (37.50%) | 6/23 (26.09%) | 17 |

## Interpretation limits

- One independent Astra medium judge session per audit jointly sees anonymous reports and both rubrics. Shared context can induce cross-report and cross-rubric dependence.
- The detector and judge use the same model family/configuration for the new report; anonymous labels do not remove correlated errors or self-preference.
- Extraction and matching occur in the same response with GT visible; GT-independent extraction is an instruction, not a separate blinded extraction pass.
- All four reports are rejudged with the same pilot procedure; these scores are not directly interchangeable with the original per-GT GPT-5.4 judgments.
- An unmatched finding is not necessarily false: the ground truth is finite and may omit valid additional findings.
- All-output recall includes unavailable/failed reports as full FN; completed-output recall excludes those reports. Pending judge responses are excluded from both until available.
