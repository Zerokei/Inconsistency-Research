# 同合约公开子步骤 Decider v1 → Taint

实验 211 在 registry_version 247 采用实验 209 模型原判。136 个静态入口中 96 个暂缓，37 个 concern、3 个 insufficient 共 40 个进入终审。四项事后人工复核只作对照。评估沿用 9 个冻结家族 GT，非目标命中、独立误报、待核和开发集外发现另列。

## 终审结果

| registry_version 247 开发集 | 结果 |
|---|---:|
| 静态子入口 / Decider 暂缓 / Taint 终审 | 136 / 96 / 40 |
| 新请求 / 完整复用 | 22 / 18 |
| confirmed / refuted / unresolved | 14 / 24 / 2 |
| TP / Other_TP / FP / FN（去重 finding） | 9 / 2 / 3 / 0 |
| 家族 Precision / Recall | 9/12 = 75.0% / 9/9 = 100% |

14 个报警均已逐根因裁决。96 个暂缓入口省去 70.6% 的 Taint 任务。两项 Other_TP 是 Vader M-17 与 Spartan 的 DAO LP 奖励时间重置，分别匹配已登记 finding。两项 unresolved 来自 Maia 的 claimWeight 和 claimGovernance，回执要求提供抽象 modifier 的具体实现，两项均未报警。尚未在留出项目测量泛化表现。[终审回执索引与分类](outcomes.json) · [逐项报警裁决](adjudications.json) · [汇总](scores.json)

**最后一个冻结 GT。** Spartan #124 的 SynthVault.depositForMember 被确认为第三方重置成员级计时并推迟其既有仓位提款，匹配 AC-THIRD-PARTY-RELOCK-01。此前已由实验 198、201 分别恢复的 Vader LP 抵押与 Phoenix 历史委托场景使用同请求回执。[登记参考](../../datasets/test_cases/spartan-m3/description/assets/evaluation-reference.json)

**误报。** 三项来自同一 Spartan Pool，分别指向新增 LP 铸造、现有 LP 赎回与交易输出。三个父入口已经使用相同的池余额结算，没有核验这些余额属于当前调用者。模型把默认给调用者收款误作上游对出资人取得授权。按不同敏感操作与后果各计一个误报。同版原审 L-34 另涉及 sync 改变池余额差；核对未发现原报告为这三个父子授权绕过主张提供依据。[登记源码](../../datasets/test_cases/spartan-m3/buggy/Dao.sol#L1369) · [同版本 Code4rena 原审](https://code4rena.com/reports/2021-07-spartan)

**未确认的源码观察。** Vader `Vault.depositForMember` 写入成员与 synth 对应的时间戳，提款时读取同一字段。该版本初始化的等待时间为 1 秒。复核未找到把这个函数的提款计时重置认定为漏洞的同版本审计 finding 或公开攻击事件。Decider 放行，Taint 返回 `refuted`。该项未登记为 GT，不计入正例或 FN。家族 Recall 只按 9 个冻结目标计算。 [同版本审计](https://code4rena.com/reports/2021-04-vader) · [参数初值](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3752) · [时间写入](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3784) · [提款条件](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L3854)

## 本地回执核验

40 个入选入口中，19 个有历史终审任务。核对同一子入口、全部父位置、模型、提示词、输出预算及完整请求哈希后，18 份已完成回执可复用。其中 16 份来自实验 86，另两份分别使用实验 198 的测试实例绑定及 201 的历史委托执行上下文。可复用回执中 10 项 confirmed，8 项 refuted。逐根因核得 8 个目标 GT 与 2 个 Other_TP。其余 22 项为 21 个新增静态入口及 1 个在 86 达到输出上限的旧入口 repayForMember。该旧入口只提高输出上限，新入口补入本声明完整源码和 Decider 提取的关联函数并保留原行号。GT、上游模型选择和人工裁决不进入 Taint 输入。

从仓库根运行 `uv run --offline python experiments/211-substep-decider-e2e/score.py verify`，可只读核验路由、请求身份、原始回执、逐项裁决与冻结汇总。请求参数及归档来源见 [manifest](manifest.json)。
