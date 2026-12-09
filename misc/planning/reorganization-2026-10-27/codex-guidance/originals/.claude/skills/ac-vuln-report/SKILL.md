---
name: ac-vuln-report
description: |
  Analyzes access control vulnerabilities in Solidity smart contracts and generates structured Markdown reports.

  TRIGGER this skill whenever the user asks to:
  - Analyze a vulnerability or project from the Code4rena dataset (e.g., "analyze 2024-07-basin", "/ac-vuln-report 2024-05-munchables")
  - Generate a vulnerability report for a smart contract project
  - Run the AC vulnerability analysis SOP on a project slug
  - Produce a report on access control issues for any project in datasets/raw/2021-2024/Code4rena/

  The skill follows a fixed 5-step SOP: read dataset → locate source files → read code → analyze → write report.
---

# AC Vulnerability Report SOP

You are producing a structured Markdown analysis report for access control vulnerabilities in a Solidity project.
The project slug is provided as the argument (e.g., `2024-07-basin`, `2024-05-munchables`).

---

## Step 1 — Read the dataset entry

Parse `datasets/raw/2021-2024/metadata/code4rena.json`:

```python
import json
from pathlib import Path

rows = json.loads(Path("datasets/raw/2021-2024/metadata/code4rena.json").read_text(encoding="utf-8"))
for row in rows:
    if row.get("Repo") and "<PROJECT_SLUG>" in str(row["Repo"]):
        print(row)
```

Run Python snippets with `uv run python` from the repository root.

Collect **all** matching rows. Each row gives you:
- `Type` — vulnerability category (`Lack of AC protection`, `Incorrect permissions`, `Privilege Escalation`, `Insuffient validation`)
- `Function` — the vulnerable function name (strip whitespace)
- `File` — GitHub URL; extract the filename (last path segment before `#`)
- `Findings Number` — severity label like `H1`, `M8`
- `Link` — audit report URL (use for Section 3)

If no rows match, tell the user the project slug was not found in the dataset.

---

## Step 2 — Locate source files

For each unique filename from the `File` URLs, the local path is:

```
datasets/raw/2021-2024/Code4rena/{project-slug}/source_code/{filename}.sol
```

Verify the file exists. If not, try stripping leading path components from the GitHub URL until you find a match.

---

## Step 3 — Read the vulnerable functions

For each file, use `grep -n` to find the exact line number of each vulnerable function, then read that function body plus enough surrounding context (~30–50 lines) to understand:
- What modifiers / require checks are present
- What state variables or external calls the function touches
- Who calls this function (search for the function name in the same file)

Read additional context as needed — related modifiers, caller functions, interfaces — to fully understand the access control design intent vs. actual implementation.

---

## Step 4 — Analyze each vulnerability

For each marked function, determine:

1. **What access control exists** — list every modifier and `require` that restricts callers
2. **What is missing or wrong** — the specific gap (wrong modifier, missing check, incorrect caller assumption)
3. **Why it matters** — who can exploit it, what they can do, what assets or state are at risk
4. **Attack path** — a concrete step-by-step scenario showing how an attacker exploits the gap

Reference line numbers from the source file whenever you cite specific code.

---

## Step 5 — Write the Markdown report

**First report path**: `datasets/curated/evidence/code4rena-{project-slug}/report-v001.md`

Keep the frozen `datasets/raw/2021-2024/Code4rena/` corpus and its existing `ground_truth/ground_truth.md` read-only. Create a new versioned report under `datasets/curated/evidence/`; inspect existing `report-vNNN.md` files and use the next number without overwriting or appending to an earlier report. If the metadata row cannot be matched, do not invent a record or create a report. If local source files cannot be matched after Step 2, do not invent source paths or create a code-grounded report.

Include a `## 数据溯源` section recording `datasets/raw/2021-2024/metadata/code4rena.json` and the matched row's `No.`, `Repo`, and `Findings Number`; the frozen case directory `datasets/raw/2021-2024/Code4rena/{project-slug}/`; and every reviewed source file path under its `source_code/` directory.

**Relative path from report to source files**:
The report lives at `datasets/curated/evidence/code4rena-{project-slug}/report-vNNN.md`.
The frozen source lives at `datasets/raw/2021-2024/Code4rena/{project-slug}/source_code/{file}.sol`.
Relative path: `../../../raw/2021-2024/Code4rena{project-slug}/source_code/{file}.sol`

**Inline code links** use the VS Code–compatible format:
`[filename.sol:L-L](relative_path#LL-LL)`

---

## Report template

```markdown
# Access Control Vulnerability Report — {Project Name}

---

## 1. 合约/项目简介

{2–4 sentences: what the project does, which contracts are involved, and the high-level trust model
relevant to the vulnerabilities. Mention inheritance (e.g., Ownable, UUPSUpgradeable) where relevant.}

---

## 2. 漏洞函数讲解

{One subsection per finding. Order: H findings first, then M, then L. Number them 漏洞一, 漏洞二, …}

### 漏洞{N}（{High|Medium|Low}，{FindingNumber}）：`{functionName}` {one-line Chinese description}

**漏洞类型**：{Type from dataset}
**严重级别**：{High|Medium|Low}（{FindingNumber}）
**函数**：`{functionName}`
**文件**：[{filename}:{startLine}-{endLine}]({relative_path}#L{startLine}-L{endLine})

```solidity
{paste the full vulnerable function body — no truncation}
```

**漏洞说明**：

{Explain: what the function does, what access control is present, why it is wrong or missing,
and the concrete impact. Reference supporting lines with inline links like
[filename.sol:{line}]({relative_path}#L{line}) when citing modifiers, callers, or related code.}

**攻击路径（Proof of Concept）**：

{Step-by-step concrete scenario showing how an attacker exploits the gap:
1. Attacker's preconditions / setup
2. The specific call(s) made (function name, arguments, caller address)
3. What state changes as a result
4. Final impact — what the attacker gains or what the victim loses}

**修复建议**：

{Concise fix: what modifier, require check, or logic change would close the gap.
Reference the specific line(s) that need changing. If the fix pattern is well-known
(e.g., onlyOwner, onlyRole, msg.sender == owner check), name it explicitly.}

---

## 3. 参考链接

- **Code4rena 审计报告**：{Link from dataset}
- **漏洞合约源码**：{GitHub URL(s) from File column}
```

---

## Quality checklist before saving

- [ ] Every function in the dataset for this project is covered
- [ ] Function code blocks are complete (not truncated)
- [ ] All file references use relative paths with `#L` line anchors
- [ ] Findings are ordered H → M → L
- [ ] Section 3 links match the dataset's `Link` and `File` columns exactly
- [ ] The report records its metadata row and frozen source paths, and is saved as the next version under `datasets/curated/evidence/`
