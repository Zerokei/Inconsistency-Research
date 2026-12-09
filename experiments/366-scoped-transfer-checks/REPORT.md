# 三个判例中的 caller、决定和转移依据

在 registry_version 412、修订 2 的七份既有配置上运行正式 Scanner，沿用完整生产范围和缓存回执，开启 `--semantic-first` 并合开五族。事后按九个入口配对。dev21 有 14 条报警，dev22 有 9 条。消掉的五条分别来自 Talos 和 P404NFT，三个独立 GT 的五条原报警均保留。[清单与源码指纹](manifest.json) · [逐项结果](results.json)

| 入口 | dev21 → dev22 | D 和 B 的实际结果 |
|---|---:|---|
| Backd `LpGauge.userCheckpoint(user)` | 1 → 1 | L95 给参数 `user` 增记；caller 可以选择账户，成功路径上没有建立该账户对 caller 的依据。保留给后续风险分析。 |
| Talos `transferFrom(from,to,amount)` | 3 → 0 | 外部奖励 hook 返回后重新读取 `allowance[from][msg.sender]`。L97 的受检减法及其无限额分支共同覆盖 L99 的扣账和 L104 的收方选择。L97 自身生成消费已授额度的决定，有相应依据。 |
| P404NFT 四参数 `safeTransferFrom` | 4 → 2 | L205 的检查经内部调用绑定实际 caller、该 token 的持有人和本次所有权更新。L255/L261 的余额决定获得 B。L129 沿用原来的否定回执。L97 的枚举写入，以及另一条路径的 L163 发行，仍然报警。 |
| HERMES `mint`、Stader `depositFor` | 0 → 0 | 原决定及 owner 身份、本次本金对应受益人选择的依据都保留。 |
| Reward `setReward` 两份源码、Stax `migrateStake`、Pools `lockUnits` | 6 → 6 | #31 两条、#72 一条、#133 两条同根因报警均保留。Stax 的另一条收益结算报警也保留。 |

**ERC20 的判据。** 显式的足额检查本身即可建立依据。依靠减法证明有限额度时，要绑定本次读取的账本、来源人、spender、转账操作数及实际执行的分支。只比较最大值，然后无条件转账，不能证明有限额度也足够。外部调用之前完成的必经检查可以约束本次指令；若在外部调用之前缓存额度，回来后才检查旧值，则需要重新取证。[转账依据](../../Scanner/scanner/authorization/transfer_instruction.py) · [缺检查、错位与跨调用对照](../../Scanner/tests/test_snapshot_writeback.py)

**NFT 的判据。** P404NFT 明文允许标准持有人、单项批准、持有人指定的 operator，以及由管理员维护的协议操作员。对最后一种资格，本版核对该身份的运行期维护入口。源码把零地址用作“内部跳过鉴权”的标记；这里实参能追溯到普通非零入口 caller。若上游传入可任意指定的地址，这项推理不能成立。只在同一 token 的所有权变更和两笔单位余额写入处接入 B。稍后未展开的递归仍记入入口局限。测试覆盖错 token、可公开改写的操作员、可跳过的检查、额外余额条件和不同账本的伴随写入。[NFT 作用域证明](../../Scanner/scanner/authorization/collection_transfer.py) · [语义反例](../../Scanner/tests/test_collection_transfer.py)

Backd 的保警是按已约定的粗粒度规则进入下一步分析。这里没有把它计成已确认漏洞。九个入口来自讨论和既有回归，本轮没有测量全库 precision 或 recall。七份配置均保留项目内其他入口的未完成状态，九个计分入口的语义首问都有有效回执。[冻结的配对授权图](panel.json.gz)

从仓库根运行 `uv run --offline python experiments/366-scoped-transfer-checks/verify.py` 可只读核验[Scanner 快照](scanner.tar.gz)、面板指纹、逐图求解结果、原有 GT 以及具体 B 的作用域。实现层的边界用 `PYTHONPATH=Scanner uv run --offline pytest -q Scanner/tests/test_collection_transfer.py Scanner/tests/test_snapshot_writeback.py` 复核。
