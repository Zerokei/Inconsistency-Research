# 公开子步骤绕过父流程的授权约束 · v1

2026-11-18 冻结。适用于同一 Solidity 合约声明内的公开父子调用。

**漏洞定义。** 公开父入口 `P` 在调用公开子步骤 `S` 时，为一项具体效果建立了必要的授权约束。如果在可达状态中，主体能够独立调用 `S`，缺少相应授权或等效凭据仍能成功造成该效果，就符合此模式。

## Detector 的候选规则

满足以下两个条件，即选中子函数 `S`。

1. `P` 和 `S` 是同一合约声明中两个不同的、有实现的运行期函数。两者都是 `public` 或 `external`，且按编译器声明均为非只读函数，即排除 `view`、`pure` 和旧版的 `constant`。
2. 从 `P` 出发，沿同一声明内的具名调用、显式 `this` 调用或 modifier 可以到达 `S`。中间允许经过内部辅助函数。对选入的基类也逐个声明应用同一规则。

每个 `S` 生成一个候选，汇集能抵达它的父入口、相应调用路径与源码位置。带权限检查的 `S` 同样入选。Detector 只使用声明和调用关系，全部候选交给 Taint。[结构计数口径](../../experiments/67-public-substep-frequency/REPORT.md)

## Taint 的判断依据

沿「经 `P` 调用 `S`」和「独立调用 `S`」比较同一项具体效果。先说明该效果影响谁的什么权益或状态，再指出父路径如何为这次操作取得授权。依据可以是显式身份检查，也可以来自父路径对操作对象、金额或业务步骤的绑定。最后核查直接调用能否成功，以及主体是否已获得其他有效授权。父入口多一项限制，只有在这项限制保护了该效果、且直接调用可越过所需授权时，才支持越权判断。

例如 Reaper Farm 的 `redeemAll → redeem` 和 `depositAll → deposit` 都入选。赎回流程把份额所有者固定为调用者，直接赎回他人份额时却缺少相应核验。存款流程允许为别人存款，直接调用仍从付款人自己的账户扣款，属于这项模式的合法对照。[赎回源码](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L2447) · [存款源码](../../datasets/test_cases/dc-fantom-0xcda5dea176f2df95082f4dadb96255bdb2bc7c7d-01-report/buggy/MainContractFlattened.sol#L2265)

## 冻结时的证据

- **候选工作量。** registry 203 的 83 个入样项目，在选定的目标合约及其基类中共得到 68 个子函数，平均每个项目 0.82 个，第 95 百分位为 4 个，样本最大值为 8 个。[实验 67](../../experiments/67-public-substep-frequency/REPORT.md)
- **GT 适用范围。** 120 个在研机制中，已有 8 个可由这项模式直接解释。冻结候选带出其中 7 个的父子证据。第 8 个是 Spartan 124，相关函数位于同文件中未入样的 `SynthVault` 合约声明。Malt 103 另需后续解除质押路径的证据，列为条件项。Taint 的端到端检出效果尚待验证。[实验 68 逐案复核](../../experiments/68-public-substep-gt-scope/REPORT.md)

<a id="yield-172"></a>

## v1 范围外 · 172 Yield M-07（跨合约）

父入口 `Wand.addAsset` 有 `auth`，通过 `joinFactory.createJoin(asset)` 创建规范 Join，再配置权限并登记。子入口 `JoinFactory.createJoin` 对外开放，直接调用也能占用同一工厂和资产对应的创建地址。两条路径上的工厂调用者分别是 Wand 和外部直接调用者，初始 ROOT 授予该调用者。受保护的子步骤是规范实例创建；直接调用无需完成整个资产登记流程。[父入口](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L3559) · [子入口](../../datasets/test_cases/yield-m7/buggy/JoinFactory.sol#L2125)

实验 67 将 172 单列在首次配置组，Yield 也未进入其 83 项目主样本。即使纳入源码，v1 的同声明规则也无法连接 Wand 与 JoinFactory。实验 86 的源码索引有 `JoinFactory.createJoin`，但其 68 个公开子步骤任务中没有 Yield 入口，Taint 未对本项作出裁决。实验 86 的 6/8 是原冻结目标的 E2E 结果。172 单列待归类，评估 v1 漏报时排除本项。[实验 67 选材与计数](../../experiments/67-public-substep-frequency/results.json) · [实验 86 任务清单](../../experiments/86-full-detector-e2e/inventory.json) · [分家族结果](../../experiments/86-full-detector-e2e/REPORT.md)
