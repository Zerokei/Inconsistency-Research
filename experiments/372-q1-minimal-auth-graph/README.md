# 实验 372 · Q1 最小化授权分析图

这个离线实验回答一个问题：在给定的成功路径上，调用者能否决定从某个个人账户转出资产，且该账户对这次决定缺少授权？输入由人工提取，构建器把主体、资金流、授权事实和路径约束转为图，求解器逐边检查，输出覆盖证明或一组具体反例。运行时仅用 Python 标准库。

## 如何读结果

| 结果 | 含义 |
| --- | --- |
| `COVERED_REACH` | 在每个可行分支上，调用者是扣款人（R0），或沿适用的个人授权边可达扣款人（R1）。 |
| `COVERED_SHIELD` | 每个可行分支都有覆盖，其中至少一个分支依靠专用于该资金边的签名（A2）或链上承诺（A3）。 |
| `SUSPICIOUS` | 存在可行分支缺少上述覆盖。报告给出地址等价类、布尔标志、可达主体和适用的拒绝原因。 |
| `EDGE_INFEASIBLE` / `PATH_INFEASIBLE` | 前者表示该边的守卫与路径约束冲突，后者表示整条路径无可行赋值。 |

图级 `SAFE` 表示所有可行的个人资金出边均已覆盖。每个地址符号可与其他个人符号互为别名，除非事实已给出等式或不等式。不同的已登记合约是独立实例，个人与合约的身份互斥。无守卫等价于真，空析取等价于假。图中合约出款归 Q3，可提供结算上下文；审批写入归 Q2。Q1 只消费当前路径上的授权事实。

## 两层 Python API

以下示例从仓库根目录设置 `PYTHONPATH=experiments/372-q1-minimal-auth-graph` 后运行。

**底层原语。** 第一笔扣款有已消耗的个人额度，第二笔交付由卖家签名固定接收人。

```python
from q1_graph import AuthorizationGraph, PersonAuthKind, ShieldKind, ShieldMode, analyze_q1

g = AuthorizationGraph()
g.add_caller_node("U")
for party in ("buyer", "seller", "recipient"):
    g.add_user_node(party)
g.require_neq("seller", "U")
g.require_neq("buyer", "seller")
g.add_money_edge("buyer", "seller", asset="USD", amount="price", edge_id="payment")
g.add_auth_edge("U", "buyer", auth_kind=PersonAuthKind.ERC20_ALLOWANCE,
                asset="USD", amount="price", consumed=True)
sale = g.add_money_edge("seller", "recipient", asset="lot", edge_id="delivery")
g.add_edge_shield(sale, principal="seller", asset="lot", kind=ShieldKind.A2_SIGNATURE,
                  mode=ShieldMode.A2_FIXED_RECIPIENT, bound_recipient="recipient")
assert analyze_q1(g).verdict == "SAFE"
```

**高层事实。** 构建器按签名的卖家、资产、标价和收款人生成候选盾，求解器复核该盾在每个可行分支上是否成立。把下面的入金事实删去，交付边就会变为 `SUSPICIOUS`。

```python
from q1_graph import Q1GraphBuilder, render_text

b = Q1GraphBuilder().require_neq("seller", "U")
b.add_signature("seller", signed_assets=["lot"], signed_price_asset="ETH",
                signed_price_amount="price", signed_payee="seller")
b.add_transfer_from("seller", "buyer", asset="lot", edge_id="delivery")
b.add_eth_payable_in(edge_id="deposit")
b.add_contract_eth_send("seller", amount="price", edge_id="payout")
graph, report = b.analyze()
assert report.verdict == "SAFE"
print(render_text(graph, report))
```

**规则边界。** A1 的每一跳按同一资产匹配，显式给出的消耗金额按目标扣款的金额符号匹配。单件 NFT 批准绑定集合和 tokenId，全量操作批准绑定集合。Mode A 校验记名调用者，Mode B 校验固定去向，Mode C 校验给约定收款人的对价。Mode C 接受个人直付或个人经一个合约转付，双方资金边须在同一可行赋值中生效，中转两腿还须同资产。提供约定价格时，直付边或中转的一腿须有相同的金额符号或人工核对的 `satisfies_price`；省略价格金额只声明资产范围。底层直接指定对价边时，事实作者承担核实价格的责任。

金额符号、独立授权模式及同一笔结算的资金腿均由事实作者按源码核对。系统不推导数值不等式、手续费分摊、资金守恒或多笔支付的总额，也不建立隐式净权益字段。它不验证链上签名本身，不检查跨交易防重放。反例适用于录入的单路径事实，整合约结论需要独立核查其他路径。

## JSON 与 CLI

独立案例是带有 `case_id` 和 `facts` 的对象；套件用 `cases` 数组包装案例。下面的例子将支付账户绑定到调用者。`expected_*` 只供结果比对。

```json
{
  "case_id": "caller_funded",
  "path_constraints": [{"op": "eq", "lhs": "buyer", "rhs": "U"}],
  "facts": [{"kind": "transfer_from", "edge_id": "payment", "src": "buyer",
             "dst": "seller", "asset": "USD", "amount": "price"}],
  "expected_verdict": "SAFE",
  "expected_edge_statuses": {"payment": "COVERED_REACH"}
}
```

从仓库根目录运行。省略 `--out` 时写入标准输出，`--json` 是 `--format json` 的兼容选项。套件的 `--strict` 在预期失配时返回退出码 1。

```sh
export PYTHONPATH=experiments/372-q1-minimal-auth-graph
suite="$PYTHONPATH/cases/q1_suite.json"
case_id=quixotic_fill_sell_order_eth_normal
uv run --offline pytest -q "$PYTHONPATH/tests"
uv run --offline python -m q1_graph suite "$suite" --strict
uv run --offline python -m q1_graph case "$suite" --case-id "$case_id" --format text
uv run --offline python -m q1_graph case "$suite" --case-id "$case_id" --format json
uv run --offline python -m q1_graph case "$suite" --case-id "$case_id" --format mermaid --out /tmp/q1.mmd
uv run --offline python -m q1_graph case "$suite" --case-id "$case_id" --format svg --out /tmp/q1.svg
uv run --offline python -m q1_graph case "$suite" --case-id "$case_id" --format html --out /tmp/q1.html
```

## 定版核验

- 冻结套件为 registry 412、cohort revision 4 的 10 个源码正常或修复路径投影与 13 个合成用例，严格回归 **23/23**。这是开发回归集，未作独立留出评估。[案例和源码边界](cases/CATALOG.md) · [输入 SHA-256 与只读命令](manifest.json)
- 构建器和底层求解器均复核合约中转；单独出款、跨资产中转、烧毁充当入金和复用目标边均无法成立。未绑定的记名调用者会登记条款失配；确定不等时不会生成候选盾。无条件盾可以直接完成证明。拒绝证据保留守卫，反例只展示在其具体赋值中生效的诊断。
- 实验测试通过 **147** 项，其中新增 **44** 项参数化测试实例。Quixotic 的 ETH 路径给出 `deposit → payout` 证明并判为 `SAFE`。签名作用域反例的 Mermaid 输出同时包含固定收款边和未覆盖出边，图级判定为 `SUSPICIOUS`。[对抗与导出测试](tests/test_soundness_adversarial.py)
- 根目录回归实测 **387 passed、2 failed、35 subtests passed**。归档重建测试缺少 `traitforge-h6-EntropyGenerator/integrity.json`；覆盖矩阵测试发现 `pooltogether-draw-h2` 元数据与冻结指纹不符。两处失败均在本实验目录以外。

## 本地源码优先交互实验台

从仓库根目录启动后，用浏览器访问 `http://127.0.0.1:8765/`。页面通过 `/api/suite?scope=all` 载入 **51 例**，包括 23 例冻结套件和 28 例 r412-v4 Q1 GT。精简 Solidity 源码按行高亮对应事实，可从源码选中图上元素，也可从图返回相应源码行。

```sh
PYTHONPATH=experiments/372-q1-minimal-auth-graph uv run --offline python -m q1_graph serve --host 127.0.0.1 --port 8765
```

扩展后的实验测试共 **211 项**，宿主机已有全量通过记录。本次沙箱复核通过 210 项，另 1 项 `test_http_endpoints_and_shutdown` 因无法绑定 TCP 端口而失败。`-k "not real_http"` 仍会选中此项；沙箱内使用 `-k "not http_endpoints_and_shutdown"` 可复核其余 210 项。[宿主机验证记录](../../Scanner/AUTHORIZATION-RULES.md#q1-两套语义形式化口径与自动化抽取解耦架构)

## r412-v4 的 28 个 Q1 GT 表达力核验

对 registry 412、cohort revision 4 的 28 份单路径事实逐案求解，**26/28（92.9%）** 判为 `SUSPICIOUS`。这个分母衡量既有路径事实的规则表达力。两例判为 `SAFE` 的路径界定了显式资产流的可见范围。[28 个 Q1 GT 输入](cases/q1_gt_r412_v4.json)

- **Spartan `Dao.depositLPForMember`** 的 LP 由调用者自付并给成员入账。GT 涉及的影响是重置成员收益时间戳 `mapMember_lastTime`，该成员没有对应的显式资金出边。
- **Gondi `MultiSourceLoan.mergeTranches`** 合并贷款分层并替换贷款哈希，路径没有显式资金划转。

## 两套语义单函数盲抽试测与规则沉淀

六条指定路径有五条完成抽取。离线复算中，三条预期可疑路径和两条正常签单路径均与预期相符。F5（P404Token）缺少有效抽取回执，保留为未完成。[逐案记录与复算命令](pilot_formalize/README.md) · [两套语义形式化规格](pilot_formalize/TWO_SEMANTICS_SPEC.md) · [Scanner 授权规则总表](../../Scanner/AUTHORIZATION-RULES.md#q1-两套语义形式化口径与自动化抽取解耦架构)
