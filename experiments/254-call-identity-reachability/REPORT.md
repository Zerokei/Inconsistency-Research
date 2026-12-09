# 实验 254 · 从源码寻找调用身份不可达的业务操作

**三个开发案例均自动生成了目标候选，四个目标操作中直接报告 0 个。** #128 的局部身份冲突已证明；#130 的独立输入缺少 owner 绑定；#170 找到两条缺转发候选及角色来源，但尚未封闭所有可执行路径。

| 独立输入 | 全部候选记录 | 与该案登记问题对齐 | 直接报 |
|---|---:|---|---:|
| #128 | 3 | TraitForgeNft._incrementGeneration → EntropyGenerator.initializeAlphaIndices | 0 |
| #130 | 3 | Airdrop.allowDaoFund | 0 |
| #170 | 2 | WildcatMarket.closeMarket、继承的 setMaxTotalSupply | 0 |

这些是位置和操作能够对齐的静态候选。若仅计直接报警，三个指定根因均未直接命中；候选阶段定位 3/3。八条记录中另外四条分别为 #128 包的 Airdrop.allowDaoFund、Airdrop.setTraitToken 和 #130 包的 Airdrop.setTraitToken、EntropyGenerator.setAllowedCaller。前者含同项目另案的操作；额外候选未计作新发现或误报。#11 不在样本内。[未按目标过滤的回执](results.json)

## 输入和规则

准备进程通过 registry_version 252 的冻结清单校验每个源码文件与本案已有的 v1 绑定。分析子进程仅接收匿名源码数组及投影后的实例图。无文件名、case ID、报告、GT、修复、部署脚本或指定目标函数。相同字节在本包内去重。三个案例参与过规则设计，本次验证输入隔离、自动发现和推理边界。未访问链、网络或模型。[清单](manifest.json) · [输入准备与复跑](run.py)

本版按 solc AST 枚举可变外部入口的写入点及其基于身份相等的 modifier，展开简单 getter 和内部鉴权 helper。开始枚举时不指定变量名、接口或操作名。两类候选来自以下证据：

- 在固定接收实例上，已知调用帧的实际 sender 与所需角色不同。结合上游写入、同字段的其他写入者及独立的入口前缀复核，判断能否进一步报告业务操作不可达。SMT 核验的是 guard 位置的身份相容性。
- 对具备同一权限条件的一组方法，某个合约可向其中的相邻方法转发，但源码中找不到受保护写方法的相应转发。登记的 role 边、构造时从部署方取得角色字段、只根据相邻转发猜测身份分别记载。扫描继承、内部及可解析库方法、同选择器调用、通用 CALL、动态调用和汇编，另列同字段的其他写入点。部分条目只能定位到内存结构体字段变更，没有证明它是唯一的持久化途径。

直接判定目前只覆盖较小的可验证代码子集，包括经具体前缀见证的唯一公开状态转换，以及绑定完整、写入和角色合约都可穷尽的简单转换。泛型执行器能证明任意目标与 calldata 可转发时排除；受限制的动态调用保留待证。对缺失的依赖保留语义未知。只用已提供的文件，不用替代库模拟缺失实现。[分析器](detector.py)

## 逐案

**#128。** 无需读取换代注释，分析器从运行期的 currentGeneration 递增、随后对已绑定 EntropyGenerator 的直接调用，以及 modifier 中的身份相等检查生成候选。实际调用帧 sender 为 NFT，owner 绑定到另一个部署账户，局部公式依次得到 sat、unsat。没有找到另一个显式写 currentGeneration 的运行期函数；其他字段确实另有写入者。三个公开入口的条件路径均追到该 guard。forge 的具体前缀卡在 IEntityForging 类型，两个 mint 入口卡在带参数 modifier，保留后续结构条件。最小版也未证明所有等效状态变化及公开入口的业务前提，因此没有把局部证明升级为完整报警。[唯一显式递增和调用](../../datasets/test_cases/traitforge-h6/buggy/EntropyGenerator.sol#L4682) · [guard](../../datasets/test_cases/traitforge-h6/buggy/EntropyGenerator.sol#L83)

**#130。** 从唯一显式写 daoAllowed 的 allowDaoFund、onlyOwner 和 NFT 对同权限方法的调用生成候选。能找到 NFT 转发 startAirdrop，未找到向 allowDaoFund 的同名或同选择器转发。该案独立输入没有实例绑定，单凭接口调用无法得知 Airdrop.owner() 是 NFT。另一个独立输入 #128 含字节完全相同的源码，图中确有 Airdrop 的 owner → NFT；它也自动生成了 allowDaoFund 候选，但没有绑定 NFT 的 airdropContract 接收字段，也没有证明 started 等业务条件和所有等效状态变化。对照中撤去 #128 全部绑定，整个回执与 #130 相同。两个案例未借用彼此的配置。[操作](../../datasets/test_cases/traitforge-m8/buggy/NukeFund.sol#L2636) · [实际转发](../../datasets/test_cases/traitforge-m8/buggy/NukeFund.sol#L4433) · [仅属 #128 的图](../../datasets/test_cases/traitforge-h6/description/assets/instance-bindings.json)

**#170。** 从两个 onlyController 操作的 state.isClosed、state.maxTotalSupply 写入出发，分析器自动连接 Market 构造时向 msg.sender 取参数、从返回结构赋值 controller、具体 Controller 对该结构字段写 address(this) 三处源码。它找到 Controller 向市场转发利率、准备金率、账户资格等方法，未找到上述两个业务方法的转发。Controller 单元仅完成语法解析，部分文件虽在展平 Market 中有对应声明，实际使用的 EnumerableSet、LibStoredInitCode 等实现缺失。语法层可找普通转发，但不能据此认证运行期辅助代码均无其他调用能力；目标一侧的内存结构写回与汇编也超出本版完整证明能力。对照临时加入关闭市场的显式转发后，只剩供应上限候选。[角色来源](../../datasets/test_cases/wildcat-h3/buggy/src/WildcatMarketController.sol#L238) · [供应上限](../../datasets/test_cases/wildcat-h3/buggy/WildcatMarketConfig.sol#L2805) · [关闭市场](../../datasets/test_cases/wildcat-h3/buggy/WildcatMarketConfig.sol#L3290)

## 对照和复核

小型合约中，两种简单不可达机制各产生一个直接报告。已有显式转发、继承转发、已绑定角色的公开通用转发都消除缺转发结论。受限的动态调用和另一处状态写入使结果保留候选。把真实 #128 的 owner 改绑成 NFT 后，换代回调身份冲突消失。对照只变换内存中的输入。[对照代码](controls.py) · [对照结果](controls.json)

从本目录运行以下命令，复算所有匿名输入及对照，并与保存结果比较；加 --write 才重建结果。依赖本地 Python、Node、实验 73 的 solc 包、实验 241/244 的前缀解释与结构遍历，以及 z3。完整业务路径的全程序验证、留出集效果及全库误报均未测。

```sh
uv run --offline python run.py
uv run --offline python controls.py
```
