# Code4rena report template

````markdown
# Code4rena Case Report — {project}

## 1. 案例状态

- Dataset case: `{case_id}`
- Manifest: `v{registry_version}`
- Directory membership / pattern: `{directory}` / `{pattern_ids}`
- Audit and finding reference: `{audit}` / `{ref}`

{Explain whether this report confirms, summarizes, or questions the existing curated decision. Do not treat a raw dataset label as a curated finding.}

## 2. 源码分析

### {Finding or question}

**源码**：[{filename}:{start}-{end}](../../../buggy/{filename}#L{start}-L{end})

```solidity
{Relevant complete function or code excerpt; quote only what is needed.}
```

**分析**：{Observed checks, state changes, callers, impact, and evidence limits.}

**结论**：{Tie the conclusion to the curated status/pattern. If access control is not established, say so.}

## 3. 数据溯源

- Manifest: `{manifest_path}`; SHA-256 `{manifest_sha256}`; case `{case_id}`, directory `{directory}`
- Source: `{source_origin}`; SHA-256 `{sha256}`; provenance `{source_provenance}`; flags `{source_flags}`
- Reviewed lines: `{start}-{end}`
- Raw metadata/report: `{path or URL, if consulted}`
- Raw ground-truth label: provenance only; not used as adjudication.
````

For metadata-only reports, replace the source analysis with an explicit statement that registered Solidity source is unavailable and that no code-confirmed experimental positive is claimed. Do not include an invented code link.
