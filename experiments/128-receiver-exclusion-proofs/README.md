# 实验 128 · 自动排除已有防护的跨合约接收入口

在 registry_version 235 的冻结开发队列上，**首轮 Taint 任务由 112 份降至 87 份，减少 25 份（22.3%）**。这 25 项全部来自实验 127 的 65 个有直接排除证据的入口，自动恢复了这些结论的 38.5%。11 个开发 GT 均保留在首轮。实验 120 的 167 个接收入口现在分为首轮 87、配置复核 36、暂缓 44。每个入口计一次，具体实现和储存效果的限制随每个新判定输出。[冻结分流及源码证据](routing.json) · [评估与按项目统计](results.json)

| 实验 127 的人工复核组 | 入口数 | 新增自动排除 | 仍在首轮 |
|---|---:|---:|---:|
| 有直接排除证据 | 65 | 25 | 40 |
| 有条件排除 | 27 | 0 | 27 |
| 有理由保留的其他入口 | 9 | 0 | 9 |
| 开发 GT | 11 | 0 | 11 |

## 这版接受哪些证据

- **配置地址，10 项。** 在具体接收实现中找实际执行的 caller 比较；多个可放行地址要逐一追溯。可接受不可变字段，或构造时写入、运行时由已获授权者维护的标量字段。检查内部调用、继承、赋值、可能跳过函数体的 modifier，遇到未解释的任意存储写入时保留候选。完整编译有缺失时可用同一项目已登记的源文件或有文件名的源码段重新解析 import；匹配有歧义时停止。Gro 的 burnGToken 同时允许两名处理器，二者的配置都受 owner 约束。[授权判据](authority.cjs) · [实现与导入解析](context.cjs)
- **本地 immutable 地址，4 项。** 当完整项目因其他 import 缺失而无法通过类型检查时，只接受位于同一接收实现中的明确比较。基类须能追到已登记、编译器已解析的纯接口或仅含字面量常量的基类。排除符号遮蔽、可覆写的鉴权 helper 和会跳过内层检查的前置 modifier。4 项都来自同一 Maia 项目的 Router 防护。[局部判据](immutable.cjs)
- **代币余额与额度，8 项。** 用实际读取余额或 allowance 的接口确认存储映射，再展开具体 transfer、transferFrom 或 approve 的更新路径。核对借记主体、获批 spender 和额度写入，识别标准无限额度分支。未解释的 hook、额外写入和外部调用均保留。**同一资产内转移份额，另 1 项。** 完整函数体在检查溢出的算术下，从 caller 名下扣减多少就向指定账户加多少，两个更新使用同一个资产键。[余额与额度判据](ledger.cjs)
- **按 caller 隔离的双层账本，2 项。** 沿内部函数、库和 storage 引用检查每处可能的写入。每条路径只会修改当前 caller 对应的汇总账本和用户分账，两本账使用同一种数值记录。TwabController.mint 和 burn 均满足；按 caller 登记一个角色或仅在入口向 helper 传递 msg.sender 不足以满足。外部调用、汇总到未分区的状态、未解释的引用或汇编都保留。[分账判据](namespace.cjs) · [接收端源码](../../datasets/test_cases/vault-h4/buggy/Vault.sol#L6352)

按人工排除依据拆分，协议身份类完成 14/36，账户或对象限定类完成 11/25，依赖公开操作或工厂语义的 4 项仍在首轮。18 个有直接排除项的项目中，9 个已减少首轮任务。Decent 减少 6 项，Gro、2023-05 Maia、TraitForge 各 4 项，PT V5 Vault 和 Tap Token 各 2 项，Spartan、GFA、Vader 各 1 项。重复使用同一 modifier 的接收入口会分别计数。[分项目结果](results.json)

## 后续开发边界

剩下的 40 项包括 22 个显式身份检查、14 个按账户或对象限定的入口，以及 4 个需解释上游和公开操作关系的入口。下一组可检验的边界是第 23、24 项：NFTX 给已有 vault 调费时，授权地址要从 vaultId 对应的工厂名册读取，需证明登记只能追加新实例。第 25 项同样有 caller 余额借记，但还有配置的外部 hook。第 20 项公开工厂与第 110 项开发 GT 可作为对照，区分标准实例创建和实例初始权限的归属。这些已知标签仅用于评估。[112 项逐项记录](../127-receiver-manual-audit/CASES.md)

本轮结论限于登记源码中的接收实现。部署实例、代理实际配置以及项目内其他漏洞不在排除结论内。65 项来自开发阶段的单次逐项复核，全部标签在规则开发前已可见。尚无新项目的盲测结果，也没有端到端 Taint precision 测量。[实验协议与冻结哈希](manifest.json)

## 构建和只读核验

新源码使用本目录的 `build(projectId, sources)`。它经实验 116、117、120 的原始候选路径和 126 的原始分流，只对首轮候选追加证明，在 TaskBuilder 组包前暂缓有证据的候选。可用 `{includeSecondary:true}` 另取配置复核包。决策函数只接收源码视图和候选的接收实现位置。复核标签、GT 及新产生的证明存放在 Taint 输入之外。[正常构建入口](build.cjs) · [分流实现](gate.cjs)

在仓库根目录运行下列命令即可只读核验。第一条覆盖正例及有类似局部证据但须保留的对照。第二条从 25 个非空项目的源码复算冻结接收入口的分流。第三条复算评估。最后一条独立从源码发现候选，组装任务并逐字节比对旧版任务包的 SHA-256。

```sh
node --test experiments/128-receiver-exclusion-proofs/gate.test.cjs
node experiments/128-receiver-exclusion-proofs/run.cjs | diff - experiments/128-receiver-exclusion-proofs/routing.json
node experiments/128-receiver-exclusion-proofs/evaluate.cjs | diff - experiments/128-receiver-exclusion-proofs/results.json
node experiments/128-receiver-exclusion-proofs/rebuild.cjs
```

将最后一条改为 `rebuild.cjs --packets-parent /private/tmp` 会在新目录下生成复算的任务包。两个子目录 review 和 secondary 内的包均可送入原请求构造器。离线核验可分别将各目录下 JSON 文件拼接后作为标准输入交给 `uv run --offline python experiments/119-source-authorization-workload/verify_packets.py`。原始请求仅在内存中构造，本轮外部推理调用为零。[离线请求核验记录](prepared.json)
