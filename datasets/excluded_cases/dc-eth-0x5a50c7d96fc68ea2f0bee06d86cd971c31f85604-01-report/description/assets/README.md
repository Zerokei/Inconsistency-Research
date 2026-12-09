# RC / TokenSale（CVE-2020-17753）地址与授权根因复核

复核日期：2026-10-22。完整源码与证据已保存本地；本轮未改变网页分类、候选身份或冻结数据，未发布网站。

结论：实际存在问题的部署是 **TokenSale `0xc1cF194C1449713Bf811a93F4E1A6211C1713E34`**。原披露链接的 `0x403E…446A` 和当前候选 `0x5a50…5604` 都是 RC，均关联这个 TokenSale。建议按真实漏洞位置复核本候选，归入 **Incorrect Authorization Subject（权限约束主体错误，Pattern 12）**。

此前将原披露地址 `0x403E…446A` 直接称作 TokenSale 的判断不准确；完整验证源码、ABI、构造参数和部署日志已纠正这一点。

## 1. 完整源码与来源

- 实际 TokenSale 完整编译源码：[TokenSale.sol](../../../vulnerability-atlas/content/supplemental-source/rc-tokensale/c1cf194c/TokenSale.sol)，427 行，保留下载内容及换行。
- 同目录保存编译器 metadata、标准 JSON 编译输入、ABI、来源记录及部署关联证据。源码同时包含依赖声明和其他合约声明，实际编译目标为 `TokenSale.sol:TokenSale`。
- 三个地址各自的完整源码保存于 [sources](sources/)；原始 Sourcify JSON、Etherscan 页面、创建交易页面与原披露保存于 [retrieval](retrieval/)。
- 来源与源码比较：[provenance.json](provenance.json)。部署调用关系：[deployment-linkage.json](deployment-linkage.json)。文件校验和：[sha256-manifest.json](sha256-manifest.json)。

三份 Sourcify 记录的 creationMatch、runtimeMatch 均为 `match`；运行时代码比较仅标记 CBOR 元数据替换。这里不把该结果写成原始元数据字节完全一致。另独立提取 Etherscan 的源码和 ABI：源码在统一换行后与 Sourcify 相同，ABI 完全相同。

来源：

- [原披露 Phishing.md](https://github.com/hellowuzekai/blockchains/blob/master/Phishing.md)
- [实际 TokenSale 的 Etherscan 验证源码](https://etherscan.io/address/0xc1cf194c1449713bf811a93f4e1a6211c1713e34#code)
- [实际 TokenSale 的 Sourcify 完整验证记录](https://sourcify.dev/server/v2/contract/1/0xc1cf194c1449713bf811a93f4e1a6211c1713e34?fields=all)

## 2. 地址与实际调用关系

| 对象 | 地址 | 实际编译目标 | 构造参数关系 |
|---|---|---|---|
| 原披露列出的地址 | `0x403E518F21F5Ce308085Dcf6637758C61f92446A` | RC，solc 0.4.21 | `_tokenSaleContract = 0xc1cf…3e34` |
| 当前候选地址 | `0x5a50C7D96fC68ea2F0bEE06D86CD971c31F85604` | RC，solc 0.4.24 | `_tokenSaleContract = 0xc1cf…3e34` |
| 实际漏洞合约 | `0xc1cF194C1449713Bf811a93F4E1A6211C1713E34` | TokenSale，solc 0.4.21 | 自身保存代币与 RC 角色表 |

两份 RC ABI 都没有 `addMeByRC()`、`claim()`；TokenSale ABI 包含两者。两个 RC 构造参数的第一个地址均指向同一个实际 TokenSale，并由构造函数执行外部注册调用。

```text
原披露地址 403E… 的 RC ─┐
                       ├──→ c1cf… 的 TokenSale
当前候选地址 5a50… 的 RC ┘        addMeByRC / rc / onlyRC / claim
```

还核对了两笔成功的 RC 创建交易：

- [403E RC 创建交易](https://etherscan.io/tx/0x0eab683355c9fe4fe977b860e43ee2d97f84314eaaddefb3760bb12aac007af9)：区块 5392280，日志索引 42，由 `c1cf…` 发出 `NewRC(403E…)`。
- [5a50 RC 创建交易](https://etherscan.io/tx/0x7c93f3d7317e20e2a7ef0b13343799aaa19f666c4fa3ff5a72602dc69a6a42bd)：区块 5636634，日志索引 62，由 `c1cf…` 发出 `NewRC(5a50…)`。

因此，关联同时由源码、构造参数和实际登记事件支持，不能再描述为“两个地址没有调用关联”。两个 RC 之间没有直接互调证据；它们共享同一 TokenSale。

原披露 RC 附带的 TokenSale 完整声明，与真正 TokenSale 的声明在统一换行后完全相同。当前候选附带的声明仅将 `tokenValueInEther` 的形参及对应引用从 `_oneTokenInUsdWei` 改为 `_oneTokenInFiatWei`；登记、鉴权及 claim 逻辑相同。差异记录于 [TokenSale-declaration-comparison.diff](TokenSale-declaration-comparison.diff)。

## 3. 授权根因

以实际 c1cf TokenSale 源码为准：

| 语义 | 源码位置 | 行为 |
|---|---|---|
| 管理员身份 | TokenSale.sol L48–56 | owner 在部署时初始化；正常 onlyOwner 检查 msg.sender |
| 角色登记时的 check | TokenSale.sol L380 | `tx.origin == owner` |
| 角色登记时的 set | TokenSale.sol L382 | `rc[msg.sender] = true` |
| 后续权限消费 | TokenSale.sol L336–339 | onlyRC 检查 `rc[msg.sender]` |
| 资产 effect | TokenSale.sol L420–422 | claim 调用配置代币的 transfer |

根因是**用于证明授权的主体与实际获授角色的主体不同**。owner 发起一条调用链，不足以证明其批准链中的任意中间合约成为 RC。正常 owner 部署 RC 时的自注册路径，被扩展为 owner 调用链中的任何合约均可自行取得 RC 身份。

源码及原披露支持以下攻击路径：

1. TokenSale 的 owner 发起一笔交易，被诱导进入攻击者控制的合约。
2. 恶意合约调用实际 TokenSale 的 addMeByRC。此时 tx.origin 是 owner，msg.sender 是恶意合约。
3. 检查通过，恶意合约被写入 rc 角色表；登记不会因外层交易结束而自动撤销。
4. 攻击者随后经恶意合约调用 claim(attacker, amount)，onlyRC 按登记结果正常放行，转走 TokenSale 所配置代币的库存。

普通攻击者独立发起的注册调用无法满足 owner 条件；需要上述 owner 调用链。claim 本身没有缺少 onlyRC，真正问题位于上游角色授予时的主体错配。转移范围受实际配置代币及其余额、转账实现限制，不能称为任意代币或全部管理员权限。

## 4. Pattern 判断与修复方向

最合适的单标签是 **Incorrect Authorization Subject（权限约束主体错误）**。它直接解释 `tx.origin` 和获权 `msg.sender` 的错配。Authorization Enforcement Gap 是更宽泛的描述；Inconsistent Authorization State Updates 描述了错误建立角色状态的结果；Missing External Contract Authentication 需要进一步引入创建来源或资格约束；Unauthorized Asset Disposition 则偏向接管后的资产效果。均不如 Pattern 12 精确，不据此追加标签。

修复应让 owner 明确批准指定 RC 地址，例如经受控的 `setRC(address,bool)` 登记，或将部署和注册放进受信工厂流程。不能只把条件机械改成 `msg.sender == owner`，同时保留 `rc[msg.sender] = true`：那会登记 owner 自己，并破坏正常 RC 构造函数调用注册的流程。

以上是源码推导的修复方向，未核验项目方最终补丁。

## 5. 验证范围

- 已保存完整验证源码，核对三个地址的编译目标、ABI、构造参数、源码差异及两笔实际 RC 创建交易的登记事件。
- 公开 RPC 请求返回 HTTP 403，因此未读取实时 storage 或 rc getter。历史登记关系已通过 Etherscan 创建交易日志独立核验；不据此声称当前 owner、角色状态或库存仍与部署时一致。
- 没有执行攻击 EVM 复现，没有确认历史恶意盗币交易，也不把披露日期称为攻击日期。
- 网页分类与冻结候选身份暂未改变。后续正式案例应明确实际缺陷位于关联的 c1cf TokenSale，保留原 RC 候选键和原始披露地址用于追溯。
