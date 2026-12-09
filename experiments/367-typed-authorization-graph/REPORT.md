# 两类节点、七种边的正式构图与求解

本轮把授权–操作图规范接入 C1、C2、E1、E2、E3。普通扫描从 Solidity 编译结果和语义回执中提取事实，把同一调用展开、同一路径上的决定和依据放进一张图。Z3 对每条决定分别求解。A1、A2、A3、B2、B3、D1 继续按各自的候选和终审流程运行。[设计规范](../../Scanner/AUTHORIZATION-GRAPH.md) · [当前形式化规则](../../Scanner/AUTHORIZATION-RULES.md#统一图规则)

## 实际迁移

| 环节 | 进入正式 Scanner 的实现 |
|---|---|
| 确定决定 | 每条 D 指向具体操作、资源和决定位，并在旁表保留 caller 如何触发效果或改变所选值的源码证据。参与提问的账户写入采用对应方向的肯定回执。 |
| 记录事实 | 图分别记录流转、持有、签发、参与角色及对象关联。可定性的资产流转也能出现在没有 D 的路径上。源码识别的资源有各自实例与键，两个账本的同一地址可以对应不同的对象。 |
| 核验依据 | B 引用事实边。签名指令须绑定签发人、资源持有人以及实际签入的角色。用付款覆盖增记，须把已付的本金、实际收款方与本次响应连起来。用账内转记覆盖收方选择，余额单元须属于相应账本。 |
| 求解及读图 | 同一 B 的必要守卫取 AND，可替代的 B 取 OR。若能找到一组成功路径取值使一项 D 缺少依据，就对这项 D 报警。路径图独立于项目名、源码和家族名，报告旁表保留位置和取证信息。 |

原来每项决定各带一份匿名图，依据按局部义务编号匹配。dev23 的正常入口只接受新图。普通运行默认启用语义前端，纯静态运行记录未定性的写入。旧实验按其快照和预算独立回放。[图格式和连接约束](../../Scanner/scanner/authorization/relations.py) · [求解](../../Scanner/scanner/authorization/rule.py) · [路径合并与源码索引](../../Scanner/scanner/authorization/paths.py)

## 同源码、同回执的配对结果

使用 registry_version 412、修订 2，重编实验 366 的七份完整生产配置。九个入口在运行结束后按宿主、源码、函数签名及位置匹配。dev22 与 dev23 的 **17 项决定和 9 条报警逐项相同**，可行性、Decider 首问和原有入口局限也相同。普通入口与显式开启语义前端的七份图输出逐份相同，新增模型请求为零。[固定输入及来源指纹](manifest.json) · [逐项计数](results.json)

| 入口 | 决定 | 报警 | 实际求解 |
|---|---:|---:|---|
| TalosStrategyStaked `transferFrom` | 3 | 0 | L97 的额度消费有依据。L99 从谁扣账、L104 把余额记给谁，是同一路径上的两项 D。绑定到来源账户和 caller 的额度检查可以分别覆盖它们。 |
| Stader `depositFor` | 1 | 0 | U 付款给 S，记录本次本金用于 L41 的增记，U 因此可以选择受益人。 |
| HERMES `mint` | 2 | 0 | 管理员身份绑定到合约发行权限，再绑定到本次效果。 |
| P404NFT 四参数 `safeTransferFrom` | 4 | 2 | L255、L261 的余额写入仍被同一 NFT 的转移授权覆盖。L97 枚举写入、另一条路径上的 L163 发行仍报。入口保留原有 IR 提取上限。 |
| Backd `userCheckpoint` | 1 | 1 | caller 能指定 L95 的入账用户，已有证据无法推出该选择的授权。 |
| Reward `setReward` 两份源码 | 2 | 2 | 两份代码的入账决定都报出，对应 #31 的同一根因。 |
| Stax `migrateStake` | 2 | 2 | L131 保留 #72 的原根因，另有一条收益结算报警。 |
| Vader `lockUnits` | 2 | 2 | 来源人可以处分自己的权益。任由 U 指定第三方来源时，这个本人依据无法覆盖所有成功取值，#133 的扣账和收方选择均报警。 |

三个已知 GT 根因共对应五条报警。将七份配置的全部 1,213 个入口按每个 Detector 的 `risk_decisions` 加总，dev22 为 **252**，dev23 为 **269**。逐项比对后，原 252 条报警均保留，新增 17 条的 D 在旧版已存在。其中 E2 有 11 条、E3 有 4 条、C1 有 2 条。17 条均失去了旧的 `role check`，其中 11 条仍有 `payment origin`，但无法覆盖所有成功取值。这 17 条尚未逐根因裁决。七份配置都有部分语义问题缺少缓存回执。[逐配置统计与回执状态](results.json) · [原报警、现报警及依据差异](alarms.json.gz) · [上一版的根因定位](../366-scoped-transfer-checks/REPORT.md)

## 独立项目与语义反例

从已登记的项目范围另取 DODO 与 ALP，以 `--static-only` 运行各自的部署配置。DODO 两份配置各导出 19 张路径图，ALP 三份配置分别导出 83、0、0 张。冻结后将全部 121 张图去掉文件名、源码和 Detector 标签重新求解，逐决定结果一致。真实输出中七种边均有出现。这里按配置计数，DODO 的重复范围也分别计入。ALP 多编译器配置各有源码诊断，两个零图配置只说明该配置没有导出决定或流转路径。两个项目用于检查构图与重放，本轮未给它们的新报警裁定 TP 或 FP。[部署清单](manifest.json) · [冻结图](holdout.json.gz)

定向测试还检查了签名人缺少本次资源的处分权、签入 spender 却未签入收方、付款到了其他收款人、付款绑定到其他操作、账本不一致、只有部分分支具备授权等情形。单项有效证据只能覆盖其适用的决定。测试也验证旧格式以及证据循环引用会被拒绝。[图规则反例](../../Scanner/tests/test_authorization_graph.py) · [从 Solidity 验签到额度写入](../../Scanner/tests/test_operation_principals.py)

## 复核

同一版实现通过 Scanner 的 86 项测试和 48 项子测试，仓库默认测试通过 389 项和 35 项子测试。[验收记录](checkpoint.json)

从仓库根运行 `uv run --offline python experiments/367-typed-authorization-graph/verify.py`，可校验 Scanner 快照、输入图和九个入口的决定映射，并用快照中的求解器重放两个额外项目。依赖本地 `z3`。

用 `uv run --offline python experiments/367-typed-authorization-graph/run.py /tmp/scanner-367-rerun` 可从登记的源码指纹、编译器和冻结回执重建七份项目的普通扫描。两个额外项目通过 `misc/dataset-workbench/project_inputs.py scan` 的已登记项目入口运行，参数为 `--detectors C1,C2,E1,E2,E3 --static-only`。每次复跑使用独立输出目录。[源码面板](panel.json.gz) · [实现快照](scanner.tar.gz)
