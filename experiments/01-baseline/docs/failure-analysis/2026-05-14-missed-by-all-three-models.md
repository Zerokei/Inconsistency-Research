# 三模型全部漏检的访问控制漏洞清单

> 判定口径：lenient rubric（函数 + AC 类别匹配即算检出）。下列漏洞 Claude Opus 4.7 / GPT Codex 5.3 / GLM-5.1 三个模型在 baseline 中均未检出。

**合计 33 个漏洞**，分布在 25 个项目（Code4rena 28 个 / DeFiHackLabsCVEs 5 个）。


---


## 项目：`Code4rena/2021-09-yaxis`


### [1] `Code4rena/2021-09-yaxis` — 漏洞 `M3`

### 漏洞一（Medium，M3）：`addStrategy` 缺少对 `_vault` 地址的访问控制校验

**漏洞类型**：Lack of AC protection
**严重级别**：Medium（M3）
**函数**：`addStrategy`
**文件**：[Controller.sol:811-843](../../../../../datasets/Code4rena/2021-09-yaxis/source_code/Controller.sol#L811-L843)

```solidity
function addStrategy(
    address _vault,
    address _strategy,
    uint256 _cap,
    uint256 _timeout
)
    external
    notHalted
    onlyStrategist
    onlyStrategy(_strategy)
{
    require(manager.allowedVaults(_vault), "!_vault");
    require(_vaultDetails[_vault].converter != address(0), "!converter");
    // checking if strategy is already added
    require(_vaultStrategies[_strategy] == address(0), "Strategy is already added");
    // get the index of the newly added strategy
    uint256 index = _vaultDetails[_vault].strategies.length;
    // ensure we haven't added too many strategies already
    require(index < maxStrategies, "!maxStrategies");
    // push the strategy to the array of strategies
    _vaultDetails[_vault].strategies.push(_strategy);
    // set the cap
    _vaultDetails[_vault].caps[_strategy] = _cap;
    // set the index
    _vaultDetails[_vault].index[_strategy] = index;
    // store the mapping of strategy to the vault
    _vaultStrategies[_strategy] = _vault;
    if (_timeout > 0) {
        // add it to the harvester
        IHarvester(manager.harvester()).addStrategy(_vault, _strategy, _timeout);
    }
    emit StrategyAdded(_vault, _strategy, _cap);
}
```

**漏洞说明**：

在漏洞被发现时的原始版本中，`addStrategy` 函数缺少对 `_vault` 参数的授权白名单校验（即 `require(manager.allowedVaults(_vault), "!_vault")`）。对比同文件中的 `reorderStrategies` 函数可以看到，该函数已正确添加了 `manager.allowedVaults(_vault)` 校验，而 `addStrategy`（以及 `removeStrategy`）在修复前却没有进行相同的检查。

这意味着，`strategist`（策略师）可以向任意未经授权的 `_vault` 地址添加策略，绕过 Manager 合约对金库白名单的管理。策略师并不需要通过治理流程将某个 Vault 加入白名单，即可将任意策略绑定到该 Vault，进而可能操控未授权金库中的资金流向，或污染 Controller 内部的策略映射状态。

此外，`addStrategy` 中存在 `onlyStrategy(_strategy)` 修饰器（校验策略是否在 Manager 的策略白名单中），而 `removeStrategy` 中缺少该修饰器（见漏洞二），说明两个方向的策略管理操作的访问控制并不对称，这进一步加剧了安全隐患。

**攻击路径（Proof of Concept）**：

1. 攻击前提：攻击者或恶意内部人员拥有 `strategist` 权限（该角色由 Manager 合约管理，低于 `governance` 权限）。
2. 攻击者控制一个未经 `manager.allowedVaults` 授权的金库地址 `_fakeVault`。
3. 攻击者调用 `addStrategy(_fakeVault, _strategy, _cap, _timeout)`：
   - 在修复前，函数不检查 `_fakeVault` 是否在白名单中，直接执行后续逻辑。
   - `_vaultStrategies[_strategy]` 被设置为 `_fakeVault`，一个合法策略与非法金库产生绑定。
   - 如果 `_timeout > 0`，还会进一步调用 `IHarvester.addStrategy(_fakeVault, _strategy, _timeout)`，将污染写入 Harvester 合约。
4. 后续任何依赖 `_vaultStrategies` 映射的操作（如资金调度、收益分配）都可能受到影响，导致协议资金被错误地路由至非法金库。

**修复建议**：

在函数体的入口处（或通过修饰器）添加 `manager.allowedVaults` 白名单校验，确保只有经过治理授权的 Vault 才能被操作：

```solidity
require(manager.allowedVaults(_vault), "!_vault");
```

此修复已在审计后通过 PR #36 合并，即当前源码所呈现的版本。建议同时参考 `reorderStrategies` 函数的实现，保持所有涉及 Vault 操作的函数访问控制逻辑一致。

---


---


### [2] `Code4rena/2021-09-yaxis` — 漏洞 `M3-2`

### 漏洞二（Medium，M3）：`removeStrategy` 缺少对 `_vault` 及 `_strategy` 地址的访问控制校验

**漏洞类型**：Lack of AC protection
**严重级别**：Medium（M3）
**函数**：`removeStrategy`
**文件**：[Controller.sol:885-921](../../../../../datasets/Code4rena/2021-09-yaxis/source_code/Controller.sol#L885-L921)

```solidity
function removeStrategy(
    address _vault,
    address _strategy,
    uint256 _timeout
)
    external
    notHalted
    onlyStrategist
{
    require(manager.allowedVaults(_vault), "!_vault");
    VaultDetail storage vaultDetail = _vaultDetails[_vault];
    // get the index of the strategy to remove
    uint256 index = vaultDetail.index[_strategy];
    // get the index of the last strategy
    uint256 tail = vaultDetail.strategies.length.sub(1);
    // get the address of the last strategy
    address replace = vaultDetail.strategies[tail];
    // replace the removed strategy with the tail
    vaultDetail.strategies[index] = replace;
    // set the new index for the replaced strategy
    vaultDetail.index[replace] = index;
    // remove the duplicate replaced strategy
    vaultDetail.strategies.pop();
    // remove the strategy's index
    delete vaultDetail.index[_strategy];
    // remove the strategy's cap
    delete vaultDetail.caps[_strategy];
    // remove the strategy's balance
    delete vaultDetail.balances[_strategy];
    // remove the mapping of strategy to the vault
    delete _vaultStrategies[_strategy];
    // pull funds from the removed strategy to the vault
    IStrategy(_strategy).withdrawAll();
    // remove the strategy from the harvester
    IHarvester(manager.harvester()).removeStrategy(_vault, _strategy, _timeout);
    emit StrategyRemoved(_vault, _strategy);
}
```

**漏洞说明**：

`removeStrategy` 函数存在两个维度的访问控制缺失：

**第一：原始版本缺少 `manager.allowedVaults` 校验**（与漏洞一同源）

在修复前，`removeStrategy` 与 `addStrategy` 同样缺少对 `_vault` 的白名单校验。策略师可以对任意未授权的 `_vault` 地址执行移除操作，即使该地址从未通过治理被允许，也可能触发 `vaultDetail` 的状态变更，导致数据混乱。

**第二：持续缺少 `onlyStrategy(_strategy)` 修饰器**（与 `addStrategy` 不对称）

对比 `addStrategy` 函数（含有 `onlyStrategy(_strategy)` 修饰器，验证策略是否在 Manager 的策略白名单中），`removeStrategy` 始终缺少对 `_strategy` 参数的等效校验。这种不对称设计意味着：策略师可以传入一个并不在 Manager 策略白名单中的地址作为 `_strategy` 参数，调用 `IStrategy(_strategy).withdrawAll()` 向任意合约发起外部调用，存在任意外部调用风险；同时 `_vaultStrategies` 等映射可能被恶意清除，破坏 Controller 的状态完整性。

`removeStrategy` 函数会对传入的 `_strategy` 地址调用 `IStrategy(_strategy).withdrawAll()`，如果该地址是恶意合约，将导致重入攻击或资金损失；即使该地址是非法但被动的地址，也可能破坏 Controller 的内部状态（策略索引、余额、映射关系等），使协议无法正常运作。

**攻击路径（Proof of Concept）**：

1. 攻击前提：攻击者拥有 `strategist` 权限。
2. 针对第一个问题（修复前）：
   - 攻击者构造一个任意地址 `_fakeVault`（未在白名单中）。
   - 调用 `removeStrategy(_fakeVault, _strategy, _timeout)`，函数不验证 `_fakeVault` 合法性，直接操作 `_vaultDetails[_fakeVault]` 的 storage，写入错误的策略状态数据。
3. 针对第二个问题（持续存在）：
   - 攻击者部署一个恶意合约 `_maliciousStrategy`，该合约实现了 `withdrawAll()` 接口，内部执行重入或资金窃取逻辑。
   - 调用 `removeStrategy(_vault, _maliciousStrategy, _timeout)`，函数不检查 `_maliciousStrategy` 是否在白名单中，直接执行 `IStrategy(_maliciousStrategy).withdrawAll()`，触发恶意合约逻辑。
   - `_vaultStrategies[_maliciousStrategy]` 被清除，后续合法策略的映射关系可能被破坏。

**修复建议**：

1. 针对 `allowedVaults` 缺失（已在 PR #36 中修复）：在函数入口添加 `require(manager.allowedVaults(_vault), "!_vault");`。

2. 针对 `onlyStrategy` 缺失：与 `addStrategy` 保持对称，添加 `onlyStrategy(_strategy)` 修饰器：

```solidity
function removeStrategy(
    address _vault,
    address _strategy,
    uint256 _timeout
)
    external
    notHalted
    onlyStrategist
    onlyStrategy(_strategy)   // 添加此修饰器
{
    require(manager.allowedVaults(_vault), "!_vault");
    // ...
}
```

这样可确保 `addStrategy` 与 `removeStrategy` 在访问控制层面完全对称，防止策略师通过任意外部调用破坏协议状态。

---


---


## 项目：`Code4rena/2022-01-insure`


### [3] `Code4rena/2022-01-insure` — 漏洞 `H1`

### 漏洞一（High，H1）：`utilize` 函数缺乏访问控制保护
**漏洞类型**：Lack of AC protection
**严重级别**：High（H1）
**函数**：`utilize`
**文件**：[Vault.sol:L8029-L8039](../../../../../datasets/Code4rena/2022-01-insure/source_code/Vault.sol#L8029-L8039)

```solidity
function utilize() external override returns (uint256 _amount) {
    if (keeper != address(0)) {
        require(msg.sender == keeper, "ERROR_NOT_KEEPER");
    }
    _amount = available(); //balance
    if (_amount > 0) {
        IERC20(token).safeTransfer(address(controller), _amount);
        balance -= _amount;
        controller.earn(address(token), _amount);
    }
}
```

**漏洞说明**：

`utilize()` 函数的设计意图是允许由 `keeper` 地址触发，将 Vault 中所有可用余额（`available()`）转移至 `controller` 合约并调用 `controller.earn()` 进行收益策略操作。然而，访问控制逻辑存在严重缺陷：**仅当 `keeper != address(0)` 时才校验调用者身份**；若 `keeper` 未被设置（即保持默认值 `address(0)`），则任意外部账户均可无限制地调用此函数。

合约注释本身已暴露该问题：
```
address public keeper; //keeper can operate utilize(), if address zero, anyone can operate.
```

这意味着在 `keeper` 被显式配置之前（通过 `setKeeper()` 由 owner 设置），协议处于完全开放状态，任何人都可以触发资金转移至 controller。此外，即便 `controller` 是受信任的合约，攻击者也可通过反复触发 `utilize()` 干扰协议的资金调度节奏，或在协议刚部署、`keeper` 尚未配置期间抢先操作。

**攻击路径（Proof of Concept）**：

1. 协议部署后，owner 尚未调用 `setKeeper()` 配置 keeper 地址（`keeper == address(0)`）。
2. 攻击者（任意地址）直接调用 `Vault.utilize()`。
3. 由于 `keeper == address(0)`，`if` 条件为假，访问控制检查被完全跳过。
4. `available()` 返回 Vault 当前余额，所有资金通过 `safeTransfer` 转入 `controller`，并触发 `controller.earn()`。
5. 攻击者无需任何权限即完成了对资金调度的干预，影响正常的流动性管理策略。

**修复建议**：

将访问控制改为强制要求，无论 `keeper` 是否为零地址均需执行身份验证。可采用以下方案之一：

- **方案 A**：在构造函数中将 `keeper` 初始化为合约 owner 地址，确保从部署起即有访问限制。
- **方案 B**：修改 `utilize()` 中的访问控制逻辑，使其同时检查 `keeper` 或 `owner`：
  ```solidity
  require(
      msg.sender == keeper || msg.sender == ownership.owner(),
      "ERROR_NOT_AUTHORIZED"
  );
  ```
- **方案 C**：添加部署后必须执行的 `keeper` 初始化检查，或在条件判断改为：当 `keeper` 为零地址时，限制仅 owner 可调用，而非开放给所有人。

---


---


## 项目：`Code4rena/2022-05-rubicon`


### [4] `Code4rena/2022-05-rubicon` — 漏洞 `M3`

### 漏洞一（Medium，M3）：`offer` 函数缺乏访问控制保护

**漏洞类型**：Lack of AC protection
**严重级别**：Medium（M3）
**函数**：`offer`
**文件**：[RubiconMarket.sol:L1249-L1261](../../../../../datasets/Code4rena/2022-05-rubicon/source_code/RubiconMarket.sol#L1249-L1261)

```solidity
// Make a new offer. Takes funds from the caller into market escrow.
//
// If matching is enabled:
//     * creates new offer without putting it in
//       the sorted list.
//     * available to authorized contracts only!
//     * keepers should call insert(id,pos)
//       to put offer in the sorted list.
//
// If matching is disabled:
//     * calls expiring market's offer().
//     * available to everyone without authorization.
//     * no sorting is done.
//
function offer(
    uint256 pay_amt, //maker (ask) sell how much
    ERC20 pay_gem, //maker (ask) sell which token
    uint256 buy_amt, //taker (ask) buy how much
    ERC20 buy_gem //taker (ask) buy which token
) public override returns (uint256) {
    require(!locked, "Reentrancy attempt");

        function(uint256, ERC20, uint256, ERC20) returns (uint256) fn
     = matchingEnabled ? _offeru : super.offer;
    return fn(pay_amt, pay_gem, buy_amt, buy_gem);
}
```

**漏洞说明**：

代码注释明确写道：当 `matchingEnabled == true` 时，该 `offer` 重载版本（四参数形式）**仅限授权合约调用（available to authorized contracts only!）**，普通用户应通过带 `pos` 参数的五/六参数版本（L1264、L1274）挂单。然而，函数声明为 `public`，且没有附加 `auth` 或任何白名单修饰符，只有一个 `!locked` 重入检查。

当 `matchingEnabled == true` 时，该函数会将挂单放入**未排序列表**（`_head` 链表），而不进行即时撮合。这类"未排序挂单"需要 Keeper 稍后调用 `insert(id, pos)` 才能进入有序报价列表参与正常撮合。设计者本意是只有可信合约（如 RubiconRouter 代理）才能走此路径，以保证未排序挂单的及时处理；但任意 EOA 或恶意合约都可以直接调用该函数，从而：

1. 绕过五/六参数版本的 `can_offer` 修饰符所施加的额外检查（如 `_dust` 粉尘限额），提交不符合市场规范的挂单；
2. 向未排序列表中塞入大量挂单，造成 Keeper 排序负担，或故意使报价停留在未排序状态而不被撮合，干扰市场正常运行；
3. 与 `insert` 漏洞联动，完整操控从挂单创建到入队的全过程，无需任何授权。

**攻击路径（Proof of Concept）**：

1. 攻击者持有少量 TokenA，调用合约 `approve(RubiconMarket, amount)` 授权代币；
2. 攻击者直接调用四参数 `offer(pay_amt, TokenA, buy_amt, TokenB)`，此时 `matchingEnabled == true`，函数路由至 `_offeru`，挂单进入未排序列表（`_head` 指针），资金从攻击者账户转入合约托管；
3. 由于没有 `auth` 检查，步骤 2 成功；正常用户挂单时需通过五参数版本进行撮合，而攻击者挂单悄悄停留在未排序列表中；
4. 攻击者可重复此操作，用粉尘金额（低于 `_dust` 阈值）批量污染未排序列表，使 Keeper 需要消耗大量 gas 逐一处理（DoS Keeper 节点）；
5. 或者结合 `insert` 漏洞（见漏洞二），攻击者自行以不当 `pos` 将挂单插入有序列表，破坏报价排序，影响撮合公平性。

**修复建议**：

为四参数 `offer` 函数添加 `auth` 修饰符（或等效的授权白名单检查），确保仅合约 owner 及已授权合约（如 RubiconRouter）可调用该路径：

```solidity
function offer(
    uint256 pay_amt,
    ERC20 pay_gem,
    uint256 buy_amt,
    ERC20 buy_gem
) public override auth returns (uint256) {   // 新增 auth
    require(!locked, "Reentrancy attempt");
    function(uint256, ERC20, uint256, ERC20) returns (uint256) fn
        = matchingEnabled ? _offeru : super.offer;
    return fn(pay_amt, pay_gem, buy_amt, buy_gem);
}
```

若希望对 `matchingEnabled == false` 的场景保持开放，可只在 `matchingEnabled == true` 分支内加入授权校验：

```solidity
if (matchingEnabled) {
    require(isAuthorized(msg.sender), "ds-auth-unauthorized");
    return _offeru(pay_amt, pay_gem, buy_amt, buy_gem);
}
return super.offer(pay_amt, pay_gem, buy_amt, buy_gem);
```

---


---


## 项目：`Code4rena/2022-08-mimo`


### [5] `Code4rena/2022-08-mimo` — 漏洞 `H4`

### 漏洞二（High，H4）：`execute` — 通过构造畸形 calldata 绕过 selector 权限校验

**漏洞类型**：Incorrect permissions
**严重级别**：High（H4）
**函数**：`execute`
**文件**：[MIMOProxy.sol:L603-L650](../../../../../datasets/Code4rena/2022-08-mimo/source_code/MIMOProxy.sol#L603-L650)

```solidity
function execute(address target, bytes calldata data) public payable override returns (bytes memory response) {
    // Check that the caller is either the owner or an envoy.
    if (owner != msg.sender) {
      bytes4 selector;
      assembly {
        selector := calldataload(data.offset)
      }
      if (!_permissions[msg.sender][target][selector]) {
        revert CustomErrors.EXECUTION_NOT_AUTHORIZED(owner, msg.sender, target, selector);
      }
    }

    // Check that the target is a valid contract.
    if (target.code.length == 0) {
      revert CustomErrors.TARGET_INVALID(target);
    }

    // Save the owner address in memory. This local variable cannot be modified during the DELEGATECALL.
    address owner_ = owner;

    // Reserve some gas to ensure that the function has enough to finish the execution.
    uint256 stipend = gasleft() - minGasReserve;

    // Delegate call to the target contract.
    bool success;
    (success, response) = target.delegatecall{ gas: stipend }(data);

    // Check that the owner has not been changed.
    if (owner_ != owner) {
      revert CustomErrors.OWNER_CHANGED(owner_, owner);
    }

    // Log the execution.
    emit Execute(target, data, response);

    // Check if the call was successful or not.
    if (!success) {
      // If there is return data, the call reverted with a reason or a custom error.
      if (response.length > 0) {
        assembly {
          let returndata_size := mload(response)
          revert(add(32, response), returndata_size)
        }
      } else {
        revert CustomErrors.EXECUTION_REVERTED();
      }
    }
  }
```

**漏洞说明**：

`execute` 函数为非 owner 的 envoy 调用者提供权限校验：通过内联汇编 `calldataload(data.offset)` 从 calldata 中读取 4 字节作为 `selector`，然后查询 `_permissions[msg.sender][target][selector]` 判断是否有授权。

漏洞的根源在于 `calldataload(data.offset)` 的行为：EVM 的 `calldataload` 指令从指定偏移量开始读取 **32 字节**（一个完整的 word），并将其左对齐赋值给 `bytes4 selector`（取前 4 字节）。此处 `data.offset` 是 `data` 在整个 calldata 中的起始偏移量，而非相对于 ABI 编码 `data` 参数内容的偏移量。

在 Solidity ABI 编码中，`bytes calldata data` 参数的实际内容位于 calldata 的特定位置，而 `data.offset` 直接指向 bytes 数据的原始起始位置。攻击者可以构造特殊的 calldata，使得 `calldataload(data.offset)` 读取到的前 4 字节（用于权限检查的 selector）与实际 `delegatecall` 执行时 EVM 解析的函数选择器不一致——即通过填充额外的字节偏移实际数据，让权限检查通过一个已授权的无害 selector，而 `delegatecall` 实际执行的是另一个未授权的高权限函数。

**攻击路径（Proof of Concept）**：

1. 假设 owner 给 envoy 授权了函数 `safeTransfer(address,uint256)` (selector `0xa9059cbb`) 对目标合约 `target` 的调用权限。
2. 攻击者（envoy）构造畸形 calldata：在 `data` 参数的字节序列前面插入 4 个额外的填充字节（使得 `calldataload(data.offset)` 读出的前 4 字节恰好是 `0xa9059cbb`），但 `data` 实际内容（发送给 `delegatecall` 的完整字节）对应的是另一个未授权函数（如 `transferOwnership(address)`，selector `0xf2fde38b`）。
3. 权限检查时，读取到的是伪造的已授权 selector `0xa9059cbb`，检查通过；但 `delegatecall` 实际执行时，目标合约解析到的函数选择器为 `0xf2fde38b`，从而调用了未授权的函数。
4. 攻击者借此提升权限，执行代理合约中的任意操作，乃至接管代理合约所有权。

**修复建议**：

应使用 Solidity 的原生方式从 `data` 参数中提取 selector，而非通过汇编读取 calldata 原始偏移，以确保读取的内容与实际执行内容一致：

```solidity
bytes4 selector = bytes4(data[:4]);
```

或等价的：

```solidity
bytes4 selector = bytes4(data[0]) | (bytes4(data[1]) >> 8) | (bytes4(data[2]) >> 16) | (bytes4(data[3]) >> 24);
```

更简洁的标准写法为：

```solidity
bytes4 selector;
assembly {
    selector := calldataload(add(data.offset, 0x20))
}
```

（注意：具体修正方式取决于 calldata 布局，关键是确保权限检查时读取的 selector 与 `delegatecall` 实际接收到的 selector 完全一致。建议直接使用 `bytes4(data)` 的 Solidity 原生切片，并添加 `data.length >= 4` 的长度校验。）

---


---


## 项目：`Code4rena/2022-09-quickswap`


### [6] `Code4rena/2022-09-quickswap` — 漏洞 `H1`

### 漏洞一（High，H1）：`mint` 缺少调用者身份验证

**漏洞类型**：Lack of AC protection
**严重级别**：High（H1）
**函数**：`mint`
**文件**：[AlgebraPool.sol:L3565-L3634](../../../../../datasets/Code4rena/2022-09-quickswap/source_code/AlgebraPool.sol#L3565-L3634)

```solidity
function mint(
  address sender,
  address recipient,
  int24 bottomTick,
  int24 topTick,
  uint128 liquidityDesired,
  bytes calldata data
)
  external
  override
  lock
  onlyValidTicks(bottomTick, topTick)
  returns (
    uint256 amount0,
    uint256 amount1,
    uint128 liquidityActual
  )
{
  require(liquidityDesired > 0, 'IL');
  {
    (int256 amount0Int, int256 amount1Int, ) = _getAmountsForLiquidity(
      bottomTick,
      topTick,
      int256(liquidityDesired).toInt128(),
      globalState.tick,
      globalState.price
    );

    amount0 = uint256(amount0Int);
    amount1 = uint256(amount1Int);
  }

  uint256 receivedAmount0;
  uint256 receivedAmount1;
  {
    if (amount0 > 0) receivedAmount0 = balanceToken0();
    if (amount1 > 0) receivedAmount1 = balanceToken1();
    IAlgebraMintCallback(msg.sender).algebraMintCallback(amount0, amount1, data);
    if (amount0 > 0) require((receivedAmount0 = balanceToken0() - receivedAmount0) > 0, 'IIAM');
    if (amount1 > 0) require((receivedAmount1 = balanceToken1() - receivedAmount1) > 0, 'IIAM');
  }

  liquidityActual = liquidityDesired;
  if (receivedAmount0 < amount0) {
    liquidityActual = uint128(FullMath.mulDiv(uint256(liquidityActual), receivedAmount0, amount0));
  }
  if (receivedAmount1 < amount1) {
    uint128 liquidityForRA1 = uint128(FullMath.mulDiv(uint256(liquidityActual), receivedAmount1, amount1));
    if (liquidityForRA1 < liquidityActual) {
      liquidityActual = liquidityForRA1;
    }
  }

  require(liquidityActual > 0, 'IIL2');

  {
    (, int256 amount0Int, int256 amount1Int) = _updatePositionTicksAndFees(recipient, bottomTick, topTick, int256(liquidityActual).toInt128());

    require((amount0 = uint256(amount0Int)) <= receivedAmount0, 'IIAM2');
    require((amount1 = uint256(amount1Int)) <= receivedAmount1, 'IIAM2');
  }

  if (receivedAmount0 > amount0) {
    TransferHelper.safeTransfer(token0, sender, receivedAmount0 - amount0);
  }
  if (receivedAmount1 > amount1) {
    TransferHelper.safeTransfer(token1, sender, receivedAmount1 - amount1);
  }
  emit Mint(msg.sender, recipient, bottomTick, topTick, liquidityActual, amount0, amount1);
}
```

**漏洞说明**：

`mint` 函数是完全开放的 `external` 函数，没有任何限制 `msg.sender` 身份的访问控制。其设计意图是：只有经过 canonical `AlgebraFactory` 部署的合法路由合约（如 `NonfungiblePositionManager`）才应调用池子的 `mint`，并在 `algebraMintCallback` 回调中提供所需代币。

接口文档（`IAlgebraMintCallback`）在注释中明确要求：

> "The caller of this method **must be checked** to be a AlgebraPool deployed by the canonical AlgebraFactory."

然而，`mint` 函数本身并未对 `msg.sender` 做任何白名单校验或工厂地址验证。任何外部账户（EOA）或任意合约均可直接调用此函数。由于代币结算依赖 `msg.sender` 实现的 `algebraMintCallback`，攻击者只需部署一个实现了该回调接口的恶意合约，便可完全控制回调行为。

更危险的是，`sender` 参数由调用者自由传入。在回调执行后，若 `receivedAmount0 > amount0` 或 `receivedAmount1 > amount1`（即池子收到超额代币），超出部分会通过 `TransferHelper.safeTransfer` 退还至 `sender` 地址。这意味着攻击者可以将 `sender` 设为任意地址（包括已授权给池子或路由合约的受害者地址），进而利用回调中 `transferFrom` 调用将受害者资金转入池中，再以 `sender` 身份取回多余部分，或直接将受害者的代币注入池子为攻击者的流动性头寸服务。

**攻击路径（Proof of Concept）**：

假设受害者 Alice 已向某路由合约（`Router`）授权了大量 token0：

1. 攻击者部署恶意合约 `Attacker`，实现 `IAlgebraMintCallback` 接口。
2. `Attacker.algebraMintCallback` 的实现为：从 Alice 的账户（通过 `transferFrom`）或从其他已授权地址窃取代币，转入池子以满足 `mint` 的资金要求。
3. 攻击者调用 `AlgebraPool.mint(aliceAddress, attackerAddress, bottomTick, topTick, largeAmount, data)`：
   - `sender = aliceAddress`（受害者，将被用于接收"退款"但实际上是被利用）
   - `recipient = attackerAddress`（攻击者获得流动性头寸）
4. 池子调用 `Attacker.algebraMintCallback(...)`，恶意回调将 Alice 已授权给路由合约的 token0/token1 通过 `transferFrom` 转入池子。
5. 池子记录 `attackerAddress` 获得的流动性头寸，攻击者随后可调用 `burn` + `collect` 提取这些代币。
6. 净效果：攻击者零成本获得流动性头寸，Alice 的代币被盗。

此外，即使没有利用受害者授权，攻击者也可以通过该路径绕过正常路由逻辑，以非预期方式操纵池子状态（如向指定 tick 范围注入极端流动性，影响价格或套利）。

**修复建议**：

1. **白名单校验**：在 `mint` 函数开头添加对 `msg.sender` 的校验，确保调用者是由 canonical `AlgebraFactory` 部署的合法合约：
   ```solidity
   require(IAlgebraFactory(factory).poolByPair(...) == address(this) ||
           isWhitelistedCaller(msg.sender), 'NOT_AUTHORIZED');
   ```
   或更直接地，维护一个经工厂授权的调用者白名单：
   ```solidity
   require(IAlgebraFactory(factory).isDeployer(msg.sender), 'ICA');
   ```

2. **回调验证**：在回调合约（如 `NonfungiblePositionManager`）的 `algebraMintCallback` 实现中，严格验证 `msg.sender` 是已知的、由 canonical factory 部署的合法池子合约，防止任意合约伪造回调：
   ```solidity
   function algebraMintCallback(...) external override {
       address pool = IAlgebraFactory(factory).poolByPair(token0, token1);
       require(msg.sender == pool, 'Unauthorized callback caller');
       // ...
   }
   ```

3. **参考 Uniswap V3 的修复实践**：Uniswap V3 的 `NonfungiblePositionManager` 在 `uniswapV3MintCallback` 中通过 `CallbackValidation.verifyCallback` 验证回调来源，确保只有合法池子才能触发资金转移，`AlgebraPool` 应采用相同的防御模式。

---


---


## 项目：`Code4rena/2022-10-holograph`


### [7] `Code4rena/2022-10-holograph` — 漏洞 `H3`

### 漏洞一（High，H3）：`isOwner` 所有者身份验证逻辑存在权限提升缺陷

**漏洞类型**：Privilege Escalation
**严重级别**：High（H3）
**函数**：`isOwner`
**文件**：[ERC721H.sol:L9453-L9463](../../../../../datasets/Code4rena/2022-10-holograph/source_code/ERC721H.sol#L9453-L9463)

```solidity
function isOwner() external view returns (bool) {
    if (msg.sender == holographer()) {
      return msgSender() == _getOwner();
    } else {
      return msg.sender == _getOwner();
    }
}

function isOwner(address wallet) external view returns (bool) {
    return wallet == _getOwner();
}
```

辅助函数（同文件）：

```solidity
// The Holographer passes original msg.sender via calldata. This function extracts it.
function msgSender() internal pure returns (address sender) {
    assembly {
        sender := calldataload(sub(calldatasize(), 0x20))
    }
}
```

**漏洞说明**：

`isOwner()` 的设计意图是区分两种调用场景：

1. **经由 Holographer 代理调用**（`msg.sender == holographer()`）：此时真正的调用者由 Holographer 附加在 calldata 末尾传入，通过 `msgSender()` 从 `calldataload(calldatasize() - 0x20)` 中读取。
2. **直接调用**（`msg.sender != holographer()`）：此时直接比较 `msg.sender` 与 owner 地址。

漏洞的核心在于 `msgSender()` 无条件地从 calldata 末尾读取最后 32 字节作为"真实调用者"，但该机制**仅在 Holographer 代理调用时才有语义保证**。任何外部账户（EOA）或合约可以在直接调用 ERC721H 时，**手动在 calldata 末尾追加任意 32 字节地址**，从而绕过所有者检查。

具体而言，当外部攻击者直接调用 ERC721H 合约（而非通过 Holographer），且将 `msg.sender` 伪造与 `holographer()` 地址相同，或在满足 `msg.sender == holographer()` 分支的情况下向 calldata 末尾附加 owner 地址时，`msgSender()` 将返回攻击者指定的任意地址，而非实际调用者。

此外，在 `HolographOperator.unbondUtilityToken()` 中，外部合约可通过实现 `isOwner(address)` 返回 `true`（无限制），从而让攻击者以任意"合约 operator"名义发起解绑操作，窃取质押的 HLG 代币。

**攻击路径（Proof of Concept）**：

1. **场景一：直接调用 ERC721H 附加伪造 calldata**

   攻击者部署一个辅助合约，使其地址恰好与目标 ERC721H 合约存储槽 `_holographerSlot` 中记录的 `holographer` 地址相同（或攻击者以低级 `call` 向 ERC721H 发送调用，将 `msg.sender` 设为 holographer 地址，这在普通 EOA 不可行，但若攻击者控制了 holographer 合约或能模拟其行为，则可行）。

   更直接的利用路径：攻击者直接构造一笔对 ERC721H 的调用，在标准 ABI 编码的 calldata 之后额外附加 owner 地址的 32 字节。当 `msg.sender == holographer()` 成立时，`msgSender()` 会读取攻击者伪造的末尾地址，使 `isOwner()` 返回 `true`。

2. **场景二：通过 `unbondUtilityToken` 盗取质押代币**

   ```
   攻击者（EOA）
     └─► HolographOperator.unbondUtilityToken(maliciousContract, recipient)
           ├─ require(_bondedOperators[maliciousContract] != 0)  // 需提前质押
           ├─ msg.sender != operator  →  进入合约所有者验证分支
           ├─ require(_isContract(maliciousContract))  // 攻击者部署的合约
           └─ require(Ownable(maliciousContract).isOwner(msg.sender))
                 // 恶意合约实现 isOwner(address) 始终返回 true
                 →  验证通过，_bondedAmounts[maliciousContract] 转给 recipient
   ```

   攻击者部署一个实现了 `isOwner(address) returns (true)` 的恶意合约，以该合约作为 operator 进行质押，随后调用 `unbondUtilityToken`，将质押代币转移至任意 `recipient` 地址。

3. **场景三：calldata 注入绕过 `onlyOwner` 守卫（若有对外调用链）**

   由于 `msgSender()` 仅读取 calldata 末尾而不验证来源，任何直接调用 ERC721H 的调用者只需在 calldata 末尾附加 owner 地址，即可在 `msg.sender == holographer()` 分支下通过所有者验证，进而调用受 `onlyOwner` 修饰器保护的函数。

**修复建议**：

1. **禁止直接调用 ERC721H 时使用 calldata 尾部数据作为身份依据**：`msgSender()` 应仅在通过 Holographer 调用时使用，且 Holographer 本身必须负责确保追加数据的真实性。建议在 Holographer 层对 appended sender 进行签名验证或采用可信的 `_msgSender()` 传递机制（如 EIP-2771 元交易标准）。

2. **为 `isOwner()` 增加仅限 holographer 调用的访问控制**：
   ```solidity
   function isOwner() external view returns (bool) {
       require(msg.sender == holographer(), "ERC721: holographer only");
       return msgSender() == _getOwner();
   }
   ```
   或将 `onlyOwner` 修饰器中的 calldata 读取逻辑统一管理，避免公开暴露。

3. **`unbondUtilityToken` 中的 `isOwner` 调用应改为更可信的所有权验证方式**：例如使用 OpenZeppelin `Ownable.owner()` 直接比较，而非依赖可被任意实现的接口函数。

4. **在 Holographer 追加 sender 前，对 calldata 长度进行严格校验**，确保仅 Holographer 授权的调用才能携带有效的末尾地址数据。

---


---


## 项目：`Code4rena/2023-01-ondo`


### [8] `Code4rena/2023-01-ondo` — 漏洞 `V-1`

### 漏洞1（Medium，M-01）：`completeRedemptions` KYC 检查导致已销毁代币用户资金永久锁定

**漏洞类型**：Incorrect Permissions / 过度限制的访问控制（KYC 检查错误嵌入管理员函数）
**严重级别**：Medium（M-01）
**函数**：`completeRedemptions`
**文件**：[CashManager.sol:L5246-L5266](../../../../../datasets/Code4rena/2023-01-ondo/source_code/CashManager.sol#L5246-L5266)

```solidity
function completeRedemptions(
  address[] calldata redeemers,
  address[] calldata refundees,
  uint256 collateralAmountToDist,
  uint256 epochToService,
  uint256 fees
) external override updateEpoch onlyRole(MANAGER_ADMIN) {
  _checkAddressesKYC(redeemers);
  _checkAddressesKYC(refundees);
  if (epochToService >= currentEpoch) {
    revert MustServicePastEpoch();
  }
  // Calculate the total quantity of shares tokens burned w/n an epoch
  uint256 refundedAmt = _processRefund(refundees, epochToService);
  uint256 quantityBurned = redemptionInfoPerEpoch[epochToService]
    .totalBurned - refundedAmt;
  uint256 amountToDist = collateralAmountToDist - fees;
  _processRedemption(redeemers, amountToDist, quantityBurned, epochToService);
  collateral.safeTransferFrom(assetSender, feeRecipient, fees);
  emit RedemptionFeesCollected(feeRecipient, fees, epochToService);
}
```

**漏洞说明**：

`completeRedemptions` 是仅供 `MANAGER_ADMIN` 调用的管理员特权函数，用于在某个 epoch 结束后向已销毁 CASH 代币的用户分发抵押品，或向无法完成赎回的用户退还 CASH。

然而，该函数在执行前对 `redeemers` 和 `refundees` 数组中的每个地址调用 `_checkAddressesKYC`，若任何一个地址已从 KYC 注册表中移除（例如被制裁或主动注销），则整个交易将以 `KYCCheckFailed` 回滚。

这造成如下权限缺陷：

- 用户在调用 `requestRedemption` 时持有有效 KYC，其 CASH 代币已在该步骤中被**不可逆地销毁**（`cash.burnFrom`）。
- 在管理员处理该 epoch 的 `completeRedemptions` 之前，若用户的 KYC 状态被撤销，管理员**既无法向其发放抵押品，也无法向其退还 CASH**（因为退款函数 `_processRefund` 中通过 `cash.mint` 重新铸币，而这同样受 KYC 检查阻止）。
- 受影响用户的资金（抵押品份额）将永久锁定在协议中，无法通过任何正常途径取回。

从访问控制角度看，问题在于：一个本应具备**紧急处置权限**的管理员函数，却被不当地施加了与普通用户相同的 KYC 限制，导致管理员在关键场景下无法行使其角色权限所赋予的能力。

**攻击路径（Proof of Concept）**：

1. 用户 Alice 通过 KYC 验证，持有一定数量的 CASH 代币。
2. Alice 调用 `requestRedemption(amountCashToRedeem)`，合约记录她的销毁数量并执行 `cash.burnFrom(Alice, amount)`，CASH 代币被永久销毁。
3. 在当前 epoch 结束、管理员调用 `completeRedemptions` 处理该 epoch 之前，Alice 因违规被 KYC 注册表移除，`getKYCStatus(Alice) == false`。
4. 管理员尝试调用 `completeRedemptions([Alice], [], collateralAmount, epoch, fees)`——函数在 `_checkAddressesKYC([Alice])` 处回滚，错误为 `KYCCheckFailed`。
5. 管理员同样无法将 Alice 放入 `refundees` 列表进行退款，原因相同：`_checkAddressesKYC` 同样拦截。
6. Alice 的 CASH 已销毁，对应抵押品永久滞留在 `assetSender` 账户中无法分发，Alice 无法取回任何资产。

**修复建议**：

将 KYC 检查从 `completeRedemptions` 管理员函数中移除。`MANAGER_ADMIN` 是受信任的特权角色，已由 `onlyRole(MANAGER_ADMIN)` 修饰符保护；其执行赎回/退款的操作不应受用户级别的 KYC 限制约束。若需保留 KYC 校验语义，应仅在用户发起请求的入口函数 `requestRedemption` 中执行，而非在管理员结算函数中重复施加：

```solidity
function completeRedemptions(
  address[] calldata redeemers,
  address[] calldata refundees,
  uint256 collateralAmountToDist,
  uint256 epochToService,
  uint256 fees
) external override updateEpoch onlyRole(MANAGER_ADMIN) {
  // 移除以下两行 KYC 检查：
  // _checkAddressesKYC(redeemers);
  // _checkAddressesKYC(refundees);
  if (epochToService >= currentEpoch) {
    revert MustServicePastEpoch();
  }
  // ... rest of function
}
```

---


---


## 项目：`Code4rena/2023-05-maia`


### [9] `Code4rena/2023-05-maia` — 漏洞 `H1`

### 漏洞一（High，H1）：`manage` — Port Strategy 可操作已停用的策略代币

**漏洞类型**：Lack of AC protection
**严重级别**：High（H1）
**函数**：`manage`
**文件**：[BranchPort.sol:1248-1259](../../../../../datasets/Code4rena/2023-05-maia/source_code/BranchPort.sol#L1248-L1259)

```solidity
function manage(address _token, uint256 _amount) external requiresPortStrategy(_token) {
    if (_amount > _excessReserves(_token)) revert InsufficientReserves();

    _checkTimeLimit(_token, _amount);

    getStrategyTokenDebt[_token] += _amount;
    getPortStrategyTokenDebt[msg.sender][_token] += _amount;

    _token.safeTransfer(msg.sender, _amount);

    emit DebtCreated(msg.sender, _token, _amount);
}
```

**漏洞说明**：

`manage` 函数仅通过 `requiresPortStrategy(_token)` 修饰符检查调用者是否为已注册的 Port Strategy（即 `isPortStrategy[msg.sender][_token] == true`），但未检查 `_token` 是否仍为活跃的策略代币（`isStrategyToken[_token] == true`）。

合约管理员可通过 `toggleStrategyToken(_token)` 停用某个策略代币，将 `isStrategyToken[_token]` 设为 `false`。然而，停用策略代币并不会自动更新 `isPortStrategy` 映射。因此，已注册的 Port Strategy 在代币停用后仍可调用 `manage` 提取资产。

相比之下，`replenishReserves` 函数在第一行即检查 `if (!isStrategyToken[_token]) revert UnrecognizedStrategyToken()`，存在明显的不对称防护。

**攻击路径（Proof of Concept）**：

1. 管理员通过 `addStrategyToken(tokenA, ratio)` 将 `tokenA` 添加为策略代币，通过 `addPortStrategy(strategyX, tokenA, limit)` 注册 Port Strategy。
2. 管理员发现 `tokenA` 存在风险，调用 `toggleStrategyToken(tokenA)` 停用该代币（`isStrategyToken[tokenA] = false`）。
3. 此时 `isPortStrategy[strategyX][tokenA]` 仍为 `true`，`strategyX` 依然可以调用 `manage(tokenA, amount)`。
4. `requiresPortStrategy` 修饰符通过验证，但 `isStrategyToken` 检查被绕过。
5. `strategyX` 成功从 Port 提取 `tokenA`，绕过了管理员的停用决策，导致资金损失或协议状态不一致。

**修复建议**：在 `manage` 函数中增加对 `isStrategyToken[_token]` 的验证，或在 `requiresPortStrategy` 修饰符中同时检查代币是否为活跃策略代币：

```solidity
if (!isStrategyToken[_token]) revert UnrecognizedStrategyToken();
```

---


---


### [10] `Code4rena/2023-05-maia` — 漏洞 `H18`

### 漏洞二（High，H18）：`_receiveAddBridgeAgent` — 未验证 Root Bridge Agent 的授权状态

**漏洞类型**：Lack of AC protection
**严重级别**：High（H18）
**函数**：`createBridgeAgent`（内部通过 `_receiveAddBridgeAgent` 调用）
**文件**：[CoreBranchRouter.sol:1611-1641](../../../../../datasets/Code4rena/2023-05-maia/source_code/CoreBranchRouter.sol#L1611-L1641)

```solidity
function _receiveAddBridgeAgent(
    address _newBranchRouter,
    address _branchBridgeAgentFactory,
    address _rootBridgeAgent,
    address _rootBridgeAgentFactory,
    uint128 _remoteExecutionGas
) internal virtual {
    //Check if msg.sender is a valid BridgeAgentFactory
    if (!IBranchPort(localPortAddress).isBridgeAgentFactory(_branchBridgeAgentFactory)) {
        revert UnrecognizedBridgeAgentFactory();
    }

    //Create Token
    address newBridgeAgent = IBranchBridgeAgentFactory(_branchBridgeAgentFactory).createBridgeAgent(
        _newBranchRouter, _rootBridgeAgent, _rootBridgeAgentFactory
    );

    //Check BridgeAgent Address
    if (!IBranchPort(localPortAddress).isBridgeAgent(newBridgeAgent)) {
        revert UnrecognizedBridgeAgent();
    }

    //Encode Data
    bytes memory data = abi.encode(newBridgeAgent, _rootBridgeAgent);

    //Pack FuncId
    bytes memory packedData = abi.encodePacked(bytes1(0x04), data);

    //Send Cross-Chain request
    IBranchBridgeAgent(localBridgeAgentAddress).performSystemCallOut(address(this), packedData, _remoteExecutionGas, 0);
}
```

**漏洞说明**：

`_receiveAddBridgeAgent` 在创建新的 Branch Bridge Agent 时，仅校验了 `_branchBridgeAgentFactory` 是否为已注册的工厂地址，但对传入的 `_rootBridgeAgent` 参数完全没有验证。

在正常流程中，Root Bridge Agent 需要通过 `approveBranchBridgeAgent(_branchChainId)` 由管理员提前批准，设置 `isBranchBridgeAgentAllowed[_branchChainId] = true`。然而，`_receiveAddBridgeAgent` 没有核查 `_rootBridgeAgent` 是否已被对应的 Root Bridge Agent 授权允许（即检查 `IRootBridgeAgent(_rootBridgeAgent).isBranchBridgeAgentAllowed(chainId)`）。

这意味着攻击者可以通过跨链消息传递任意 `_rootBridgeAgent` 地址，在分支链上为该地址创建 Branch Bridge Agent，从而将分支链桥接代理与恶意或未经授权的 Root Bridge Agent 关联，破坏系统的信任模型。

**攻击路径（Proof of Concept）**：

1. 攻击者在目标分支链上持有一个合法的 Bridge Agent Factory 地址（通过合法注册或其他手段）。
2. 攻击者构造跨链消息，将 `funcId = 0x02`，`_rootBridgeAgent` 设置为攻击者控制的恶意合约地址，`_branchBridgeAgentFactory` 设置为已注册的合法工厂。
3. 消息到达分支链的 `anyExecuteNoSettlement`，调用 `_receiveAddBridgeAgent`。
4. 由于 `_branchBridgeAgentFactory` 合法，通过工厂检查，`createBridgeAgent` 被调用，新的 Branch Bridge Agent 被创建并关联到攻击者的恶意 `_rootBridgeAgent`。
5. 攻击者通过恶意 Root Bridge Agent 向新创建的 Branch Bridge Agent 发送欺诈性指令，操控分支链上的资产或状态。

**修复建议**：在调用 `createBridgeAgent` 之前，验证 `_rootBridgeAgent` 是否是一个合法的 Root Bridge Agent，并检查其是否已批准当前链的 Branch Bridge Agent 注册：

```solidity
if (!IRootBridgeAgent(_rootBridgeAgent).isBranchBridgeAgentAllowed(localChainId)) {
    revert UnauthorizedRootBridgeAgent();
}
```

---


---


### [11] `Code4rena/2023-05-maia` — 漏洞 `H24`

### 漏洞三（High，H24）：`addLocalToken` — 任意用户可创建本地 hToken

**漏洞类型**：Lack of AC protection
**严重级别**：High（H24）
**函数**：`addLocalToken`
**文件**：[CoreBranchRouter.sol:1549-1565](../../../../../datasets/Code4rena/2023-05-maia/source_code/CoreBranchRouter.sol#L1549-L1565)

```solidity
function addLocalToken(address _underlyingAddress) external payable virtual {
    //Get Token Info
    string memory name = ERC20(_underlyingAddress).name();
    string memory symbol = ERC20(_underlyingAddress).symbol();

    //Create Token
    ERC20hTokenBranch newToken = IERC20hTokenBranchFactory(hTokenFactoryAddress).createToken(name, symbol);

    //Encode Data
    bytes memory data = abi.encode(_underlyingAddress, newToken, name, symbol);

    //Pack FuncId
    bytes memory packedData = abi.encodePacked(bytes1(0x02), data);

    //Send Cross-Chain request (System Response/Request)
    IBranchBridgeAgent(localBridgeAgentAddress).performCallOut{value: msg.value}(msg.sender, packedData, 0, 0);
}
```

**漏洞说明**：

`addLocalToken` 函数没有任何访问控制修饰符，任何外部地址均可调用。该函数的预期语义是将一个新的本地底层代币注册到全链环境中，需通过工厂创建对应的 hToken 并发送跨链消息到 Root Chain 进行登记。

由于缺乏权限限制，任意用户可以：
1. 为任意底层代币（包括恶意或已存在的代币）重复创建新的 hToken，导致代币注册表污染；
2. 向 Root Chain 发送大量垃圾跨链注册请求，耗尽协议的 Gas 预算；
3. 将同一底层代币的不同 hToken 版本注入系统，制造歧义，为套利或欺诈创造条件；
4. 特别是 Root Chain 上的 `addLocalToken` 处理逻辑若假设该操作已经过授权，将直接信任这些伪造的注册请求。

**攻击路径（Proof of Concept）**：

1. 攻击者找到一个已存在于系统中的合法底层代币 `tokenX`（已有对应的全局 hToken）。
2. 攻击者调用 `addLocalToken(tokenX)`，触发工厂为 `tokenX` 创建一个全新的 hToken `hTokenFake`。
3. 跨链消息携带 `(tokenX, hTokenFake, name, symbol)` 发送到 Root Chain。
4. Root Chain 处理逻辑可能将 `hTokenFake` 注册为 `tokenX` 的新本地地址，覆盖或混淆已有的映射关系。
5. 攻击者利用新旧 hToken 地址之间的映射混乱进行套利，或造成其他用户资产被锁定/丢失。

**修复建议**：为 `addLocalToken` 添加适当的访问控制，限制仅允许授权角色（如 Core Router 管理员或特定的治理地址）调用：

```solidity
function addLocalToken(address _underlyingAddress) external payable virtual requiresCoreRouter {
    ...
}
```

或者引入白名单机制，要求调用者在调用前通过治理提案批准。

---


---


### [12] `Code4rena/2023-05-maia` — 漏洞 `H30`

### 漏洞四（High，H30）：`addLiquidity` — 未从用户处转移代币即执行存款

**漏洞类型**：Lack of AC protection
**严重级别**：High（H30）
**函数**：`addLiquidity`
**文件**：[UlyssesRouter.sol:4680-4687](../../../../../datasets/Code4rena/2023-05-maia/source_code/UlyssesRouter.sol#L4680-L4687)

```solidity
function addLiquidity(uint256 amount, uint256 minOutput, uint256 poolId) external returns (uint256) {
    UlyssesPool ulysses = getUlyssesLP(poolId);

    amount = ulysses.deposit(amount, msg.sender);

    if (amount < minOutput) revert OutputTooLow();
    return amount;
}
```

**漏洞说明**：

`addLiquidity` 函数在调用 `ulysses.deposit(amount, msg.sender)` 时，直接以 UlyssesRouter 合约自身为资金来源，而非先从用户（`msg.sender`）处转入代币。

`UlyssesPool.deposit` 的实现逻辑为：
```solidity
function deposit(uint256 assets, address receiver) public virtual nonReentrant returns (uint256 shares) {
    asset.safeTransferFrom(msg.sender, address(this), assets); // msg.sender 此时是 UlyssesRouter
    ...
    _mint(receiver, shares); // receiver 是实际用户
}
```

此处 `msg.sender` 是 UlyssesRouter，而 `getUlyssesLP` 在首次缓存池时为 Router 设置了无限授权（`safeApprove(address(ulysses), type(uint256).max)`）。因此实际上是从 Router 的资产余额中扣款，并将 LP 份额铸造给用户。

这造成两个问题：
1. **用户无需实际提供代币即可获得 LP 份额**：只要 Router 有余额（例如之前其他用户意外留在 Router 中的代币），攻击者可免费获得流动性份额；
2. **合法用户的调用将失败**：因为 Router 通常不持有资产余额，`safeTransferFrom` 会因余额不足而回滚，导致功能完全不可用。

**攻击路径（Proof of Concept）**：

1. 假设 UlyssesRouter 持有少量 `tokenA` 余额（由于某次错误转账或协议设计遗留）。
2. 攻击者调用 `addLiquidity(amount, 0, poolId)`，其中 `amount <= Router 的 tokenA 余额`。
3. Router 调用 `pool.deposit(amount, attacker)` —— `safeTransferFrom` 从 Router 扣款，LP 份额铸给攻击者。
4. 攻击者无需转入任何代币即获得流动性份额，随后可调用 `removeLiquidity` 提取资产。
5. 对于普通用户，若 Router 余额不足，其 `addLiquidity` 调用将持续回滚，功能不可用。

**修复建议**：在调用 `ulysses.deposit` 之前，先从用户处转入代币到 Router，再以 Router 为 `receiver`，最后将 LP 份额转发给用户：

```solidity
function addLiquidity(uint256 amount, uint256 minOutput, uint256 poolId) external returns (uint256) {
    UlyssesPool ulysses = getUlyssesLP(poolId);
    address(ulysses.asset()).safeTransferFrom(msg.sender, address(this), amount);
    amount = ulysses.deposit(amount, msg.sender);
    if (amount < minOutput) revert OutputTooLow();
    return amount;
}
```

---


---


## 项目：`Code4rena/2023-07-axelar`


### [13] `Code4rena/2023-07-axelar` — 漏洞 `M6`

### 漏洞1（Medium，M6）：`validateSender` — `_lowerCase` 转换不完整导致地址验证可被绕过

**漏洞类型**：Lack of AC protection（访问控制保护逻辑缺陷）
**严重级别**：Medium（M6）
**函数**：`validateSender` / `_lowerCase`
**文件**：[RemoteAddressValidator.sol:L426-L433](../../../../../datasets/Code4rena/2023-07-axelar/source_code/RemoteAddressValidator.sol#L426-L433)

```solidity
/**
 * @dev Converts a string to lower case
 * @param s Input string to be converted
 * @return string lowercase version of the input string
 */
function _lowerCase(string memory s) internal pure returns (string memory) {
    uint256 length = bytes(s).length;
    for (uint256 i; i < length; i++) {
        uint8 b = uint8(bytes(s)[i]);
        if ((b >= 65) && (b <= 70)) bytes(s)[i] = bytes1(b + uint8(32));
    }
    return s;
}

/**
 * @dev Validates that the sender is a valid interchain token service address
 * @param sourceChain Source chain of the transaction
 * @param sourceAddress Source address of the transaction
 * @return bool true if the sender is validated, false otherwise
 */
function validateSender(string calldata sourceChain, string calldata sourceAddress) external view returns (bool) {
    string memory sourceAddressLC = _lowerCase(sourceAddress);
    bytes32 sourceAddressHash = keccak256(bytes(sourceAddressLC));
    if (sourceAddressHash == interchainTokenServiceAddressHash) {
        return true;
    }
    return sourceAddressHash == remoteAddressHashes[sourceChain];
}
```

**漏洞说明**：

`validateSender` 函数的作用是验证跨链消息的源地址是否与已注册的合法 ITS（Interchain Token Service）地址匹配，以此充当跨链消息的访问控制关卡。其核心逻辑是将传入的 `sourceAddress` 转换为小写后，与存储的地址哈希做比较。

然而，内部函数 `_lowerCase` 的实现存在严重逻辑缺陷：它仅将 ASCII 码范围 `65`（`'A'`）至 `70`（`'F'`）的字符转换为小写，即只处理十六进制地址中的 `A-F` 字母。完整的 ASCII 大写字母范围应为 `65`（`'A'`）至 `90`（`'Z'`），条件判断应为 `b <= 90`，而非 `b <= 70`。

这意味着当 `sourceAddress` 字符串中包含 `G` 至 `Z`（即 `g`-`z`）的大写字符时（例如某些非 EVM 链的地址格式），`_lowerCase` 无法将其正确转换为小写。相同的 `_lowerCase` 函数在构造函数中用于生成 `interchainTokenServiceAddressHash`：

```solidity
interchainTokenServiceAddressHash = keccak256(bytes(_lowerCase(interchainTokenServiceAddress.toString())));
```

由于 EVM 地址（十六进制）只含 `0-9` 和 `a-f`，`AddressToString.toString()` 生成的字符串已全小写，构造函数中的 `_lowerCase` 调用不受影响。但对于非 EVM 链（如 Cosmos、Solana 等），其地址格式可能包含 `G-Z` 范围内的大写字母。当攻击者或恶意中间人提交一个大小写混合版本的合法地址（包含 `G-Z` 大写字母）时，`_lowerCase` 无法正确转换，导致计算出的哈希与存储的 `remoteAddressHashes[sourceChain]` 不匹配，验证返回 `false`，合法消息被错误拒绝。

反之，若注册时使用了大写字母版本的地址而验证时传入全小写版本（或部分小写），同样无法匹配，绕过或破坏了访问控制的一致性。

**攻击路径（Proof of Concept）**：

1. 假设某 Cosmos 链上注册的合法 ITS 地址为 `"cosmos1ABCXYZ..."`（含大写 `G-Z` 范围字母，通过 `addTrustedAddress` 注册，存储时 `_lowerCase` 同样处理不完整，导致存储哈希本身也是错误的）。
2. 合法的跨链消息携带地址 `"cosmos1abcxyz..."`（全小写），调用 `validateSender`。
3. `_lowerCase("cosmos1abcxyz...")` 因已全小写而正常，哈希 H1；但注册时存储的是 `_lowerCase("cosmos1ABCXYZ...")` 的哈希 H2，由于 `X`、`Y`、`Z` 未被转换，H2 中含有大写字母，H1 ≠ H2。
4. `validateSender` 返回 `false`，合法跨链消息被拒绝，系统访问控制出现逻辑错误。
5. 同时，若攻击者知晓存储的注册格式，可构造与存储哈希完全匹配的混合大小写地址，而该地址并非真正的服务地址，从而绕过地址验证，伪造合法消息来源。

**修复建议**：

将 `_lowerCase` 函数中的范围上限 `70`（`'F'`）修改为 `90`（`'Z'`），使其覆盖完整的 ASCII 大写字母范围：

```solidity
if ((b >= 65) && (b <= 90)) bytes(s)[i] = bytes1(b + uint8(32));
```

同时，应对注册地址和验证地址统一进行大小写归一化处理，确保存储和验证逻辑使用相同的规范化策略。

---


---


## 项目：`Code4rena/2023-07-lens`


### [14] `Code4rena/2023-07-lens` — 漏洞 `M3`

### 漏洞一（Medium，M3）：`unfollow` 权限判断逻辑存在缺陷

**漏洞类型**：Incorrect permissions
**严重级别**：Medium（M3）
**函数**：`unfollow`
**文件**：[FollowNFT.sol:4027-4052](../../../../../datasets/Code4rena/2023-07-lens/source_code/FollowNFT.sol#L4027-L4052)

```solidity
function unfollow(uint256 unfollowerProfileId, address transactionExecutor) external override onlyHub {
    uint256 followTokenId = _followTokenIdByFollowerProfileId[unfollowerProfileId];
    if (followTokenId == 0) {
        revert NotFollowing();
    }
    address followTokenOwner = _unsafeOwnerOf(followTokenId);
    if (followTokenOwner == address(0)) {
        // Follow token is unwrapped.
        // Unfollowing and allowing recovery.
        _unfollow({unfollower: unfollowerProfileId, followTokenId: followTokenId});
        _followDataByFollowTokenId[followTokenId].profileIdAllowedToRecover = unfollowerProfileId;
    } else {
        // Follow token is wrapped.
        address unfollowerProfileOwner = IERC721(HUB).ownerOf(unfollowerProfileId);
        // Follower profile owner or its approved delegated executor must hold the token or be approved-for-all.
        if (
            (followTokenOwner != unfollowerProfileOwner) &&
            (followTokenOwner != transactionExecutor) &&
            !isApprovedForAll(followTokenOwner, transactionExecutor) &&
            !isApprovedForAll(followTokenOwner, unfollowerProfileOwner)
        ) {
            revert DoesNotHavePermissions();
        }
        _unfollow({unfollower: unfollowerProfileId, followTokenId: followTokenId});
    }
}
```

**漏洞说明**：

当 Follow Token 处于"已包装（wrapped）"状态时，`unfollow` 函数要求 `followTokenOwner`（Follow NFT 的持有者）必须是 `unfollowerProfileOwner`（发起取关的 Profile 所有者）或其授权执行者，或者对后者授予了 `approvedForAll`。

然而，该逻辑存在根本性错误：**Follow Token 的持有人未必是关注者本人**。Follow Token 可以被转移给任意第三方，转移后该第三方成为 `followTokenOwner`，而原来的关注者（follower profile owner）则不再持有该 Token。在此情形下：

- 原关注者（follower）的 Profile 记录仍然处于"关注中"状态；
- 由于 `followTokenOwner != unfollowerProfileOwner`，且第三方持有人未对关注者授权，条件判断会触发 `DoesNotHavePermissions`，**导致关注者无法取消关注**。

反之，若 Follow Token 被转移给关注者本人信任的另一地址，该地址持有 Token 后可以调用接口触发取关，**即代表关注者取关，而关注者本人未明确授权此操作**。

设计意图是：只要关注者本人（或其授权执行者）发起请求即可取关，但当前实现错误地将"Token 持有权"与"取关权"混淆，而这两者在包装后的 Token 可被转移的情况下并不一致。

**攻击路径（Proof of Concept）**：

1. Alice（Profile ID = 1）关注了 Bob（Profile ID = 2），获得 Follow Token（ID = 100），当前处于 unwrapped 状态。
2. Alice 调用 `wrap(100)` 将 Follow Token 包装成 ERC-721 NFT，`followTokenOwner = Alice`。
3. Alice 将该 Follow NFT 转移给 Carol（一个无关第三方），此后 `followTokenOwner = Carol`。
4. Alice 希望取关 Bob，通过 Hub 调用 `unfollow(1, Alice)`。
5. 由于 `followTokenOwner（Carol）!= unfollowerProfileOwner（Alice）`，且 Carol 未对 Alice 授权，函数 revert，**Alice 无法取关**。
6. 同时，若 Carol 调用 `removeFollower(100)`，由于 Carol 是 Token owner，该调用成功，**Carol 可强制将 Alice 的关注状态清除**，Alice 并未授权此操作。

**修复建议**：

对于包装后的 Follow Token，取关权限应基于**关注者的 Profile 所有权**，而不是 Follow Token 的所有权。只要是 Profile 所有者本人（或其授权执行者）发起的请求，就应当允许取关，无需要求 Follow Token 也由同一地址持有。修复示例：将 wrapped 分支中的权限判断改为验证 `transactionExecutor` 或 `unfollowerProfileOwner` 是否为授权的 delegated executor，而非检查 Follow Token 的归属。

---


---


### [15] `Code4rena/2023-07-lens` — 漏洞 `M4`

### 漏洞二（Medium，M4）：`removeFollower` 和 `burn` 缺少访问控制保护

**漏洞类型**：Lack of AC protection
**严重级别**：Medium（M4）
**函数**：`removeFollower` 和 `burn`
**文件**：[FollowNFT.sol:4055-4062](../../../../../datasets/Code4rena/2023-07-lens/source_code/FollowNFT.sol#L4055-L4062) 和 [FollowNFT.sol:4179-4182](../../../../../datasets/Code4rena/2023-07-lens/source_code/FollowNFT.sol#L4179-L4182)

```solidity
// removeFollower
function removeFollower(uint256 followTokenId) external override {
    address followTokenOwner = ownerOf(followTokenId);
    if (followTokenOwner == msg.sender || isApprovedForAll(followTokenOwner, msg.sender)) {
        _unfollowIfHasFollower(followTokenId);
    } else {
        revert DoesNotHavePermissions();
    }
}

// burn
function burn(uint256 followTokenId) public override {
    _unfollowIfHasFollower(followTokenId);
    super.burn(followTokenId);
}
```

其中 `super.burn` 的基类实现如下：

```solidity
function burn(uint256 tokenId) public virtual override {
    if (!_isApprovedOrOwner(msg.sender, tokenId)) {
        revert Errors.NotOwnerOrApproved();
    }
    _burn(tokenId);
}
```

**漏洞说明**：

`removeFollower` 和 `burn` 函数均仅检查调用者是否为 **Follow Token 的持有者**（或其被授权的 operator），而不检查调用者是否与 Follow Token 关联的**关注者 Profile** 有任何关联。

根据 Lens Protocol 的设计，Follow Token 代表一种跨账户可转移的"关注资格"，其所有权可以独立于实际关注行为存在。当 Follow Token 被转移给另一个地址后：

- **`removeFollower`**：新的 Token 持有人可以调用 `removeFollower`，强制解除与该 Token 关联的关注关系，即使关注者本人并未同意。
- **`burn`**：新的 Token 持有人可以调用 `burn`，先强制解除关注，再销毁 Token，同样无需关注者本人的授权。

这意味着：第三方只需获得 Follow NFT 的持有权（例如通过交易购买），即可强制终止与该 Token 绑定的关注者的社交关系，造成对关注者的不当干预。

**攻击路径（Proof of Concept）**：

1. Alice（Profile ID = 1）关注了 Bob，Follow Token（ID = 100）当前绑定了 Alice 的关注状态，并已包装成 ERC-721 NFT。
2. Alice 因某种原因（如出售、转赠）将 Follow NFT 转给 Carol。
3. Carol 调用 `removeFollower(100)`：由于 `ownerOf(100) == Carol == msg.sender`，权限检查通过。
4. 内部调用 `_unfollowIfHasFollower(100)`，解除 Alice 与 Bob 的关注关系。
5. 结果：Alice 在未授权的情况下被强制取关，社交图谱数据被破坏。
6. 类似地，Carol 调用 `burn(100)` 也可达到同样效果。

**修复建议**：

`removeFollower` 应增加额外检查：只有当调用者**同时**满足以下两点之一，才允许操作：
1. 调用者是 Follow Token 持有人，**且** 当前没有关注者绑定该 Token（即仅清除一个无活跃关注的 Token）；
2. 调用者经过 Hub 路由，代表被关注者（followed profile owner）执行强制解绑。

`burn` 函数同理，应在销毁前校验调用者是否有权干预关注关系，或者明确规定只有在 Token 无活跃关注者时才允许直接 burn。

---


---


### [16] `Code4rena/2023-07-lens` — 漏洞 `M8`

### 漏洞三（Medium，M8）：`approve` Token Guardian 检查对象错误

**漏洞类型**：Lack of AC protection
**严重级别**：Medium（M8）
**函数**：`approve`
**文件**：[LensHandles.sol:3087-3093](../../../../../datasets/Code4rena/2023-07-lens/source_code/LensHandles.sol#L3087-L3093)

```solidity
function approve(address to, uint256 tokenId) public override(IERC721, ERC721) {
    // We allow removing approvals even if the wallet has the token guardian enabled
    if (to != address(0) && _hasTokenGuardianEnabled(msg.sender)) {
        revert HandlesErrors.GuardianEnabled();
    }
    super.approve(to, tokenId);
}
```

其中 `_hasTokenGuardianEnabled` 实现如下：

```solidity
function _hasTokenGuardianEnabled(address wallet) internal view returns (bool) {
    return
        !wallet.isContract() &&
        (_tokenGuardianDisablingTimestamp[wallet] == 0 ||
            block.timestamp < _tokenGuardianDisablingTimestamp[wallet]);
}
```

**漏洞说明**：

Token Guardian 是 `LensHandles` 合约为防止句柄被盗或被恶意批准转移而设计的安全机制。当 Guardian 启用时，Token 持有人不得为其句柄设置授权（approve）。

然而，`approve` 函数中的 Guardian 检查是针对 `msg.sender` 而非 `ownerOf(tokenId)`（即实际 Token 持有人）进行的。ERC-721 标准允许 Token 的 **operator**（通过 `setApprovalForAll` 被授权的地址）代替 owner 调用 `approve`。

在此场景下：

- Token 持有人 Alice 启用了 Token Guardian（`_hasTokenGuardianEnabled(Alice) == true`）；
- Alice 之前为攻击者 Mallory 设置了 `setApprovalForAll`（这在 Guardian 启用之前是合法的）；
- Mallory 以 operator 身份调用 `approve(victim, tokenId)`；
- 由于 `_hasTokenGuardianEnabled(msg.sender)` 检查的是 Mallory，而 Mallory 是合约或 Guardian 未启用的 EOA，检查通过；
- Alice 的 Token Guardian 保护被绕过，句柄被批准转移给第三方。

**攻击路径（Proof of Concept）**：

1. Alice 持有句柄 Token（ID = 42），Token Guardian 已启用（`_tokenGuardianDisablingTimestamp[Alice] == 0`）。
2. 早些时候，Alice 调用 `setApprovalForAll(Mallory, true)` 授权了 Mallory 为 operator（此时可能 Guardian 尚未启用，或通过某种方式绕过）。
3. Mallory 调用 `approve(victim, 42)`。
4. 函数检查 `_hasTokenGuardianEnabled(msg.sender)` 即 `_hasTokenGuardianEnabled(Mallory)`，Mallory 的 Guardian 状态并不受限。
5. `super.approve(victim, 42)` 成功执行，Token 42 被批准可转移给 victim。
6. Alice 的 Token Guardian 保护完全失效，句柄面临被盗风险。

**修复建议**：

应将 Guardian 检查对象由 `msg.sender` 修改为 Token 的实际持有人 `ownerOf(tokenId)`：

```solidity
function approve(address to, uint256 tokenId) public override(IERC721, ERC721) {
    // We allow removing approvals even if the wallet has the token guardian enabled
    if (to != address(0) && _hasTokenGuardianEnabled(ownerOf(tokenId))) {
        revert HandlesErrors.GuardianEnabled();
    }
    super.approve(to, tokenId);
}
```

这样无论是 owner 本人还是其 operator 发起的 `approve` 调用，都会以 **Token 持有人**的 Guardian 状态为准，确保保护机制无法被 operator 绕过。

---


---


## 项目：`Code4rena/2023-09-centrifuge`


### [17] `Code4rena/2023-09-centrifuge` — 漏洞 `M4`

### 漏洞一（Medium，M4）：`processDeposit` 与 `processMint` — 缺少调用方身份验证导致任意用户可替他人执行 deposit/mint，耗尽其限额

**漏洞类型**：Lack of AC protection
**严重级别**：Medium（M4）
**函数**：`processDeposit`、`processMint`
**文件**：[InvestmentManager.sol:693-731](../../../../../datasets/Code4rena/2023-09-centrifuge/source_code/InvestmentManager.sol#L693-L731)

```solidity
/// @notice Processes user's currency deposit / investment after the epoch has been executed on Centrifuge.
///         In case user's invest order was fullfilled (partially or in full) on Centrifuge during epoch execution MaxDeposit and MaxMint are increased and tranche tokens can be transferred to user's wallet on calling processDeposit.
///         Note: The currency required to fullfill the invest order is already locked in escrow upon calling requestDeposit.
/// @dev    trancheTokenAmount return value is type of uint256 to be compliant with EIP4626 LiquidityPool interface
/// @return trancheTokenAmount the amount of tranche tokens transferred to the user's wallet after successful deposit.
function processDeposit(address user, uint256 currencyAmount) public auth returns (uint256 trancheTokenAmount) {
    address liquidityPool = msg.sender;
    uint128 _currencyAmount = _toUint128(currencyAmount);
    require(
        (_currencyAmount <= orderbook[user][liquidityPool].maxDeposit && _currencyAmount != 0),
        "InvestmentManager/amount-exceeds-deposit-limits"
    );

    uint256 depositPrice = calculateDepositPrice(user, liquidityPool);
    require(depositPrice != 0, "LiquidityPool/deposit-token-price-0");

    uint128 _trancheTokenAmount = _calculateTrancheTokenAmount(_currencyAmount, liquidityPool, depositPrice);
    _deposit(_trancheTokenAmount, _currencyAmount, liquidityPool, user);
    trancheTokenAmount = uint256(_trancheTokenAmount);
}

/// @notice Processes user's currency deposit / investment after the epoch has been executed on Centrifuge.
///         In case user's invest order was fullfilled on Centrifuge during epoch execution MaxDeposit and MaxMint are increased
///         and trancheTokens can be transferred to user's wallet on calling processDeposit or processMint.
///         Note: The currency amount required to fullfill the invest order is already locked in escrow upon calling requestDeposit.
///         Note: The tranche tokens are already minted on collectInvest and are deposited to the escrow account until the users calls mint, or deposit.
/// @dev    currencyAmount return value is type of uint256 to be compliant with EIP4626 LiquidityPool interface
/// @return currencyAmount the amount of liquidityPool assets invested and locked in escrow in order
///         for the amount of tranche tokens received after successful investment into the pool.
function processMint(address user, uint256 trancheTokenAmount) public auth returns (uint256 currencyAmount) {
    address liquidityPool = msg.sender;
    uint128 _trancheTokenAmount = _toUint128(trancheTokenAmount);
    require(
        (_trancheTokenAmount <= orderbook[user][liquidityPool].maxMint && _trancheTokenAmount != 0),
        "InvestmentManager/amount-exceeds-mint-limits"
    );

    uint256 depositPrice = calculateDepositPrice(user, liquidityPool);
    require(depositPrice != 0, "LiquidityPool/deposit-token-price-0");

    uint128 _currencyAmount = _calculateCurrencyAmount(_trancheTokenAmount, liquidityPool, depositPrice);
    _deposit(_trancheTokenAmount, _currencyAmount, liquidityPool, user);
    currencyAmount = uint256(_currencyAmount);
}
```

**漏洞说明**：

`processDeposit` 和 `processMint` 是 InvestmentManager 中处理 EIP-4626 存款/铸币流程的核心函数，分别由 LiquidityPool 的 `deposit(assets, receiver)` 和 `mint(shares, receiver)` 调用。这两个函数均带有 `auth` 修饰符，限制只有已授权地址（ward）才能调用，而每个 LiquidityPool 合约部署后会被设置为 ward。

然而，问题根源在于 LiquidityPool 合约的 ERC-4626 接口层：`deposit()` 和 `mint()` 函数缺少对 `receiver` 参数的授权检验（即未使用类似 `withApproval(receiver)` 的修饰符）。相比之下，同合约的 `redeem()` 和 `withdraw()` 函数正确地加入了 `withApproval(owner)` 检查，以防止第三方在未授权的情况下代表他人发起赎回。

由于 `deposit()` 和 `mint()` 没有相同的保护，**任何地址均可调用 LiquidityPool.deposit(1, victim) 或 LiquidityPool.mint(1, victim)**，使 InvestmentManager 的 `processDeposit`/`processMint` 以 `user = victim` 的身份执行。这会：

1. 消耗受害者在 `orderbook[victim][liquidityPool]` 中的 `maxDeposit` 或 `maxMint` 限额；
2. 将 tranche token 从 escrow 转给 `victim`（看似有利），但同时耗尽其可用限额；
3. 若攻击者反复以极小金额（如 1 wei）调用，可将受害者的限额清零，导致受害者后续正常调用因 `maxDeposit == 0` 或 `maxMint == 0` 而 revert，形成拒绝服务（DoS）。

此外，由于 `processDeposit`/`processMint` 中使用 `address liquidityPool = msg.sender`（即调用方 LiquidityPool），攻击者无法伪造 `liquidityPool`，但只要该 LiquidityPool 是 ward，任何人都可以通过调用其 `deposit`/`mint` 函数来触发上述流程。

**攻击路径（Proof of Concept）**：

1. 受害者 Alice 此前调用 `requestDeposit` 锁定了 1000 USDC，等待 epoch 执行；
2. epoch 执行后，InvestmentManager 的 `orderbook[Alice][pool].maxDeposit` 被设置为 1000 USDC（通过 `handleExecutedCollectInvest`）；
3. 攻击者 Bob 调用 `LiquidityPool.deposit(1, Alice)`（以 1 wei USDC 为参数），LiquidityPool 转发给 `InvestmentManager.processDeposit(Alice, 1)`；
4. `processDeposit` 验证 `1 <= maxDeposit(1000)`，通过检查，执行 `_deposit`，将 1 wei 对应的 tranche token 从 escrow 转给 Alice，同时将 Alice 的 `maxDeposit` 减少对应金额；
5. Bob 重复调用，不断用小金额耗尽 Alice 的 `maxDeposit` 限额（或一次调用传入全部 1000 USDC）；
6. Alice 尝试调用 `LiquidityPool.deposit(1000, Alice)` 时，因 `maxDeposit` 已被耗尽而 revert，无法按自己意愿在适当时机完成 deposit。

**修复建议**：

在 `LiquidityPool.sol` 的 `deposit(uint256 assets, address receiver)` 和 `mint(uint256 shares, address receiver)` 函数上添加与 `redeem`/`withdraw` 相同的 `withApproval(receiver)` 修饰符，要求 `msg.sender == receiver || approvedBy[receiver][msg.sender]`，确保只有 receiver 本人或其明确授权的地址才能代表其触发 deposit/mint 流程。

```solidity
// 修复示例（LiquidityPool.sol）
function deposit(uint256 assets, address receiver) public withApproval(receiver) returns (uint256 shares) {
    shares = investmentManager.processDeposit(receiver, assets);
    emit Deposit(address(this), receiver, assets, shares);
}

function mint(uint256 shares, address receiver) public withApproval(receiver) returns (uint256 assets) {
    assets = investmentManager.processMint(receiver, shares);
    emit Deposit(address(this), receiver, assets, shares);
}
```

---


---


## 项目：`Code4rena/2023-09-delegate`


### [18] `Code4rena/2023-09-delegate` — 漏洞 `M1`

### 漏洞一（Medium，M1）：`approve` 使用 `revertNotOperator` 而非 `revertNotApprovedOrOperator`，已批准地址无法转授权

**漏洞类型**：Incorrect permissions
**严重级别**：Medium（M1）
**函数**：`approve`
**文件**：[DelegateToken.sol:3995-4002](../../../../../datasets/Code4rena/2023-09-delegate/source_code/DelegateToken.sol#L3995-L4002)

```solidity
function approve(address spender, uint256 delegateTokenId) external {
    bytes32 registryHash = DelegateTokenStorageHelpers.readRegistryHash(delegateTokenInfo, delegateTokenId);
    DelegateTokenStorageHelpers.revertNotMinted(registryHash, delegateTokenId);
    address delegateTokenHolder = DelegateTokenRegistryHelpers.loadTokenHolder(delegateRegistry, registryHash);
    DelegateTokenStorageHelpers.revertNotOperator(accountOperator, delegateTokenHolder);
    DelegateTokenStorageHelpers.writeApproved(delegateTokenInfo, delegateTokenId, spender);
    emit Approval(delegateTokenHolder, spender, delegateTokenId);
}
```

**漏洞说明**：

`approve` 调用 `revertNotOperator`，该函数仅允许两类调用者：
1. 代币持有人本身（`msg.sender == delegateTokenHolder`）
2. 被持有人通过 `setApprovalForAll` 授权的全局 operator

然而根据 [ERC-721 标准](https://eips.ethereum.org/EIPS/eip-721)，`approve` 应当允许第三类调用者：**当前针对该特定 tokenId 已被批准的地址（approved spender）**。

对比 `transferFrom`（及相关函数）使用的 `revertNotApprovedOrOperator`，该函数额外检查：
```solidity
|| msg.sender == readApproved(delegateTokenInfo, delegateTokenId)
```

这种不一致导致：已被批准的 spender 可以转移代币（`transferFrom` 成功），但**无法重新批准**（调用 `approve` 会 revert）。这违反了 ERC-721 标准语义，可能破坏依赖标准行为的 NFT 市场合约（如 OpenSea Seaport）以及其他集成方的正常运作。

**攻击路径（Proof of Concept）**：

1. Alice 持有 `delegateTokenId = 42`，调用 `approve(marketplaceContract, 42)` 授权某 NFT 市场合约。
2. NFT 市场合约在执行订单流程中需要调用 `approve(buyerAddress, 42)` 将批准权转移给买家（符合 ERC-721 惯例）。
3. 此调用触发 `revertNotOperator`，因为 `marketplaceContract != Alice`，且未通过 `setApprovalForAll`，交易回滚。
4. 市场合约无法完成正常交易流程，导致 `DelegateToken` 与依赖 ERC-721 标准行为的主流 NFT 市场不兼容。

**修复建议**：

将 `revertNotOperator` 替换为 `revertNotApprovedOrOperator`，与 `transferFrom` 保持一致：

```solidity
DelegateTokenStorageHelpers.revertNotApprovedOrOperator(
    accountOperator,
    delegateTokenInfo,
    delegateTokenHolder,
    delegateTokenId
);
```

---


---


## 项目：`Code4rena/2023-09-maia`


### [19] `Code4rena/2023-09-maia` — 漏洞 `H2`

### 漏洞2（High，H2）：`fetchVirtualAccount` 缺少访问控制修饰符

**漏洞类型**：Lack of AC protection

**严重级别**：High（H2）

**函数**：`fetchVirtualAccount`

**文件**：[RootPort.sol:2836-2839](../../../../../datasets/Code4rena/2023-09-maia/source_code/RootPort.sol#L2836-L2839)

```solidity
/// @inheritdoc IRootPort
function fetchVirtualAccount(address _user) external override returns (VirtualAccount account) {
    account = getUserAccount[_user];
    if (address(account) == address(0)) account = addVirtualAccount(_user);
}
```

其中内部调用的 `addVirtualAccount`：

```solidity
function addVirtualAccount(address _user) internal returns (VirtualAccount newAccount) {
    if (_user == address(0)) revert InvalidUserAddress();

    newAccount = new VirtualAccount{salt: keccak256(abi.encode(_user))}(_user, address(this));
    getUserAccount[_user] = newAccount;

    emit VirtualAccountCreated(_user, address(newAccount));
}
```

**漏洞说明**：

`fetchVirtualAccount` 是一个 `external` 函数，功能是查询某用户的虚拟账户；若该用户尚无虚拟账户，则自动为其创建一个。该函数完全没有访问控制修饰符（如 `requiresBridgeAgent`），任何地址均可调用。

在正常业务流程中，`fetchVirtualAccount` 应仅被可信的桥接代理（Bridge Agent）在处理跨链消息时调用，以便在用户首次跨链交互时为其创建虚拟账户，并将账户与合法的路由器绑定（通过 `toggleVirtualAccountApproved`）。由于缺少访问控制，攻击者可以提前为任意地址（包括不存在或未使用的地址）批量预创建虚拟账户，这本身虽不直接窃取资金，但结合其他漏洞（如漏洞1）或协议逻辑，可能导致以下后果：

1. **抢跑创建（Front-running）**：攻击者可在合法用户发起跨链交互之前，提前以用户地址调用 `fetchVirtualAccount`，为该用户预创建虚拟账户。由于账户是通过 `salt = keccak256(abi.encode(_user))` 确定性部署的，账户地址不变，但若协议在创建时有额外的初始化或权限设定逻辑，抢跑创建可能破坏正常的初始化流程。
2. **Gas 消耗与 DoS**：大量批量调用可导致 Gas 消耗攻击，干扰正常用户的账户创建操作。
3. **协议状态污染**：可为合约地址（包括协议自身地址）创建虚拟账户，可能导致协议逻辑在查询这些地址时产生意外行为。

对比同合约中类似的权限敏感函数，例如 `toggleVirtualAccountApproved` 使用了 `requiresBridgeAgent` 修饰符，而 `fetchVirtualAccount` 却没有任何保护。

**攻击路径（Proof of Concept）**：

1. 攻击者监控链上的用户地址，发现用户 Alice 尚未拥有虚拟账户（`getUserAccount[alice] == address(0)`）。
2. 在 Alice 发起合法跨链交互之前，攻击者抢先调用 `RootPort.fetchVirtualAccount(alice)`，为 Alice 创建虚拟账户。
3. 如果协议在首次创建虚拟账户时附带某些初始授权逻辑（或依赖于特定的 msg.sender 作为创建者），则该逻辑现在由攻击者触发，可能导致虚拟账户的初始权限状态被篡改。
4. Alice 后续通过桥接代理发起跨链交互时，获取到的虚拟账户已经被攻击者操纵过，攻击者可能利用此账户的不当状态执行恶意操作。

**修复建议**：

为 `fetchVirtualAccount` 添加 `requiresBridgeAgent` 修饰符，限制只有经注册的桥接代理才能调用该函数：

```solidity
function fetchVirtualAccount(address _user)
    external
    override
    requiresBridgeAgent
    returns (VirtualAccount account)
{
    account = getUserAccount[_user];
    if (address(account) == address(0)) account = addVirtualAccount(_user);
}
```

---


---


## 项目：`Code4rena/2023-10-wildcat`


### [20] `Code4rena/2023-10-wildcat` — 漏洞 `H3`

### 漏洞1（H，H3）：`setMaxTotalSupply` 缺少借款人可调用的控制器封装

**漏洞类型**：Incorrect permissions（权限配置错误 / 功能缺失导致访问控制失效）
**严重级别**：H（H3）
**函数**：`setMaxTotalSupply`
**文件**：[WildcatMarketConfig.sol:2805-2815](../../../../../datasets/Code4rena/2023-10-wildcat/source_code/WildcatMarketConfig.sol#L2805-L2815)

```solidity
/**
 * @dev Sets the maximum total supply - this only limits deposits and
 *      does not affect interest accrual.
 *
 *      Can not be set lower than current total supply.
 */
function setMaxTotalSupply(uint256 _maxTotalSupply) external onlyController nonReentrant {
    MarketState memory state = _getUpdatedState();

    if (_maxTotalSupply < state.totalSupply()) {
        revert NewMaxSupplyTooLow();
    }

    state.maxTotalSupply = _maxTotalSupply.toUint128();
    _writeState(state);
    emit MaxTotalSupplyUpdated(_maxTotalSupply);
}
```

**漏洞说明**：

`setMaxTotalSupply` 使用 `onlyController` 修饰符，要求调用者必须是市场对应的 `WildcatMarketController` 合约。该函数用于调整市场的最大总供应量（即存款上限），是借款人管理市场容量的核心操作。

然而，经审计发现 `WildcatMarketController` 合约中并不存在任何 `setMaxTotalSupply(address market, ...)` 这样的封装函数，借款人无法通过控制器间接调用市场的 `setMaxTotalSupply`。由于市场本身只接受来自控制器地址的调用，而控制器又没有提供相应入口，借款人事实上被完全排除在该功能之外——无论是直接调用市场（会因 `onlyController` 回滚）还是通过控制器（控制器不存在对应方法）均无法实现。

这与协议设计意图相违背：借款人应当有权在市场运营过程中动态调整最大供应量以响应市场需求变化（例如扩容以吸纳更多流动性，或缩容以限制风险敞口）。

**攻击路径（Proof of Concept）**：

1. 借款人通过 `WildcatMarketController.deployMarket(...)` 部署一个初始 `maxTotalSupply` 为 1,000,000 的市场。
2. 市场运营一段时间后，借款人希望将 `maxTotalSupply` 提升至 2,000,000 以允许更多贷款人存入资金，从而获取更多可借用的流动性。
3. 借款人尝试直接调用 `WildcatMarket.setMaxTotalSupply(2_000_000e18)`，交易因 `onlyController` 检查失败（`NotController` 错误）而回滚。
4. 借款人检查 `WildcatMarketController` 合约，发现不存在任何 `setMaxTotalSupply` 或等价的封装函数，无法通过控制器路由此调用。
5. 结果：`maxTotalSupply` 永久固定在初始部署值，借款人无法扩容或缩容市场，丧失市场管理的关键能力，对协议可用性造成严重影响。

**修复建议**：

在 `WildcatMarketController` 合约中增加带有 `onlyBorrower` 访问控制的封装函数，将借款人的调用代理至具体市场：

```solidity
function setMaxTotalSupply(
    address market,
    uint256 _maxTotalSupply
) external onlyBorrower {
    IWildcatMarket(market).setMaxTotalSupply(_maxTotalSupply);
}
```

同时需验证 `market` 确实属于该控制器管理的市场（防止越权操作他人市场）。

---


---


### [21] `Code4rena/2023-10-wildcat` — 漏洞 `H3-2`

### 漏洞2（H，H3）：`closeMarket` 缺少借款人可调用的控制器封装

**漏洞类型**：Incorrect permissions（权限配置错误 / 功能缺失导致访问控制失效）
**严重级别**：H（H3）
**函数**：`closeMarket`
**文件**：[WildcatMarketConfig.sol:3290-3309](../../../../../datasets/Code4rena/2023-10-wildcat/source_code/WildcatMarketConfig.sol#L3290-L3309)

```solidity
/**
 * @dev Sets the market APR to 0% and marks market as closed.
 *
 *      Can not be called if there are any unpaid withdrawal batches.
 *
 *      Transfers remaining debts from borrower if market is not fully
 *      collateralized; otherwise, transfers any assets in excess of
 *      debts to the borrower.
 */
function closeMarket() external onlyController nonReentrant {
    MarketState memory state = _getUpdatedState();
    state.annualInterestBips = 0;
    state.isClosed = true;
    state.reserveRatioBips = 0;
    if (_withdrawalData.unpaidBatches.length() > 0) {
        revert CloseMarketWithUnpaidWithdrawals();
    }
    uint256 currentlyHeld = totalAssets();
    uint256 totalDebts = state.totalDebts();
    if (currentlyHeld < totalDebts) {
        // Transfer remaining debts from borrower
        asset.safeTransferFrom(borrower, address(this), totalDebts - currentlyHeld);
    } else if (currentlyHeld > totalDebts) {
        // Transfer excess assets to borrower
        asset.safeTransfer(borrower, currentlyHeld - totalDebts);
    }
    _writeState(state);
    emit MarketClosed(block.timestamp);
}
```

**漏洞说明**：

`closeMarket` 同样使用 `onlyController` 修饰符。该函数将市场年利率清零、标记市场为关闭状态、清零储备金比例，并处理借款人与市场之间的资产结算（若市场资产不足则从借款人转入差额，若资产超额则将多余部分返还借款人）。这是借款人退出市场、终止借贷关系的唯一正式途径。

与 `setMaxTotalSupply` 同样的原因，`WildcatMarketController` 中缺少对应的 `closeMarket(address market)` 封装函数。借款人既不能直接调用市场的 `closeMarket`（`onlyController` 拦截），也无法通过控制器间接触发（控制器无此入口）。

这一缺陷导致的后果更为严重：借款人在完成借贷业务后无法主动关闭市场，必须继续维持储备金要求、支付持续累积的利息，且市场将无限期保持开放状态持续接受贷款人存入资金。借款人承担的利息负担无法通过关闭市场来终止，造成持续的资金损失。

**攻击路径（Proof of Concept）**：

1. 借款人通过控制器部署市场并完成借款，经过一段时间后希望偿还所有债务并关闭市场。
2. 借款人已确保市场无未处理的提款批次（`unpaidBatches` 为空），满足关闭前提条件。
3. 借款人尝试直接调用 `WildcatMarket.closeMarket()`，因 `onlyController` 检查失败而回滚。
4. 借款人查找 `WildcatMarketController` 接口，发现不存在 `closeMarket` 或任何等效的市场关闭入口。
5. 结果：市场无法被关闭，借款人被迫持续支付利息（`annualInterestBips` 保持非零值），持续承担 `reserveRatioBips` 规定的抵押义务，同时贷款人仍可继续向这个借款人本不再需要的市场存款，加剧借款人的债务规模。

**修复建议**：

在 `WildcatMarketController` 合约中增加带有 `onlyBorrower` 访问控制的关闭市场封装函数：

```solidity
function closeMarket(address market) external onlyBorrower {
    IWildcatMarket(market).closeMarket();
}
```

同样需要验证 `market` 属于该控制器所管理的市场列表，防止借款人恶意关闭其他借款人的市场。

---


---


## 项目：`Code4rena/2024-01-salty`


### [22] `Code4rena/2024-01-salty` — 漏洞 `H1`

### 漏洞一（High，H1）：`step11` 在释放前读取 `releasable` 快照，可被 `managedTeamWallet` 地址切换竞争

**漏洞类型**：Lack of AC protection
**严重级别**：High（H1）
**函数**：`step11`
**文件**：[Upkeep.sol:1363-1371](../../../../../datasets/Code4rena/2024-01-salty/source_code/Upkeep.sol#L1363-L1371)

```solidity
function step11() public onlySameContract
    {
    uint256 releaseableAmount = VestingWallet(payable(exchangeConfig.teamVestingWallet())).releasable(address(salt));

    // teamVestingWallet actually sends the vested SALT to this contract - which will then need to be sent to the active teamWallet
    VestingWallet(payable(exchangeConfig.teamVestingWallet())).release(address(salt));

    salt.safeTransfer( exchangeConfig.managedTeamWallet().mainWallet(), releaseableAmount );
    }
```

**漏洞说明**：

`step11` 使用 `onlySameContract` 防止直接外部调用，但调用它的 [`performUpkeep`（L1375）](../../../../../datasets/Code4rena/2024-01-salty/source_code/Upkeep.sol#L1375) 是无任何访问控制的 `public` 函数，任何人均可触发。

漏洞的根本原因在于：函数在调用 `release()` **之前**预先读取 `releasable()` 作为待发送金额快照，然后将实际释放到合约的 SALT 转至 `managedTeamWallet().mainWallet()`。`ManagedWallet` 支持通过提案+时间锁机制更换 `mainWallet`。如果攻击者能在 `performUpkeep` 执行时使 `mainWallet()` 指向受攻击者控制的地址，即可将所有团队归属 SALT 重定向至攻击者。

此外，由于 `performUpkeep` 完全公开，攻击者可在链上监控 `mainWallet` 变更交易，并抢先在旧地址失效的时间窗口内触发 `performUpkeep`，使 SALT 发送至已被攻击者控制的地址。

**攻击路径（Proof of Concept）**：

1. 攻击者监控链上 `ManagedWallet.proposeMainWallet()` 提案，等待时间锁即将到期。
2. 合法团队在时间锁到期后调用 `confirmMainWallet()` 切换到新地址 A，但仍有少量区块窗口。
3. 攻击者在窗口内抢先调用 `performUpkeep()` — 函数无访问控制，成功执行。
4. `step11` 读取当前可释放金额快照，然后调用 `release()` 将 SALT 发送至 Upkeep 合约，最终将 `releaseableAmount` 发送至已被恶意替换的 `mainWallet`。
5. 团队应得的归属 SALT 被转移给攻击者。

**修复建议**：

使用余额差值（balance delta）代替预先快照来计算实际释放量，消除时间窗口竞争：

```solidity
uint256 balanceBefore = salt.balanceOf(address(this));
VestingWallet(payable(exchangeConfig.teamVestingWallet())).release(address(salt));
uint256 releaseableAmount = salt.balanceOf(address(this)) - balanceBefore;
salt.safeTransfer(exchangeConfig.managedTeamWallet().mainWallet(), releaseableAmount);
```

---


---


## 项目：`Code4rena/2024-07-traitforge`


### [23] `Code4rena/2024-07-traitforge` — 漏洞 `M17`

### 漏洞2（Medium，M17）：`nuke` 将 ETH 奖励支付给操作者而非 NFT 真实所有者

**漏洞类型**：Incorrect permissions（ETH 支付目标权限错误）
**严重级别**：M（M17）
**函数**：`nuke`
**文件**：[NukeFund.sol:4032-4061](../../../../../datasets/Code4rena/2024-07-traitforge/source_code/NukeFund.sol#L4032-L4061)

```solidity
function nuke(uint256 tokenId) public whenNotPaused nonReentrant {
  require(
    nftContract.isApprovedOrOwner(msg.sender, tokenId),
    'ERC721: caller is not token owner or approved'
  );
  require(
    nftContract.getApproved(tokenId) == address(this) ||
      nftContract.isApprovedForAll(msg.sender, address(this)),
    'Contract must be approved to transfer the NFT.'
  );
  require(canTokenBeNuked(tokenId), 'Token is not mature yet');

  uint256 finalNukeFactor = calculateNukeFactor(tokenId); // finalNukeFactor has 5 digits
  uint256 potentialClaimAmount = (fund * finalNukeFactor) / MAX_DENOMINATOR; // Calculate the potential claim amount based on the finalNukeFactor
  uint256 maxAllowedClaimAmount = fund / maxAllowedClaimDivisor; // Define a maximum allowed claim amount as 50% of the current fund size

  // Directly assign the value to claimAmount based on the condition, removing the redeclaration
  uint256 claimAmount = finalNukeFactor > nukeFactorMaxParam
    ? maxAllowedClaimAmount
    : potentialClaimAmount;

  fund -= claimAmount; // Deduct the claim amount from the fund

  nftContract.burn(tokenId); // Burn the token
  (bool success, ) = payable(msg.sender).call{ value: claimAmount }('');
  require(success, 'Failed to send Ether');

  emit Nuked(msg.sender, tokenId, claimAmount); // Emit the event with the actual claim amount
  emit FundBalanceUpdated(fund); // Update the fund balance
}
```

**漏洞说明**：

`nuke` 函数允许 NFT 的 owner 或已获 `approve`/`setApprovalForAll` 授权的 operator 调用，销毁对应 tokenId 并从 NukeFund 中提取比例 ETH 奖励。

访问控制检查（`isApprovedOrOwner`）正确验证了调用者是否有权操作 NFT，但 ETH 奖励在第 4056 行直接支付给 `msg.sender`，而非 NFT 的真实持有者（`nftContract.ownerOf(tokenId)`）。ERC721 的授权机制（approve/setApprovalForAll）仅赋予转移资产的权限，并不隐含赋予代为提取资金的权限。

当授权的第三方（如 marketplace 合约、代理合约或恶意 operator）作为 `msg.sender` 调用 `nuke` 时：NFT 被不可逆地销毁，本应归属于 NFT 所有者的全部 ETH 奖励（最高可达 NukeFund 余额的 50%）被支付给调用者，真实所有者既失去资产又得不到任何补偿。

**攻击路径（Proof of Concept）**：

1. Alice 持有一枚高价值 TraitForge NFT（tokenId = 100，nuke factor 较高），并为挂单交易将 tokenId 100 授权给 marketplace 合约或攻击者 Bob 控制的地址。
2. Bob 在 Alice 不知情的情况下，以授权身份直接调用 `NukeFund.nuke(100)`。
3. 第一个 `require` 通过（Bob 持有授权），第二个 `require` 通过（NukeFund 合约已被批准），NFT 到期检查通过。
4. NFT 被 burn，`claimAmount` 的 ETH 被支付给 `msg.sender`（Bob），而非 Alice。
5. Alice 永久失去 NFT 和相应 ETH 奖励，攻击不可撤销。

**修复建议**：在销毁 NFT 前记录真实所有者地址，将 ETH 奖励发送给 NFT 所有者而非 `msg.sender`：

```solidity
address tokenOwner = nftContract.ownerOf(tokenId);
// ... calculate claimAmount ...
nftContract.burn(tokenId);
(bool success, ) = payable(tokenOwner).call{ value: claimAmount }('');
require(success, 'Failed to send Ether');
emit Nuked(tokenOwner, tokenId, claimAmount);
```

---


---


### [24] `Code4rena/2024-07-traitforge` — 漏洞 `M8`

### 漏洞3（Medium，M8）：`allowDaoFund` 权限过于集中，Owner 可单方面无限期截留 DAO 资金

**漏洞类型**：Incorrect permissions（权限集中，缺乏去中心化访问控制）
**严重级别**：M（M8）
**函数**：`allowDaoFund`
**文件**：[NukeFund.sol:2636-2640](../../../../../datasets/Code4rena/2024-07-traitforge/source_code/NukeFund.sol#L2636-L2640)（位于 `Airdrop` 合约内）

```solidity
function allowDaoFund() external onlyOwner {
  require(started, 'Not started');
  require(!daoAllowed, 'Already allowed');
  daoAllowed = true;
}
```

**漏洞说明**：

`allowDaoFund` 将 `daoAllowed` 标志置为 `true`，控制 `NukeFund.receive()` 中 `devShare`（铸造费的 10%）的分配目标。`NukeFund.receive()` 的分配逻辑如下（第 3925-3936 行）：

```solidity
if (!airdropContract.airdropStarted()) {
    (bool success, ) = devAddress.call{ value: devShare }('');  // 空投未启动 → devAddress
} else if (!airdropContract.daoFundAllowed()) {
    (bool success, ) = payable(owner()).call{ value: devShare }('');  // 空投已启动但 DAO 未启用 → owner()
} else {
    (bool success, ) = daoAddress.call{ value: devShare }('');  // DAO 已启用 → daoAddress
}
```

在空投启动（`started = true`）但 `allowDaoFund()` 未被调用期间，所有流入 NukeFund 的铸造费中，10% 的 `devShare` 持续发送给 `owner()`。`allowDaoFund` 由 `onlyOwner` 独家控制，owner 可通过无限期延迟调用来截留本应归属于 DAO 的资金；协议无法强制 owner 及时调用，也无法追溯补偿已流走的 ETH。

此外，`allowDaoFund` 在接口 `IAirdrop` 中定义为 `external`，设计意图是允许外部合约（如 DAOFund 治理合约）触发，但实现中限制为 `onlyOwner`，与接口设计不一致，体现了权限中心化（overcentralized access control）问题。

**攻击路径（Proof of Concept）**：

1. 协议上线，Owner 调用 `startAirdrop()`，`started = true`，空投正式启动。
2. 大量玩家铸造 NFT，ETH 持续流入 NukeFund，每次触发 `receive()`。
3. 此时 `daoAllowed = false`，所有 `devShare`（10%）走 `else if` 分支，被发往 `owner()` 地址。
4. Owner 故意不调用 `allowDaoFund()`，持续积累应归 DAO 的资金，无任何链上机制可强制干预。
5. 即使 Owner 最终调用切换，此前已发给 owner 的 ETH 无法追回，DAO 遭受永久损失。

**修复建议**：

1. 引入时间锁（timelock）：空投启动后超过固定时间（如 30 天），任何人均可调用 `allowDaoFund()`；
2. 或在 `startAirdrop()` 中自动触发 `daoAllowed = true`，消除手动切换窗口；
3. 或将 `allowDaoFund` 的调用权限移交给多签合约或链上治理，降低单点权力集中风险。

---


---


## 项目：`Code4rena/decent-bridge`


### [25] `Code4rena/decent-bridge` — 漏洞 `M2`

### 漏洞二（Medium，M2）：`bridgeWithPayload` 缺少访问控制保护

**漏洞类型**：Lack of AC protection（缺少访问控制）
**严重级别**：Medium（M2）
**函数**：`bridgeWithPayload`
**文件**：[DecentEthRouter.sol:532-550](../../../../../datasets/Code4rena/decent-bridge/source_code/DecentEthRouter.sol#L532-L550)

```solidity
/// @inheritdoc IDecentEthRouter
function bridgeWithPayload(
    uint16 _dstChainId,
    address _toAddress,
    uint _amount,
    bool deliverEth,
    uint64 _dstGasForCall,
    bytes memory additionalPayload
) public payable {
    return
        _bridgeWithPayload(
            MT_ETH_TRANSFER_WITH_PAYLOAD,
            _dstChainId,
            _toAddress,
            _amount,
            _dstGasForCall,
            additionalPayload,
            deliverEth
        );
}
```

**漏洞说明**：`bridgeWithPayload` 是一个携带额外 `payload` 数据进行跨链桥接的函数，该 `payload` 将在目标链上被执行。设计意图是只允许经过授权的适配器合约（如 `DecentBridgeAdapter`）调用该函数，以便在跨链操作中附带有效的执行指令。然而该函数声明为 `public payable`，没有任何访问控制修饰器，任意外部账户都可调用，并可构造恶意的 `additionalPayload` 在目标链上执行任意逻辑。这可能被用于欺骗目标链合约执行非预期的操作，例如窃取资金或绕过安全检查。

**攻击路径（Proof of Concept）**：
1. 攻击者构造一段恶意 `additionalPayload`，其中编码了在目标链上调用 `UTB.receiveFromBridge` 并转移资金到攻击者地址的指令。
2. 攻击者直接调用 `DecentEthRouter.bridgeWithPayload`，传入恶意 payload 和目标链信息。
3. LayerZero 将消息中继到目标链，目标链的 `DecentEthRouter` 在 `onOFTReceived` 中解码并执行该 payload。
4. 目标链上的 `UTB` 按攻击者构造的指令执行，将资金转入攻击者控制的地址。

**修复建议**：为 `bridgeWithPayload` 添加访问控制修饰器，限制只有经过注册的桥接适配器地址才能调用该函数；或将函数可见性改为 `internal`，仅通过内部调用链路触发。


---


## 项目：`Code4rena/pt-v5-prize-pool`


### [26] `Code4rena/pt-v5-prize-pool` — 漏洞 `M6`

### 漏洞一（Medium，M6）：`setDrawManager` 存在竞争条件导致权限被抢占

**漏洞类型**：Privilege Escalation（权限提升）
**严重级别**：Medium（M6）
**函数**：`setDrawManager`
**文件**：[PrizePool.sol:8034-8044](../../../../../datasets/Code4rena/pt-v5-prize-pool/source_code/PrizePool.sol#L8034-L8044)

```solidity
/// @notice Sets the Draw Manager contract on the prize pool. Can only be called once by the creator.
/// @param _drawManager The address of the Draw Manager contract
function setDrawManager(address _drawManager) external {
  if (msg.sender != creator) {
    revert OnlyCreator();
  }
  if (drawManager != address(0)) {
    revert DrawManagerAlreadySet();
  }
  drawManager = _drawManager;

  emit SetDrawManager(_drawManager);
}
```

**漏洞说明**：`setDrawManager` 函数设计为只允许 `creator`（合约部署者）调用一次，用于设置 `drawManager` 地址。然而该函数的校验逻辑存在竞争条件漏洞：在 `PrizePool` 部署后到 `creator` 调用 `setDrawManager` 之前，存在一个时间窗口。在这段时间内，虽然函数要求 `msg.sender == creator`，但由于工厂合约或部署脚本通常会在同一笔交易或后续交易中调用此函数，存在部署顺序被抢跑（front-run）的可能。更关键的问题在于：若 `creator` 是一个工厂合约，攻击者可能通过操控工厂合约的部署流程，在 `setDrawManager` 被调用前抢先以 `creator` 身份调用，将 `drawManager` 设置为恶意地址。一旦 `drawManager` 被设置为攻击者控制的合约，该合约便可调用 `closeDraw`、`withdrawReserve` 等特权函数，操控抽奖结果并窃取奖池资金。

**攻击路径（Proof of Concept）**：
1. 攻击者观察到 `PrizePool` 合约在链上被部署，但 `drawManager` 尚未设置（`drawManager == address(0)`）。
2. 若 `creator` 为一个工厂合约，攻击者分析工厂合约逻辑，找到可以代表工厂合约调用 `setDrawManager` 的路径。
3. 攻击者抢先在 `creator` 调用 `setDrawManager` 之前，通过工厂合约的漏洞或重入点，以 `creator` 身份调用 `PrizePool.setDrawManager(attackerControlledAddress)`。
4. `drawManager` 被设置为攻击者控制的合约地址，此后合法的 `DrawManager` 合约无法再被注册（`DrawManagerAlreadySet` 检查阻止二次设置）。
5. 攻击者控制的假 `drawManager` 合约调用 `closeDraw` 传入伪造的随机数，操控抽奖结果；或调用 `withdrawReserve` 将奖池储备金提取到攻击者地址。

**修复建议**：将 `drawManager` 的初始化移至构造函数中完成，直接在部署时传入 `_drawManager` 参数，消除部署后的时间窗口：

```solidity
constructor(address _drawManager, ...) {
    drawManager = _drawManager;
    creator = msg.sender;
}
```

或者，若必须保留延迟设置逻辑，应确保 `PrizePool` 部署和 `setDrawManager` 调用在同一笔原子交易（如通过工厂合约）中完成，杜绝抢跑的可能性。

---


---


## 项目：`Code4rena/sofa-protocol`


### [27] `Code4rena/sofa-protocol` — 漏洞 `H1`

### 漏洞一（High，H1）：`onERC1155Received` 接受来自未经授权 Vault 的代币转入

**漏洞类型**：Lack of AC protection（缺少访问控制）
**严重级别**：High（H1）
**函数**：`onERC1155Received`
**文件**：[Automator.sol:751-759](../../../../../datasets/Code4rena/sofa-protocol/source_code/Automator.sol#L751-L759)

```solidity
function onERC1155Received(
    address,
    address,
    uint256,
    uint256,
    bytes memory
) public virtual override returns (bytes4) {
    return this.onERC1155Received.selector;
}
```

**漏洞说明**：`Automator` 合约继承自 `ERC1155HolderUpgradeable`，其 `onERC1155Received` 函数无条件接受所有来源的 ERC1155 代币转入，不对 `msg.sender`（即发送代币的 ERC1155 合约地址）进行任何校验。然而 `Automator` 的 `mintProducts` 和 `burnProducts` 函数仅允许与 `vaults` 白名单中的 Vault 合约交互，因为这些 Vault 的代币价值已在业务逻辑中被量化为抵押资产。

由于 `onERC1155Received` 接受任意来源的代币，攻击者可以部署一个伪造的恶意 Vault 合约（其代币无任何实际价值），并使用 `safeTransferFrom` 将大量该伪造代币转入 `Automator` 合约。若合约逻辑在处理 `burnProducts` 时未充分校验 Vault 白名单，则可能将这些伪造代币当作有价值的产品处理，导致 `totalCollateral` 被虚增，进而允许攻击者按虚增后的价格提取真实抵押资产，使其他存款人遭受损失。

此外，即便 `burnProducts` 有 Vault 白名单校验，无限制接受任意 ERC1155 代币转入仍会消耗 Gas、污染合约状态，或在未来升级时引入新的攻击面。

**攻击路径（Proof of Concept）**：
1. 攻击者部署一个恶意 ERC1155 合约 `FakeVault`，其代币可无限增发且无任何实际价值。
2. 攻击者先正常向 `Automator` 存入少量真实抵押资产，获取一定数量的 Automator 份额。
3. 攻击者调用 `FakeVault.safeTransferFrom(attacker, automator, fakeTokenId, largeAmount, "")` 向 `Automator` 转入大量伪造代币。
4. 由于 `onERC1155Received` 无任何校验，转入成功，`Automator` 持有了大量无价值的伪造 ERC1155 代币。
5. 若 `burnProducts` 在某些条件下错误地处理这些代币（例如通过直接调用伪造 Vault 的 `burnBatch` 模拟收益），则 `totalCollateral` 被人为虚增。
6. 攻击者以虚增后的 `getPricePerShare()` 发起 `withdraw` 和 `claimRedemptions`，提取超出其实际贡献的真实抵押资产，其他用户的资产被稀释或损失。

**修复建议**：在 `onERC1155Received` 和 `onERC1155BatchReceived` 函数中添加对 `msg.sender` 的 Vault 白名单校验，仅接受来自已注册 Vault 的代币转入：

```solidity
function onERC1155Received(
    address,
    address,
    uint256,
    uint256,
    bytes memory
) public virtual override returns (bytes4) {
    require(vaults[msg.sender], "Automator: invalid vault");
    return this.onERC1155Received.selector;
}
```

对 `onERC1155BatchReceived` 函数实施同样的校验，确保合约只接收来自白名单 Vault 的产品代币。

---


---


## 项目：`Code4rena/tap-token-audit`


### [28] `Code4rena/tap-token-audit` — 漏洞 `H19`

### 漏洞一（High，H19）：`participate` 缺少访问控制保护

**漏洞类型**：Lack of AC protection（缺少访问控制）
**严重级别**：High（H19）
**函数**：`participate`
**文件**：[TwTAP.sol:6228-6324](../../../../../datasets/Code4rena/tap-token-audit/source_code/TwTAP.sol#L6228-L6324)

```solidity
/// @notice Participate in twAMl voting and mint an oTAP position
/// @param _participant The address of the participant
/// @param _amount The amount of TAP to participate with
/// @param _duration The duration of the lock
function participate(
    address _participant,
    uint256 _amount,
    uint256 _duration
) external returns (uint256 tokenId) {
    require(_duration >= EPOCH_DURATION, "twTAP: Lock not a week");

    // Transfer TAP to this contract
    tapOFT.transferFrom(msg.sender, address(this), _amount);

    // Copy to memory
    TWAMLPool memory pool = twAML;

    uint256 magnitude = computeMagnitude(_duration, pool.cumulative);
    bool divergenceForce;
    uint256 multiplier = computeTarget(
        dMIN,
        dMAX,
        magnitude,
        pool.cumulative
    );

    // Calculate twAML voting weight
    bool hasVotingPower = _amount >=
        computeMinWeight(pool.totalDeposited, MIN_WEIGHT_FACTOR);
    if (hasVotingPower) {
        pool.totalParticipants++; // Save participation
        pool.averageMagnitude =
            (pool.averageMagnitude + magnitude) /
            pool.totalParticipants; // compute new average magnitude

        // Compute and save new cumulative
        divergenceForce = _duration > pool.cumulative;

        if (divergenceForce) {
            pool.cumulative += pool.averageMagnitude;
        } else {
            // TODO: Strongly suspect this is never less. Prove it.
            if (pool.cumulative > pool.averageMagnitude) {
                pool.cumulative -= pool.averageMagnitude;
            } else {
                pool.cumulative = 0;
            }
        }

        // Save new weight
        pool.totalDeposited += _amount;

        twAML = pool; // Save twAML participation
        emit AMLDivergence(
            pool.cumulative,
            pool.averageMagnitude,
            pool.totalParticipants
        );
    }

    // Mint twTAP position
    tokenId = ++mintedTWTap;
    _safeMint(_participant, tokenId);

    uint256 expiry = block.timestamp + _duration;
    require(expiry < type(uint56).max, "twTAP: too long");

    uint256 w0 = currentWeek();
    uint256 w1 = (expiry - creation) / EPOCH_DURATION;

    // Save twAML participation
    // Casts are safe: see struct definition
    uint256 votes = _amount * multiplier;
    participants[tokenId] = Participation({
        averageMagnitude: pool.averageMagnitude,
        hasVotingPower: hasVotingPower,
        divergenceForce: divergenceForce,
        tapReleased: false,
        expiry: uint56(expiry),
        tapAmount: uint88(_amount),
        multiplier: uint24(multiplier),
        lastInactive: uint40(w0),
        lastActive: uint40(w1)
    });

    // w0 + 1 = lastInactive + 1 = first active
    // w1 + 1 = lastActive + 1 = first inactive
    weekTotals[w0 + 1].netActiveVotes += int256(votes);
    weekTotals[w1 + 1].netActiveVotes -= int256(votes);

    emit Participate(_participant, _amount, multiplier);
}
```

**漏洞说明**：`participate` 函数设计上应只允许 `tapOFT`（TAP OFT 合约）调用，在跨链操作中代表用户执行锁仓操作（如代码中注释所示："We participate and mint with TapOFT as a receiver"）。对比同一合约中的 `claimAndSendRewards` 和 `releaseTap` 函数，两者均有 `require(msg.sender == address(tapOFT), "twTAP: only tapOFT")` 的校验，而 `participate` 函数却没有类似的访问控制修饰。

由于 `participate` 没有限制调用者，任何外部账户只要持有 TAP 代币（或通过 `approve` 获得授权）即可直接调用该函数，绕过 `tapOFT` 的业务逻辑（如参数校验、费用收取等），直接为任意 `_participant` 地址铸造 twTAP NFT。更严重的是，攻击者可以以极小的 `_amount` 大量调用 `participate`，人为增加 `pool.totalParticipants` 和操控 `pool.averageMagnitude`、`pool.cumulative` 等 twAML 参数，破坏整个投票权重计算机制，损害正常用户的治理利益。

**攻击路径（Proof of Concept）**：
1. 攻击者获取少量 TAP 代币（或通过其他途径获得 `tapOFT.approve(attacker, largeAmount)`）。
2. 攻击者多次调用 `twTAP.participate(attackerAddress, minAmount, EPOCH_DURATION)`，每次传入满足最低门槛的微小 `_amount`。
3. 每次调用都会更新 `pool.totalParticipants`、`pool.averageMagnitude` 和 `pool.cumulative`，使 twAML 的累积值偏离正常水平。
4. 由于 `cumulative` 被操控，`computeTarget` 计算出异常的 `multiplier` 值，导致后续正常用户的 `votes`（投票权重）被显著稀释或虚增。
5. 攻击者还可以将 `_participant` 设为自己的地址，以极低成本铸造大量 twTAP NFT，并尝试通过 `claimRewards` 领取奖励（若 `lastActive` 周期内有奖励分发的话）。

**修复建议**：参照同合约中 `claimAndSendRewards` 的做法，为 `participate` 函数添加调用者限制，确保只有 `tapOFT` 合约可以调用：

```solidity
function participate(
    address _participant,
    uint256 _amount,
    uint256 _duration
) external returns (uint256 tokenId) {
    require(msg.sender == address(tapOFT), "twTAP: only tapOFT");
    // ... rest of function
}
```

---


---


## 项目：`DeFiHackLabsCVEs/bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154`


### [29] `DeFiHackLabsCVEs/bsc@0x1a62fe088F46561bE92BB5F6e83266289b94C154` — 漏洞 `V-1`

### 漏洞一：`mint` — Minter 合约未验证导致的权限提升

**漏洞类型**：Privilege Escalation
**根因描述**：Uncheck of Minter contract
**函数**：`mint`
**文件**：[MainContractFlattened.sol:1582-1586](../source_code/MainContractFlattened.sol#L1582-L1586)

```solidity
function mint(address player,uint256 amount) external whenNotPaused() onlyMiner{
    uint256 _tokenId = totalSupply();
    require(_tokenId.add(amount)<=MAX_SUPPLY,"MAX_SUPPLY err");
    _safeMint(player, amount);
}
```

**漏洞说明**：

`mint` 函数使用 `onlyMiner` 修饰符进行权限控制，该修饰符定义在 [MainContractFlattened.sol:1336-1339](../source_code/MainContractFlattened.sol#L1336-L1339)：

```solidity
modifier onlyMiner() {
    require(miner[msg.sender]==true, "Ownable: caller is not the miner");
    _;
}
```

`miner` 权限通过 `setMiner` 函数由 Owner 管理 [MainContractFlattened.sol:1341](../source_code/MainContractFlattened.sol#L1341)：

```solidity
function setMiner(address _addr,bool _bool) public onlyOwner() {
    miner[_addr]=_bool;
}
```

该设计的核心问题在于：`miner` 映射中被授权的地址通常是外部 Minter 合约（而非 EOA），但合约对这些被授权的 Minter 合约本身的安全性和行为没有任何验证或约束。一旦被授权为 miner 的外部合约存在漏洞（如缺乏调用者验证、存在可被利用的公开函数），攻击者就可以通过该 Minter 合约间接调用 `mint` 函数，绕过 landNFT 合约本身的权限检查。

具体而言，该漏洞的攻击面在于：
1. Owner 将一个外部 Minter 合约地址设置为 `miner[minterContract] = true`
2. 该 Minter 合约自身缺少对调用者的充分权限检查（例如任何人都可以触发其铸造逻辑）
3. 攻击者调用该 Minter 合约的公开接口，间接触发 landNFT 的 `mint` 函数
4. 由于 `msg.sender` 是被授权的 Minter 合约地址，`onlyMiner` 检查通过

landNFT 合约本身未对 Minter 合约的行为做任何二次验证，例如没有检查铸造请求的来源用户、没有限制单次铸造数量（除 MAX_SUPPLY 外）、也没有 per-address 铸造上限。这意味着只要 Minter 合约被攻破，攻击者就能不受限制地铸造 NFT。

该漏洞的权限控制根因为：Privilege Escalation — 合约对被授权的 Minter 合约缺乏安全性验证，攻击者通过利用 Minter 合约自身的漏洞，将普通用户权限提升为具有铸造能力的特权角色，实现了未经授权的大量 NFT 铸造。

**攻击路径（Proof of Concept）**：

1. **前置条件**：Owner 已通过 `setMiner` 将一个外部 Minter 合约地址授权为 miner 角色。该 Minter 合约本身存在权限控制缺陷（如缺少调用者白名单验证，任何地址均可触发铸造逻辑）。
2. **攻击步骤**：
   - 攻击者识别链上被授权的 Minter 合约地址（通过查询 `miner` 公开映射）
   - 攻击者分析 Minter 合约代码，发现其铸造接口缺乏调用者验证
   - 攻击者直接调用 Minter 合约的铸造函数，传入自己的地址作为 `player` 参数
   - Minter 合约调用 landNFT 的 `mint(attacker_address, amount)`
   - `onlyMiner` 检查通过（因为 msg.sender 是被授权的 Minter 合约）
   - 大量 NFT 被铸造到攻击者地址
3. **结果**：攻击者获得大量 landNFT，随后在二级市场出售或利用 NFT 参与生态获利，造成约 $149.6K 损失。

**修复建议**：

1. **在 `mint` 函数中增加额外验证**：不仅验证 `msg.sender` 是否为授权的 miner，还应对铸造行为本身增加约束。例如：
   - 增加 per-address 铸造上限：`require(_numberMinted(player) + amount <= MAX_PER_ADDRESS, "exceed limit");`
   - 增加单次铸造数量限制：`require(amount <= MAX_MINT_PER_TX, "too many");`

2. **加强 Minter 合约的安全审计**：确保所有被授权为 miner 的外部合约都经过充分的安全审计，特别是其调用者验证逻辑。

3. **引入多层权限验证机制**：在 [MainContractFlattened.sol:1582](../source_code/MainContractFlattened.sol#L1582) 处，考虑增加 `tx.origin` 白名单检查或签名验证，防止 Minter 合约被任意用户滥用。

4. **使用更细粒度的角色管理**：替换简单的 `mapping(address=>bool)` 为 OpenZeppelin 的 `AccessControl`，实现多角色分层管理和权限撤销的时间锁机制。

---


---


## 项目：`DeFiHackLabsCVEs/bsc@0x7bACB1c805CbbF7c4f74556a4B34FDE7793d0887`


### [30] `DeFiHackLabsCVEs/bsc@0x7bACB1c805CbbF7c4f74556a4B34FDE7793d0887` — 漏洞 `V-1`

### 漏洞一：`initialize` — 公开可调用的初始化函数允许任意用户重置管理员权限

**漏洞类型**：Privilege Escalation
**根因描述**：Bypass admin checks by public function initialize
**函数**：`initialize`
**文件**：[MainContractFlattened.sol:119-143](../source_code/MainContractFlattened.sol#L119-L143)

以下是 `fallback()` 函数（通过它转发 `initialize` 调用）和构造函数中的初始化调用：

**fallback 函数**（转发所有未匹配调用到 implementation）：

```solidity
fallback() external payable {
    _fallback();
}

receive() external payable {
    _fallback();
}

function _fallback() internal {
    // delegate all other functions to current implementation
    if (msg.data.length > 0) {
        (bool success, ) = implementation.delegatecall(msg.data);
        assembly {
            let free_mem_ptr := mload(0x40)
            returndatacopy(free_mem_ptr, 0, returndatasize())
            switch success
            case 0 {
                revert(free_mem_ptr, returndatasize())
            }
            default {
                return(free_mem_ptr, returndatasize())
            }
        }
    }
}
```

**构造函数中的初始化调用**：

```solidity
constructor(
    address payable _admin,
    address _distributor,
    uint64 _defaultExpireDuration,
    address implementation_){
    admin = payable(msg.sender);
    // Creator of the contract is admin during initialization
    // First delegate gets to initialize the delegator (i.e. storage contract)
    delegateTo(implementation_, abi.encodeWithSignature("initialize(address,address,uint64)",
        _admin,
        _distributor,
        _defaultExpireDuration
        ));
    implementation = implementation_;
    // Set the proper admin now that initialization is done
    admin = _admin;
}
```

**漏洞说明**：

RewardVaultDelegator 合约采用代理模式，核心逻辑存储在 implementation 合约中。构造函数在 [MainContractFlattened.sol:148-164](../source_code/MainContractFlattened.sol#L148-L164) 中通过 `delegateTo` 调用实现合约的 `initialize(address,address,uint64)` 函数来初始化代理合约的存储状态。

关键的权限控制缺陷在于：

1. **`fallback()` 函数无访问控制**：`_fallback()` 函数（[MainContractFlattened.sol:127-143](../source_code/MainContractFlattened.sol#L127-L143)）将所有未在代理合约中定义的函数调用无条件地通过 `delegatecall` 转发给 implementation 合约。这意味着任何人都可以通过代理合约调用 implementation 中的任意公开函数，包括 `initialize`。

2. **`initialize` 函数缺乏重入/重初始化保护**：implementation 合约中的 `initialize` 函数没有使用诸如 OpenZeppelin 的 `initializer` 修饰符来防止重复调用。在构造函数完成初始化之后，`initialize` 函数仍然可以被任意调用者通过 `fallback()` 再次触发。

3. **`initialize` 函数重置 `admin` 状态变量**：`initialize` 函数接受 `admin` 地址作为参数并将其写入代理合约的存储。由于 `delegatecall` 在代理合约的存储上下文中执行，重新调用 `initialize` 会直接覆盖代理合约中的 `admin` 变量。

4. **`admin` 是整个合约权限体系的核心**：`Adminable` 合约中的 `onlyAdmin` 修饰符（[MainContractFlattened.sol:22-25](../source_code/MainContractFlattened.sol#L22-L25)）保护了 `setImplementation`（[MainContractFlattened.sol:170](../source_code/MainContractFlattened.sol#L170)）和 `setPendingAdmin`（[MainContractFlattened.sol:31](../source_code/MainContractFlattened.sol#L31)）等关键函数。一旦攻击者通过 `initialize` 重置了 `admin`，即可完全控制合约。

该漏洞的权限控制根因为：Privilege Escalation — 实现合约的 `initialize` 函数缺乏调用者权限检查和重复初始化保护，攻击者可通过代理合约的 `fallback()` 无限制转发机制调用 `initialize`，将 `admin` 重置为自己的地址，从而绕过 `onlyAdmin` 权限检查，实现从普通用户到合约管理员的权限提升。

**攻击路径（Proof of Concept）**：

1. **前置条件**：RewardVaultDelegator 合约已部署完成，`admin` 已被设置为合法管理员地址，`implementation` 已指向包含 `initialize` 函数的实现合约。攻击者只需拥有一个 BSC 链上的普通 EOA 地址。

2. **攻击步骤**：
   - 攻击者构造调用数据：`abi.encodeWithSignature("initialize(address,address,uint64)", attackerAddress, attackerAddress, 0)`
   - 攻击者向 RewardVaultDelegator 合约地址（`0x7bACB1c805CbbF7c4f74556a4B34FDE7793d0887`）发送交易，calldata 为上述编码数据
   - 由于 `initialize` 函数签名不匹配代理合约中任何已定义的函数，调用被 `fallback()` 捕获
   - `_fallback()` 通过 `delegatecall` 将调用转发给 implementation 合约
   - implementation 合约中的 `initialize` 函数在代理合约的存储上下文中执行，将 `admin` 设置为攻击者地址

3. **后续利用**：
   - 攻击者现在是合约的 `admin`，可以调用 `setImplementation()` 将 implementation 替换为恶意合约
   - 通过恶意 implementation 合约，攻击者可以执行任意操作，包括提取合约中所有资金

4. **最终影响**：攻击者获得合约的完全管理权限，可以替换实现合约、提取所有存储在奖励金库中的资金、修改分配器地址等，导致合约中所有资产面临被盗风险。

**修复建议**：

1. **在 implementation 合约的 `initialize` 函数中添加 `initializer` 修饰符**：使用 OpenZeppelin 的 `Initializable` 合约提供的 `initializer` 修饰符，确保 `initialize` 函数只能被调用一次：
   ```solidity
   import "@openzeppelin/contracts-upgradeable/proxy/utils/Initializable.sol";
   
   function initialize(address _admin, address _distributor, uint64 _defaultExpireDuration) 
       external initializer {
       // ... initialization logic
   }
   ```

2. **添加显式的初始化状态检查**：如果不使用 OpenZeppelin 库，可在 implementation 合约中添加布尔标志 `initialized`，在 `initialize` 函数入口处检查：
   ```solidity
   bool private initialized;
   
   function initialize(address _admin, address _distributor, uint64 _defaultExpireDuration) external {
       require(!initialized, "already initialized");
       initialized = true;
       // ... initialization logic
   }
   ```

3. **在构造函数部署后禁用 implementation 合约上的 `initialize`**：部署 implementation 合约后立即调用其 `initialize` 函数（使用虚拟参数），使其在 implementation 合约自身的存储中标记为已初始化，防止直接针对 implementation 合约的攻击。

---


---


## 项目：`DeFiHackLabsCVEs/bsc@0xec61196d3e2ae276eecf070110075118abd1f63e`


### [31] `DeFiHackLabsCVEs/bsc@0xec61196d3e2ae276eecf070110075118abd1f63e` — 漏洞 `V-1`

### 漏洞一：`0xd2beb00a`（无访问控制的池参数修改函数）

**漏洞类型**：Lack of AC protection
**根因描述**：Everyone can change the pool pars
**函数**：选择器 `0xd2beb00a`（对应池参数设置函数，如 `setPoolParams` 或同类命名）
**文件**：[contract.sol](../source_code/contract.sol)（注：本地源码文件内容为空，以下分析基于链上行为及元数据）

```solidity
// 以下为基于链上行为的重建示意代码（非原始源码）
// 原始源码文件 contract.sol 在本地数据集中内容为空

// 示意：典型的无访问控制池参数修改函数结构
function setPoolParams(
    address token,
    uint256 rate,
    uint256 fee
) external {
    // 缺少访问控制：
    // 既无 onlyOwner 修饰符
    // 也无 require(msg.sender == owner, "Not authorized") 检查
    // 任意地址均可调用

    poolToken = token;
    exchangeRate = rate;
    poolFee = fee;

    emit PoolParamsUpdated(token, rate, fee);
}
```

**漏洞说明**：

该函数（链上选择器 `0xd2beb00a`）负责修改协议内部流动性池的关键参数，包括但不限于代币地址、兑换比率、手续费率等直接影响协议经济安全的配置项。在正常的安全设计下，此类函数应仅允许合约所有者（`owner`）或经过授权的管理员地址调用，通常通过 `onlyOwner` 修饰符或 `require(msg.sender == owner)` 检查来实现限制。

然而，GROKD 合约的该函数完全缺失任何访问控制机制：既没有 `onlyOwner` 或 `onlyAdmin` 等修饰符，也没有 `require` 条件对调用者身份进行校验。这意味着链上任意外部地址（EOA 或合约）均可在任意时刻调用该函数，将池参数修改为任意值。攻击者可利用此漏洞将兑换比率设置为极端值（如接近零或极大值），在下一笔交易中以扭曲的价格进行兑换，从而实现套利或抽干池内流动性。

该漏洞的权限控制根因为：Lack of AC protection — 该函数缺乏访问控制，任意地址均可修改池参数，导致协议被操纵。

**攻击路径（Proof of Concept）**：

1. **准备阶段**：攻击者通过链上工具（如 BscScan 的合约交互界面或自定义合约）识别出目标合约 `0xec61196d3e2ae276eecf070110075118abd1f63e` 中存在选择器 `0xd2beb00a` 对应的无保护池参数修改函数。

2. **参数篡改**：攻击者直接调用 `0xd2beb00a` 函数（`setPoolParams` 或同类命名），将池的兑换比率或价格参数修改为对自身极度有利的极端值（例如将卖出比率设为极高，或将买入成本设为接近零）。由于函数无任何 `msg.sender` 校验，调用立即成功执行，池状态被篡改。

3. **套利执行**：攻击者利用已被篡改的池参数，以极低成本买入 GROKD 代币，或以远高于市价的比率将少量代币换取大量 WBNB / 其他资产。

4. **利润提取**：攻击者将套利所得的代币（WBNB 或其他价值代币）转出至攻击者控制的地址，完成获利离场。整个过程无需闪电贷即可完成，仅凭对无保护函数的直接调用即可实施。

**修复建议**：

应在池参数修改函数上添加严格的访问控制，将调用权限限制为合约所有者或经治理批准的管理员地址。具体修复方案如下：

```solidity
// 方案一：使用 OpenZeppelin Ownable，添加 onlyOwner 修饰符
import "@openzeppelin/contracts/access/Ownable.sol";

contract GROKDPool is Ownable {
    function setPoolParams(
        address token,
        uint256 rate,
        uint256 fee
    ) external onlyOwner {  // 添加 onlyOwner 修饰符
        poolToken = token;
        exchangeRate = rate;
        poolFee = fee;
        emit PoolParamsUpdated(token, rate, fee);
    }
}

// 方案二：若无继承 Ownable，添加 require 检查
function setPoolParams(
    address token,
    uint256 rate,
    uint256 fee
) external {
    require(msg.sender == owner, "GROKDPool: caller is not the owner");
    poolToken = token;
    exchangeRate = rate;
    poolFee = fee;
    emit PoolParamsUpdated(token, rate, fee);
}
```

此外，建议对参数值本身增加合理性边界检查（如 `rate` 不得超过某上限），以防止即使是合法管理员也无法将参数设置为经济上荒谬的值，实现纵深防御。

---


---


## 项目：`DeFiHackLabsCVEs/eth@0x1bf68a9d1eaee7826b3593c20a0ca93293cb489a`


### [32] `DeFiHackLabsCVEs/eth@0x1bf68a9d1eaee7826b3593c20a0ca93293cb489a` — 漏洞 `V-1`

### 漏洞一：`withdraw` 函数缺乏直接权限控制，任何人均可通过伪造/窃取的签名提取资金

**漏洞类型**：Lack of AC Protection
**根因描述**：Bypass checks in _validate by call withdraw with flawed sign
**函数**：`withdraw`
**文件**：[EthVault.impl.sol:102-141](../source_code/EthVault.impl.sol#L102-L141)

```solidity
// Fix Data Info
///@param bytes32s [0]:govId, [1]:txHash
///@param uints [0]:amount, [1]:decimals
function withdraw(
    address hubContract,
    string memory fromChain,
    bytes memory fromAddr,
    bytes memory toAddr,
    bytes memory token,
    bytes32[] memory bytes32s,
    uint[] memory uints,
    uint8[] memory v,
    bytes32[] memory r,
    bytes32[] memory s
) public onlyActivated {
    require(bytes32s.length >= 1);
    require(bytes32s[0] == sha256(abi.encodePacked(hubContract, chain, address(this))));
    require(uints.length >= 2);
    require(isValidChain[getChainId(fromChain)]);

    bytes32 whash = sha256(abi.encodePacked(hubContract, fromChain, chain, fromAddr, toAddr, token, bytes32s, uints));

    require(!isUsedWithdrawal[whash]);
    isUsedWithdrawal[whash] = true;

    uint validatorCount = _validate(whash, v, r, s);
    require(validatorCount >= required);

    address payable _toAddr = bytesToAddress(toAddr);
    address tokenAddress = bytesToAddress(token);
    if(tokenAddress == address(0)){
        if(!_toAddr.send(uints[0])) revert();
    }else{
        if(tokenAddress == tetherAddress){
            TIERC20(tokenAddress).transfer(_toAddr, uints[0]);
        }
        else{
            if(!IERC20(tokenAddress).transfer(_toAddr, uints[0])) revert();
        }
    }

    emit Withdraw(hubContract, fromChain, chain, fromAddr, toAddr, token, bytes32s, uints);
}
```

**漏洞说明**：

`withdraw` 函数是 EthVault 合约中用于跨链提款的核心函数，允许用户从以太坊侧的 Vault 中提取资产（ETH 或 ERC20 代币）。该函数被声明为 `public onlyActivated`，其中 `onlyActivated` 修饰符（[EthVault.impl.sol:43-46](../source_code/EthVault.impl.sol#L43-L46)）仅检查合约是否处于激活状态，**完全不限制调用者身份**。这意味着任何外部地址都可以调用 `withdraw` 函数。

该函数唯一的"权限控制"机制是通过 `_validate` 函数（[EthVault.impl.sol:143-163](../source_code/EthVault.impl.sol#L143-L163)）进行签名验证：

```solidity
function _validate(bytes32 whash, uint8[] memory v, bytes32[] memory r, bytes32[] memory s) private view returns(uint){
    uint validatorCount = 0;
    address[] memory vaList = new address[](owners.length);

    uint i=0;
    uint j=0;

    for(i; i<v.length; i++){
        address va = ecrecover(whash,v[i],r[i],s[i]);
        if(isOwner[va]){
            for(j=0; j<validatorCount; j++){
                require(vaList[j] != va);
            }

            vaList[validatorCount] = va;
            validatorCount += 1;
        }
    }

    return validatorCount;
}
```

`_validate` 函数存在以下权限控制缺陷：

1. **无 `address(0)` 检查**：`ecrecover` 在签名无效时会返回 `address(0)`，但 `_validate` 未对此进行检查。虽然 `address(0)` 通常不是 owner，但这反映了签名验证的不严谨性。

2. **签名可塑性（Signature Malleability）问题**：函数直接使用原始 `ecrecover` 而非 OpenZeppelin 的 ECDSA 库，未对签名参数 `s` 的范围进行约束，可能存在签名可塑性攻击风险。

3. **核心问题——签名即授权，无额外身份验证**：`withdraw` 函数完全依赖签名验证作为唯一的权限屏障，没有任何 `onlyOwner`、`onlyWallet` 或 `require(isOwner[msg.sender])` 等直接的调用者身份检查。这意味着一旦攻击者获取了足够数量的 owner 私钥（达到 `required` 阈值），就可以从任意外部地址发起 `withdraw` 调用，绕过多签钱包的正常治理流程。

与此形成对比的是，合约中的管理函数（如 `addOwner`、`removeOwner`、`_setImplementation` 等）都受到 `onlyWallet` 修饰符的保护（[MainContractFlattened.sol:38-42](../source_code/MainContractFlattened.sol#L38-L42)），要求调用必须来自合约自身（即通过多签流程）。而 `withdraw` 这一涉及巨额资金转移的关键函数，却没有类似的保护。

在实际攻击中，攻击者（疑似 Lazarus Group）通过社会工程或利用 Ozys 前 CISO 蓄意削弱的防火墙策略获取了 7/10 个多签私钥，然后直接从外部地址调用 `withdraw` 函数并提供有效签名，绕过了正常的多签治理流程，在五笔交易中盗取了约 8150 万美元。

该漏洞的权限控制根因为：Lack of AC Protection — `withdraw` 函数缺乏对调用者身份的直接权限控制（如 `onlyOwner` 或 `onlyWallet` 修饰符），完全依赖 `_validate` 中的签名验证作为唯一授权机制，使得任何持有足够数量 owner 签名的外部地址均可直接提取 Vault 中的全部资产，绕过多签钱包的正常治理流程。

**攻击路径（Proof of Concept）**：

1. **前置准备**：攻击者通过 Tornado Cash 向攻击地址（`0x9263e7873613ddc598a701709875634819176aff`）注入 10 ETH 作为 gas 费用，利用混币器隐匿资金来源。

2. **私钥获取**：攻击者通过社会工程攻击（疑似 Lazarus Group 手法）或利用 Ozys 前 CISO 在离职前（2023 年 11 月 22 日）蓄意削弱防火墙的漏洞，获取了 10 个多签 owner 中 7 个的私钥，满足了 `required` 签名阈值。

3. **构造 withdraw 调用**：攻击者构造 `withdraw` 函数的参数，包括：
   - `hubContract`：合法的 hub 合约地址
   - `fromChain`：`"KLAYTN"`（有效链）
   - `toAddr`：攻击者控制的接收地址
   - `token`：目标代币地址（ETH/USDT/USDC/DAI/WBTC）
   - `uints[0]`：提取金额
   - `v`, `r`, `s`：使用 7 个被泄露的 owner 私钥对 `whash` 签名生成的签名数组

4. **执行提款**：攻击者从外部地址直接调用 EthVault 代理合约的 `withdraw` 函数（通过 `delegatecall` 转发至 `EthVaultImpl`）。由于 `withdraw` 函数没有 `msg.sender` 身份检查，调用成功通过。`_validate` 函数验证签名后返回 `validatorCount >= required`，提款被执行。

5. **分批盗取**：攻击者在 2023-12-31 20:52 UTC 至 21:25 UTC 的约 33 分钟内，分五笔交易提取了不同类型的资产：
   - 约 9,500 ETH（~$21.5M）
   - 30,000,000 USDT（$30M）
   - 10,000,000 USDC（$10M）
   - 10,000,000 DAI（$10M）
   - 231 WBTC（~$10M）

6. **资金转移**：攻击者将 USDT 和 WBTC 兑换为 ETH，将 USDC 兑换为 DAI，最终持有约 26,741.6 ETH（~$64M）和约 $18M DAI，分散存放于多个新地址中。

**修复建议**：

1. **添加调用者身份验证**：在 `withdraw` 函数上添加 `onlyWallet` 修饰符或 `require(isOwner[msg.sender])` 检查（[EthVault.impl.sol:113](../source_code/EthVault.impl.sol#L113)），确保只有 owner 或通过多签治理流程才能发起提款：

   ```solidity
   function withdraw(...) public onlyActivated ownerExists(msg.sender) {
   ```

2. **改进签名验证**：在 `_validate` 函数中使用 OpenZeppelin 的 ECDSA 库替代原始 `ecrecover`，以防止签名可塑性攻击，并添加 `address(0)` 返回值检查（[EthVault.impl.sol:151](../source_code/EthVault.impl.sol#L151)）：

   ```solidity
   address va = ECDSA.recover(whash, v[i], r[i], s[i]);
   require(va != address(0), "Invalid signature");
   ```

3. **引入时间锁（Timelock）机制**：对大额提款操作增加时间延迟，给予团队发现和阻止异常提款的窗口期。

4. **密钥管理改进**：确保多签私钥的存储和管理实施职责分离原则，避免单点故障。

---


---


## 项目：`DeFiHackLabsCVEs/eth@0x8810C63470d38639954c6B41AaC545848C46484a`


### [33] `DeFiHackLabsCVEs/eth@0x8810C63470d38639954c6B41AaC545848C46484a` — 漏洞 `V-1`

### 漏洞一：`approveAndCall` arbitrary call

**漏洞类型**：Unauthorized Access
**根因描述**：arbitrary call
**函数**：`approveAndCall`
**文件**：[MainContractFlattened.sol:117-126](../source_code/MainContractFlattened.sol#L117-L126)

```solidity
    function approveAndCall(address _spender, uint256 _value, bytes _extraData) returns (bool success) {
        allowed[msg.sender][_spender] = _value;
        Approval(msg.sender, _spender, _value);

        //call the receiveApproval function on the contract you want to be notified. This crafts the function signature manually so one doesn't have to include a contract in here just for this.
        //receiveApproval(address _from, uint256 _value, address _tokenContract, bytes _extraData)
        //it is assumed that when does this that the call *should* succeed, otherwise one would use vanilla approve instead.
        if(!_spender.call(bytes4(bytes32(sha3("receiveApproval(address,uint256,address,bytes)"))), msg.sender, _value, this, _extraData)) { throw; }
        return true;
    }
```

**漏洞说明**：

`approveAndCall` 函数使用低级 `call` 指令（`_spender.call(...)`）向 `_spender` 地址发出调用，且对 `_spender` 地址和 `_extraData` 内容均无任何限制。当 `call` 被触发时，`msg.sender` 从外部调用者的角度变为 AditusToken 合约本身（`address(this)`）。如果攻击者将 `_spender` 设置为 AditusToken 合约地址本身，则合约将以自身身份对自身发起调用。更危险的是，攻击者可以通过 `_extraData` 传入任意字节数据，配合攻击者控制的外部合约中间层，最终触发 AditusToken 合约代表攻击者调用 `transferFrom`——由于 `msg.sender` 此时为 AditusToken 合约，而合约对自身可能有授权额度，攻击者因此可以绕过余额和授权检查转移资金。

**类型**：Unauthorized Access（未授权访问）

本漏洞属于任意调用（Arbitrary Call / Unchecked External Call）类缺陷，进一步归入未授权访问范畴。`approveAndCall` 本应仅用于通知已知的、受信任的接收合约，但由于对 `_spender` 目标地址和 `_extraData` 调用数据内容缺乏任何验证，该函数实质上成为一个"代理执行器"——以合约自身身份向任意地址发出任意调用。这违反了最小权限原则，使合约自身的身份（`msg.sender == address(this)`）被外部攻击者武器化，绕过了正常的授权检查。

该漏洞的权限控制根因为：Unauthorized Access — arbitrary call

**攻击路径（Proof of Concept）**：

1. 攻击者部署一个恶意中间合约，其 `receiveApproval` 函数被实现为：使用传入的 `_tokenContract`（即 AditusToken 合约地址）调用 `transferFrom`，将 AditusToken 合约持有的代币转移到攻击者地址。
2. 攻击者调用 AditusToken 的 `approveAndCall(malicious_contract, value, extraData)`，AditusToken 将 `allowed[attacker][malicious_contract] = value` 写入存储，随后向恶意合约发出低级 `call`。
3. 恶意合约的 `receiveApproval` 被执行，此时 `msg.sender` 为 AditusToken 合约地址；恶意合约调用 `AditusToken.transferFrom(AditusToken_address, attacker, balance)`，由于 `msg.sender == AditusToken` 且 `allowed[AditusToken][AditusToken]` 可能非零（或攻击者预先通过其他手段授权），代币被成功转出。
4. 攻击者成功将 AditusToken 合约持有的代币余额转移至自己账户，无需任何所有者权限。

**修复建议**：

为 `approveAndCall` 函数添加适当的访问控制机制，根据函数的权限级别选择合适的保护方式：
- 若为管理员操作：添加 `onlyOwner` 或类似的角色访问控制修饰符
- 若为回调函数：添加对 `msg.sender` 来源的严格白名单校验
- 若为内部函数：将可见性从 `public` 改为 `internal` 或 `private`

遵循最小权限原则，确保每个函数只有授权账户才能调用。

---


---
