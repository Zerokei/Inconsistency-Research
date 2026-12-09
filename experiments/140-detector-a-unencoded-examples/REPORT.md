# Detector A v2 剩余未编码检查的源码案例

在 registry_version 235 的 99 个生产源码包上重放实验 138。2,897 条未编码检查中有 2,272 个 `require` 和 625 个 `if … revert` 分支。以下按“把这条授权判断表示成 SMT 还缺什么”选例。表内展示源码中的条件表达式，`if` 示例均在相应分支回滚。[完整源码索引](CHECKS.md) · [逐条机器记录](checks.json.gz)

## 可从源码还原的授权条件

| 位置 | 实际条件 | 值得支持的最小范围 |
|---|---|---|
| Centrifuge · `onlyGateway` | `msg.sender == address(gateway)` | `gateway` 的声明类型为 `GatewayLike`。读出该配置的合约地址并做地址比较，适合作为 v2 地址支持的下一步。[检查](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L364) · [配置声明](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L344) |
| Vader · `Ownable._checkOwner` | `owner() == _msgSender()` | 本文件的两个基础实现分别返回 `_owner` 与 `msg.sender`。解析具体合约采用的重写后，可以展开这种单一返回值的本地函数。这一完整条件出现 29 次、跨 24 个源码包。[检查](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L89) · [owner 定义](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L81) · [sender 定义](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L25) |
| Maia · ERC721 `approve` | `msg.sender == owner \|\| isApprovedForAll[owner][msg.sender]` | 左侧已有编码支持，右侧要按持有人、操作者两个地址读取同一张授权表。全部失败节点中，有 67 条检查（27 个包）直接出现连续下标；其中也含余额、额度等表，不全承担身份授权。[检查](../../datasets/test_cases/maia-2023-09-h1/buggy/VirtualAccount.sol#L504) |
| Maia · `retryDeposit` | `getDeposit[_depositNonce].owner != msg.sender` | 映射值是 `Deposit` 记录，读取由 nonce 选中的记录的 `owner`。相同映射声明、相同键、同一状态下，字段值应一致。这条检查在条件成立时回滚。[检查](../../datasets/test_cases/maia-2023-05-h24/buggy/maia-BranchBridgeAgent.54a45beb.sol#L327) · [映射声明](../../datasets/test_cases/maia-2023-05-h24/buggy/maia-BranchBridgeAgent.54a45beb.sol#L122) |
| Unlock · `_checkRole` | `!hasRole(role, account)` | 源码中的 `hasRole` 返回 `_roles[role].members[account]`。需要本地函数展开、`bytes32` 角色键和经过结构体成员的第二层映射三者配合；只展开一层函数仍无法编码完整检查。[检查](../../datasets/test_cases/unlock-m8/buggy/PublicLock.sol#L1355) · [函数体](../../datasets/test_cases/unlock-m8/buggy/PublicLock.sol#L1343) |
| MIMO · `execute` | `!_permissions[msg.sender][target][selector]` | 这是调用者、目标和 4 字节选择器构成的权限表。完整检查还依赖外层 owner 分支；要把表中的键和具体消息数据关联起来，还需还原 selector 的来源。[上下文与检查](../../datasets/test_cases/mimo-h4/buggy/MIMOProxy.sol#L605) |
| Backd · `onlyRole` | `_roleManager().hasRole(role, msg.sender)` | 这里的 `hasRole` 经外部接口调用，`_roleManager()` 返回构造时绑定的接口引用。要判断调用是否实际拒绝，需目标实现、返回和回滚语义。适合与 Unlock 的本地角色查询分开评估。[检查](../../datasets/test_cases/backd-h1/buggy/Minter.sol#L1952) · [绑定](../../datasets/test_cases/backd-h1/buggy/Minter.sol#L2000) |

## 可作为对照的业务或协议检查

| 位置 | 实际条件 | 支持后能回答的问题 |
|---|---|---|
| Vader · SafeCast `toUint248` | `value <= type(uint248).max` | 给定输入为 uint256，证明窄化转换允许的范围。整数 `type(T).min/max` 的字面写法出现在 245 条检查的失败节点中，跨 14 包。适合作为整数语义测试。[源码](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L2108) |
| Vader · ERC20Permit `permit` | `block.timestamp <= deadline` | 判断签名是否过期。区块时间可以作为同一次执行内一致的环境量。这一步仅能回答凭证时效。[源码](../../datasets/test_cases/vader-v2-h21/buggy/VaderPoolV2.sol#L2031) |
| Gro · SafeERC20 `_callOptionalReturn` | `abi.decode(returndata, (bool))` | 判断 token 操作返回的布尔值，并考虑解码失败时回滚。这一完整条件有 18 条、跨 18 包，均可从索引定位。[源码](../../datasets/test_cases/gro-h3/buggy/Controller.sol#L482) |
| Maia · ERC20MultiVotes `delegateBySig` | `nonce == nonces[signer]++` | 检查用于签名防重放。需要先读旧值再更新，以及处理运算和整笔交易的回滚。适合单独做带状态效果的建模。[源码](../../datasets/test_cases/maia-2023-05-m19/buggy/UniswapV3Staker.sol#L6282) |

## 范围和复核

取每个新建 v2 编码器第一次处理的整个 guard，保留其真实返回空值的条件。进入先行路径条件或已编码条件回滚分析的后续调用不重复计数。沿实际递归求值记录失败的最深子表达式；一个未支持的外层调用会遮住参数内部的障碍。按首个失败点互斥计数，函数调用 1,086，成员读取 719，类型或绑定 357，运算符 252，下标 142，环境量 131，显式转换 126，长度 67，其他 17。位置按各源码包分别计数，不同项目复用的库实现可能出现多次。样例用于说明实际建模成本，未测量新增恒放行、送审或 GT 命中。[冻结清单](manifest.json) · [原始 v2 全库结果](../138-always-passing-auth-v2/REPORT.md)

从仓库根目录核验。第一条只读复算源码索引。其余命令重建到新目录，逐包对齐实验 138 全部计数，并比较逐条记录。

```sh
node experiments/140-detector-a-unencoded-examples/catalog.cjs | cmp - experiments/140-detector-a-unencoded-examples/CHECKS.md
profile_dir=$(mktemp -d)
node experiments/140-detector-a-unencoded-examples/cases.cjs --out "$profile_dir/checks.json.gz"
cmp "$profile_dir/checks.json.gz" experiments/140-detector-a-unencoded-examples/checks.json.gz
```
