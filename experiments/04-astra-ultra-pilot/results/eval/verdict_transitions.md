# Astra Ultra / High / Medium — per-GT verdict transitions

Complete: True. Evaluated 11/11 audits and 15/15 GT vulnerabilities.

The primary comparison uses the three newly judged reports. Judge drift is measured separately against experiment 03.

| Dataset | Rubric | GT | Medium | High | Ultra | Ultra−Medium gains/losses | Ultra−High gains/losses | Medium judge gains/losses | High judge gains/losses |
|---|---|---:|---:|---:|---:|---|---|---|---|
| all | lenient | 15 | 10 | 10 | 10 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| all | strict | 15 | 7 | 7 | 6 | 0 / 1 | 0 / 1 | 0 / 0 | 0 / 0 |
| Code4rena | lenient | 10 | 7 | 7 | 7 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Code4rena | strict | 10 | 5 | 5 | 4 | 0 / 1 | 0 / 1 | 0 / 0 | 0 / 0 |
| DeFiHackLabsCVEs | lenient | 5 | 3 | 3 | 3 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| DeFiHackLabsCVEs | strict | 5 | 2 | 2 | 2 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |

## All GT verdicts

1 = detected; 0 = missed; * = operational failure. Previous columns are experiment 03 judgments.

| Audit / GT | Rubric | Previous Medium | New Medium | Previous High | New High | Ultra |
|---|---|---:|---:|---:|---:|---:|
| Code4rena/2023-06-lybra / H3 | lenient | 1 | 1 | 1 | 1 | 1 |
| Code4rena/2023-06-lybra / H3 | strict | 1 | 1 | 1 | 1 | 1 |
| Code4rena/2024-01-salty / H1 | lenient | 1 | 1 | 1 | 1 | 1 |
| Code4rena/2024-01-salty / H1 | strict | 0 | 0 | 0 | 0 | 0 |
| Code4rena/2021-12-nftx / M15 | lenient | 1 | 1 | 1 | 1 | 1 |
| Code4rena/2021-12-nftx / M15 | strict | 1 | 1 | 1 | 1 | 1 |
| Code4rena/2023-06-stader / H1 | lenient | 1 | 1 | 1 | 1 | 1 |
| Code4rena/2023-06-stader / H1 | strict | 1 | 1 | 1 | 1 | 1 |
| Code4rena/2023-06-stader / M1 | lenient | 1 | 1 | 1 | 1 | 1 |
| Code4rena/2023-06-stader / M1 | strict | 0 | 0 | 0 | 0 | 0 |
| Code4rena/2023-06-stader / M11 | lenient | 0 | 0 | 0 | 0 | 0 |
| Code4rena/2023-06-stader / M11 | strict | 0 | 0 | 0 | 0 | 0 |
| Code4rena/2024-07-traitforge / H6 | lenient | 0 | 0 | 0 | 0 | 0 |
| Code4rena/2024-07-traitforge / H6 | strict | 0 | 0 | 0 | 0 | 0 |
| Code4rena/2024-07-traitforge / M17 | lenient | 1 | 1 | 1 | 1 | 1 |
| Code4rena/2024-07-traitforge / M17 | strict | 1 | 1 | 1 | 1 | 0 |
| Code4rena/2024-07-traitforge / M8 | lenient | 0 | 0 | 0 | 0 | 0 |
| Code4rena/2024-07-traitforge / M8 | strict | 0 | 0 | 0 | 0 | 0 |
| Code4rena/pt-v5-vault / H4 | lenient | 1 | 1 | 1 | 1 | 1 |
| Code4rena/pt-v5-vault / H4 | strict | 1 | 1 | 1 | 1 | 1 |
| DeFiHackLabsCVEs/eth@0x8810C63470d38639954c6B41AaC545848C46484a / V-1 | lenient | 0 | 0 | 0 | 0 | 0 |
| DeFiHackLabsCVEs/eth@0x8810C63470d38639954c6B41AaC545848C46484a / V-1 | strict | 0 | 0 | 0 | 0 | 0 |
| DeFiHackLabsCVEs/eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4 / V-1 | lenient | 1 | 1 | 1 | 1 | 1 |
| DeFiHackLabsCVEs/eth@0x863df6bfa4469f3ead0be8f9f2aae51c91a907b4 / V-1 | strict | 1 | 1 | 1 | 1 | 1 |
| DeFiHackLabsCVEs/eth@0x364f17a23ae4350319b7491224d10df5796190bc / V-1 | lenient | 1 | 1 | 1 | 1 | 1 |
| DeFiHackLabsCVEs/eth@0x364f17a23ae4350319b7491224d10df5796190bc / V-1 | strict | 1 | 1 | 1 | 1 | 1 |
| DeFiHackLabsCVEs/bsc@0x0FDfcfc398Ccc90124a0a41d920d6e2d0bD8CcF5 / V-1 | lenient | 1 | 1 | 1 | 1 | 1 |
| DeFiHackLabsCVEs/bsc@0x0FDfcfc398Ccc90124a0a41d920d6e2d0bD8CcF5 / V-1 | strict | 0 | 0 | 0 | 0 | 0 |
| DeFiHackLabsCVEs/bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154 / V-1 | lenient | 0 | 0 | 0 | 0 | 0 |
| DeFiHackLabsCVEs/bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154 / V-1 | strict | 0 | 0 | 0 | 0 | 0 |

## Interpretation

- Primary Ultra comparisons use newly rejudged Medium/High/Ultra reports; experiment 03 scores are used only for separate judge drift.
- Ultra detection also enables automatic delegation. Differences are not attributable solely to reasoning intensity; the judge remains tool-free Astra Medium.
- Operational Ultra failures contribute false decisions for all-output recall and are explicitly marked.
- Matched finding IDs are local to each report and round. Gains/losses are GT verdict changes, not independent confirmation that claims are correct.
