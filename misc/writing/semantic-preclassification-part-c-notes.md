# Finding 级语义直判预分类：第 C 段

本文件及同名 JSON 是研究草案。判断单位为 `(case_id, finding_id)`；三组 Vader 重复登记继续按各自稳定身份保留。

## 当前快照

- `datasets/manifest.json` SHA-256：`4a254ccd751206e818b2992c5771aadbaa277bc6b5a65dc6a70a25cb1085bb2a`。
- `datasets/ac_categories.json` SHA-256：`4691174955601a978f13a27a78d8e723d0b3d9a006d4c2a77763e5e82e60c41c`。
- 本段为全局 ordinal **118–173**，共 **56** 条、**21** 个 case；起点为 `rabbithole-h1 / H-01`，终点为 `yield-m7 / AC-ROUTER-ALLOWANCE-01`。
- 旧 #124 `salty-h1 / H1` 与旧 #128 `stader-m11 / M11` 已随对应 case 转为 excluded，不再进入当前分母。

## 统计

| primary | 数量 |
|---|---:|
| `ownership_consent` | 15 |
| `governance_control` | 33 |
| `issuance_credential` | 2 |
| `trusted_source` | 0 |
| `delegated_execution` | 1 |
| `relation_only` | 5 |
| `outside_authorization` | 0 |
| `uncertain` | 0 |
| 合计 | 56 |

方向为 `escape` **52**、`blocked` **4**。置信度为 high **53**、medium **3**、low **0**。#155 使用 `trusted_source` secondary，#173 使用 `delegated_execution` secondary。

## 本轮纳入决定：#144 `vader-m1 / M-01`

归入 `relation_only / escape / high`。rev7 将缺失边界限定为 `Pools.removeLiquidity` 没有约束 caller 必须是配置的 Router：该底层入口的注释说明其由 Router 包装，原报告明确提出 `onlyRouter` 修复，维护者也说明用户应按设计使用 Router。直接调用者能提取自身份额，但会跳过 Router 的 IL 保护计算、`removeDepositData` 和补偿支付；这不消除底层子步骤的 caller 边界。

本项明确排除有意公开的 `removeLiquidityDirectly`，也不与独立的 `transferTo` 钓鱼 finding 合并。没有证据表明调用者处分了他人资产或取得无凭证发行，因此 secondary 为空。

## Vader 重复登记

三个 case `vader-h14`、`vader-m1`、`vader-m11` 仍共享 10 组相同 finding，当前 ordinal 为：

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

`vader-m1 / M-01` 的 reference 已更新到 rev7；上述 10 组共享 finding 的事实与分类未改变。

## Medium 与 blocked 边界

- #121 `rubicon-m31 / M-31`：`delegated_execution / escape / medium`，仍用于测试 authorized-contract 专用能力与一般业务资格之间的边界。
- #167 `vader-v2-m21 / M-21`：`ownership_consent / escape / medium`，普通 caller 处置未记账正差额的权属预期依赖受控救援语义。
- #172 `yield-m7 / M-07`：`governance_control / escape / medium`，公开 `createJoin` 抢占治理接入所依赖的唯一 CREATE2 地址。
- #128、#129、#130、#170（当前编号）仍为 `relation_only / blocked`：它们分别涉及授权身份不匹配、真实 owner 缺转发入口或合法治理入口缺失，没有反向证明未授权主体已成功行使控制权。

以上内容未修改正式 GT、分类库、历史实验或网站；旧 176 条草案保存在 `archive/semantic-preclassification-2026-11-10-176-records/`。
