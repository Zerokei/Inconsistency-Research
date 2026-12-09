# Solidity 语义到授权图的映射附录

<a id="授权操作图设计规范"></a>

Scanner 1.0.0 的形式化定义、设计原则与全部授权规则已统一维护在[Scanner 形式化定义、设计原则与授权规则总表](AUTHORIZATION-RULES.md)。本页仅保留 Solidity 语义到授权图的映射示例及历史锚点入口。

## Solidity 语义如何映射到图

下表中的代码片段保留与授权有关的操作数。箭头上写的字段用来区分事实的作用范围。

| 源码或合约语义 | 节点和事实边 | D 与 B |
|---|---|---|
| NFT 转移先执行 `_isApprovedOrOwner(caller, id)`，转移中核对 `ownerOf(id) == from`。 | 建对象 r＝（集合，id）和转移 x。转移前有 `HOLDS(from,r)`，`BIND(x,r,作用于)`。若用单件授权 g，则核对 `BIND(g,r,作用于)` 和 `PARTY(g,caller,操作员)`。全系列批准还须核对该集合及 r 的当前持有人。 | U 决定转移及收方。本人或任一有效批准可以覆盖本次转移的相关 D。检查 id₁ 而实际转移 id₂ 时，两者的对象绑定必须另行证明。[ERC721 的检查和转移](../datasets/test_cases/lens-m4/fixed/@openzeppelin/contracts/token/ERC721/ERC721.sol#L239) |
| ERC20 `permit(owner,spender,…)` 验证签名后执行 `_approve(owner,spender,value)`。 | 指令 g 具备 `ISSUES(owner,g)`、`PARTY(g,spender,操作员)`。域、nonce、有效期及签入字段约束 g。写额度的操作 x 要绑定同一账本、owner 和 spender。 | 任何 U 都能提交。B 覆盖按已签条款设置额度的 D。该消息没有收方字段，不能从签名推出对某个收方的同意。[消息构造、验签和写入](../datasets/test_cases/ethena-m1/fixed/@openzeppelin/contracts/token/ERC20/extensions/ERC20Permit.sol#L58) |
| ERC20 `transferFrom(from,to,amount)` 用当前 spender 检查额度，再执行转移。 | 有效额度 g 绑定来源账户在此代币上的余额及获准 spender。本次 x 有来源 from、收方 to 和 `FLOW(from,to)`。有限额分支查足额，无限额分支使用同一条额度记录。 | 转账接口允许获准 spender 指定 to，故额度与本次指令结合，可覆盖来源扣账和收方选择。仅比较是否为最大值，还需核对有限额路径如何放行。[转账入口](../datasets/test_cases/ethena-m1/fixed/@openzeppelin/contracts/token/ERC20/ERC20.sol#L158) · [额度检查](../datasets/test_cases/ethena-m1/fixed/@openzeppelin/contracts/token/ERC20/ERC20.sol#L324) |
| Vader `units[token][member] -= n`，`units[token][msg.sender] += n`（账本名简写）。 | 两笔写入可配为 `FLOW(member,U)`，资源绑定同一 token 的份额。member 来自入口参数。 | 有 `DECIDES(U,x,来源=member)`。当 member 与 U 不同时，这两笔写入没有提供 member 的委托。流转事实成立，来源决定仍应报警。[Pools.lockUnits](../datasets/test_cases/vader-h14/buggy/Pools.sol#L746) |
| WETH 执行 `balanceOf[msg.sender] += msg.value`。Stader 的 `depositFor` 执行 `balances[_receiver] += msg.value`。 | 付款 p 有 `FLOW(U,S)`，增记 x 有 `PARTY(x,T,收方)`。实际本金与写入的关系产生 `BIND(p,x,对价用于)`。WETH 的 T 固定为 U，Stader 的 T 由 U 指定。 | 本金支付者可为这次增记选择 T。外部收款时须将该收款人绑定到本次增记。另一笔手续费仅能支持对应的费用操作。[WETH 入金](../datasets/test_cases/dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report/fixed/vendor/canonical-weth/WETH9.sol#L34) · [Stader 冻结源码，L40–41](../experiments/303-scanner-037-full-rescan/sources/ba/ba13a18abe324695ec2c25b9702738af3d97a6efa6b453fe4cf229ec31e86179.gz) |
| Maia VirtualAccount 接收一组目标和指令，再执行 `_call.target.call(_call.callData)`。 | 每次调用各建一个 x，有 `PARTY(x,target,调用目标)`。外层目标和指令由 U 选定，下游看到的直接 caller 为虚拟账户 S。 | 目标和指令分别有 D。账户本人身份或对该账户有效的 router 批准，可覆盖代表该账户发出的调用。仅有“target 是合约”的检查无法产生 B。[调用](../datasets/test_cases/maia-2023-09-h1/fixed/VirtualAccount.sol#L66) · [守卫](../datasets/test_cases/maia-2023-09-h1/fixed/VirtualAccount.sol#L166) |
| 同一守卫的 `IRootPort(localPortAddress).isRouterApproved(this,msg.sender)` 从哪里取批准？ | 令 q 为本次资格查询，有 `PARTY(q,localPortAddress,证明方)`。读取构造时固定的实例，并按本账户与当前 caller 查询。若改为读取入口参数指定的实例，证明方就成了 U 可选的值。 | 对已绑定的协议实例，可以使用其有效批准。对 U 可选的证明方要生成单独的资格决定 D。该地址自己返回 true 不能覆盖这项选择。[实例的来源](../datasets/test_cases/maia-2023-09-h1/fixed/VirtualAccount.sol#L35) · [查询使用处](../datasets/test_cases/maia-2023-09-h1/fixed/VirtualAccount.sol#L167) |
| `onlyOwner` 约束本合约的发行，或受检地址绑定到持仓的 owner。 | 前者将 caller 的身份绑定到 S 的管理权限，后者用 `HOLDS(owner,r)` 将身份绑定到具体仓位。两者都要沿赋值和调用恢复被检查身份的来源。 | 合约管理员可以决定 S 管辖的发行及其收方。仓位持有人可以处分该仓位。动用另一个人独立持有的资产，需要该资源一侧的依据。[身份依据的适用范围](AUTHORIZATION-RULES.md#授权依据总表) |
| 成功路径要求 U 等于维护者任命的角色，或属于其维护的名单。 | 静态层定位守卫、角色写入与受支配的操作。语义裁决确认该身份可以作出本次选择时，建立同一授权对象的 `PARTY(g,U,操作员)` 与 `BIND(g,r,作用于)`。 | B 绑定到这次操作的决定位，生效条件包含该身份检查。仅影响费率的成员资格不授予指定收款人或调用目标的权限。[操作级角色规则](AUTHORIZATION-RULES.md#授权依据总表) |
| 地址索引的写入推进结算时间、整理枚举，或给用户登记可兑现权益。 | 静态层先确定账户、写入和使用处。只有业务用途支持权益效果才建相应操作。更新枚举位置可以作为转移的一部分，单独的索引写入不足以推出 `FLOW`。 | 在语义先行模式中，增记命题获肯定后仍须证明 caller 的影响才建 D。否定终止该解释，缺证据记为抽取未完成。[账户写入规则](AUTHORIZATION-RULES.md#语义怎样进入图) |

## 节点

见总表的[节点](AUTHORIZATION-RULES.md#节点)。

## 有向边集合

见总表的[有向边集合](AUTHORIZATION-RULES.md#有向边集合)。

## 检测目标与报警门槛

见总表的[检测目标与报警门槛](AUTHORIZATION-RULES.md#检测目标与报警门槛)。

## 数值分析的边界

见总表的[显式排除边界](AUTHORIZATION-RULES.md#显式排除边界)。

## 从误报中选择可复用的语义

见总表的[从误报中选择可复用的语义](AUTHORIZATION-RULES.md#从误报中选择可复用的语义)。
