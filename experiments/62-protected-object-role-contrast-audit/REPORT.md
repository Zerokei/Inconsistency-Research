# 实验 62：Protected Object / Role Contrast 全量 GT 审计报告

## 结论

这个思路有明显价值，但不能作为统一的权限漏洞 Detector。

对 registry 203 的 173 条 finding 逐条检查后：

| 判定层级 | finding 口径 | 去重机制口径 |
|---|---:|---:|
| 能锚定具体本地状态或确定外部状态效果 | 145/173（83.82%） | 125/153（81.70%） |
| 同时存在强同对象约束对照 | 81/173（46.82%） | 77/153（50.33%） |
| 当前定义下可由初始静态/符号 Detector 直接筛选 | 31/173（17.92%） | 27/153（17.65%） |

因此：

1. **“权限漏洞通常能落到一个受保护对象”基本成立。** 104 条落到本地 storage，41 条落到确定的外部状态效果；另有 16 条本质是授权判定、8 条是流程能力、4 条是合法转换受阻，不能强行伪装成状态变量写入。
2. **“比较同一对象的所有 writer/effect path”只覆盖约一半机制。** 145 条有对象锚的 finding 中，81 条在登记 buggy source 内还能找到不同角色、guard 或状态条件下的同对象写入、删除或同类效果路径；64 条只有单一路径或弱政策线索。
3. **可形式化不等于可直接检测。** 81 条强对象对照中只有 31 条被保守标为 `direct`；其余还涉及部署窗口、项目语义、跨交易、动态 payload、外部合约行为或复杂路径恢复。

`153` 个去重机制来自移除 Vader 三个 case 对同一源码机制的 20 条重复投影；原始 173 条 finding 全部保留在逐案矩阵中。

## 两阶段审计口径

### 第一阶段：是否有具体关键对象

严格对象锚只包括：

- `local_storage`：具体 slot、mapping、array 或 struct field；
- `external_state_effect`：可确定 token balance/allowance、NFT ownership、mint/burn 等外部状态效果。

授权来源判断、动态执行能力、流程顺序和 blocked transition 都保留形式化结果，但不计入对象锚定分子。这样可以避免为了提高覆盖率，把“某个函数最终会影响资金”泛化成任意变量。

### 第二阶段：是否有同对象强对照

强对照要求另一条路径作用于同一 `O/K`，并实际写入、删除或造成同类外部状态效果；约束必须有可比较差异。以下均不算强对照：

- `onlyOwner` setter 写角色配置，而漏洞 consumer 只读取该配置并改变另一业务对象；
- 一个路径改 approval、另一个路径改 ownership；
- constructor-only 初值与运行期漏洞写入；
- 同一变量只有一个 writer，其他位置只是 reader；
- 动态 calldata 未在源码中确定，却按 GT 反推成某个具体效果；
- 两条路径实际约束相同，只是函数名或参数符号不同。

完整定义见 [PROTOCOL.md](PROTOCOL.md)。

## 全量结果

### 对象与对照分布

| 维度 | 数量 |
|---|---:|
| `local_storage` | 104 |
| `external_state_effect` | 41 |
| `authorization_decision` | 16 |
| `workflow_capability` | 8 |
| `blocked_transition` | 4 |
| `strong_same_object` | 93 |
| `weak_policy_only` | 71 |
| `none` | 9 |

`strong_same_object=93` 比严格分子 81 多 12 条：这些 finding 确实有关系/流程层的强对照，但没有本实验要求的具体 storage 或确定外部效果锚，因此不能计入“关键变量 writer 对照”覆盖。

### 按既有预分类观察

既有五类/关系类仅作只读基线，不参与本轮判定：

| 旧主类 | 总数 | 对象锚定 | 对象锚 + 强对照 | direct |
|---|---:|---:|---:|---:|
| `ownership_consent` | 41 | 39 | 30 | 19 |
| `governance_control` | 83 | 81 | 36 | 10 |
| `issuance_credential` | 15 | 13 | 8 | 2 |
| `trusted_source` | 14 | 8 | 6 | 0 |
| `delegated_execution` | 10 | 3 | 0 | 0 |
| `relation_only` | 10 | 1 | 1 | 0 |

这个分布符合模式本身的边界：对“谁能处分余额、仓位、owner/config 槽”很有效，对来源真实性、动态执行、跨链身份、流程与合法转换受阻明显不足。

## 代表性强对照

- **Owner 槽错位**：无约束 `owned()/init()` 写 `_owner`，而 `transferOwnership` 仅允许现 owner 改写同一槽。
- **公开子步骤**：`generateReward` 直接修改 `reward.remain/waitRelease`，正常外层路径则先执行时间频率与价格来源约束。
- **同一资产效果的主体绑定差异**：Bancor 公共 `safeTransferFrom(from,to)` 与正常兑换把 `from` 固定为 `msg.sender`。
- **同一池状态的角色差异**：Vader V2 `mint` 以 `onlyRouter` 修改 `pairInfo`，而 `mintFungible` 对同一 supply/reserves 执行同类发行却无该约束。
- **首次配置与运行期维护**：initializer 写 owner/role/config，运行期另有 `onlyOwner`、role-admin 或 multisig 路径写同一具体字段。只有存在这个精确 writer 时才计强；constructor-only 不计。

## 不能由该模式独立覆盖的典型情况

- **RabbitHole H-01**：`setMinterAddress` 写角色配置，漏洞 `mint` 写 token supply/balance；setter 与 consumer 是不同对象。需要检查 guard 是否真正阻断，而不是 writer 对照。
- **Gro H-03**：owner 写 `vaultIndexes`，漏洞路径只读取它且 OR 谓词放过未登记 caller；属于 predicate correctness。
- **Lens M-08**：错误 Guardian subject 出现在 approval 路径，转移路径按 owner 检查但修改 ownership；属于 subject binding，不是同变量 writer。
- **MIMO H-04**：permission map 的受限 setter 与动态 delegatecall consumer 是不同对象；需要 payload/check binding。
- **初始化唯一 writer**：若关键配置只由 initializer 写入，且唯一对照是 constructor 或 reader，只能得到部署/生命周期政策线索。
- **blocked transition**：合法主体被错误拒绝时没有漏洞状态写入，必须由 blocked/predicate lane 表达。

这说明未来 Portfolio 至少仍需保留 predicate/guard、binding、workflow/temporal、provenance/deployment 与 blocked-transition 等路径；Object/Role Contrast 适合作为其中一个高价值 lane。

## 复核过程

1. 固定 registry 203、173 条 stable finding identity、manifest 与语义预分类哈希；
2. 三个与主线程同模型/同推理等级的子专家分别复核 ordinal 1–58、59–116、117–173；
3. 每个分区先正向编码，再对所有 `weak/none` 做逆向漏标检查；
4. 主审检查全部 strong、constructor-only、setter/consumer、blocked、动态 payload 和 Vader 重复投影；
5. 主审对 28 条作显式裁决：21 条升级、7 条降级；
6. 合并脚本校验 173 个连续身份、枚举、不变量、源码文件与行号，并生成 173 行矩阵。

本实验是评估侧人工 Oracle，不是 Detector 运行，也没有把 GT 暴露给未来模型输入。`direct=31` 是当前形式化边界下的可直接筛选集合，不是实测 recall。

## 交付物

- [逐条结构化结果](results/object-role-audit-v1.json)
- [173 条中文矩阵](results/per-gt-formalization-v1.md)
- [三份子专家分区](evaluation/review-partition-a.json)
- [主审裁决](config/root-adjudications-v1.json)
- [固定 GT inventory](results/gt-inventory-v1.json)
- [确定性构建脚本](tools/build_results.py)

