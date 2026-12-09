# 默认抽取管线的同版本验收

Scanner 1.0.0.dev4 在 registry_version 412 修订 2 的 57 个直接可表达开发根因上取得 **42/57 严格纯源码覆盖**。原 37 项保留，实验 330–333 的 5 项均由默认扫描入口检出。每个目标按实际操作、作用域和根因计一次。68 次扫描使用同一实现指纹和本地 Decider 缓存，新模型请求为零。[逐根因结果](results.json) · [运行清单](manifest.json)

## 一次扫描如何取得这些事实

同一编译组共享声明、生产宿主、入口枚举、带成功退出条件的 IR 及源码定位。常规执行沿用原路径；已知 ABI 编码可生成一份规范化操作视图，动态数组可额外分析各数组均为空的输入。专门化遇到未知循环或下标会在入口记录限制。计算来源随原操作数传递。静态层在同一宿主内汇总提款用途和储备分类，再回到产生实际状态变化或付款的入口构图。外层提供家族选择及源码证据，风险规则的输入仍为匿名的决定、依据和路径。[编译及操作抽取](../../Scanner/scanner/authorization/frontend.cjs) · [跨入口事实与构图](../../Scanner/scanner/authorization/semantic_facts.py) · [默认管线](../../Scanner/scanner/authorization/pipeline.py)

| 新增根因 | 本次默认扫描核对的证据 |
|---|---|
| LeetSwap #12 | 确认合约以自身资金向配置收款人付款；两个成功参数赋值可选择不同付款资产，普通 swap 的两种配置资产均受覆盖。 |
| Loopring #52 | 规范化的底层调用形成真实付款意图。配置 Seller 的分支上，向同一收款人发送含该资产的出售指令与付款可共同生效。 |
| Maple #105 | 两个鉴权提款入口分别确定两笔余额的支配角色；实际转记具有净扣减、净增记及本次零出资的可行路径。 |
| BGeoToken #35 | 旧版已在余额增记处报警。本版从空数组实参到达同一增记处，核实两处成员相关循环执行零次、校验仍成功。普通路径与空数组路径共享同一报警位置。 |
| Vader 的 burnSynth 兑付资产 | 储备的互补入账、两个正常兑付入口与本次实际计算、扣账及付款绑定到同一储备和池键。可变的付款资产缺少相应的对象依据。 |

在其余 15 项的登记入口中，新增风险决定还与 Vader 的另一项借款根因有两处入口重叠。两次报警的对象是付款资产，该 GT 涉及成员的抵押权益；两次报警都没有增加根因计数。15 项中有 1 项持有历史实例证据、1 项持有普通测试配置条件证据、1 项仅有类型编译命中。其余 12 项尚缺同根因见证。[分层参考](../333-reserve-asset-identity/results.json)

## 回归与误报

- 68 次默认扫描及对照共 4,510 条入口记录。51 份与目标直接相关的构建配置另行复编，成功组的 AST、448 个非空编译对象、已知缺编部分均与实验 313 的冻结回执一致。原有 3,906 项决定均能按操作位置和角色重新定位。[字节码核对](bytecode.json)
- 显式不可变地址鉴权改变了 9 张旧图。6 项原风险决定获得了覆盖，分别是同一组 Maia 合约三个 mint 入口上的账本增记和发行决定；其余旧决定的风险位均保留。开发集已有 37 个严格根因逐项核对通过。[同版回执](runs.json.gz)
- 新增 143 项路径决定，其中 19 项有风险，分布在 13 个“配置与入口”组合。3 项空数组路径的决定与普通路径上已有的报警重合，报告保留两份图证据并合并风险提示。新增风险数包含同一根因的不同决定和待复核项。
- 定向核对 8 个真实合法入口，7 个在对应决定上受覆盖，Behodler 的公开归集仍有 1 个 FP。另在 Maple 项目方修复版复编，两个入口仍各有一项转记误报。三种不可变角色鉴权写法在原样与改名构造中的普通路径和空数组路径均受覆盖。这些数值描述所选对照；完整项目级 precision 尚未评测。[合法入口](results.json) · [固定版本和改名对照](controls.json)

## 复核与复现

从仓库根运行。前两条验证冻结结果和当前选版的合法对照。第三条在临时目录恢复旧版，再验证指定的 329–333 实验。最后四条在新目录重建报告、原构建比较和本次评分；带有 `--freeze` 的命令会写入当前实验目录。

```sh
uv run --offline python experiments/335-unified-extraction/verify.py
uv run --offline python experiments/335-unified-extraction/controls.py
uv run --offline python experiments/335-unified-extraction/previous.py 333
uv run --offline python experiments/327-redeemable-account-use/replay.py /tmp/scanner-335-projects
uv run --offline python experiments/335-unified-extraction/bytecode.py /tmp/scanner-335-bytecode.json
cmp /tmp/scanner-335-bytecode.json experiments/335-unified-extraction/bytecode.json
uv run --offline python experiments/335-unified-extraction/verify.py --freeze /tmp/scanner-335-projects
```

根目录测试通过 389 项和 35 个子测试，Scanner 测试通过 42 项和 48 个子测试。另在恢复的上一选版上完成实验 333 归档复核。此次验收使用本地工作区，输入清单和实现指纹见 manifest。
