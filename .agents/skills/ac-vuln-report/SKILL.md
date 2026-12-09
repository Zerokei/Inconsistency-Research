---
name: ac-vuln-report
description: Analyze a Code4rena Solidity project or finding, or write its vulnerability report, using a contest slug, finding reference, or registered case ID. Apply to case analysis, not repository maintenance or saved-result verification.
---

# Code4rena case report

Use this skill for a requested Code4rena analysis or report. Dataset directory membership and the manual category file determine current inclusion and labels; original source labels and historical model annotations are provenance only. Explain independent disagreements without changing the user's classification.

Use the manifest snapshot specified by the user or experiment; otherwise use `datasets/manifest.json`. Record its path and SHA-256 in saved reports. Read `datasets/AGENTS.md` before any explicitly requested dataset change.

1. Match exact manifest records by `dataset == "Code4rena"` and `audit == "Code4rena/<slug>"`, or exact `case_id`. A project request covers every matching finding by default; list case IDs, original references and directory membership, and analyze all matches. Resolve original references through the case's `description/case.json` source records, not substring matching. Ask only if a requested single finding is ambiguous. Read derived `status`, `pattern_ids`, `source_files`, `snippets`, and hashes. Current categories live in `datasets/ac_categories.json`; full reasons and review history live in each `description/index.html`. A test-case classification is not independent proof of exploitability. Excluded or missing-source cases are not clean negatives. Zero matches must be stated; investigate outside the dataset only when requested, without implying experimental inclusion.
2. Read the exact `source_files[].path` bytes under the case's `buggy/` and verify SHA-256. Use registered snippet intervals and HTML annotations for reviewed anchors. Preserve `source_origin`, `source_flags`, and `source_provenance`: reconstructed, report-excerpt and public-reproduction sources are not verified complete originals. Registered input is not guaranteed project/import closure. Do not substitute another version or infer a verified fix from an empty `fixed/` or repair suggestion. Use `rg -n` for search and `uv run` for Python.
3. Explain demonstrated behavior, evidence limits and the relationship to current manual categories. Preserve explicit exclusion reasons. If no registered Solidity exists, provide only a metadata/provenance note, not a source-confirmed positive.
4. Answer questions in the conversation; save files only for a report/save request. Save a versioned report for each covered case under its `description/assets/reports/report-vNNN.md`, without overwriting earlier analysis. Include manifest version/hash, case ID, membership, source paths/hashes/provenance and reviewed lines in `## 数据溯源`; link actual case source files with correct relative paths. The current case detail remains `description/index.html`; use the workbench only for separately authorized updates to that detail or classification. Old source paths remain historical provenance, and old layouts are restored only in temporary archive views.

Use [references/report-template.md](references/report-template.md) for reports. Report generation does not authorize changing manual classifications, manifest snapshots, Solidity versions or historical reports.
