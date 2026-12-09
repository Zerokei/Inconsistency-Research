# Astrid fixed / EigenLayer 外部调用授权复核

## 审核结论

本次只审查 Astrid `fixed/RestakedETH.sol`、`fixed/Delegator.sol` 与四个历史 EigenLayer 实现源码的权限衔接，不把任何旧版 `AstridProtocol` 源码补入 `fixed/`。攻击区块的历史实现槽和业务 getter 已由同 run 的 [`astrid/trace-review.md`](../astrid/trace-review.md) 及原始 RPC response 记录绑定；用户要求本次按源代码审核，不因未重查生产状态而阻塞。

在审阅的外部存款、排队提款、完成提款及 withdrawer 路径中，没有发现普通外部调用者可以借 Astrid `Delegator` 或 EigenLayer 接口移动 Astrid / Delegator 资产的授权缺口。无需继续把“EigenLayer 外部调用权限”标为待确认。这个结论限于该调用路径，不保证 Astrid 全系统安全，也不覆盖旧 AstridProtocol 版本、部署角色的实际授予细节或链上配置以外的风险。

## 身份和源码对应

- Astrid fixed 的 `Delegator.sol` 与攻击区块 Delegator 共同实现 `0x0e71a63a94ce1792c4cd13a5003258c1bcab61d1` 的 Sourcify source `Delegator.sol` **逐字节相同**，SHA-256 均为 `9d4df33c49bbd02034f1da956a1cd0bc89bfa5538500e1febb15a068c80ae3b9`。
- Astrid fixed 的 `RestakedETH.sol` 与攻击区块三种 receipt proxy 共用实现 `0x39f3e1a8cfb38e750732d1e99c76979f91574ccb` 的 Sourcify source `RestakedETH.sol` **逐字节相同**，SHA-256 均为 `4c801673f57f0dca15a6a138ae1020ead6e06c1f918945157d01678bcbd6f153`。
- 四份拟作为 fixed context 的 EigenLayer 源码，均来自攻击区块槽位记录的历史实现，并在已存 Sourcify source manifest 中标为 `exact_match` / `runtimeMatch=exact_match` / `creationMatch=exact_match`：StrategyManager `0x5d25eef8cfedaa47d31fe2346726de1c21e342fb`、DelegationManager `0xf97e97649da958d290e84e6d571c32f4b7f475e4`、Slasher `0xef31c292801f24f16479dd83197f1e6aebb8d6d8`、StrategyBaseTVLLimits `0xdfda04f980be6a64e3607c95ca26012ab9aa46d3`。这些 source bundle 位于 [`astrid/sources/`](../astrid/sources/) 并由 [`source-manifest.json`](../astrid/sources/source-manifest.json) 索引。
- `0xa9f08c2d…` 是分离的登记源码地址，`0x4D5B4B9C…` 是受害 Astrid proxy 攻击时的实现。二者旧 AstridProtocol 源码均未在本复核中新增到 `fixed/` 或作为 EigenLayer context。攻击交易是伪 receipt token 提现路径；它本身没有调用 EigenLayer 队列或完成提款流程。

## 资产移动与权限链

| 操作 | 源码行为与权限 | 对普通调用者的影响 |
|---|---|---|
| Astrid Delegator restake | `Delegator.restake` 检查 token、manager、strategy 地址有代码，然后以 `address(this)` 的余额给 StrategyManager 授权并调用 `depositIntoStrategy`；函数要求 `ASTRID_ROLE`（fixed/Delegator.sol:97–117）。初始化/更新时只有设定的 Astrid 协议地址取得该角色（:52–80）。 | 普通 caller 不能直接触发 Delegator 去质押合约余额。 |
| EigenLayer deposit | StrategyManager 的公开 `depositIntoStrategy` 从调用者 `msg.sender` 处 `safeTransferFrom` 资产，并将产生的 shares 记给调用者（`StrategyManager.sol:221–244,693–704`）。 | 普通 caller 只能用自己持有且已授权的 token 存款；本案 Delegator wrapper 调用时，EigenLayer 中 depositor 是 Delegator。 |
| 排队提款 | `Delegator.queueWithdrawal` 限 `ASTRID_ROLE`，读取 Delegator 自己持有的 shares，并以 `address(this)` 作为 staker/depositor 调用 manager（fixed/Delegator.sol:120–175）。StrategyManager 的 `queueWithdrawal` 只削减 `msg.sender` 自己的 shares，`_removeShares` 检查数量不超过该 depositor 余额（`StrategyManager.sol:337–425,722–744`）。 | 外部 caller 不能传入 Astrid Delegator 地址来扣它的 shares；被调用方看到的 `msg.sender` 是 Delegator，且只有获授权 Astrid 合约能让它进入此 wrapper。 |
| 完成提款 / withdrawer | Delegator 的 `completeQueuedWithdrawal` 要求 `ASTRID_ROLE`，并重建队列数据，其中 `depositor=address(this)`、`withdrawer=address(this)`（fixed/Delegator.sol:195–241）。StrategyManager 完成提款时要求当前 caller 等于排队数据中的 `withdrawer`，token 或 shares 交给该 caller（`StrategyManager.sol:450–468,796–850`）。 | 伪造参数或直接公开调用 manager 无法把 Delegator 的 queued withdrawal 导给外部地址；只有 Delegator 自己可以完成，且 wrapper 再由 Astrid role 控制。 |
| Strategy token 转出 | `StrategyBase.deposit` 与 `withdraw` 都有 `onlyStrategyManager`，分别只记账 manager 已转入的 token 和把资产送到 manager 指定 recipient（`StrategyBase.sol:59–61,92–128,135–169`）。TVL limit setter 需要 `onlyUnpauser`（`StrategyBaseTVLLimits.sol:43–45`）。 | 普通调用者不能绕过 StrategyManager 直接让策略向任意地址转出。 |
| 委托与 slashing | `DelegationManager.delegateTo` 以 caller 自己作为 staker；`delegateToBySignature` 校验 staker 签名。增减委托 shares 和 `undelegate` 限 StrategyManager（`DelegationManager.sol:89–139,141–208`）。Slasher 的 `canWithdraw` 是只读检查；middleware 更新需 operator 预先 opt-in，重置 frozen 状态为 owner-only（`Slasher.sol:88–210,272`）。 | 普通 caller 只能管理自己的委托或查询状态；无法修改别人的 manager shares，也不能靠只读 slashing 检查转走资产。 |
| receipt token 转账 / 铸烧 | RestakedETH 的 `mint` 和 `burn(from, amount)` 要求 `MINTER_ROLE`（fixed/RestakedETH.sol:96–115）。ERC-20 `transferFrom`、`transferAllFrom` 均检查 `from` 对 `msg.sender` 的 allowance（:346–376）。Rebase、pause 和升级各由专门角色控制（:125–149）。 | 普通 caller 不能直接为自己铸币、销毁他人余额或转走他人 receipt token；需有 MINTER_ROLE 或用户授权。`burn(from, amount)` 是 minter 的强权限，需作为部署信任边界管理。 |

## 风险判断与剩余边界

在本次覆盖的角色路径里，Delegator 的关键资产动作均由 `ASTRID_ROLE` 闸门控制；EigenLayer manager 仍把 shares 绑定到调用者，完成提款则把 caller 固定为队列中指定的 withdrawer，而 Astrid wrapper 把 withdrawer 固定为 Delegator 自身。Strategy 实现也只接受 StrategyManager 调用。组合后没有发现普通 caller 能经这些外部方法动用 Astrid / Delegator 资产。

剩余的信任边界是 Astrid 协议合约本身被授予 `ASTRID_ROLE` / receipt-token `MINTER_ROLE` 后如何对外暴露调用，以及治理或角色管理员如何授予、撤销权限。Role ID 和 initializer 代码可读，但本次不凭当前或历史 storage 缺省推断其真实部署授予者；也不需要该缺省来判断外部 EigenLayer queue/withdrawer 检查是否可被任意 caller 绕过。旧 AstridProtocol `0xa9…` / `0x4D5…` 的版本问题仍由其对应 case 源码 review 单独处理，绝不将其外部源码包装为 fixed 修复输入。

## 复核依据

- 受害 proxy、攻击 block、Delegator/receipt 地址及 EigenLayer proxy→implementation 历史绑定：[`trace-review.md`](../astrid/trace-review.md)，及旁边 `rpc-attack-block-*-response.json`、`rpc-eigenlayer-core-implementations-at-attack-response.json`、`rpc-restakedeth-implementations-historic-response.json`、`rpc-strategy-implementations-at-attack-response.json`。
- Astrid fixed 源：`datasets/test_cases/dc-eth-0xa9f08c2df8e09b32eefa85f5ec459c040248b06c-01-report/fixed/Delegator.sol`、`RestakedETH.sol`。
- EigenLayer exact-match compiler sources：`misc/fixed-scope-review/2026-10-30-user-scope-and-traces/astrid/sources/<lowercase implementation address>/…`。所有外部源仅作为同一 Astrid/EigenLayer 调用链的 context 候选；不得把旧 AstridProtocol 实现并入 fixed。
