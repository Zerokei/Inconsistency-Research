---
name: defi-hack-report
description: |
  Analyzes access control vulnerabilities in DeFiHackLabs attack incident contracts and generates structured Markdown reports.

  TRIGGER this skill whenever the user asks to:
  - Analyze a DeFiHackLabs attack incident by address (e.g., "analyze 0x0288fba0bf19072d30490a0f3c81cd9b0634258a")
  - Analyze by chain@address identifier (e.g., "/defi-hack-report bsc@0x0288...")
  - Generate a vulnerability report for a DeFi hack incident contract
  - Run the DeFi hack analysis SOP on an address or chain@address
  - Produce a report on access control issues for any entry in datasets/raw/2021-2024/DeFiHackLabsCVEs/
  - Mention "DeFiHackLabs", "DeFi hack", or "DCs dataset" in the context of vulnerability analysis

  The skill follows a fixed 5-step SOP: read dataset → locate source files → read code → gather web context → analyze (AC-focused) → write report.
---

# DeFiHackLabs AC Vulnerability Report SOP

You are producing a structured Markdown analysis report for access control vulnerabilities in a DeFiHackLabs attack incident contract.
The identifier is provided as the argument — either a contract address (e.g., `0x0288fba0...`) or a `{chain}@{address}` string (e.g., `bsc@0x0288fba0...`).

**Core constraint**: All vulnerabilities in this dataset are access control (AC) problems. Your analysis and Root Cause conclusion **must** always center on the AC dimension.

---

## Step 1 — Read the dataset entry

Parse `datasets/raw/2021-2024/metadata/defi_hack_labs_cves.json`:

```python
import json
from pathlib import Path

CHAIN_MAP = {
    'ETH': 'eth', 'BSC': 'bsc', 'Base': 'base', 'Linea': 'linea',
    'FANTOM': 'fantom', 'FTM': 'fantom', 'Fantom': 'fantom',
    'OPT': 'opt', 'Opt': 'opt', 'POLY': 'poly', 'Poly': 'poly',
}

rows = json.loads(Path("datasets/raw/2021-2024/metadata/defi_hack_labs_cves.json").read_text(encoding="utf-8"))

target = '<USER_INPUT>'  # address or chain@address

for row in rows:
    chain_raw = row.get("Chian")
    addr_raw = row.get("address")
    if not chain_raw or not addr_raw:
        continue
    chain_lower = CHAIN_MAP.get(str(chain_raw).strip(), str(chain_raw).strip().lower())
    addr = str(addr_raw).strip()
    dir_id = f"{chain_lower}@{addr}"

    if target.lower() in (addr.lower(), dir_id.lower()):
        date_raw = row.get("Date")
        date_str = str(int(date_raw)) if date_raw else ''
        date_fmt = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}" if len(date_str) == 8 else str(date_raw)

        func_raw = row.get("Function")
        func = str(func_raw).strip() if func_raw else ''

        print(f"dir_id:      {dir_id}")
        print(f"Type:        {row.get('Type')}")
        print(f"Root_Cause:  {row.get('Root_Cause')}")
        print(f"Function:    {func}")
        print(f"Date:        {date_fmt}")
        print(f"DefiHacks:   {row.get('DefiHacks')}")
        print(f"Sources:     {row.get('Sources')}")
        print(f"SourceCode:  {row.get('SourceCode')}")
        break
else:
    print(f"No match for '{target}' in DeFiHackLabs&CVEs sheet.")
```

Run Python snippets with `uv run python` from the repository root.

Collect these fields:
- `dir_id` — `{chain}@{address}`, used for directory lookup
- `Type` — AC vulnerability category (`Lack of AC protection`, `Privilege Escalation`, `Insufficient validation`, `Unauthorized Access`, `Signature-Related Issues`)
- `Root_Cause` — brief description of the root cause (e.g., "Everyone can call erc20TransferFrom")
- `Function` — the vulnerable function name (strip whitespace; may contain a selector like `velocore__execute(0xec378808)` or be a pure selector like `0xd2beb00a`)
- `Date` — attack date formatted as `YYYY-MM-DD`
- `DefiHacks` — reference URL (X/Twitter link or Web3Sec Notion page)
- `Sources` — data source label
- `SourceCode` — `1` if source available, `NA` if not

If no rows match, tell the user the address was not found in the dataset.

---

## Step 2 — Locate source files

The source code directory is:

```
datasets/raw/2021-2024/DeFiHackLabsCVEs/{dir_id}/source_code/
```

1. Verify the directory exists.
2. Read `config.json` to extract `ContractName`:
   ```python
   import json
   with open('datasets/raw/2021-2024/DeFiHackLabsCVEs/{dir_id}/source_code/config.json') as f:
       config = json.load(f)
   print(config['ContractName'])
   ```
3. The primary source file is `MainContractFlattened.sol`. If absent, fall back to `contract.sol`.
4. If neither exists (or the directory is missing), inform the user that source code is unavailable and produce a metadata-only report (skip Steps 3–4, go to Step 5 with available metadata).

---

## Step 3 — Read the vulnerable function

### 3a. Resolve the function name

- **Regular name** (e.g., `transfer`, `swap`): use as-is.
- **Name with selector** (e.g., `velocore__execute(0xec378808)`): extract the name part before `(`.
- **Pure selector** (e.g., `0xd2beb00a`): resolve from the ABI in `config.json`:
  ```python
  import json
  with open('datasets/raw/2021-2024/DeFiHackLabsCVEs/{dir_id}/source_code/config.json') as f:
      config = json.load(f)
  abi = json.loads(config['ABI']) if isinstance(config['ABI'], str) else config['ABI']
  for item in abi:
      if item.get('type') == 'function':
          print(item['name'])
  ```
  Match the selector against computed function selectors, or search the source code for the selector string.

### 3b. Find and read the function

Use `grep -n "function {functionName}"` on `MainContractFlattened.sol` to locate the line number. Read the function body plus ~30–50 lines of surrounding context to understand:

- What modifiers / `require` checks are present
- What state variables or external calls the function touches
- Who calls this function (search for the function name in the same file)

If `src/` exists, also search within modular source files — the non-flattened version may be cleaner for analysis.

Read additional context as needed — related modifiers, caller functions, role definitions, interfaces — to fully understand the access control design intent vs. actual implementation.

---

## Step 3.5 — Gather attack context from web

The dataset's `DefiHacks` URL (X/Twitter or Web3Sec Notion) may lack sufficient detail. Supplement with web research:

1. **Try the `DefiHacks` URL first**: Use WebFetch to read the link content. Extract attack description, loss amount, attacker address, transaction hash if available.

2. **If information is insufficient, search the web**: Use WebSearch with these keyword combinations:
   - `"{contract_address}" hack attack exploit`
   - `"{ContractName}" DeFi hack {chain} {date}`
   - Priority sources: Rekt.news, BlockSec, SlowMist, DeFiHackLabs GitHub (POC repo), Twitter/X security researcher threads

3. **Collect key information**:
   - Exact attack time and block height
   - Attacker address and transaction hash
   - Loss amount (USD and token quantities)
   - Detailed attack method description (from third-party security team analysis)
   - Whether a public POC exists (e.g., from DeFiHackLabs/DeFiHackLabs GitHub)
   - **Specifically**: how the attack leveraged access control weaknesses

4. **Integrate findings into Step 4 analysis.**

---

## Step 4 — Analyze the vulnerability (AC-focused)

**Core constraint: All vulnerabilities are access control problems. Analysis MUST center on the AC root cause.**

Use `Root_Cause` from the dataset as the starting point and apply this framework:

1. **What access control exists** — list every modifier and `require` that restricts callers on the vulnerable function
2. **What is missing or wrong (AC defect)** — the specific AC gap: missing modifier, wrong permission check, incorrect caller assumption, missing role validation, overly permissive visibility
3. **How the attacker exploited the AC defect** — concrete attack scenario, incorporating real attack details from Step 3.5 (transaction hash, attacker address, etc.)
4. **Root Cause conclusion** — must explicitly map to one of the AC categories:
   - `Lack of AC protection` — function has no access restriction at all
   - `Privilege Escalation` — attacker gains higher privileges than intended
   - `Insufficient validation` — access checks exist but are incomplete or bypassable
   - `Unauthorized Access` — unauthorized party accesses restricted functionality
   - `Signature-Related Issues` — signature verification is missing or flawed
   
   **Verify** that your conclusion aligns with the `Type` value from the dataset.

**Important**: Even if external reports attribute the attack to other categories (reentrancy, flash loan, price manipulation, etc.), you must analyze the AC dimension — was the root enabler of the attack a missing or flawed access control check?

Reference line numbers from the source file whenever you cite specific code.

---

## Step 5 — Write the Markdown report

**First report path**: `datasets/curated/evidence/defihacklabscves-{dir_id-lowercase}/report-v001.md`

Keep the frozen `datasets/raw/2021-2024/DeFiHackLabsCVEs/` corpus and its existing `ground_truth/ground_truth.md` read-only. Create one new versioned report under `datasets/curated/evidence/`; normalize the chain and address to lowercase in the evidence directory name, inspect existing `report-vNNN.md` files, and use the next number without overwriting or appending to an earlier report. If the metadata row cannot be matched, do not invent a record or create a report. If source is unavailable, follow Step 2's metadata-only path, mark the source as unavailable, and do not invent source paths.

Include a `## 数据溯源` section recording `datasets/raw/2021-2024/metadata/defi_hack_labs_cves.json` and the matched row's `No.`, `address`, `Chian`, and `Sources`; the frozen case directory `datasets/raw/2021-2024/DeFiHackLabsCVEs/{dir_id}/`; and every reviewed source file path under its `source_code/` directory when available.

**Relative path from report to source files**:
The report lives at `datasets/curated/evidence/defihacklabscves-{dir_id-lowercase}/report-vNNN.md`.
The frozen source lives at `datasets/raw/2021-2024/DeFiHackLabsCVEs/{dir_id}/source_code/{file}.sol`.
Relative path: `../../../raw/2021-2024/DeFiHackLabsCVEs{dir_id}/source_code/{file}.sol`

**Inline code links** use the VS Code–compatible format:
`[filename.sol:L-L](relative_path#LL-LL)`

---

## Report template

```markdown
# Access Control Vulnerability Report — {ContractName}

---

## 1. 合约/项目简介

**合约名称**：{ContractName}
**链**：{Chain (e.g., Ethereum / BSC / Base)}
**合约地址**：`{address}`
**攻击日期**：{YYYY-MM-DD}
**漏洞分类**：{Type from dataset}

{2–4 sentences: what the contract does, its key functionality, and the trust model
relevant to the vulnerability. Mention inheritance (e.g., Ownable, UUPSUpgradeable) where relevant.}

**攻击概况**：
{Summary from web research: loss amount, attacker address (if known), transaction hash (if found),
brief description of the attack. If no web info was found, state "暂无公开攻击详情报道。"}

---

## 2. 漏洞函数讲解

### 漏洞一：`{functionName}` {one-line Chinese description}

**漏洞类型**：{Type from dataset}
**根因描述**：{Root_Cause from dataset}
**函数**：`{functionName}`
**文件**：[{filename}:{startLine}-{endLine}]({relative_path}#L{startLine}-L{endLine})

```solidity
{paste the full vulnerable function body — no truncation}
```

**漏洞说明**：

{Explain: what the function does, what access control is present (or absent), why it is wrong or missing,
and the concrete impact. Use Root_Cause as the guiding context. Reference supporting lines with inline
links like [filename.sol:{line}]({relative_path}#L{line}) when citing modifiers, callers, or related code.

The explanation MUST conclude with an explicit AC root cause statement:
"该漏洞的权限控制根因为：{AC category} — {specific description}"}

**攻击路径（Proof of Concept）**：

{Step-by-step concrete scenario showing how an attacker exploits the AC gap:
1. Attacker's preconditions / setup
2. The specific call(s) made (function name, arguments, caller address)
3. What state changes as a result
4. Final impact — what the attacker gains or what the victim loses

If real attack details were found in Step 3.5 (tx hash, attacker address), incorporate them here.}

**修复建议**：

{Concise fix: what modifier, require check, or logic change would close the AC gap.
Reference the specific line(s) that need changing. If the fix pattern is well-known
(e.g., onlyOwner, onlyRole, msg.sender == owner check), name it explicitly.}

---

## 3. 参考链接

- **攻击事件详情**：{DefiHacks URL from dataset}
- **漏洞合约源码**：[MainContractFlattened.sol]({relative_path_to_MainContractFlattened})
- **数据来源**：{Sources value}
{If additional web sources were found in Step 3.5, list them here:}
- **外部分析报告**：{URL(s) from web search — Rekt.news, BlockSec, SlowMist, etc.}
```

---

## Quality checklist before saving

- [ ] The vulnerability from the dataset entry is fully covered
- [ ] Function code block is complete (not truncated)
- [ ] All file references use relative paths with `#L` line anchors
- [ ] Root_Cause from dataset is reflected in the vulnerability explanation
- [ ] AC root cause conclusion explicitly stated and matches dataset `Type`
- [ ] Chain and Date information are correctly included in Section 1
- [ ] Attack context from web (loss amount, tx hash, etc.) included if found
- [ ] Section 3 includes the DefiHacks URL from the dataset
- [ ] ContractName matches the value from config.json
- [ ] If the Function column contained a selector, the actual function name was resolved
- [ ] The versioned report is saved under `datasets/curated/evidence/` with its metadata row and frozen source paths recorded; frozen ground truth is unchanged
