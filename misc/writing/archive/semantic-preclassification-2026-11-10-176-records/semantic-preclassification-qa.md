# 语义预分类独立 QA

核验日期：2026-11-10。结论：**通过**。本次只新增本 QA 文件；未修改分类 JSON、datasets、正式 GT 或实验历史。核验期间主审完成的 #20、#26、#110 调整已纳入最终稳定快照。

## 命令与核验范围

从仓库根目录执行 `UV_CACHE_DIR=/private/tmp/semantic-preclass-uv uv run --offline python -`，以内联标准库 `json / hashlib / re / collections` 脚本做只读断言；另用 `shasum -a 256` 记录输入哈希、`git status --short -- misc/writing datasets` 检查工作区范围。没有执行会重写汇总产物的 `build_semantic_preclassification.py`。

内联检查独立重新构建清单，而非调用汇总脚本的验证函数；实际检查如下：

1. 按 manifest 中 classified cases 原顺序、各 case 的 judge 原数组顺序构建全局 1-based ordinal。得到 **120 个 case、176 条记录**；分段分别为 A 1–59、B 60–118、C 119–176，没有缺口、重叠或顺序变化。
2. 176 个 `(case_id, finding_id)` 全部唯一；每段及合并 JSON 的身份逐条与 manifest/case.json 一致。120 份 case.json 的 manifest SHA-256 校验通过，judge 索引的 id/description 与 details 附件一致。
3. 每条恰有约定的 14 个字段，必需文本非空。primary 只使用八个允许值；secondary 为数组，只使用五个语义类、不重复、不等于 primary；direction 仅为 escape/blocked/none/uncertain；confidence 仅为 high/medium/low。
4. `old_categories` 集合与当前分类库一致；合并 JSON 除旧标签排序外，与三段记录所有字段一致。#11、40–44、60–61 共 8 条的旧标签顺序被汇总脚本按 manifest.pattern_ids 规范化，集合未变化，不构成分类差异。
5. 以精确 `(finding_id, description)` 分组得到 **156 个去重 finding**。仅有 Vader 的 10 组三重记录；各组的描述、source_scope 文件 SHA-256、primary、secondary、direction、confidence 一致。
6. 分别重算每段及全量 primary/direction/confidence/secondary 数量；三个 part notes 的 primary 表、汇总 Markdown 的 176/156 分布表及置信度声明均与重算一致。
7. 检查开始与结束时，manifest、分类库、三个 part JSON/notes 及合并 JSON/Markdown 的 SHA-256 均未变化，确保最终结果来自同一稳定快照。

最终 manifest SHA-256：`ad394b1e9648922487739209e1515fb9d4cd70cb65d74b08ba9296618e8275e7`。合并 JSON SHA-256：`e41b370c4b97be7ff404de37cf4cba4ab3a3dcb79e6de216df986ca3aed0d9cf`（包含主审新增的候选语义扩展及调整记录元数据；176 条 records 不受影响）。

## 重算统计

| primary | A（59） | B（59） | C（58） | 全量（176） | 去重（156） |
|---|---:|---:|---:|---:|---:|
| ownership_consent | 16 | 10 | 15 | 41 | 37 |
| governance_control | 26 | 24 | 33 | 83 | 67 |
| issuance_credential | 7 | 6 | 2 | 15 | 15 |
| trusted_source | 6 | 8 | 0 | 14 | 14 |
| delegated_execution | 3 | 6 | 1 | 10 | 10 |
| relation_only | 0 | 3 | 4 | 7 | 7 |
| outside_authorization | 1 | 2 | 3 | 6 | 6 |
| uncertain | 0 | 0 | 0 | 0 | 0 |
| 合计 | 59 | 59 | 58 | 176 | 156 |

| 其他计数 | A | B | C | 全量 | 去重 |
|---|---:|---:|---:|---:|---:|
| case 数量 | 46 | 51 | 23 | 120 | 120 |
| escape | 58 | 55 | 51 | 164 | 144 |
| blocked | 0 | 2 | 4 | 6 | 6 |
| none | 1 | 2 | 3 | 6 | 6 |
| uncertain direction | 0 | 0 | 0 | 0 | 0 |
| high | 50 | 46 | 54 | 150 | 130 |
| medium | 9 | 13 | 4 | 26 | 26 |
| low | 0 | 0 | 0 | 0 | 0 |
| 有 secondary 的记录 | 8 | 5 | 2 | 15 | 15 |

## Vader 三重登记

三个 case 为 `vader-h14`、`vader-m1`、`vader-m11`。下表每行描述相同的一种 finding；其余记录均为单例。30 条登记记录产生 20 条重复增量，因此 `176 - 10 × (3 - 1) = 156`。

| finding_id | 三个 ordinal | primary |
|---|---|---|
| AC-INIT-FACTORY-01 | 137 / 148 / 159 | governance_control |
| AC-INIT-DAO-01 | 138 / 149 / 160 | governance_control |
| AC-INIT-POOLS-01 | 139 / 150 / 161 | governance_control |
| AC-INIT-ROUTER-01 | 140 / 151 / 162 | governance_control |
| AC-INIT-USDV-01 | 141 / 152 / 163 | governance_control |
| AC-INIT-UTILS-01 | 142 / 153 / 164 | governance_control |
| AC-INIT-VADER-01 | 143 / 154 / 165 | governance_control |
| AC-INIT-VAULT-01 | 144 / 155 / 166 | governance_control |
| AC-USDV-ORIGIN-01 | 145 / 156 / 167 | ownership_consent |
| AC-VADER-ORIGIN-01 | 146 / 157 / 168 | ownership_consent |

去重因此从 governance_control 减 16、ownership_consent 减 4，其他 primary 不变。去重只是统计投影，176 个正式登记身份原样保留。

## 主审调整同步确认

- **#20**：`dc-bsc-0x274b3e185c9c8f4ddef79cb9a8dc0d94f73a7675-01-report / V-1`，part A 与合并记录均为 **outside_authorization / none / medium**，secondary 为空；汇总“五类之外”表也已同步。已计入 A 的 outside=1、none=1，以及全量 outside=6、none=6。
- **#26**：`dc-bsc-0x8317c460c22a9958c27b4b6403b98d2ef4e2ad32-01-report / V-1`，当前为 trusted_source / escape / medium；A 的 trusted=6、issuance=7，汇总 trusted=14、issuance=15。
- **#110**：`mimo-m6 / M-06`，当前为 outside_authorization / none / high；B 的 relation=3、outside=2、blocked=2、none=2，汇总 relation=7、outside=6、blocked=6、none=6。

本 QA 验证结构、身份和统计一致性，不替代 finding 的协议语义人工裁决；没有发现需要修改分类数据的结构错误。
