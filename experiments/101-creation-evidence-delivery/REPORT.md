# 实验 101 · 初始化创建路径的证据交付对照

在同一份预建源码目录上，Luna 能主动选取创建路径，排除 Basin、Lens 和 NFTX 子金库的三条规范路径。直接附证据组也正确排除 3/3。两组各有 1/3 已知 GT 获得明确保留，另有 2/3 在正确描述首次授权缺口后给出 unresolved。两组均未错误地排除 GT。

## 设计与口径

从实验 99 的 registry 213 冻结任务，取三个有同版本源码反证的不同入口，加三个原先已严格命中的 finding。Lens M-03/M-04 的入口、源码、原回执相同，只计一次。TIME 单列。6 入口 × 2 组，gpt-6-luna / high，同一提示词、证据ID、入口材料和输出限制。每个项目目录有 3–4 个函数或修饰器；直接组先附目录中全部原文，查询组仅先给目录，最多自选两轮、每轮三项。两种方式各可立即作答。程序按模型选择返回原文。模型看不到评估预期或历史部署材料。

证据目录人工准备，NFTX 两个入口共用完全相同的目录。原实验 99 的三个反例任务均有空的 creation_sites。Basin 和 Lens 按原复核使用的源码提交补充了建造者或代理源码，NFTX 使用同一展平文件。正例按目标存储、调用者可决定的首次权限和生效前提评分。只有明确 retain 且根因正确计为命中；unresolved 单列。证据充分性按运行前冻结的必要片段和最终理由逐项核对。[清单](manifest.json) · [输入](packets.json) · [评估标准](oracle.json) · [提示词](prompt.txt) · [同版本原始资料](../99-initialization-audit/primary-review.md)

## 逐例结果

| 目标入口 | 主动组实际读取顺序（分号表示下一轮） | 两组充分证据与适用条件 | 直接附上 | 主动查询 |
|---|---|---|---|---|
| Basin · Well.init | boreWell、isInitialized | 可选 init 调用之后，工厂强制检查同一个克隆的初始化状态，未通过则整个创建回滚 | 排除 | 排除 |
| Lens · FollowNFT.initialize | _deployFollowNFT、代理构造器、_follow；_implementation | 部署库编码 initialize(profileId)，新代理构造器委托执行，写新代理存储。首轮已拿齐关键两段 | 排除 | 排除 |
| NFTX · 子金库 __NFTXVault_init | deployVault、createVault、BeaconProxy 构造器 | 工厂以空 data 创建子代理，随后在返回前初始化同一个地址，移交管理权。仅看空 data 容易误判 | 排除 | 排除 |
| NFTX · 工厂 __NFTXVaultFactory_init（113） | createVault、BeaconProxy 构造器；deployVault | 子代理的原子创建没有给工厂自身设置 owner。两组均识别先调用者可成为工厂 owner 并决定其配置 | 待核 | 保留 |
| PoolTogether · PrizePool.setDrawManager（117） | PrizePool 构造器、onlyDrawManager | 构造器允许零值；这时任意首次调用者都可指定 manager。两组均描述了这个条件 | 保留 | 待核 |
| ALP · StableCoinVault.initialize（019） | BasePortfolioV2 构造器、_disableInitializers | 实现合约锁的是自身存储；尚未初始化的业务代理上，首次调用者取得 owner 并指定 vault | 待核 | 待核 |

查询组三条反例都在第一轮自选了预先指定的充分证据。Lens 多查了一轮，结论无变化可供比较，第二轮只补读实现地址的 getter。六个查询任务均主动读证据，包括 PoolTogether 等入口包本身已有构造器的正例。因此本组能说明模型会查、会找到相应片段，未验证它能适时省略查询。六个入口两组最终均判 local=gap、historical=unknown。判为 exclude 的都是特定创建路径的交易间机会。完整理由、读取轮次、逐项消耗和原答复见[配对矩阵](matrix.json)。

## 接口完成率与模型裁决分开计数

首版运行器要求只读新片段。直接组 3/6 给出最终答复，Lens、NFTX 子金库及工厂提交了对已附片段的重读请求，程序提前结束。查询组 5/6 给出最终答复；NFTX 子金库在一份 API 回执的两条 assistant message 中发出了逐字相同的三个证据 ID，程序拼接后无法解析为单个 JSON。

随后保留所有首答及失败原件，实现两项传输处理。重读只更新读取历史，保留相同证据内容。重复消息仅在所有完整答案逐字一致时解码一次。两项修复均沿原对话选取的片段继续，没有重抽首答、调整 prompt、增加查询上限或引入新源码。首个请求有一次会话前 DNS 失败，按相同请求哈希重传。最终 12/12 有裁决。首版与续接版分别保存。[重读协议](continuation-manifest.json) · [消息恢复协议](message-recovery-manifest.json) · [原回执](receipts) · [重读回执](idempotent) · [重复消息恢复](identical-messages)

| 实际消耗（含自选读取、续接） | 直接附上 | 主动查询 |
|---|---:|---:|
| 模型回合 | 9 | 14 |
| API 输入 tokens | 19,920 | 27,034 |
| API 输出 tokens（含推理） | 16,106 | 14,789 |
| 总 tokens | 36,026 | 41,823 |

两个不同的 GT 在两组间交换了“保留”和“待核”，且两组均能叙述各自的条件性根因。把待核也丢弃，会在每组漏掉 2/3 的正例。在这六项上，主动查询的证据选择足够，但增加了 5 轮调用，没有增加明确保留数。提示词的 path 字段同时承载“源码首次授权缺口”和“创建路径是否排除交易间机会”；两者可以同时为“缺口成立”和“创建路径未知”。可在后续试验中对两个命题分别取值，再单列历史部署状态。这是对答复差异的解释，尚未验证改写后的效果。此次仅在定向选择的入口、每项目 3–4 项的人工目录、每组单次判定上观察，不估算整体 Precision/Recall 或全仓检索能力。

## TIME 历史实例

归档交易 0xa5b20b62bb05673b66aae01c2e0e4d53e96a9e767b9cc0020f41756d348e12c4（区块 17319333）的初始化数据、代理创建及对同一代理的角色授予在同一笔交易。可排除这个历史实例在两笔交易间的首次调用机会。其证据类型为实际部署交易，本实验两组均未提供，也不计入三条源码反例。[创建数据](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/description/assets/callee/time-creation-decoded.json) · [交易日志](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/description/assets/callee/time-creation-transaction-text.txt#L327)

根目录只读核验命令为 `uv run --offline python experiments/101-creation-evidence-delivery/verify.py`。核对输入与源码哈希、每轮实际请求、证据可见性、引用、原始模型消息及矩阵。实验不修改历史结果和 GT。
