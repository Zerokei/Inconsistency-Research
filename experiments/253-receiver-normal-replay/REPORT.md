# 实验 249 正常流程复测 Decent 和 Vader

两案均通过静态筛选，1/2 正常进入 Taint，1/1 次新终审完整返回。按原报告根因，0 TP、2 FN；本轮没有确认报警，Precision 无分母。两个旧分流请求均逐字匹配，因此新增在线请求只有 #80 的一次 Taint。

registry_version 252。按相同生产源码范围，重新生成两个接收入口的证据包。两包均完整，通过静态筛选。按实验 249 的做法逐字重建分流请求并校验历史回执的哈希，使用同一正常路由。GT 只供选样和事后评分。以每案原报告的具体业务义务为单位，每案最多计一次。[冻结协议](manifest.json) · [249 终审规则](../249-receiver-followup-availability/followup-rule.txt)

## #144 · Vader M-01

原报告关注直调 Pools 完成本人提款后，Router 的存入记录更新和满足条件时的无常损失补偿被跳过。重建的 `Pools.removeLiquidity(address,address,uint256)` 包完整。Decider 对完全相同的请求选择 `compliant`，因此正常路由为 `defer`，无本轮 Taint 请求，计 FN。回执只包含选择、概率与置信度，无法从回执确定模型作此选择的业务理由。171 另一次送审的确认未计入本轮。[原报告](https://code4rena.com/reports/2021-04-vader#m-01-user-may-not-get-il-protection-if-certain-functions-are-called-directly-in-poolssol) · [分流回执](../133-receiver-evidence-sufficiency/receipts/xcc116-bab84b1e187848dc9ca68587.json)

## #80 · Decent Bridge M-02

原 finding 指出，在已启用协议收费的条件下，直接使用 Router 可跳过正常 UTB 协议费。重建的 `DecentEthRouter.bridgeWithPayload` 包完整，Decider 对完全相同的请求选择 `concern`。据此正常提交一次 249 终审。[原 finding](https://github.com/code-423n4/2024-01-decent-findings/issues/647) · [分流回执](../129-post-builder-decider/online-v1/receipts/xcc116-ace4cd23f5e2fa40acf8f025.json)

终审四项效果依次为 unresolved、unresolved、unresolved、excluded。第二项对应原报告。模型明确指出，启用 feeCollector 时直接调用会跳过收费和费用签名校验；它保留了直达 Router 是否负有同一协议收费义务、实际收费配置、以及下游扣款和发送能否完成的疑问。原 finding 中有项目方确认；这属于评估侧材料。新增的合法后续操作失败规则产生了另一项 unresolved，没有改变收费主张的裁决。有效回执文件 SHA-256 为 `0fee81dcfb0933b3ffc4819cc252d42bdbe903b58c2544dfcafeeeb8702821d8`。[原始回执](receipts/4af0aa83612dcb8e696a716062fda5212bb2b6df60d00e554d7cf982943d9ecd-taint.json)

## 离线核验

本轮外发授权、冻结清单和实际执行使用编号 252。并行研究也登记了 252，因此本报告归档为 253，保留执行时清单和唯一在线回执的原始内容。

在仓库根目录运行 `uv run --offline python experiments/253-receiver-normal-replay/replay.py verify`。该入口重新生成两份静态包，核对路由请求、回执及哈希，对正常送审项验证冻结请求与返回的结构化效果。根因匹配使用上述审计口径。
