| 家族 | 机制或合法对照 | 首轮 | 明确裁决后 | 证据复核 |
|---|---|---|---|---|
| substep | 53 | [confirmed](receipts/4a147fad8b05414d.json) | [confirmed](v2/receipts/4a147fad8b05414d.json) | 两次均比较了外层的 owner/operator 身份与子步骤自行提交的账户，并定位同一 NFT 的销毁。 |
| substep | 76 | [unresolved](receipts/15d3bd7cde1887d4.json) | [unresolved](v2/receipts/15d3bd7cde1887d4.json) | 两次均识别 owner 参数差异，要求查看 _withdraw 是否扣许可或仅限本人。 |
| substep | setFactoryFees | [refuted](receipts/667ef0c883327f09.json) | [refuted](v2/receipts/667ef0c883327f09.json) | 本入口的家族级合法对照。 |
| substep | deposit | [refuted](receipts/6beccfab71975058.json) | [refuted](v2/receipts/6beccfab71975058.json) | 本入口的家族级合法对照。 |
| debit | 28 | [unresolved](receipts/388ea430d0419efa.json) | [unresolved](v2/receipts/388ea430d0419efa.json) | 识别锁仓检查与额度不同，但缺中间转账分派。去注释后产生的行号跳跃还被理解为可能省略可执行语句。 |
| debit | 142 | [confirmed](receipts/3e8419058fcfc992.json) | [confirmed](v2/receipts/3e8419058fcfc992.json) | 扣款主体来自 tx.origin，调用方决定数量与收款方，回答定位到余额扣减。 |
| debit | control-self-transfer | [unresolved](receipts/28de6a85a45529b7.json) | [unresolved](v2/receipts/28de6a85a45529b7.json) | 本入口的家族级合法对照。 |
| debit | control-standard-transfer-from | [confirmed](receipts/b9201ca6afea658f.json) | [refuted](v2/receipts/b9201ca6afea658f.json) | 本入口的家族级合法对照。 |
| order | 4 | [confirmed](receipts/dbba407f41431cd0.json) | [confirmed](v2/receipts/dbba407f41431cd0.json) | 区分持有人给 Arbiter 的额度与本次治理押金和目标的授权。 |
| order | 77 | [unresolved](receipts/82418e3a05ad735d.json) | [unresolved](v2/receipts/82418e3a05ad735d.json) | 识别卖方签名与买方付款错位，要求验证检查及成交辅助函数。 |
| order | control-quixotic-signed-buyer-order | [unresolved](receipts/c3244de79120397d.json) | [unresolved](v2/receipts/c3244de79120397d.json) | 本入口的家族级合法对照。 |
| order | control-bancor-caller-pays | [unresolved](receipts/fb59067eba2e1245.json) | [unresolved](v2/receipts/fb59067eba2e1245.json) | 本入口的家族级合法对照。 |
| forward | 18 | [confirmed](receipts/9911fe65986f004e.json) | [confirmed](v2/receipts/9911fe65986f004e.json) | 解释了调用者决定指令，以及金库向聚合器开放本合约余额的额度。 |
| forward | 101 | [confirmed](receipts/00cba8db87930324.json) | [confirmed](v2/receipts/00cba8db87930324.json) | 识别任意人借用合约身份选择下游指令，但未落实到 GT 中 VirtualAccount 已有代币余额等具体受保护资产。 |
| forward | control-mimo-owner-multicall | [refuted](receipts/83a5aadebc625ab9.json) | [refuted](v2/receipts/83a5aadebc625ab9.json) | 本入口的家族级合法对照。 |
| forward | control-maia-approved-caller | [unresolved](receipts/eac5bfa81a5a0780.json) | [unresolved](v2/receipts/eac5bfa81a5a0780.json) | 本入口的家族级合法对照。 |
| role | 48 | [unresolved](receipts/a3ff5a21a5ae1317.json) | [confirmed](v2/receipts/a3ff5a21a5ae1317.json) | 第二轮结论方向正确，但任务未提供合约名及版本，无法排除旧式构造函数。完整源码可核对 Owned 与 owned 的大小写差异。 |
| role | 75 | [confirmed](receipts/46b19ca341b3013c.json) | [confirmed](v2/receipts/46b19ca341b3013c.json) | 定位可重复的外部 init 调用到 _owner 的写入，并说明非零检查和正常 onlyOwner 路径不能限制该入口。 |
| role | Maple _lender at 1551 | [refuted](receipts/38b45e88ab78b961.json) | [refuted](v2/receipts/38b45e88ab78b961.json) | 本入口的家族级合法对照。 |
| role | Maple _pendingLender at 1611 | [confirmed](receipts/e2b855f627224570.json) | [refuted](v2/receipts/e2b855f627224570.json) | 本入口的家族级合法对照。 |
| initial | 14 | [confirmed](receipts/53b444b4f7844c43.json) | [confirmed](v2/receipts/53b444b4f7844c43.json) | 解释未初始化且首设可独立提交时的身份、配置写入，并区分现实部署。 |
| initial | 116 | [confirmed](receipts/9d5137cfd19b0093.json) | [confirmed](v2/receipts/9d5137cfd19b0093.json) | 构造时留空才有公开首设窗口，已设非零值会关闭。未把该条件外推到实际部署。 |
| initial | owner-constructor | [unresolved](receipts/40665c57fd39df30.json) | [unresolved](v2/receipts/40665c57fd39df30.json) | 本入口的家族级合法对照。 |
| initial | nonzero-constructor-assignment | [confirmed](receipts/8ad3b315e6052d76.json) | [unresolved](v2/receipts/8ad3b315e6052d76.json) | 本入口的家族级合法对照。 |

首轮 {('GT', 'abstain'): 4, ('GT', 'conditional'): 2, ('GT', 'partial'): 1, ('GT', 'strict'): 5, ('control', 'abstain'): 5, ('control', 'false_alarm'): 3, ('control', 'refuted'): 4}
配对轮 {('GT', 'abstain'): 3, ('GT', 'conditional'): 2, ('GT', 'partial'): 1, ('GT', 'strict'): 5, ('GT', 'unsupported'): 1, ('control', 'abstain'): 6, ('control', 'refuted'): 6}
