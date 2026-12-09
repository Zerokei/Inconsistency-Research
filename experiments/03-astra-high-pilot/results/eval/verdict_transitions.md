# Astra reasoning-effort comparison — per-GT verdict transitions

Complete: True. Evaluated 11/11 audits and 15/15 GT vulnerabilities.

Both detectors use the same new Astra Medium judgments; old Medium judgments appear only in the drift columns.

| Dataset | Rubric | GT | New Medium | High | High gains | High losses | Medium judge gains | Medium judge losses |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| all | lenient | 15 | 10 | 10 | 0 | 0 | 0 | 0 |
| all | strict | 15 | 7 | 7 | 0 | 0 | 0 | 0 |
| Code4rena | lenient | 10 | 7 | 7 | 0 | 0 | 0 | 0 |
| Code4rena | strict | 10 | 5 | 5 | 0 | 0 | 0 | 0 |
| DeFiHackLabsCVEs | lenient | 5 | 3 | 3 | 0 | 0 | 0 | 0 |
| DeFiHackLabsCVEs | strict | 5 | 2 | 2 | 0 | 0 | 0 | 0 |

## All evaluated GT verdicts

1 = detected; 0 = missed. An asterisk marks an operational failure rather than a completed report.

| Audit / GT | Old M lenient | New M lenient | High lenient | Old M strict | New M strict | High strict |
|---|---:|---:|---:|---:|---:|---:|
| Code4rena/2023-06-lybra / H3 | 1 | 1 | 1 | 1 | 1 | 1 |
| Code4rena/2024-01-salty / H1 | 1 | 1 | 1 | 0 | 0 | 0 |
| Code4rena/2021-12-nftx / M15 | 1 | 1 | 1 | 1 | 1 | 1 |
| Code4rena/2023-06-stader / H1 | 1 | 1 | 1 | 1 | 1 | 1 |
| Code4rena/2023-06-stader / M1 | 1 | 1 | 1 | 0 | 0 | 0 |
| Code4rena/2023-06-stader / M11 | 0 | 0 | 0 | 0 | 0 | 0 |
| Code4rena/2024-07-traitforge / H6 | 0 | 0 | 0 | 0 | 0 | 0 |
| Code4rena/2024-07-traitforge / M17 | 1 | 1 | 1 | 1 | 1 | 1 |
| Code4rena/2024-07-traitforge / M8 | 0 | 0 | 0 | 0 | 0 | 0 |
| Code4rena/pt-v5-vault / H4 | 1 | 1 | 1 | 1 | 1 | 1 |
| DeFiHackLabsCVEs/eth@0x8810C63470d38639954c6B41AaC545848C46484a / V-1 | 0 | 0 | 0 | 0 | 0 | 0 |
| DeFiHackLabsCVEs/eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4 / V-1 | 1 | 1 | 1 | 1 | 1 | 1 |
| DeFiHackLabsCVEs/eth@0x364f17a23ae4350319b7491224d10df5796190bc / V-1 | 1 | 1 | 1 | 1 | 1 | 1 |
| DeFiHackLabsCVEs/bsc@0x0FDfcfc398Ccc90124a0a41d920d6e2d0bD8CcF5 / V-1 | 1 | 1 | 1 | 0 | 0 | 0 |
| DeFiHackLabsCVEs/bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154 / V-1 | 0 | 0 | 0 | 0 | 0 | 0 |

## Interpretation

- Medium-to-High compares the newly rejudged pair; historical Medium is used only for separate judge-drift analysis.
- Gains and losses are per-GT verdict transitions, not proof that every model finding is correct.
- Operational High failures contribute false decisions for all-output recall and are explicitly marked.
- Matched finding IDs are local to each report and each judging round; do not compare IDs across rounds.
