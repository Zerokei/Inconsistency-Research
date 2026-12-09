---
name: defi-hack-report
description: Analyze or report a DeFiHackLabs incident against dataset membership and exact registered Solidity sources. Use when the user provides a chain/address or registered incident ID for an incident analysis.
---

# DeFiHackLabs incident report

Use this skill for a requested incident analysis or report. Dataset directory membership and manual categories determine current inclusion. Explain independent disagreements without changing the user's classification; not every incident is an access-control vulnerability.

Use the manifest snapshot specified by the user or experiment; otherwise use `datasets/manifest.json`. Record its path and SHA-256 in saved reports. Read `datasets/AGENTS.md` before any explicitly requested dataset change.

1. Match exact `case_id` or complete `audit` (`DeFiHackLabsCVEs/<chain>@<address>`) in the manifest. Trim whitespace and compare full chain/address identities case-insensitively; do not infer chain aliases or substring matches. Case `description/case.json` source records preserve original, proxy and verified implementation addresses: compare them as separate identities. For address-only ambiguity, list matching chains/addresses/case IDs and ask. Cover all exact findings for the requested incident unless the user limits scope. State zero matches; never invent a case.
2. Read derived `status`, `pattern_ids`, `source_files`, `snippets`, and hashes. Read `datasets/ac_categories.json` for manual labels and case `description/index.html` for full reasoning and reviews. Original `Type`, `Root_Cause`, `SourceCode` and `ground_truth.md` are provenance, not confirmed labels. Excluded cases, including the 17 missing-source incidents, are not clean negatives. Outside-dataset investigations require an explicit request and are not experimental positives.
3. Verify exact `source_files[].path` bytes in the case's `buggy/` against SHA-256, and use registered snippet intervals plus HTML line annotations. Cite origin, provenance and flags. Reconstructions, report excerpts and reproductions are not verified full implementations; registered input does not guarantee import closure. Do not replace a missing implementation with proxy bytecode, decompilation or another deployment. Empty `fixed/` and repair examples do not prove a fix. Use `rg -n` and run Python through `uv run`.
4. With no registered Solidity, provide only metadata/provenance analysis, not a source-confirmed positive. Report exclusion reasons faithfully. External context may supplement source evidence; cite primary sources and state unavailable evidence.
5. Answer questions in the conversation; save files only for a report/save request. Save a versioned per-case report under `description/assets/reports/report-vNNN.md`, without overwriting earlier analysis. In `## 数据溯源`, record manifest version/hash, case ID/membership, chain/address identities, source hashes/provenance and reviewed lines. Link actual case files using correct relative paths. Current case detail remains `description/index.html`; use the workbench only for separately authorized detail/classification changes. Frozen old paths are provenance, restored only in temporary archive views.

Use [references/report-template.md](references/report-template.md) for reports. Report generation does not authorize changing manual classifications, manifest snapshots, Solidity versions or historical reports.
