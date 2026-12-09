# 两个多文件目标的⑥-B 端到端回测

实验 193 用修复后的 AST 走完⑥-B 的正常分流。两项登记的初始化问题均在静态筛选时漏掉。两个目标共计 0 TP、0 Other_TP、0 FP、2 FN、0 待裁决。定向召回率为 0/2，零报警下 Precision 无定义。评测沿用 registry_version 237，仅覆盖实验 192 修复的两份主合约，未重跑其他源码。[逐入口评分](scores.json) · [范围与预算](manifest.json)

| 登记目标 | 静态候选 | owner 证明排除 | SMT | Decider | Taint | 最终报警 |
|---|---:|---:|---:|---:|---:|---:|
| #15 · GymVaultsBank.initialize | 4 | 3 | 1 | 1 | 0 | 0 |
| TIME · TokenERC20.initialize（AC-INIT-TOKEN-ADMIN-01） | 0 | 0 | 0 | 0 | 0 | 0 |

**GymVaultsBank。** 候选均为 setter。对 `setMLMAddress`、`setWBNBAddress`、`setSinglePool`，规则从首个修饰器解析到 OpenZeppelin 的 owner 校验并排除。`setFarmingAddress` 的修饰器顺序为 `nonReentrant onlyOwner`。191 的静态 owner 证明只检查首个修饰器，因此该入口继续进入 SMT。证明器在重入保护的常量读取处返回 `unknown`，经真实 Decider 请求得到 `compliant`，终审队列为空。[静态候选](inventory.json) · [owner 证明](owner-proofs.json) · [SMT 输出](proofs.json) · [Decider 回执](receipts/51c9c7fef26c566af1d439522f9476d3d79dd5bd96b4b855d022ce5e0f8c35ec.json)

登记的 `initialize` 把参数 `_gym` 放进新构造的 `RewardPoolInfo.rewardToken`，再整体赋给存储字段。190 的结构体整体写入规则要求右值本身可追溯到调用者或入口参数，对结构体构造表达式不逐成员映射参数，因而没有为这笔初始化生成写入关系。[初始化赋值](../../datasets/test_cases/dc-bsc-0x0288fba0bf19072d30490a0f3c81cd9b0634258a-01-report/buggy/GymVaultsBank.sol#L114) · [结构体写入规则](../190-business-config-transfers/detector.cjs#L163)

**TIME。** `initialize` 直接写入销售和平台费收款人。付款时合约将收款人作为第三个参数交给内部库 `CurrencyTransferLib.transferCurrency`。190 的付款规则能识别原生币、ERC-20 和已识别的 `safeTransfer` 包装；它没有把该库调用的第三个实参识别为收款人。这条读写关系没有形成候选。[收款人写入](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/buggy/TokenERC20.sol#L94) · [付款调用](../../datasets/test_cases/dc-eth-0xc82bbe41f2cf04e3a8efa18f7032bdd7f6d98a81-01-report/buggy/TokenERC20.sol#L219) · [付款规则](../190-business-config-transfers/payment-uses.cjs#L75)

## 复核方式

静态扫描直接使用 192 的编译单元和 190 的分析入口。分流阶段按同次编译的声明 ID 解析导入，保留主文件行号，给依赖文件分配互不重叠的审阅行号。映射逐文件绑定源码哈希。模型输入只含编译器事实、读写关系、源码片段、证明结果和原问题，登记参考仅用于评分。历史 191 的全库评分对应原始单文件输入，本次单列记录两例结果。[行号映射](projects.json) · [预筛请求](requests.json.gz) · [终审队列](taint/requests.json)

在仓库根目录执行以下只读检查，可重建候选和模型请求、验证原始预筛回执、核对终审队列及复算计分。

```sh
uv run --offline python experiments/193-repaired-project-e2e/run.py verify-front
uv run --offline python experiments/193-repaired-project-e2e/run.py check-decisions
uv run --offline python experiments/193-repaired-project-e2e/run.py verify
uv run --offline python experiments/193-repaired-project-e2e/score.py
```
