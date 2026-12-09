# `principal_binding_core` 聚焦版本

## 收缩决定

v1 的 20 条记录仍保留为边界库存，但不再作为第一轮开发目标。v2 只处理一种最纯、最容易验证的关系：

```text
Observed: P(p_observed)
Expected: P(p_expected)
p_observed != p_expected
```

其中 `P` 必须是源码中已经存在的同一个授权谓词；只替换它的主体参数即可修复问题。

## Active development：3 条

| Finding | P | p_observed | p_expected | 方向 |
|---|---|---|---|---|
| Ethena M-01 | restricted-role policy | caller / receiver | actual share owner | escape |
| Lens M-08 | Token Guardian state | operator / `msg.sender` | actual NFT owner | escape |
| TraitForge M17 | `isApprovedForAll(subject, NukeFund)` | operator / `msg.sender` | `ownerOf(tokenId)` | blocked |

三条共同点：授权谓词已经存在，错误集中在其 subject argument，不需要引入新的授权类别或新的业务不变量。

## Frozen checkpoint：2 条

checkpoint 不参与 Prompt 或 Detector 规则调优，只在 active 3 条达到开发门槛后揭示：

| Finding | 扩展点 | 为什么不进入 active loop |
|---|---|---|
| Malt M-05 | cross-entry subject-key drift | 需要比较两个入口写入/读取同一时间政策状态的主体键。 |
| Olas H-02 | source-principal provenance | 需要比较实际消息来源与配置常量在两条接收路径中的 provenance。 |

它们仍然接近核心关系，但可以检验系统是否只记住了局部 guard 参数替换。

## 延后处理

- Axelar、Maia H-02：identity domain；
- ERC2771、Holograph、Vader origin：caller-context transport；
- BendDAO、Vault：effect beneficiary；
- INIT Capital、Yield Router：checked object 与 effected object/subject；
- TraitForge H6：authority role 发生变化，不只是同谓词参数替换；
- 所有完全缺少 caller→payer/owner 谓词的案例：先进入 enforcement。

## 第一轮开发门槛

在不引入协议名、函数名、modifier 名或具体资产规则的前提下：

1. active development 3/3 生成正确 `AuthorizationRiskClaim`；
2. 每条 Claim 明确给出同一个 P、p_observed、p_expected 和 distinct witness；
3. 每条至少有一个 equal-principal 或合法 operator/proxy 近邻可以被区分；
4. 不把 RabbitHole H-01 这类“谓词结果未执行”误归本类；
5. 达标后才运行 Malt/Olas checkpoint，checkpoint 结果不反向修改已冻结 active 规则。
