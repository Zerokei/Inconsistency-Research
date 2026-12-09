# 实验 350 · 默认 Scanner 识别基于旧值的扣减写回

Scanner 1.0.0.dev12 在 Backd 的原始编译配置上把 StakerVault 两条误判为增记的写入改判为扣减。第 168 行从先前读出的来源余额扣减，第 230 行还能证明写回前的余额版本与读取时相同。第 169 行的收方增记已关联到第 168 行的同一笔数量，授权判断仍报风险。BancorNetwork #55 保留原根因报警。[逐行图结果](results.json)

| 冻结配置 | 入口数 | 编译条目 | dev11 报警 | dev12 报警 | 实际变化 |
| --- | ---: | ---: | ---: | ---: | --- |
| Backd | 126 | 75 | 63 | 63 | 第 168、230 行由 E3 增记改为 E1 扣减，所有报警的入口和源码位置均保留 |
| BancorNetwork | 23 | 1 | 7 | 7 | #55 的完整决定指纹一致 |

两次扫描均通过默认授权图管线运行 C1、C2、E1、E2、E3。比较使用 registry_version 412、修订 2 的登记源码和原编译设置。两份配置分别复用 22 和 1 份已有语义回执，扣减摘要均由静态分析得到，线上模型调用为 0。两个项目的 E3 仍保留与 dev11 相同的空数组路径分析限制，均在其他入口。该专项只验证一个既有 GT。[输入及版本指纹](manifest.json) · [完整扫描输出](runs.json.gz)

## Backd 的两个决定

以下保留 StakerVault.sol 的关键语句，行号与冻结源码一致。

```solidity
// L149–154
if (msg.sender == src) {
    startingAllowance = type(uint256).max;
} else {
    startingAllowance = _allowances[src][msg.sender];
}
require(startingAllowance >= amount, Error.INSUFFICIENT_ALLOWANCE);

// L156–157
uint256 srcTokens = balances[src];
require(srcTokens >= amount, Error.INSUFFICIENT_BALANCE);

// L165
pool.handleLpTokenTransfer(src, dst, amount);

// L168–169
balances[src] = srcTokens.uncheckedSub(amount);
balances[dst] = balances[dst] + amount;
```

**第 168 行。** 真实库函数第 17–21 行返回 `unchecked { return a - b; }`。类型化读写指向同一存储声明和同一 `src`，第 157 行约束了这次减法的两个操作数。写入因此可表示成 `balances[src] ← L156 读数 − amount`。第 161–165 行之间存在可变外部调用，提取器记录 `current_value=unproven`。这表示证明在调用处中断。程序没有观测到外部调用实际修改余额。E1 的现有依据为 `own balance`，覆盖 `msg.sender == src` 的情形，图仍允许 `msg.sender != src` 时缺少覆盖该决定的依据。

**第 169 行。** 图的源码证据含有 `source=A0(src), target=A1(dst), amount=A2(amount)`。两笔写入使用同一账本、同一帧、同一路径和数量。当前的出资证明还要求能够确认实际冲减的是来源账户当时的余额。第 168 行欠缺这项证据；第 149–154 行的本人或代理额度检查也没有作为独立依据连到第 169 行指定受领人的决定。因此这里仍为 E3 `ledger credit`，`basis_sources=[]`，`risk=[true]`。上轮已按正常转记复核为 FP，本轮净消除 0 条。[前次源码复核](../348-stratified-authorization-review/EVIDENCE.md#backd)

**第 230 行。** 在 `decreaseActionLockedBalance` 中，第 229 行检查对应账户的锁定余额，第 230 行在同一版本上扣减并写回。`current_value=proven`。这处也从增记改判为扣减，图对操作调用者能否动用该账户仍报风险。

## #55 的同根因复核

冻结标签对应 BancorNetwork 的 `safeTransferFrom(IERC20Token,address,address,uint256)`，入口第 547 行，付款位置第 563–571 行。付款资源为参数代币，来源为 `_from`，收款人为 `_to`，决定者为外层 caller。现有 `payment origin` 依据绑定付款来源；外层 caller 对这次收款人选择的授权仍有缺口。新扫描实际报出了该决定，完整 SHA-256 仍为 `7db37d3730b2a6ed7555dfc28612134878193b8e6477db098d18d57d7877e18f`。对同一匿名图独立调用 Z3 得到可行且有风险。[原 GT 索引](../348-stratified-authorization-review/sample.json) · [当前见证](results.json)

## 验证与恢复

从仓库根执行以下命令可在临时目录用原编译器重扫两个配置、比较冻结结果并重解相应图。加 `--rebuild` 会重建扫描归档与逐行结果。

```sh
uv run --offline python experiments/350-snapshot-debit-writeback/run.py
PYTHONPATH=Scanner uv run --offline pytest -q Scanner/tests/test_snapshot_writeback.py
```

源码回归另含局部变量别名、不同账户键、无关的数额上界、不同增记数量、显式中间写入和外部调用。两个带条件返回的纯辅助函数复用实验 349 的已保存 yes/no 回执，静态层分别检查键、路径上界和读数版本。覆盖同一来源账户的证据只在对应写入处使用。[定向回归](../../Scanner/tests/test_snapshot_writeback.py)

在独立的 dev12 副本恢复 dev11 时，用 [original](original/) 顶层的五个文件覆盖 `Scanner/scanner/authorization/` 下同名文件，用 [原版 CLI](original/scanner/__main__.py) 恢复 Scanner/scanner/__main__.py，移出新增的 `writeback.py`，包元数据恢复为 `1.0.0.dev11`。旧、新实现指纹均在清单中。

编译和求解使用这两份配置的全部生产入口。旧值写回支持稳定键上的 uint256 算术；同账本的其他写入或可变外部调用会保守地使版本证明失效。模型回退要求拿到闭合纯函数，以及该调用点对同一旧值和数量的上界证明。只取得算术回执时，仍需从源码建立调用者对具体操作的授权。
