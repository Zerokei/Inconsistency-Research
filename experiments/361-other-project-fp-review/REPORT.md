# 实验 361 · 其他项目里反复出现的误报

默认 Scanner dev18 对 **7 个项目的签名额度授权仍报 11 条 FP**，涉及 8 个按项目去重的入口实现与写入位置组合。8 条已经识别成额度更新，但图只能解释持有人亲自提交。另 3 条把额度写入解释成给持有人增记权益。两类都能用角色、指令和状态用途解释，适合先于特定项目的计息公式开展回归。[逐入口源码与两组身份的求解结果](evidence.json)

## 怎样找到这组问题

沿用 registry_version 412、cohort 修订 2。先取实验 360 排除 Munchables、LiquidXv2Zap、TrustPad 后的全部 9 份配置，共 286 条报警。用实验 348 的已裁 FP 核对同配置、宿主、完整入口、源码字节位置、效果序号、家族、决定位和操作数。15 条与历史裁决精确匹配。其余报警未在这一步重新裁决。两份 GFA 配置独立计报警。[选择与预算](manifest.json) · [逐配置当前图](results.json)

| 历史 FP 的主要依据 | dev18 仍报 | 例子 |
|---|---:|---|
| 持有人指令 | 6 | ALP、GFA、Behodler、Vader V2，其中 5 条涉及账户额度，1 条是签名指令 |
| 已有协议角色 | 3 | MinterProxyV2 的 `mintTo` 和 `vaultInAndCall` 受 controller 检查 |
| 辅助记账 | 3 | ALP、TempleDAO、Behodler 均有账户相关写入被当成独立授益 |
| 同次业务结算 | 2 | TempleDAO 与 Connext |
| 对象由已有记录或参数关系确定 | 1 | TempleDAO 的领取入口沿同一 staker 确定兑付对象 |

MinterProxyV2 也值得后续核查。源码中的 `onlyController` 将放行身份限定为 owner 或 owner 维护的 controller 名单。3 条已裁 FP 的 D 分别是发行、支出币种选择和 spender，原图的 B 均为空。dev18 新增的身份依据目前接入本地账本增减和自有资金付款去向，这三种决定都在该接入范围之外。扩大范围时须逐项说明此控制者有权决定哪个资源的哪个操作数。[三条原裁决及源码](evidence.json) · [当前身份依据的适用范围](../../Scanner/scanner/authorization/identity_policy.py)

## 7 个项目中的实际签名授权

取实验 348 全部 7 个主要依据为 `signed_terms` 的历史 FP，沿用对应的登记源码和生产范围。Vader V2 复用实验 360 的同指纹运行，其余 6 份配置离线编译运行。7 条原报警全部精确匹配。再逐项核对这些配置中 `permit` 入口发出的 `allowance update` 和 `ledger credit` 报警，共确认 11 条。9 配置的 15 条匹配与这里的 11 条有 1 条重合。由历史误报选样，因此这些数量只能衡量本轮样本。[源码匹配与默认 CLI 入口](panel.py)

| 项目 | 额度更新 | 被报成余额增记 | 重复情况 |
|---|---:|---:|---|
| DODO VendingMachine | 1 | 0 | DVM |
| TIME | 1 | 0 | OpenZeppelin upgradeable 实现 |
| Axelar | 2 | 0 | 两个生产宿主共用相同入口和写入 |
| PoolTogether | 0 | 1 | Vault 继承 OpenZeppelin 实现 |
| Rubicon | 1 | 0 | BathToken |
| Vader V2 | 3 | 0 | UniswapV2ERC20 与 Pair 共用实现，XVader 使用 OpenZeppelin |
| Yield | 0 | 2 | FYToken 与 Pool 共用实现 |

### 八条额度更新漏接了签名对 spender 的约束

DODO 的成功路径先检查截止时间。构造摘要时，域分隔符与包含 owner、spender、value、owner nonce、deadline 的结构哈希一起参与计算。恢复出的非零签名者必须是 owner，后续写入复用了签过的 owner、spender 和 value。Vader V2 的 XVader 则通过摘要与签名恢复 helper 完成检查。两者都允许第三方提交同一份指令。[八组真实实现与实际写入](evidence.json)

```solidity
// DVM.sol，签名结构中的字段
abi.encode(PERMIT_TYPEHASH, owner, spender, value, nonces[owner]++, deadline)
// 成功校验后调用
_approve(owner, spender, value);
// _approve 中的实际写入
_ALLOWED_[owner][spender] = amount;
```

8 张图都正确记录了 spender 决定。每张图唯一的 B 为 `allowance owner`，只覆盖 `chooser == owner`。在原图中只加入调用者身份的等式或不等式再次求解，8/8 在本人分支可行且无风险，8/8 在第三方代交分支可行且报警。这一对照直接定位了缺失的依据。它没有替 Scanner 自动恢复签名字段。[逐图结果](evidence.json) · [当前额度图构造](../../Scanner/scanner/authorization/extract.py)

### 三条在构造授权决定之前已分错操作

PoolTogether 的写入是 `_allowances[owner][spender] = amount`，Yield 的写入是 `_allowance[owner][spender] = wad`。相应 getter 及代扣逻辑可观察到这个双键单元存储的是操作额度。三张图却按语义回执生成了以 owner 为对象的 `ledger credit`，B 均为空。固定为本人提交，3/3 仍报警。应先用该字段的读取和消费方式恢复正确的操作，再检查签名覆盖哪些角色。[原决定、写入与回执标识](results.json)

## 研发取舍与复核

建议把“签名者批准的参数与受保护操作实际使用的参数一致”作为下一轮问题。8 条额度更新可以单独检验 B，另外 3 条可以检验操作分类。回归时同时观察复用同一业务指令的不同提交者，以及签名与实际收方绑定不一致的反例。项目名、函数名和单独出现的签名恢复调用都不足以证明这项授权。上述 8 个位置组合含共享库与继承，同源实现需放在同一组进行开发或留出。

本轮共使用 15 份配置，133 条语义请求全部命中缓存，线上请求为零。部分配置沿用原有的不完整分析状态，计数均来自已实际发出并重新求解的目标行。此次审查未调整 Scanner，结果衡量现存 FP。运行 `uv run --offline python experiments/361-other-project-fp-review/verify.py` 可以核验归档、原始源码指纹、匹配身份及两组调用者条件。[只读复核](verify.py)
