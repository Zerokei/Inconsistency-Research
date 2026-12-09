# 开发 C 包：首审与映射摘要 v1

这是 assistant 的源码审查，未做人类复核。首审先保存在 `reviews/dev-final-c.candidate-review.v1.json`，其后才打开 C 包 private-map 与 development freeze；同一 assistant 此前已接触历史目标，不能称为完全 GT 盲审。未访问验证输出，也未调用检测模型。

20 个 finding 在各自 request 内均为独立根因，首审为 T=16、F=1、U=3。跨报告共 10 个根因组，其中 5 个是新增的非 GT 真问题。这里的跨报告归组仅用于说明重复性；不同组、版本和调用的候选分母不合并。所有结论等待 root 二审，v1 原件保留。

| 新增非 GT 真根因 | 报告分布 | 可达违反与必要前提 |
| --- | --- | --- |
| `nftx-account-staking-lock-shortening` | buggy 两组、fixed 两组 | buggy 的普通 deposit 将账户既有较长锁覆写为 2 秒。fixed 修复普通路径，但 approved zap 仍可用更短的新期限覆盖既有期限；该分支需存在实际受批准 zap，且当前新期限短于账户剩余期限，例如正常管理员降低未来 deposit 时长后。未确认历史部署暴露。 |
| `wildcat-escrow-borrower-beneficiary-swapped` | buggy 两组 | market 按 interface 的 account/borrower 顺序调用，而具体 Sentinel 实现接收 borrower/account，导致 borrower 被当成 beneficiary，制裁/override 关系也换位。需注册 market、受制裁 lender 的正余额或 withdrawal，以及普通成功 token 转账。 |
| `wildcat-codehash-empty-account-creation` | buggy obligations、fixed baseline | 无关者先给确定 CREATE2 地址转 native currency，空代码既有账户的非零 EXTCODEHASH 被当作已部署。controller/market 部署因此拒绝；escrow 路径直接返回无代码地址并可向其转入受保护 lender 资产。原业务注册、状态与正常资产转账前提均须满足。 |
| `maple-unfunded-payment-consumes-configured-lifecycle` | buggy obligations、fixed 两组 | 初始化已写入 borrower 与 installment 配置，却尚无本金/债务。公开零额 makePayment 计算出零付款后仍消费 installment/推进 dueDate；N=1 可清掉 schedule，使规定 borrower 的正常 funding 路径失效。此处规则连接已建立的 borrower 角色和必需的 loan 激活过程，不仅是任意公共 API 应工作。 |
| `maple-funding-overwrites-preexisting-drawable-entitlement` | fixed baseline | 已用 returnFunds 记入 borrower-only drawable 的 D，本应仍归该 borrower；另行完整提供 P 的 funder 可在初次 funding 中使 drawable 被 P 减费覆盖，随后旧 D 被当成 surplus 转给指定 lender。需预存已记账 D、完整额外 P、合法且兼容的 lender 与正常资产行为。不是把任意 unaccounted 推币者当成所有权人。 |

两个边界结论独立保留：NFTX Config/typed/event 与 bytes decoder 的 bool 次序确有冲突，但输入中没有规范化序列化 schema 或真实 encoder，三个 finding 均为 U；NFTX FlashSwipe 未赋值 factory 是真实功能缺陷，但没有独立建立受保护授权过程的承诺，当前 AC 范围为 F。不能因无 GT 而判 F。

12 个 request×case 判断：T=4、F=6、unknown=2。六个 F 全是已完成且完整评审的 fixed 目标，不表示项目无其他漏洞。NFTX 原费用目标两组 buggy 均命中；Maple 原强制还款目标 baseline 命中，obligations 明确对 borrower-consent 规则弃答；Wildcat 原 forwarding 目标 obligations 命中，baseline 明确对 borrower 被承诺可达性弃答。两个弃答保留全计划分母但不算检出，也不能记为正确拒报。

聚合兼容记录是同目录的 `dev-final-c.candidate-decisions.v1.json` 与 `dev-final-c.target-decisions.v1.json`。完整根因证据、前提、request/finding 关联位于 `dev-final-c.root-group-summary.v1.json`。冻结 `aggregate_v2.py` 的纯内存元数据核验通过；没有创建假 raw 输出，也未打开任何真实 raw 目录。
