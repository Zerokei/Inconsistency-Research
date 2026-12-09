# 实验 54 报告：先收敛到 Binding Replacement

## 结论

`AuthorizationBindingReplacement` 的静态路径已经实现，并修复了实验 53 暴露的 Claim 原子性问题。

- BR-0：Lens M-08、TraitForge M17，严格原子 tuple 恢复 **2/2**；
- BR-1：再加入 TraitForge H6、Malt M-05、Olas H-02，累计恢复 **5/5**；
- 共生成 184 条候选，单项目最大 70 条，低于 512 overflow 门槛；
- 未使用 Top-K，未写入 case/finding 名称或针对具体函数的专案规则；
- Ethena M-01 作为 coverage omission 从本实验分母延期，但仍在正式 GT 数据集中；
- 本轮模型调用为 0，因此不能把 5/5 写成最终 Detector recall 或漏洞确认率。

## 统一关系

本实验只处理以下变化：

```text
同一授权关系 R 的同一主体槽 slot
  observed producer  -> observed address expression
  competing producer -> competing address expression

且 observed != competing，二者连接到同一 consumer/slot 与受控后续行为。
```

每条 `authorization-binding-replacement-claim-v1` 只包含：

- 一个 consumer；
- 一个精确 slot；
- 一个 observed binding 及其 producer；
- 一个 competing binding 及其 producer；
- 一个受控 continuation；
- 可分离性、合法解释和待验证义务。

三种恢复算法只是不同的代码载体，不是三个漏洞类别：

| 载体 | 恢复方式 | 覆盖的开发案例 |
|---|---|---|
| `call_formal` | 比较同一 callee 形参槽在不同调用点的实际地址绑定 | Lens M-08、TraitForge M17、Olas H-02 |
| `authority_reference` | 比较入口实际采用的 authority reference 与同一有效合约中的另一 typed guard | TraitForge H6 |
| `keyed_state_subject` | 比较约束状态 key 与同一路径实际受影响主体 | Malt M-05 |

## 静态结果

关系恢复阶段从实验 53 冻结的 IR v4 与 principal-slot index 中得到：

- 467 个地址型 call-formal site；
- 4 个存在 typed authority alternative 的实际 modifier application；
- 1 条同时具备 keyed guard/read/write 与不同受影响主体的 route。

候选与匹配如下：

| 阶段 | 项目 | 候选数 | GT 对应原子关系 |
|---|---|---:|---|
| BR-0 | Lens M-08 | 20 | `_hasTokenGuardianEnabled.wallet: msg.sender -> from` |
| BR-0 | TraitForge M17 | 70 | `isApprovedForAll.owner: msg.sender -> owner` |
| BR-1 | TraitForge H6 | 70 | `initializeAlphaIndices authority: owner() -> allowedCaller` |
| BR-1 | Malt M-05 | 20 | `lastBlock[key]: _msgSender() -> account` |
| BR-1 | Olas H-02 | 4 | `_receiveMessage.sourceProcessor: l1DepositProcessor -> processor` |

TraitForge H6 与 M17 的登记源码字节相同，因此各自项目包会自然生成同一份跨合约候选；数字是项目级候选量，不是去重后的 finding 数。

## M17 为什么这次通过

实验 53 将 `isApprovedForAll.owner`、收益人、burn、initial owner 等多个角色合并成一条宽 Claim，静态门只检查词项共现。实验 54 改为 producer-aware tuple：调用点、callee formal position 和 producer source 都属于关系身份。

第一版实现仍曾把多个同名 `owner` producer 排序后只保留一个，导致选择了 `ERC721.approve` 而不是 `_isApprovedOrOwner` 中的全局授权近邻，BR-0 只有 1/2。修复没有加入 M17 特例，而是取消该有损选择：不同 producer 即使表达式同名，也分别生成原子 Claim。随后 BR-0 变为 2/2，累计 BR-1 变为 5/5。

## 防过拟合边界

- 生产代码只读取项目 ID、buggy source 派生 IR 和确定性关系索引；case ID、finding ID、Oracle 与预期答案只出现在隔离评估文件。
- `call_formal` 不会仅凭 ABI 签名合并 consumer；两个站点必须解析到至少一个共同 callee frame，或具有完全相同的调用目标。这样 interface/implementation 可以对齐，两个无关合约的同名函数不会被强行比较。
- authority producer 只接受地址状态、地址参数或返回地址的调用；revert 文本中的 `caller`、`allowed` 等自然语言不会生成候选。
- 不按风险分数截断 producer，也不因表达式同名合并源码位置。
- Detector 不决定 observed 或 competing 哪一方才是项目政策；这仍是后续语义层的职责。

## 尚未证明的内容

本轮五项都是已知开发样本，Oracle 参与了评估，不能证明未见项目泛化。静态 5/5 只表示目标关系存在于 184 条候选中：

- 未运行 Luna/Taint，尚未验证模型能否稳定确认五项风险；
- 未加入合法对照或外部 validation，precision 未测量；
- 尚未解决 184 条候选如何以生产方式组织给语义层；
- `missing` 与 `extra` 两种 delta 明确不在 v1 范围；
- Ethena M-01 只是从本实验延期，并非被否定或删除。

因此当前最准确的结论是：**Binding Replacement 的通用静态候选恢复路径成立，原子关系 5/5 到达后续判断层；最终漏洞判断效果仍待单独门控。**
