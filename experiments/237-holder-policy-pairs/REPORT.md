# 237 · 同一记录的持有人策略能否找回两个开发 GT

**两个根因均进入静态候选。** registry_version 249 的 Ethena M-01 和 LensHandles M-08 共 30 个可写入口。冻结的 V1 在两案均为 0 对。扩展后产生 8 对，按同一 A、策略和持有人合并成 3 项待审，找回预定的全部 3 个入口及其直接参照。样本是事先选定的开发正例，未测全库 precision、留出项目召回或 Taint 裁决。[逐项评分](results/scores.json) · [原始候选](results/candidates.json)

| 项目 | 可写入口 | A（V1 ∪ 新分支） | 有参照的新 A | 自动检索出的所有 B | 有向对 | 待审项 |
|---|---:|---:|---|---|---:|---:|
| Ethena M-01 | 20 | 2 | withdraw、redeem | 两个 A 各对应 transfer、transferFrom | 4 | 2 |
| LensHandles M-08 | 10 | 4 | approve | burn、transferFrom、safeTransferFrom 的两个重载 | 4 | 1 |

## 逐案复核

**Ethena。** 两个 A 最终扣减份额持有人的余额。在代办提款路径，allowance 允许 caller 代办，同一完全限制角色的检查作用于 caller 和 receiver。销毁 hook 还会查询固定的零地址，原始输出保留了这条检查。三者都可能与被扣份额的 owner 不同。两条 B 的正常转出都扣减同一余额账本，且要求转入地址非零，hook 因此在扣款方持有该角色时拒绝。transfer 的扣款方直接来自 caller，transferFrom 的 from 清楚地区分了代办人和持有人。两条 B 均支持同一条义务。在向 receiver 支付底层资产的普通提款上，已核验固定版确实给 _owner 加上了同一角色检查。管理员处置限制余额的分支要求 from 具有该角色，政策方向相反。[提款](../../datasets/test_cases/ethena-m1/buggy/StakedUSDe.sol#L3479) · [份额扣减及资产付款](../../datasets/test_cases/ethena-m1/buggy/StakedUSDe.sol#L3072) · [普通转出 hook](../../datasets/test_cases/ethena-m1/buggy/StakedUSDe.sol#L3493) · [登记修复](../../datasets/test_cases/ethena-m1/fixed/StakedUSDe.sol#L233)

**LensHandles。** approve 给非零地址授予单枚 token 的权限，Guardian 查 caller。父类允许已批准的 operator 代办，故 caller 可以与 ownerOf(tokenId) 分离。transferFrom 及两个 safeTransferFrom 重载都通向同一转移实现，先绑定 from 与该 token 的所有人，再对 from 查 Guardian，并清掉同一 token 的授权槽。burn 直接按 tokenId 读取所有人，在销毁时查其 Guardian 并清掉授权槽。四个入口提供同一持有人政策的证据，三个转移入口共享一个实际写入位置。按 GT 所述的保护目标，B 的政策适用于 A 的新增授权。撤销已有授权有明确例外。源码能证明受检主体的差异，策略对 operator 授新的适用性还采用了 GT 的业务解释。Lens 本轮的补查对照是合成变体。[授权](../../datasets/test_cases/lens-m8/buggy/LensHandles.sol#L3087) · [绑定与清槽](../../datasets/test_cases/lens-m8/buggy/LensHandles.sol#L2812) · [销毁](../../datasets/test_cases/lens-m8/buggy/LensHandles.sol#L2773) · [Guardian](../../datasets/test_cases/lens-m8/buggy/LensHandles.sol#L3214) · [政策依据](../../datasets/test_cases/lens-m8/description/assets/evaluation-reference.json)

## 源码筛选与对照

第一步从源码运行 236 的两个 A 选取分支。在扩展分支的实际写入上绑定记录声明、键及持有人，检查代办、授新等分支条件，并排除可识别的“持有人必在受检者中”的情况。将所有入口、V1 seeds 和新分支的义务保存后，第二步才枚举 B。要求独立公开入口、同一运行合约、同一记录声明、同一策略声明与非主体实参、同一允许或拒绝方向。余额以被扣账户对应，单枚授权以 token 键及相应权属读取对应。可用直接查询或路径上必须成立的身份等式绑定受检主体。一个 B 只有在对应写入位置、操作及键的所有保留路径上都有该检查才作为参照。V1 仍用原配对器，两个分支按有向源码位置取并集。[第一步清单](results/seeds.json) · [配对器](pairs.cjs) · [两阶段入口](run.py)

| 对照 | 实际结果 |
|---|---|
| Ethena 登记修复版补查 owner | 新分支 0 个 A |
| Ethena 合成入口限定 owner 必为 caller 或 receiver | 新分支 0 个 A |
| Lens 合成入口仅允许撤销，或授新时也检查持有人 | 两个变体各 0 个新 A |
| Ethena 仅把 B 的 from 检查换成另一个角色 | 两个 A 保留，0 对 |
| Lens 仅把 B 的 Guardian 查询从 from 改为 to | approve 保留，0 对 |
| Lens 仅把转移入口核实的权属键换成另一 token | 3 个转移 B 消失，独立读取原 token 所有人的 burn 仍保留 |

这些对照分别改变 A 的业务范围、B 的策略、受检主体和对象绑定。记录中的参考程序集与业务分支冻结后才对照 GT。评分按业务参与者比较，保留 Ethena 的额外零地址检查供复核。第一轮调试中，把该常量与入口角色混计曾导致评分器漏记两个正确的配对，逐项复核后订正了评分口径。[对照结果](results/controls.json) · [评分及复跑入口](run.py)

## 适用范围与复核

实现目前识别可解析的余额扣减和单枚 token 授权写入，沿继承、内部调用和 hook 绑定声明。代办识别复用 236 的 allowance/operator 证据。等式、非零条件和布尔分支支持这些实现的局部推理。遇到未支持的循环或路径界限时不采纳该入口，复杂自定义账本、不可解析的外部行为和一般路径可满足性均超出本次验证。原有项目清单及 V1 版本沿用。[规则](../../misc/planning/pair-holder-policy.md) · [冻结清单](manifest.json)

从仓库根目录运行下列命令会在临时目录从登记源码重算，并逐字节核对 seeds、候选、七个对照与评分。传入 --out 和新的目录可另存重建结果。单独使用 --select-a 从标准输入读取中性源码单元，--find-b 读取同一输入与指定的冻结 A 文件；两步校验源码身份。

```sh
uv run --offline python experiments/237-holder-policy-pairs/run.py
```
