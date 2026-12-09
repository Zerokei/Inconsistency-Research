# 实验 55 报告：Binding Replacement → Taint 聚焦集成门

## 结论

实验 55 完成了实验 54 的五条 `Binding Replacement` 目标关系到统一 Claim、Task、Luna Taint、统一 Verdict 和确定性 Validator 的首次端到端接入。冻结门槛未通过，因此不应直接扩展到 184 条候选。

- 目标原子关系逐字保持：**10/10**；
- 五条目标的机制与方向恢复：**2/5**；
- 五条目标被完整确认为漏洞：**0/5**；
- 五条合法近邻被排除：**5/5**；
- 合法近邻误报：**0/5**；
- 通过全部确定性验证的输出：**8/10**；
- 模型回合：10 个任务各运行一次，未进行语义重采样。

这个结果不能解释为“模型 precision 很高但 recall 较低”。模型没有确认任何目标风险，零误报主要来自整体偏保守。更准确的结论是：**静态 Detector 到 Taint 的结构接线成立，但当前 Claim/Task 还不能充分表达参照路径的政策意义和完整风险效果，Taint 对证据上限也明显偏保守。**

## 实验边界

本实验是已知开发样本上的 selected-claim capability gate：

1. 从实验 54 已生成的 184 条候选中，由隔离 Oracle 选择五条目标原子关系；
2. 每条目标配一个源码可证的合法近邻；
3. adapter 将关系转换为冻结的 `authorization-risk-claim-v2` 和 `taint-task-v1`；
4. 模型只收到 buggy source、中性 Claim/Task、IR 查询能力和固定 Prompt，不收到案例名、GT、报告、fixed、分类或期望方向；
5. `gpt-6-luna / high` 单并发运行，每任务一次完整模型回合；
6. Oracle 只在输出完成后参与匹配。

因此，本轮测量的是“已选中 Claim 能否被 Taint 正确理解和裁决”，不是实验 54 Detector 的盲测 recall，也不是生产候选调度效果。

## 逐案结果

| 目标关系 | 原子关系 | 机制 | 政策 | 输出方向 | 机制/方向命中 | 完整确认 | 配对合法近邻 |
|---|---|---|---|---|---:|---:|---:|
| Lens M-08 | `guardian.wallet: msg.sender -> from` | refuted | rejected | none | 否 | 否 | 正确排除 |
| TraitForge M17 | `isApprovedForAll.owner: msg.sender -> owner` | confirmed | requires project semantics | blocked | 是 | 否 | 正确排除 |
| TraitForge H6 | `initialize authority: owner() -> allowedCaller` | refuted | rejected | none | 否 | 否 | 正确排除 |
| Malt M-05 | `lastBlock[key]: _msgSender() -> account` | confirmed | rejected | none | 否 | 否 | 正确排除 |
| Olas H-02 | `_receiveMessage.sourceProcessor: l1DepositProcessor -> processor` | confirmed | requires deployment | escape | 是 | 否 | 正确排除 |

五个目标和五个对照都保持了输入中的精确 object、subject、expression 和 producer，未发生“模型改审另一个问题”。M17 与 Olas 已恢复正确机制及方向，但因 Claim 标为 `source_confirmable`，模型分别要求项目政策和部署保证，确定性 Validator 将两项记为 evidence-ceiling violation；因此结构化验证为 8/10。

## 失败归因

### 1. 参照路径尚未被建模成独立的政策证据

Lens 与 H6 暴露了相同的接口问题。

- Lens 的 `from` 来自 transfer hook。它不是 approve 路径中直接控制 approval write 的变量，而是“Guardian 应附着于资产 owner”这一政策的参照实现。当前 Prompt 却要求 competing binding 直接控制选定 approve effect，于是模型合理地返回 `controls_effect=no`。
- H6 的 `allowedCaller` 来自同合约另一条 typed guard；真正决定预期关系的证据还包括 `TraitForgeNft._incrementGeneration()` 调用 `initializeAlphaIndices()` 时 NFT 合约成为 `msg.sender`。当前执行假设只以 `EntropyGenerator.initializeAlphaIndices()` 为入口，没有把跨合约 caller 路径作为政策 witness frame。模型即使通过查询看到了调用点，仍将 `onlyOwner` 与 `onlyAllowedCaller` 解释成不同职责。

这不是简单缺几行源码，而是 Claim 需要区分：

```text
target execution path      实际受检入口、guard 和 effect
policy witness path        用来证明预期主体关系的合法近邻或项目调用关系
policy-to-target mapping   为什么 witness 中的授权主体应约束 target effect
```

在增加这三者之前，继续强化“competing 必须控制同一效果”只会系统性漏掉 pair-function / pair-path 类型。

### 2. Malt 的效果闭包停得过早

Malt Claim 正确表示了 `_notSameBlock()` 以 caller 更新 `lastBlock`，而 `bondToAccount()` 把 `account` 传给 `miningService.onBond`。模型也确认二者可分离且绑定差异能够到达 `onBond`。

但 Task 的受控效果在 `miningService.onBond` 处结束，没有继续组织同区块 `bond/unbond`、epoch snapshot 以及 `RewardThrottle` 经济输入之间的后续关系。于是模型将 caller 解释成 action initiator、account 解释成 beneficiary，并以合法角色分工排除风险。

这说明当前 effect frontier 足够验证“地址绑定不同”，却不足以验证“这个不同为什么改变受保护结果”。下一版应扩展通用的 effect closure，而不是加入 Malt 专案规则。

### 3. M17 与 Olas 的 Taint 证据门过于保守，或 Oracle 上限需要复核

- M17 已确认 operator 与 token owner 可分离、错误检查会阻塞 burn，并给出 `blocked`。模型仍要求项目明确说明“获授权 operator 可以 nuke 并领取 payout”。从登记源码看，入口已有 owner-or-approved 检查且后续 burn 另行验证 NukeFund 权限；在冻结 Oracle 下，这属于 Taint 未把源码中的授权组合提升为充分政策证据。
- Olas 已确认两条入口对同一内部来源槽采用不同主体，并给出 `escape`。模型只在“部署的 token relayer 保证 callback data 源自 l1DepositProcessor”这一外部保证未知时保持 conditional。按照冻结 Oracle，它违反 `source_confirmable` 上限；但这项也提示后续应单独复核：该保证究竟可由登记源码排除，还是本来就属于部署/第三方桥语义。

因此，后续不能只把 conditional 强行改成 confirmed。应先明确源码中哪些组合事实足以构成授权政策证据，并让 evidence ceiling 与这一标准一致。

## 合法对照说明

五条合法近邻全部被正确排除：

- Lens：transfer 路径按资产 owner (`from`) 检查 Guardian；
- TraitForge M17：burn 内部按 token owner 查询 operator approval；
- TraitForge H6：owner 修改 `allowedCaller` 配置本身是合法的管理职责；
- Malt：`bond()` 把 `msg.sender` 原样绑定为 `account`，该路径不存在主体分离；
- Olas：`receiveMessage()` 的 `processor` 经 guard 与配置的 `l1DepositProcessor` 强制相等。

这证明合法边界和 exact-atom 约束能够阻止模型漂移，但由于目标 0/5 完整确认，不能单独用 0 FP 宣称系统已经具备生产 precision。

## 运行与恢复记录

- 模型：`gpt-6-luna`，reasoning effort `high`；
- 并发：1；最大 40 次工具调用/回合；
- 实际模型回合：10；语义重试：0；传输重试：0；
- 工具调用合计：45，单回合最高 19；
- input tokens：988,104，其中 cached input tokens：680,832；
- output tokens：25,970，其中 reasoning output tokens：15,171。

H6、Malt、Olas 三个回合完整结束并产生合规 JSON，但原 runner 因输出引用了一次失败的超大 `read_source` 查询而将 metadata 标记为 failed：

- H6 与 Malt 明确记录该查询失败且未依赖其事实；
- Olas 的失败区间被后续两个成功的有界读取完整覆盖。

实验没有重跑模型或改写原始 metadata，而是新增版本化的确定性裁决器。它绑定原始 output、metadata 和 tool audit 的 SHA-256，只在“失败查询被明确声明为未使用，或其完整区间被成功查询覆盖”时生成 `resolution.json`。三份恢复结果通过 `--check` 逐字重现。

## 下一步

当前不应运行全部 184 条候选。下一步应在新实验中先修复三项通用接口能力：

1. 在 Claim/Task 中显式拆分 target path、policy witness path 和两者的映射理由；
2. 将 effect closure 从第一个外部效果扩展到真正受保护结果，同时设置通用预算边界；
3. 冻结一套“源码事实何时足以支持授权政策”的 evidence-ceiling 规则，再复测同一 5+5 门。

只有当目标机制/方向达到 5/5、合法对照保持 5/5、验证记录达到 10/10 后，才值得把 Taint 接到实验 54 的完整候选流。

## 验证命令

```bash
uv run --offline python experiments/55-binding-replacement-taint-gate/tools/build_inputs.py --check
uv run --offline python experiments/55-binding-replacement-taint-gate/tools/adjudicate_existing_v1_1.py --check
uv run --offline python experiments/55-binding-replacement-taint-gate/tools/evaluate.py --check
uv run --offline pytest -q experiments/55-binding-replacement-taint-gate/tests/test_experiment55.py
```

`evaluate.py --check` 在结果可重现时仍以退出码 1 表示冻结 gate 未通过；这不是脚本执行失败。
