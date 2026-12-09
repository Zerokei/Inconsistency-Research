# 实验 173 · 向 142 的 Taint 提供编译器可定位的内部虚函数实现

在原先的 Decent M-02 任务中，模型已经单列协议收费，但把直接发送能否完成列为待证。该项目的注册源码包含候选实现，原任务只摘录了抽象内部方法的调用。本轮按用户指定先单测一个入口。评分使用 registry_version 236 的同一 M-02 根因。只有有效答复明确确认该收费绕过，才启动原 32 项的批量回测。[预登记及请求摘要](manifest.json) · [142 基线](../142-receiver-taint-output-budget/README.md)

### 构建与对照

从项目的正常构建入口重建 134 的默认队列，保留 Decider 的原始输入与分流。在送 Taint 之前，对任务已有源码片段内的内部调用查询 Solidity 编译器的声明引用。若调用指向无函数体的声明，则通过编译器给出的覆盖关系和继承顺序，收录可实例化类型所选的候选函数体及相关类型声明。跨编译单元使用源码位置比对。语法解析缺少类型信息时不猜测目标，多种实现都保留候选标记。新增片段受原预算限制，同一抽象方法的一组证据无法完整交付时记录遗漏。[TaskBuilder 入口](build.cjs) · [定向测试](build.test.cjs)

本案的 36 条原证据逐字保留。任务从 14,393 字符增至 15,201 字符，新增 8 条证据，其中包括 `_debitFrom` 和 `_ld2sdRate` 的候选函数体，两者由同一条通用规则选出。具体实现和合约声明来自原项目源码，实际部署绑定另计。没有增补 GT、原审材料、正常测试或部署参数。[任务包](packet.json)

请求沿用 139/142 的完整提示词、输出结构、模型和推理强度。先以 10k 输出上限提交，只有因输出上限截断才补到 20k。旧包代入请求构造器可逐字重建 142 对应的原请求。该实验是对已知漏报的单因素开发回测。[运行入口](trial.py)

### 单例结果

| 同一个 M-02 入口 | 142 基线 | 173 新包 |
|---|---|---|
| 提交与有效性 | 复用 139 的有效 10k 回执 | 首轮 10k 截断，按预登记补到 20k，答复有效 |
| 跨链发送效果 | 待证，指出 dcntEth 绑定与扣款实现缺口 | 待证，已引用具体实现及继承声明，保留部署绑定和授权范围疑问 |
| 协议收费绕过（目标根因） | 待证，直接路径成功发送尚未建立 | 待证，提出直达路径省略收费，保留正常收费配置及其对直接服务的适用范围疑问 |
| 调用者出资的输入步骤 | 排除第三方资金主张 | 排除第三方资金主张 |
| 确认 M-02 | 否 | 否 |

最终答复的第一项引用了新增的 `virtual-5` 和 `virtual-6`。第二项单列收费并给出 `unresolved`，三项效果均未确认。按 236 的根因口径，本次单例为 0 TP、1 FN，确认报警数为零，Precision 无分母。预登记的启动条件未满足，实际批量提交 0 项。原 32 项的整组指标仍引用 142 的冻结结果。重测仅有一次有效判词，且实际完成时的输出上限与旧案不同，不能据此估计单独补源的期望收益。[旧判词](../139-receiver-effect-verdict/receipts/e2e3afbf714e18ba70fbe2f9f19db4976a8cb638a9d2b8fb21f88fc5150b2089-taint.json) · [两次请求的最终状态和原文](verdict.json) · [逐根因评分](adjudication.json)

### 离线核验

```sh
UV_CACHE_DIR=/private/tmp/uv-cache node --test experiments/173-receiver-virtual-implementation/build.test.cjs
UV_CACHE_DIR=/private/tmp/uv-cache node experiments/173-receiver-virtual-implementation/packet.cjs verify
uv run --offline python experiments/173-receiver-virtual-implementation/trial.py verify | diff - experiments/173-receiver-virtual-implementation/verdict.json
```
