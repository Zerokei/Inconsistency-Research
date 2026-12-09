# 语义预分类独立 QA

核验日期：2026-11-11。结论：**通过**。

本轮把预分类从旧的 120 案／176 条快照同步到当前 117 案／173 条清单，并按用户决定纳入 Malt M-05、MIMO M-06、Vader M-01。正式 GT、`datasets/`、历史实验和网站均未修改；旧草案完整保存在 `archive/semantic-preclassification-2026-11-10-176-records/`。

## 核验范围

使用 `uv run --offline` 执行同步、生成与独立验证脚本，完成以下断言：

1. 按当前 manifest 的 classified case 顺序和每案 judge 顺序，重建出 **117 个 case、173 条登记**；A/B/C 分段分别为 1–58、59–117、118–173，没有缺口、重叠或重复身份。
2. 与 176 条历史快照按 `(case_id, finding_id)` 比较，身份差集恰好只有三条：旧 #20 库存兑付、#124 `salty-h1 / H1`、#128 `stader-m11 / M11`。三案当前均为 `status: excluded`；没有新增身份。
3. 除 ordinal、当前旧标签顺序及三项已决定的语义改判外，其余 170 条记录的语义字段与历史快照逐字段一致。
4. 三项改判分别为当前 #103、#109、#144，全部为 `relation_only / escape`、secondary 为空；置信度分别为 high、medium、high。
5. 每条记录字段完整、枚举合法，`old_categories` 与当前分类库一致；合并 JSON 的 records 与三个 part 逐条相同。
6. 以精确 `(finding_id, description)` 分组得到 **153 个去重 finding**。仅有 Vader 的 10 组三重登记；每组 description、主类、次类和方向一致。
7. 候选 `eligibility_policy` 元数据已改用稳定身份并附当前 ordinal，避免下次清单变动后引用旧编号。
8. 再次运行生成器内容稳定；当前统计、输入哈希和输出哈希均与下表一致。

## 输入与输出哈希

| 文件 | SHA-256 |
|---|---|
| `datasets/manifest.json` | `4a254ccd751206e818b2992c5771aadbaa277bc6b5a65dc6a70a25cb1085bb2a` |
| `datasets/ac_categories.json` | `4691174955601a978f13a27a78d8e723d0b3d9a006d4c2a77763e5e82e60c41c` |
| `semantic-preclassification-part-a.json` | `4d0625e5331f99eefb44ec12750c98fcb511c1db8675997c0b34cc61fd8580c7` |
| `semantic-preclassification-part-b.json` | `f2450534e8a2b101e38a97e90e76cddad4553279b5458a8e6c5e6be8647441c5` |
| `semantic-preclassification-part-c.json` | `87e1793f3ace8df2210d513852eacaf4ce80fb94acbc66bf14c0abf515367ab2` |
| `semantic-preclassification.json` | `b7d3a211b2b64b1a4cb6e6d3d3d16634b51b7e8d491242dfa0d0c3f73dac6b0c` |
| `semantic-preclassification.md` | `b83a4a990dba2e4f451fd8db916966f37190a2835de1163f2bc01bd9e75dc139` |

## 重算统计

| primary | A（58） | B（59） | C（56） | 全量（173） | 去重（153） |
|---|---:|---:|---:|---:|---:|
| `ownership_consent` | 16 | 10 | 15 | 41 | 37 |
| `governance_control` | 26 | 24 | 33 | 83 | 67 |
| `issuance_credential` | 7 | 6 | 2 | 15 | 15 |
| `trusted_source` | 6 | 8 | 0 | 14 | 14 |
| `delegated_execution` | 3 | 6 | 1 | 10 | 10 |
| `relation_only` | 0 | 5 | 5 | 10 | 10 |
| `outside_authorization` | 0 | 0 | 0 | 0 | 0 |
| `uncertain` | 0 | 0 | 0 | 0 | 0 |
| 合计 | 58 | 59 | 56 | 173 | 153 |

| 其他计数 | A | B | C | 全量 | 去重 |
|---|---:|---:|---:|---:|---:|
| case 数量 | 45 | 51 | 21 | 117 | — |
| `escape` | 58 | 57 | 52 | 167 | 147 |
| `blocked` | 0 | 2 | 4 | 6 | 6 |
| `none` / `uncertain` direction | 0 | 0 | 0 | 0 | 0 |
| high | 50 | 45 | 53 | 148 | 128 |
| medium | 8 | 14 | 3 | 25 | 25 |
| low | 0 | 0 | 0 | 0 | 0 |
| 有 secondary 的记录 | 8 | 5 | 2 | 15 | 15 |

secondary 分布保持不变：`issuance_credential` 6、`delegated_execution` 4、`trusted_source` 3、`ownership_consent` 1、`governance_control` 1。

## 三项纳入确认

| ordinal | finding | 当前归类 | QA 要点 |
|---:|---|---|---|
| 103 | `malt-m5 / M-05` | `relation_only / escape / high` | 不同入口以付款 caller 与仓位 holder 作为同一区块限制键，形成关联操作主体不一致；快照异常是后果。 |
| 109 | `mimo-m6 / M-06` | `relation_only / escape / medium` | 公开 Factory 子步骤可绕过 Registry 的既有代理检查和登记；完整路径要求仍含语义推断。 |
| 144 | `vader-m1 / M-01` | `relation_only / escape / high` | rev7 与原报告支持 `Pools.removeLiquidity` 的 Router caller 边界；`removeLiquidityDirectly` 明确排除。 |

## Vader 三重登记

三个 case 为 `vader-h14`、`vader-m1`、`vader-m11`。30 条登记记录形成 10 个语义 finding，因而去重减少 20 条。

| finding_id | 三个 ordinal | primary |
|---|---|---|
| AC-INIT-FACTORY-01 | 134 / 145 / 156 | `governance_control` |
| AC-INIT-DAO-01 | 135 / 146 / 157 | `governance_control` |
| AC-INIT-POOLS-01 | 136 / 147 / 158 | `governance_control` |
| AC-INIT-ROUTER-01 | 137 / 148 / 159 | `governance_control` |
| AC-INIT-USDV-01 | 138 / 149 / 160 | `governance_control` |
| AC-INIT-UTILS-01 | 139 / 150 / 161 | `governance_control` |
| AC-INIT-VADER-01 | 140 / 151 / 162 | `governance_control` |
| AC-INIT-VAULT-01 | 141 / 152 / 163 | `governance_control` |
| AC-USDV-ORIGIN-01 | 142 / 153 / 164 | `ownership_consent` |
| AC-VADER-ORIGIN-01 | 143 / 154 / 165 | `ownership_consent` |

本 QA 只验证结构、迁移边界、稳定身份、计数和已决定改判的同步一致性，不代替其余 finding 的协议语义人工裁决。
