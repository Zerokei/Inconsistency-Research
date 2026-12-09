# Finding 级语义直判预分类：第 B 段

本文件及同名 JSON 是研究草案。判断单位为 `(case_id, finding_id)`；`old_categories` 仅记录原 case 级上下文。

## 当前快照

- `datasets/manifest.json` SHA-256：`4a254ccd751206e818b2992c5771aadbaa277bc6b5a65dc6a70a25cb1085bb2a`。
- `datasets/ac_categories.json` SHA-256：`4691174955601a978f13a27a78d8e723d0b3d9a006d4c2a77763e5e82e60c41c`。
- 本段为全局 ordinal **59–117**，共 **59** 条、**51** 个 case；起点为 `dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report / V-1`，终点为 `pooltogether-prize-m6 / M-06`。
- 本段身份集合没有因清单缩减而删除；所有 ordinal 已按当前 117 案清单连续重排。

## 统计

| primary | 数量 |
|---|---:|
| `ownership_consent` | 10 |
| `governance_control` | 24 |
| `issuance_credential` | 6 |
| `trusted_source` | 8 |
| `delegated_execution` | 6 |
| `relation_only` | 5 |
| `outside_authorization` | 0 |
| `uncertain` | 0 |
| 合计 | 59 |

方向为 `escape` **57**、`blocked` **2**。置信度为 high **45**、medium **14**、low **0**。共有 5 条 finding 使用一个独立 secondary。

## 本轮纳入决定

### #103 `malt-m5 / M-05`

归入 `relation_only / escape / high`。`bondToAccount` 的同区块限制按付款 caller 记录，而后续解押按仓位持有人检查；操作者可令 B 为 A 建仓，再由 A 在同一区块解押。逸出的是关联操作对有效主体使用不一致的资格关系，陈旧快照是绕过后的记账结果。资金与仓位可均由操作者合法控制，因此不增加 ownership、trusted-source 或 issuance secondary。

### #109 `mimo-m6 / M-06`

归入 `relation_only / escape / medium`。外部人可直接调用 `Factory.deploy`／`deployFor`，绕过 Registry 的既有代理检查和 `currentProxy` 登记，令公开子步骤脱离完整流程独立执行。当前证据没有证明代理或他人资产被接管，也没有展示更具体的下游授权门禁，因此不增加 secondary；“工厂创建必须经 Registry 完整路径”仍是流程语义推断，故为 medium。

## 其余 medium 条目

除 #109 外，本段原有 13 条 medium 的当前 ordinal 为：#59、#78、#80、#81、#82、#83、#87、#90、#93、#94、#97、#102、#105。它们分别保留管理意图、执行范围、资格政策、来源真实性、owner/Guardian 关系及条件性资产权益等原有边界；完整逐条理由见合并报告的“中低置信度与边界案例”及全量表。

## 统一口径

- `relation_only / blocked` 只描述合法主体或合法路径被错误阻断；#92、#100（当前编号）仍属此类。
- 实际绕过收费、资格、子步骤或跨合约完整流程时，可以是 `relation_only / escape`；不能因没有盗取他人资产就写成 `none`。
- Malt 与 MIMO 的纳入不代表所有时间 guard 或所有登记遗漏都自动成为授权问题。必须能够指出离散的有效主体、允许路径或完整调用关系。
- 初始化类 finding 仍保留“业务实例尚未可信初始化且存在非原子窗口”的前提；high 只表示条件成立时控制主体清晰。

以上内容未回写正式 GT、分类库、历史实验或网站。
