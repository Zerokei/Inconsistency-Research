# 实验 41 报告：授权 IR 目前省 token，但尚未提升理解质量

## 结论

`authorization-program-ir-v1` 的方向成立，但当前实现还不能作为源码的替代输入。

- IR 在两个项目上都更小，总字节减少 6.45%，实际输入 token 减少 7.81%；
- Curves 的冻结事实恢复与源码持平，均为 5/10；
- PoolTogether 的 IR 为 3/10，低于源码的 5/10；
- 合计 source 10/20、IR 8/20；两组均未触发冻结禁止断言；
- 4/4 Luna High 回合有效，0 工具事件、0 语义重试，故差异不是执行失败。每个隔离回合都有相同的 3 条非致命启动诊断，但均完成有效结构化输出。

这组结果不支持“IR 已优于源码”。它支持一个更窄但有价值的判断：静态事实可以被编码为略短、可定位的授权结构；真正的瓶颈是表示语义是否忠实，而不只是是否结构化。

## 成本与质量

| 指标 | Source | IR | IR 相对变化 |
|---|---:|---:|---:|
| 输入字节 | 641,587 | 600,212 | -6.45% |
| 输入 tokens | 218,180 | 201,137 | -7.81% |
| 输出 tokens | 5,780 | 5,798 | +0.31% |
| reasoning tokens | 1,130 | 796 | -29.56% |
| 冻结事实 | 10/20 | 8/20 | -2 |
| frozen forbidden | 0 | 0 | 0 |
| 额外事实错误 | 0 | 3 | +3 |

Curves IR 的输入 token 少 8.37%，事实得分持平；PoolTogether 少 7.71%，但少恢复两条冻结事实。IR 没有显著缩短运行时间，两个 arm 的总 latency 都约 115 秒。

## IR 真正提供的增量

IR 对以下关系表达得更直接：

- `FeeSplitter.setCurves`: public entry、`curves_ -> curves` 写入；
- `Security.onlyOwner/onlyManager`: 裸比较被标为 `NONBLOCKING_EXPR`；
- `Ownable._checkOwner`: `require` 被标为真实 revert；
- `RngRelayAuction -> PrizePool.closeDraw`: 参数绑定与 `seen_caller=address(RngRelayAuction)`；
- 动态 dispatch 与部署缺口以 `UNRESOLVED` 单独表示。

因此 IR 适合用作静态查询和证据定位层。问题不是这些结构无用，而是它仍混有错误或过度压缩的语义。

## 三个决定性表示缺陷

### 1. Guard 的失败语义没有恢复

构建器只把 `require` 直接标为 `stop=revert`，普通 branch 与 modifier condition 统一标为 `stop=inspect`。这会把源码中的：

```solidity
if (curvesTokenSubject != msg.sender) revert UnauthorizedCurvesTokenSubject();
```

弱化为“不知道失败是否阻断”。Luna 在 Curves IR 输出中据此错误地认为 `onlyTokenSubject` 的阻断性无法证明。下一版必须恢复 guard 的 failure successor、revert 动作和 continuation，而不是只看 guard kind。

### 2. 动态 target 与 caller 身份被混为一谈

`RngAuctionRelayerDirect.relay` 的低级 `call` 确实无法静态确定目标代码或部署身份，但 EVM `CALL` 下 callee 看到的 `msg.sender` 仍是发起调用的合约。v1 将两者都写成 unknown，使 IR 输出错误地说 listener caller 不可知。

下一版必须分别编码 destination identity、executed code、opcode、storage context 和 callee-visible caller；尤其要区分 `CALL` 与 `DELEGATECALL`。

### 3. 授权相关 return payload 被统一删除

为压缩 token，v1 不渲染普通 `return_value`。这删除了 `encodeCalldata` 返回：

```solidity
abi.encodeWithSelector(
  IRngAuctionRelayListener.rngComplete.selector,
  randomNumber,
  rngCompletedAt,
  rewardRecipient,
  sequenceId,
  results
)
```

的关系。源码臂恢复了 B6，IR 臂只知道“读取 RNG 数据”，无法说明这些字段成为 `rngComplete` payload。下一版应按用途保留 return：凡是形成 calldata、selector、地址、授权主体或后续 call/write 输入的返回值都不能压缩。

## 注意力与任务组织

即使压缩后，PoolTogether IR 仍含 746 个 frame、3,457 条记录。模型用多个 observation 解释 TwabController 的 mint/burn/delegate，而不是 relay 的构造绑定、payload 和入口可见性。这不是 context overflow；171,553 input tokens 远低于 872k。问题是完整 IR 仍没有形成面向关系的有界视图。

更合理的架构是：

```text
完整源码
  -> 确定性项目 IR（可查询、尽量无损）
  -> 通用关系视图（role state / caller transition / effect / unresolved）
  -> Luna 语义判断
  -> 统一验证、去重和报告
```

不应让模型直接扫描所有 IR frame，也不应靠 GT 特定符号裁剪。关系视图应围绕角色状态、外部效果、caller 转换、动态边界和真实 guard，通过通用图查询生成。

## 下一步门槛

建议另开 v2，不回写本实验：

1. 为 `if-revert`、`require`、裸比较建立 control-flow fidelity tests；
2. 按 EVM opcode 定义 caller/storage semantics；
3. 为 selector/calldata/主体传播保留 return dataflow；
4. 为 20 条冻结 Oracle 逐条建立 source-to-IR witness，要求 20/20 后才调用模型；
5. 在同两案上重放 source/IR，仅当 IR 不再低于 source 且错误为 0，再扩大样本。

详细逐项裁决见 [evaluation/adjudication-v1.json](evaluation/adjudication-v1.json)，表示审计见 [evaluation/representation-audit-v1.json](evaluation/representation-audit-v1.json)，机器汇总见 [results/summary-v1.json](results/summary-v1.json)。

## 结论边界

两案均为已暴露 development case，每格只有一个独立模型回合，没有估计采样方差。事实分数衡量固定的程序理解命题，不是漏洞检出率；本实验没有合法负例，也不支持 precision、总体 recall 或泛化性结论。
