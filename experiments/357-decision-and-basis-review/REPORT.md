# 实验 357 · 已确认误报出在决定还是依据

按 Scanner v1 的报警门槛复核六个不同项目的六条真实 FP。三条在生成受保护决定 D 时，就丢失了“caller 能决定什么”的语义。另三条正确定位了要保护的选择，成功路径上的授权证据也已经进入静态事实，但构图没有把它变成覆盖该决定的依据 B。六张 dev16 原图重新求解均为可行且有风险。这是针对具体报警的归因，不代表两类问题在全库各占一半。[研发原则](../../Scanner/AUTHORIZATION-GRAPH.md#检测目标与报警门槛) · [原图、源码行与回执记录](evidence.json)

## 一、先检查报告的决定是否存在

| 入口及已发决定 | 从源码能证明 caller 控制什么 | 抽取到报警发生了什么 |
|---|---|---|
| Munchables，`LockManager.unlock`，L420，C1 指令 | caller 输入提款数量，原生币分支执行 `payable(msg.sender).transfer(_quantity)`。能选择数量，接收者固定为本人，调用没有可自选的 calldata。 | 静态事实已经是原生付款，数量为第二个参数 A1。C1 从低级调用帧取第一个实参作为 data，建立 `object=A1` 的指令决定。改变数量就能通过指令可变性检查。图上没有 B，不过这里首先需要纠正的是指令操作数。 |
| LiquidXv2Zap，`withdraw`，业务 L447，低级调用 L191，E2 收款人 | `basketId == 0` 的分支执行 `safeTransferFrom(account, address(this), amount)`。caller 提供来源账户，收款人由代码固定为当前合约。 | 静态事实已经是 `from=A0, to=S`。E2 的条件允许外部来源直接生成收款人决定，得到 `chooser=U, object=S`。随后检查来源账户是否覆盖 caller。是否有权动用 A0 是独立义务，这条目的地报警没有给出改选收款人的途径。 |
| TrustPad，`claim()`，L413，E3 权益增记 | 入口将账户固定为 `msg.sender`，先更新应计收益，有正余额时付款并扣减已付额，最后刷新 `user.rewardDebt`。可领额查询在 L440 将它作为减项。caller 能触发本人的结算。 | 静态事实是本人记录的 `set`。单条写入的 Decider 回执为 yes，于是生成 `ledger credit(object=U)`。正确识别了账户，误认了写入的经济效果。图中还有四条条件性的收款依据，补充付款授权无助于解释为何这个字段会独立授予新权利。 |

`Graph` 创建决定时将 chooser 设为 U，实际影响哪个选择要由上游给出证据。C1 对 target 和首个实参检查可变性，E2 对付款来源与目的地做初筛，E3 对符合条件的写入使用账本语义或单句回执。三条报警分别暴露了把数量放进指令位、把来源的可选性带到收款人位、把结算基准放进增记位的问题。固定收款人的付款仍可涉及扣谁的钱，单独推进基准也可能损害存量权益，应分别按相应决定评估。[图构造](../../Scanner/scanner/authorization/graph.py) · [C1、E2 和 E3 的决定生成](../../Scanner/scanner/authorization/extract.py) · [语义请求的实际输入](../../Scanner/scanner/operation_semantics.py)

## 二、再检查已有依据是否覆盖该决定

| 入口及已发决定 | 确实需要保护的选择 | 已进入成功路径、但没覆盖决定的依据 |
|---|---|---|
| The Sandbox，`Land.mintQuad`，L154，E3 增记 | 参数 `to` 是新发行地块的受领人，caller 可指定它。 | L84 的 `require(isMinter(msg.sender))` 读取 `_minters[caller]`。这张表由 L23–28 的管理员入口维护。图中该谓词为 `R1640[U]`，写入对象为 A0，依据列表为空。应覆盖的是 chooser 的发行资格。 |
| AstridProtocol，`deposit`，L317，C2 证明实例 | caller 选择哪份 token 合约提供 allowance 查询，该结果参与后续入金检查。 | L313–315 从同一个 token 键取得登记项并要求 `whitelisted`。L320 入金和 L324 配对发行延用这项选择，登记入口受管理员角色约束。路径保留了 `R4201[A0].whitelisted`，而 `object=A0` 的 B 为空。授权针对本次选中的实例。 |
| Rubicon，`BathToken.permit`，L674，E3 额度更新 | 提交者带入 owner 和 spender，写入 `allowance[owner][spender]` 确实需要 owner 授权。 | 签名覆盖域、owner、spender、value、nonce 和 deadline，路径中已有时效、恢复地址非零且等于 owner 的检查。当前唯一 B 是 `chooser=owner`，只解释本人提交。代交同一份有效签名时，覆盖 spender 选择的是 owner 签过且与写入一致的指令。 |

对这三张图逐项做了两次诊断。第一次保留原始路径并否定对应守卫，三项都不可行。第二次恢复原图，把经源码核对的约束手工接到对应决定位，三项均变为路径可行、风险为否。这个对照说明现有求解规则可以使用这些依据。依据的授权含义和适用范围由本次人工复核给出。普通暂停检查、任意布尔表或只签了部分参数的签名都不能据此直接取得授权效力。[角色与对象的依据抽取](../../Scanner/scanner/authorization/terms.py) · [额度写入构图](../../Scanner/scanner/authorization/extract.py) · [固定求解器](../../Scanner/scanner/authorization/rule.py)

## 复核范围

数据版本为 registry_version 412 修订 2。按机制有意选择样本，五条来自实验 348 已裁 FP，一条来自实验 355 的 TrustPad 历史目标并经实验 356 确认保留。逐条检查实验 356 同指纹默认 CLI 实际发出的报警项、编译配置、宿主入口、源码字节范围、决定、操作数及分析事实，再调用现行 Z3 规则。表中行号对应登记源码快照。未发起新编译或模型请求。复核覆盖统一图的 C1、C2、E2、E3 报警，本轮未从 E1 和其余六族抽样。[取样与指纹](manifest.json) · [逐条证据](evidence.json)

从仓库根运行 `uv run --offline python experiments/357-decision-and-basis-review/verify.py`，可只读核验归档、源码指纹和引文，重解六张原图并重复六次诊断求解。
