# 239 · 代办持有人策略的模型终审

**两案均在这一次终审中报告。** registry_version 249 的 3 份请求各提交一次，回执全部完成且通过 228 的结构与源码行号校验。三个入口都得到 different / report，经逐条核对均命中登记机制。按根因去重为 Ethena M-01 与 LensHandles M-08，共 2/2。这是已知正例的单轮结果，未测重复稳定性或留出集误报率。[逐项回执结论](results.json) · [机制复核](adjudications.json) · [去重计分](scores.json)

| 入口 A | 主参照 | B 总数 | 去重源码行数 | 裁决 | 模型严重度 |
|---|---|---:|---:|---|---|
| Ethena · withdraw | transferFrom | 2 | 493 | different / report | medium |
| Ethena · redeem | transferFrom | 2 | 487 | different / report | low |
| LensHandles · approve | transferFrom | 4 | 383 | different / report | low |

**Ethena M-01。** 两份回执均区分了代办 allowance 与完全限制角色。普通提款在 caller 和 receiver 上查角色，但实际销毁 owner 的份额并支付资产。普通转出的 hook 会约束被扣份额的 from，赎回销毁走零地址分支。回执引用了相同的角色政策和管理员处置路径。withdraw 的评级理由强调资产可能不可逆地转出，redeem 的评级理由强调既有 allowance 等前提与实际损失规模未证。两次评级归于同一根因，根因复核未给出统一的严重度。[登记依据](../../datasets/test_cases/ethena-m1/description/assets/evaluation-reference.json)

**LensHandles M-08。** 回执指出 operator 已取得代办资格时，新增单枚授权查 caller 的 Guardian，但对照转移查持有人。它区分了授权写入和 NFT 转移的后果，在 Guardian 生效期间转移仍受限，授权可以撤销；模型因而给出 low。Guardian 对 operator 代为授新的适用性在回执中列为需维护者确认的设计意图，与登记依据的限定一致。[登记依据](../../datasets/test_cases/lens-m8/description/assets/evaluation-reference.json)


Task Builder 按编译器声明展开两端的写入、受检者、持有人绑定及代办资格，补入可解析的相关 getter、状态写入和源码注释。原始的 8 对合并为 3 项，源码按 unit 和原始行号去重。三份输入的主参照均依据公开参数上的持有人检查及到写入的路径长度选出。逐份核对了 Ethena 的份额扣减、资产支付、冻结角色及管理员处置分支，以及 Lens 的授新、撤销、operator 与 Guardian 状态。GT、固定版和人工结论仅用于评估。

模型沿用 228 的 gpt-6-luna、high、原提示文本与 JSON schema。新批次按共用配置设置 20,000 输出 token 上限，228 当时为 8,000。每项最多一次请求，按 reportability=report 计报警，并核对其理由是否对应登记根因。严重程度单列。[Task Builder](task_builder.cjs) · [冻结清单与请求哈希](manifest.json) · [228 提示](../228-pair-reportability/prompt.txt)

在仓库根目录执行下列命令可只读重建全部输入、从原始回执重算 228 裁决，并核验人工逐项复核绑定的回执和 GT 哈希及最终计数。

```sh
uv run --offline python experiments/239-holder-policy-taint/run.py verify
uv run --offline python experiments/239-holder-policy-taint/score.py
```
