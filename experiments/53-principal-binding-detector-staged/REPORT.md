# 实验 53：Principal Binding Detector 分阶段开发结果

## 结论

实验在 **PB-0 的第三个目标案例**触发首个失败门槛，并按预先冻结的顺序停止。没有继续运行其余 33 个 Claim，也没有进入 PB-1、PB-2 或 PB-3。

- 确定性静态候选门：`3/3`，通过；
- Luna Taint 目标恢复门：`2/3`，失败；
- 失败案例：TraitForge M17，预期 `blocked`，模型输出 `refuted / none`；
- 跨类哨兵：计划 3 项，因正例门已不可能通过而未运行；
- 完整合法近邻门：未完成；
- 已开始且完成的模型回合：3；语义重采样：0。

因此，本轮证明了静态流水线能够产生宽候选，但**没有证明 Principal Binding Detector v1 已达到 PB-0 的可用门槛**。静态 `3/3` 也不能解释为 Detector recall，因为当前静态匹配器只验证若干词项共存于同一 Claim，没有验证它们是否构成同一条原子授权关系。

机器可复算结果见 [`evaluation/stage-evaluation-PB-0-v1.json`](evaluation/stage-evaluation-PB-0-v1.json)。

## 实现范围

本实验实现了以下生产流水线：

```text
registered buggy Solidity + neutral target_scope
  -> authorization-program-ir-v4
  -> effect-decision-catalog-v1
  -> principal-slot-index-v1
  -> deterministic Detector Portfolio
  -> authorization-risk-claim-v2
  -> taint-task-v1
  -> gpt-6-luna / high + read-only evidence queries
  -> authorization-risk-verdict-v1
  -> deterministic stage evaluation
```

关键约束均已落实：

1. 生产输入不包含 GT、报告、fixed、人工 Oracle 或预分类标签；
2. 16 个冻结项目均从 registry 203 的登记 buggy Solidity 构建 IR；
3. Detector 不使用 Top-K；结构去重后 PB-0 六个项目共生成 36 个 Claim，单项目最大 13，未触发 256 上限；
4. 每个 Taint 任务只含一个 Claim、对应源码/IR 查询入口和开放证明义务；
5. 模型固定为 `gpt-6-luna / high`、单并发、零自动语义重试；
6. 请求、原始事件流、工具审计、解析结果、确定性 verdict 与哈希均已保存。

## PB-0 结果

| 目标语义家族 | Claim | 预期方向 | Taint 结果 | 门槛 |
|---|---|---:|---|---|
| Ethena M-01 | `claim-0cb0d61e38d199ce` | `escape` | mechanism `confirmed`，overall `conditional`，方向 `escape` | 通过 |
| Lens M-08 | `claim-1fe4a785d9108e10` | `escape` | mechanism `confirmed`，overall `conditional`，方向 `escape` | 通过 |
| TraitForge M17 | `claim-2064f09764790229` | `blocked` | mechanism `refuted`，overall `refuted`，方向 `none` | **失败** |

Ethena 首次启动在模型回合前因本机文件权限失败，保存为 `turn_started=false`；随后只进行一次字节一致的 pre-turn transport retry。该回合已经完成并返回有效 JSON，但旧本地校验器不接受 `Q003: description` 形式的 query log。原始响应未修改，修正校验器后从同一事件流确定性恢复并接纳结果，未再次调用模型。Lens 与 TraitForge 使用 v1.1 runner；v1.1 只抑制同一回合中完全相同的重复工具调用，不改变查询语义或证据内容。

三次已开始回合合计消耗：

- input tokens：313,684；
- cached input tokens：186,368；
- output tokens：6,963；
- reasoning output tokens：3,132。

## 为什么 TraitForge M17 失败

### 实际应判断的原子关系

`NukeFund.nuke(tokenId)` 有两层不同资格：

1. `isApprovedOrOwner(msg.sender, tokenId)` 判断调用者是否有权操作 NFT；
2. `isApprovedForAll(owner, NukeFund)` 应判断 NFT 的真实 owner 是否授权 NukeFund 执行销毁。

源码第二层却调用：

```solidity
nftContract.isApprovedForAll(msg.sender, address(this))
```

即把 `IERC721.isApprovedForAll(address owner, address operator)` 的 `owner` 形参绑定到了外部 operator `msg.sender`，而不是 `ownerOf(tokenId)`。当 Alice 是 owner、Bob 是获准操作该 NFT 的 operator、Alice 已授权 NukeFund 时，Bob 可通过第一层检查，却会因为系统错误查询 `Bob -> NukeFund` 的授权而被阻止。这是 `blocked` 方向的 wrong-principal binding。

### v1 Claim 如何丢失焦点

静态 IR 已正确保留：

- `NukeFund.nuke(uint256)` 的第二个 `require`；
- 对 `IERC721.isApprovedForAll(address,address)` 的调用；
- `owner <- msg.sender`、`operator <- address(this)` 的实参与形参绑定；
- 相邻第一层 `isApprovedOrOwner` 及 ERC-721 owner/operator 语义。

但 `claim-2064f09764790229` 把同一路径上的多个元素合并成一个 `affected_subject`：

```text
formal(spender) | owner | initialOwners[tokenId]
| formal(account)@ERC20._burn | formal(owner)@IERC721.isApprovedForAll
```

同时又把 burn、fund、native payout、外部 call 和 `nftContract` 等多个 effect/object 合并。模型因此把问题解释为“奖励是否必须支付给 NFT owner”，并基于代码确实向获准调用者 `msg.sender` 支付而拒绝了该政策假设。它没有被要求单独裁决第二个授权调用中 `owner` 形参的错误绑定。

所以首要失败层是：

> **Claim atomicity and relation scoping（命题原子性与关系定界）**

而不是：

- 登记源码缺失；
- Authorization IR 未恢复调用或参数；
- 查询工具无法提供证据；
- 模型运输失败。

### 静态 3/3 为什么是虚高

PB-0 的候选评分规则只要求以下元素位于同一 Claim：入口、guard 源码、observed principal 和 expected principal。由于宽 Claim 同时包含 `msg.sender`、`formal(owner)` 和目标源码行，TraitForge 被计为静态命中。

该规则没有要求：

```text
同一个 authorization consumer
  + 精确 formal slot
  + observed actual expression
  + expected principal producer
  + 被该 decision 控制的 continuation/effect
```

因此，静态门验证的是“证据词项共现”，不是“目标授权关系已经完整进入同一个原子 Claim”。

## 下一版应怎样修复

下一版不应增加 TraitForge 专用 Pattern，而应做通用的关系原子化：

1. 每个外部/内部授权调用的每个主体形参分别形成 binding relation；
2. relation 至少绑定 `decision_ref`、`call_edge_ref`、`callee formal slot`、`observed actual`、`expected principal producer` 与受控 continuation/effect；
3. 路径上的 payout beneficiary、burn account、历史 owner 等角色不能只因同属 address 类型而并入该 relation；
4. 一个决策可以产生多个独立 Claim，但每个 Claim 只允许一个待裁决的主体差异；
5. 静态候选门改为检查上述完整 tuple，而非词项共现；
6. 在同一个 PB-0 正例和哨兵集上先做零模型检查，通过后才允许新版本重新运行 Taint。

这项修复应在后继实验或明确的新版本中完成，不回写本轮冻结的 Claim、Prompt、请求、响应或评估。

## 未完成项与结论边界

- 33/36 个 PB-0 Claim 未运行；
- 三个跨类哨兵均未运行；
- 完整合法近邻判别未运行；
- PB-1、PB-2、PB-3 均未开始；
- 本轮不是 fresh holdout，三个目标家族是已知开发案例；
- 没有修改 GT、数据集分类、网页或历史实验。

所以本轮只能得出：**静态基础设施与查询式 Taint 执行链已落地，但 v1 的 Claim 关系边界不足，PB-0 验收失败，并已在首个失败门槛停止。**
