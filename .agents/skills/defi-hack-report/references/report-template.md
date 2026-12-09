# DeFiHackLabs report template

````markdown
# DeFiHackLabs Incident Report — {project or contract}

## 1. 案例身份与状态

- Dataset case: `{case_id}`
- Manifest: `v{registry_version}`
- Directory membership / pattern: `{directory}` / `{pattern_ids}`
- Chain and address: `{chain}` / `{address}`
- Frozen audit identity: `{audit}`

{State whether this is a test case or excluded record and preserve the manual decision. Do not assume every incident is an AC finding.}

## 2. 源码与事件分析

### {Function or investigation question}

**源码**：[{filename}:{start}-{end}](../../../buggy/{filename}#L{start}-L{end})

```solidity
{Relevant complete function or code excerpt; quote only what is needed.}
```

**观察**：{What the registered code does and the checks it applies.}

**影响与限制**：{Evidence-supported impact, verified incident context, and remaining uncertainty.}

**权限结论**：{Describe the actual AC evidence, or state that no confirmed AC conclusion is supported. Preserve the curated status and pattern.}

## 3. 数据溯源

- Manifest: `{manifest_path}`; SHA-256 `{manifest_sha256}`; case `{case_id}`, directory `{directory}`
- Source: `{source_origin}`; SHA-256 `{sha256}`; provenance `{source_provenance}`; flags `{source_flags}`
- Reviewed lines: `{start}-{end}`
- Raw incident metadata/report: `{path or URL, if consulted}`
- Raw labels: provenance only; not treated as adjudication.
````

For ambiguous address matches, do not use this template until the case identity is resolved. For metadata-only reports, replace the source section with an explicit unavailable-source statement; do not claim code confirmation or experimental-positive status. External event details are optional: cite only sources actually consulted and distinguish reported facts from code-level findings.
