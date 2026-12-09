# 跨集同源审计 v1

独立源码审计发现一组实际跨集近重复，以及一组验证集内部的核心实现近重复。已按根代理明确授权另存 `protocol/family-split.v2.json`；v1、输入、评审与检测记录均未覆盖。

| 合并后的 family | 成员 | 处理 | 非标准核心证据 |
| --- | --- | --- | --- |
| `erc20-airdrop-owner-reset-template` | NETM、Cryptbond | 全部开发集 | 709 个共同具名 9-token shingles，较小主体覆盖率 76.48%；共同分发额度、剩余额度、黑名单门、`distr/getTokens` 流程；`distr`、含分发记账的 `burn`、`withdrawForeignTokens` 分别有 84、69、45 token 的精确函数匹配。 |
| `safemoon-reflection-tier-template` | NOVO、SafeMoon | 全部验证集 | 2,629 个共同具名 shingles，较小主体覆盖率 59.61%；共同 FeeTier、账户层级、反射余额、迁移流程；NOVO 将部分 owner fee 改为 staking fee。 |

NETM 的开发输出此前已开放，因此合并后 Cryptbond 必须进入开发侧，不能保留为独立验证证据。NOVO／SafeMoon 原本同在验证侧，合并是为了修正独立 family 数量。以上决定来自源码结构，不使用检测表现。

对草稿 v1 的 70 条入选版本记录、67 份来源清单进行本地比较：跨集完整中性输入重复为 **0**；73 组去注释后相同的完整文件均为 OZ／标准接口、PRB math 或公共 console 依赖。不能因这些公共组件把所有代币项目合并。651 个去重后的生产主体接受了具名及标识符归一化的 9-token shingle 筛查；候选经过人工源码复核。该方法是筛查，不是不存在其他同源实现的证明。

普通函数重置 owner 的 Morph、ERCDDA、Aurora IDXM、BOMBBA 另行读过源码。短小 `owned(){ owner=msg.sender; }` 或相同失效机制不足以证明自定义核心同源；这些实现没有 NETM／Cryptbond 的分发模板证据，暂不合并。全部核心主体的六个模板标识补查也仅命中 NETM、Cryptbond。

两个 family 合并后主集暂降为 39 个 family。按根代理授权，以原冻结 tiebreak 顺序补充下一个已 qualified 的开发储备，核实确为 **Rikkei，第 5 名**，未跳过候选。完整十项排序、旧四项冻结及评审哈希保存于 `protocol/development-reserve-expansion.v1.json`。加入后主集预计 45 个目标／40 个 family，其中开发 12 个目标／10 个 family，验证 33 个目标／30 个 family；22 个真实配对、23 个仅 buggy。这里的补充是验证前的规模与覆盖调整。

正式 registry v2 仍须绑定最终 C4 v3、DC v2 的 v6 输入，并补一次最终输入哈希跨集核对。当前同源审计使用早期中性输入的生产源码超集；源码相似不依赖后续路径规范化，也未将 proof-of-concept 作为检测结果或同源判断依据。没有调用模型、网络或读取检测／裁决输出。

完整证据及文件哈希见 `family-leakage-audit.v1.json` 与 `family-leakage-audit/`。拆分 v2 SHA256：`a75b6e125f0aae8618faf20fd047d3f809e470d896eb5d905669e7fd69c2ab9f`。
