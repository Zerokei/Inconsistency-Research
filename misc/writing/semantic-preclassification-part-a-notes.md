# Finding 级语义直判预分类：第 A 段

本文件及同名 JSON 是研究草案，不构成正式 GT、分类库或实验历史修订。判断单位为 `(case_id, finding_id)`；旧分类只作为 case-level context。当前判据仍是：本应受授权约束的控制权，能否被缺乏相应授权依据的主体实际行使。

## 当前快照

- `datasets/manifest.json` SHA-256：`4a254ccd751206e818b2992c5771aadbaa277bc6b5a65dc6a70a25cb1085bb2a`。
- `datasets/ac_categories.json` SHA-256：`4691174955601a978f13a27a78d8e723d0b3d9a006d4c2a77763e5e82e60c41c`。
- 全库为 **117 个 classified case、173 条登记、153 个去重 finding**。
- 本段为全局 ordinal **1–58**，共 **58** 条、**45** 个 case；首条为 `axelar-m6 / M-06`，末条为 `dc-eth-0x6e58b4c41cab75dc0239938bf5455ab8823ee4de-01-report / V-1`。
- 旧 #20 库存兑付 finding 已随对应 case 转为 excluded，不再进入当前分母。2026-11-10 的 176 条历史草案保存在 `archive/semantic-preclassification-2026-11-10-176-records/`。

## 统计

| primary | 数量 |
|---|---:|
| `ownership_consent` | 16 |
| `governance_control` | 26 |
| `issuance_credential` | 7 |
| `trusted_source` | 6 |
| `delegated_execution` | 3 |
| `relation_only` | 0 |
| `outside_authorization` | 0 |
| `uncertain` | 0 |
| 合计 | 58 |

方向全部为 `escape`。置信度为 high **50**、medium **8**、low **0**。共有 8 条 finding 使用一个独立 secondary。

## 全部 medium 条目

| ordinal / finding | 当前判断 | 需保留的边界 |
|---|---|---|
| 17 / TrustPad V-1 | `trusted_source` | 未认证旧池可自报锁仓历史；合法迁移中也可能出现的 rewardDebt 顺序问题是另一项记账因素。 |
| 25 / BabySmartRouter V-1 | `trusted_source` | 伪 factory/pair 陈述虚构储备与成交事实；奖励是采信后的下游结果。 |
| 26 / Migrator V-1 | `ownership_consent` + `trusted_source` | recipient 的 LP 处分同意与 pair／资产语义绑定是两处可独立修复的缺口。 |
| 33 / Reward AC-REWARD-GENERATION-01 | `issuance_credential` + `trusted_source` | 分期释放节奏与自报 coinPrice 是两项独立边界。 |
| 49 / XBridge V-1 | `governance_control` | 直接改写 token 级全局提款管理角色；提款是接管后的后果。 |
| 52 / ProtocolFeeVault V-1 | `ownership_consent` | 外部人选择协议库存卖出的金额与时机；授权意图仍含推断。 |
| 56 / Pickle Controller V-1 | `trusted_source` + `delegated_execution` | 任意 Jar 身份／资产语义与 converter 指令范围同时存在。 |
| 57 / AnyswapV4Router V-1 | `trusted_source` + `ownership_consent` | 假 token 决定 underlying 与收款地址，同时利用 Router 既有 allowance 扣真实 WETH。 |

## 统一口径

- 对既有资产、仓位、锁定状态或已结算领取权的数量、时点、受益人和用途作决定，优先判断 `ownership_consent`；攻击者未直接收款并不排除权属控制逸出。
- 对协议／代理自身的 allowance、任意 calldata、delegatecall 或账户身份执行范围，优先判断 `delegated_execution`；只有同一调用还独立处分既有资产时才增加权属 secondary。
- 虚假历史、工厂、成交量或外部身份首先判断谁有权陈述该业务事实；奖励是采信后的结果时，不按最终奖励机械改成发行类。
- 直接设置 owner、角色、实现、关键依赖或可信组件属于 `governance_control`；接管后可能 mint、提款或伪造价格，不据此重复贴下游标签。
- secondary 只用于同一 finding 中可分别定位、分别修复的另一项控制权缺口，不记录一般经济后果。

以上内容仅更新 `misc/writing/` 下的预分类草案；datasets、正式 GT、历史实验和网站均未修改。
