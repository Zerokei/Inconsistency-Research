# 调用身份不可达的静态取证与 Taint 终审

在相同的三个开发输入上，加入 Taint 后命中 **3/3 个预设根因、4/4 个目标操作**。同一源码与绑定下，纯静态终审为 2/3 个根因、2/4 个操作。新增的是 #170 关闭已部署市场与调整该市场供应上限，二者归于同一根因。八份请求各取得一次有效模型回执，7 项 confirmed，1 项 unresolved。[逐项回答](results.json) · [计分与回执哈希](scores.json)

| 开发案例 | 目标业务操作 | 原静态终审 | Taint 终审 | 判断范围 |
| --- | --- | --- | --- | --- |
| #128 TraitForge H-06 | NFT 换代时调用熵生成器初始化 | 直接报 | confirmed | 给定达到换代阈值的正常阶段，NFT 发出的必经回调被熵生成器的身份检查拒绝，换代写入随调用回滚 |
| #130 TraitForge M-08 | 空投开始后开启 DAO 收款 | 直接报 | confirmed | Airdrop 的 owner 绑定为 NFT，NFT 能启动空投，运行期没有向 Airdrop 发出开启指令的路径。模型列明了到达已开始阶段的接收方及代币前提 |
| #170 Wildcat H-03 | 关闭市场 | 候选 | confirmed | 调整 APR 和储备率都不能把同一市场的 `isClosed` 写为真。无未付提款且资产查询正常时，合法身份存在可以完成关闭的状态 |
| #170 Wildcat H-03 | 调整已部署市场的供应上限 | 候选 | confirmed | 部署时的初始化不能替代运行期 setter。给定市场允许的新上限与正常资产查询，合法身份可完成该写入 |

## 检测分工

沿用实验 222 的逐入口交接办法，所有静态候选进入 Taint。静态层提供调用者、绑定、鉴权位置、写者、控制流、已解析和未解析的调用，以及可用的阶段见证。Taint 查看同一输入的完整编号源码，分别核对身份条件、业务阶段、所有替代路径、持久化业务效果。每项记录源码依据、反证或缺证。四项均成立才确认，具体反证可以推翻候选，其余情况保留未决。程序核对请求哈希、请求与操作的对应关系、引用行是否在输入内、逐项判断与总裁决是否一致。模型对源码的理解仍需评估。[交接实现](run.py) · [提示全文](prompt.txt) · [项目先例](../222-debit-taint-handoff/REPORT.md)

实验固定 registry_version 254。两个 TraitForge 输入沿用实验 258 的源码与各自绑定，Wildcat 沿用实验 261 带 27 份导入的源码及市场绑定，逐包与静态运行的输入哈希对齐。冻结的预设目标、GT、修复、旧终审裁决均保留在评测端。使用 gpt-6-luna High，无工具，输出预算 20,000 token，每条静态记录一次请求，最多 8 份不同请求。这次比较评估的是新增的 Taint 环节，未单独改变同一模型的提示做消融。[清单](manifest.json) · [冻结请求指纹](requests.json)

## #170 的裁决依据

两份独立回执均在给定 Market.controller 指向部署它的 Controller 的条件下，识别了 `onlyController` 的条件回滚。Controller 的已知市场调用不发送两个目标选择器。静态遍历剩下的一处汇编 CALL 位于资产处理库，Taint 结合源码认定其 calldata 指定了 ERC20 的 `transferFrom`。两份回执分别核对了关闭标志及供应上限如何经 `_writeState` 持久化，并说明能够修改其他参数的管理入口为何不能实现同一操作。成功阶段的前提保存在各自的 `assumptions`。这些是模型给出的源码判断。原静态规则的可验证证明能力没有在本实验中扩大。[原静态缺口](../261-wildcat-controller-closure/REPORT.md) · [身份检查](../../datasets/test_cases/wildcat-h3/buggy/WildcatMarketConfig.sol#L2260) · [状态写回](../../datasets/test_cases/wildcat-h3/buggy/WildcatMarketConfig.sol#L2572)

## 目标以外的四项回答

- #128 的输入还确认了 `Airdrop.allowDaoFund`。同项目的 #130 已登记这个问题，两份回执只对应一个已知根因。[#130 评估说明](../../datasets/test_cases/traitforge-m8/description/assets/evaluation-reference.json)
- 两个 TraitForge 输入都确认了 `Airdrop.setTraitToken`。部署脚本第 50 行先配置 token，第 51 行才把所有权交给 NFT。冻结输入包含源码和绑定，模型未看到这两笔配置的时序。交权后无法再修改 token 有源码依据，交权后仍需修改 token 的业务需求缺少独立证据。两次判定对应同一个待核报警，不能计为新 TP。也不据此断言项目有意永久冻结 token。[部署脚本](../../datasets/test_cases/traitforge-h6/description/assets/deployment/deployTasks.ts#L50)
- #130 输入的 `EntropyGenerator.setAllowedCaller` 为 unresolved。Taint 保留了 owner 为可直接调用的账户这一可能性，本输入只绑定 Airdrop.owner。缺口具体落在替代路径一项，其余三项有支持证据。[各项判断](results.json)

本开发集只有已知根因，包含同项目的两个输入。留出项目召回、全库误报和 Precision 未测。Scanner 的本地研发进度已登记；本轮结果属于开发样本评测。

## 离线复核与重建

下列命令从冻结来源重建请求、核对模型回执并复算覆盖，不发起网络请求。首次实验用 `run.py freeze` 写入请求指纹，用 `run.py submit` 调用共用传输器取得回执。原始回执与最终结论以哈希绑定。

```sh
uv run --offline python experiments/263-call-identity-taint/run.py verify
uv run --offline python experiments/263-call-identity-taint/score.py
uv run --offline pytest -q experiments/263-call-identity-taint/test_handoff.py
(cd experiments/263-call-identity-taint && shasum -a 256 -c SHA256SUMS)
```
