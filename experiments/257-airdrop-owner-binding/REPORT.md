# 实验 257 · #130 补入所有权绑定后重跑

**Airdrop.allowDaoFund() 在单边主实验中仍为候选，直接命中 0/1。** 同版 Detector 已识别持权者为 NFT；它没有给出任何可行的替代调用，也没有证明替代调用不可能。实验 255 的另两案未重跑。[完整回执](results.json)

| 输入 | 权限证据 | 对目标操作的裁决 |
|---|---|---|
| 去除绑定 | owner 未知，caller 与 owner 相等的配置可满足 | 候选，与实验 255 的本案完整输出相同 |
| 仅 Airdrop.Ownable._owner → NFT，正式登记 | 识别 registered 角色，原先的账户持权假设消失；相邻转发的接收方仍仅有类型信息 | 候选 |
| 额外提供 NFT.airdropContract → Airdrop，仅内存诊断 | 相邻转发的接收实例亦对齐 | 候选 |

## 登记与隔离

registry_version 253 新增本案唯一一条 v1 绑定，来源是审计版本 deploy-all 脚本第 51 行及 Ownable 的底层赋值。它描述这项部署配置成功生效后的状态。第二条诊断边来自同一脚本第 47 行和 NFT setter，仅用于区分证明障碍。[正式登记](../../datasets/test_cases/traitforge-m8/description/assets/instance-bindings.json) · [部署脚本](../../datasets/test_cases/traitforge-m8/description/assets/evaluation-reference/r2/deployTasks.audit.ts#L47) · [setter](../../datasets/test_cases/traitforge-m8/buggy/NukeFund.sol#L4427)

三次分析均重新运行冻结的实验 255 检测器，单独进程只收到同一份 buggy Solidity、匿名实例和相应关系边。未传入 GT、修复、部署脚本、目标函数或案例名。对照回执与实验 255 完全一致；每组都产生三条未过滤的候选，直接报警数均为零。此案为开发样本。[输入清单与哈希](manifest.json) · [运行入口](run.py)

## 剩余证明义务

- 在可见源码中找到 NFT 转发 startAirdrop、addUserAmount、subUserAmount，没有匹配 allowDaoFund 的其他选择器调用点，未识别出通用转发器，未找到 daoAllowed 的其他显式写者。以上均是扫描结果。
- 当前版本没有为 started 为真且 daoAllowed 为假的业务阶段生成入口见证。
- 唯一效果的证明器要求函数体只有一条布尔赋值。allowDaoFund 在赋值前有两个 require，因此虽然简单枚举没有发现其他写者，它也不给出唯一效果证明。
- 完整转发证明器遇到持权合约有继承就退出。TraitForgeNft 使用了继承，因此无法签发覆盖其公开入口的无转发证明。这是分析器的范围限制。
- 正式单边输入另有相邻转发接收实例未绑定的问题。内存双边对照只消除此项。其余三项在对照回执中仍保留。[证明条件](../254-call-identity-reachability/detector.py#L369)

从本目录运行以下命令只读复算三个输入并核对原始输出。加 --write 会重建本实验回执。

    uv run --offline python run.py
    shasum -a 256 -c SHA256SUMS
