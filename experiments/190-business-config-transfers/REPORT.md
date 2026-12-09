# ⑥-B 转账规则的五例定向回归

在 registry_version 237 的五份指定开发样本上，189 使用的静态前端产生 0 个候选。190 产生 9 个候选，其中 6 个问题入口匹配全部 5 项 GT。另 3 个入口均带调用者权限检查。全程使用本地 solc 编译归档生产源码，模型调用 0。[冻结清单](manifest.json) · [逐入口结果](results.json)

| GT | 同一字段上的付款证据 | 189 匹配入口 | 190 匹配入口 |
|---|---|---:|---:|
| #59 EtherCartel | `ceoAddress` 接收两处原生币手续费 | 0 | 1 |
| #61 Cryptbond | `owner` 既是原生币收款人，又是 ERC-20 转账的收款参数。两个入口写入同一字段 | 0 | 2 |
| #73 XBORNID | `owner` 在原生币和 ERC-20 提款中都作为收款人 | 0 | 1 |
| #74 LinearVesting | `token` 是经 SafeERC20 转账的结算资产 | 0 | 1 |
| #111 NewIntelTechMedia | `owner` 在原生币和 ERC-20 提款中都作为收款人 | 0 | 1 |

五例均复得 182 已覆盖的登记根因。在 Cryptbond、XBORNID 和 NewIntelTechMedia 中，190 还各选出一个 `transferOwnership`，均保留 `caller_gate_review` 标记。候选按生产实例和入口去重，问题入口须同时匹配冻结源码哈希、声明、写入位置、字段、读取位置及付款用途。本次未给候选做 Decider 或 Taint 终审，全库误报、端到端召回及独立项目效果待测。[历史裁决](../183-business-config-corpus/adjudications.json) · [本轮开发参考](reference.json)

## 规则

190 在 185 的通用外调与整体写入规则上增加三种使用证据。原生币 `send` 和 `transfer` 按 solc 内建函数类型取收款人。ERC-20 转账从 ABI 声明和接收者类型核对 `transfer(address,uint256) returns (bool)` 与 `balanceOf(address) returns (uint256)`，分别记录资产与收款人。具名实参按声明配对。这些接口特征用于筛选，具体代币行为留待后续审阅。[规则实现](payment-uses.cjs)

对库扩展和显式库调用，按 solc 实际绑定的声明识别直接转发同一资产、收款人与金额的单语句包装，或核对已审阅的 OpenZeppelin 4.9 系列四个转发函数。后者按函数声明的代码标记做哈希，跟随每一跳的声明 ID，允许空白、注释和无关函数变化。其他包装实现及非标准代币接口的覆盖仍有限。

合成对照覆盖同名空函数、相同转账签名但缺少代币接口特征、重定向收款人或底层目标，以及带权限门槛和调用者自有映射的正常配置。另将相同库代码用于一个独立的合成合约，调整排版和无关库方法后仍可识别。[定向对照](test.cjs)

## 只读核验

从仓库根目录运行。第二条重新编译五份源码、运行两版前端，再比对冻结结果。测试参考只参与结果核对。

```sh
node --test experiments/190-business-config-transfers/test.cjs
node experiments/190-business-config-transfers/replay.cjs
```
