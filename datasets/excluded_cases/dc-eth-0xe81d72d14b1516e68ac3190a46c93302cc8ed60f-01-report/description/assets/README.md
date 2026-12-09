# Coinlancer / CVE-2018-17111：原始来源与可达性复核

复核日期：2026-10-22。目标：`eth@0xe81d72d14b1516e68ac3190a46c93302cc8ed60f`。

**结论：`onlyOwner` 中的比较条件确实写反，但该合约没有任何函数使用此修饰符，原标注的可利用权限提升路径不成立。建议从已确认可利用的源码型访问控制 GroundTruth 正样本中剔除，保留为未使用的错误鉴权代码及代码复用风险材料。此次仅重新获取源码、保存复核，不修改网站分类或冻结数据。**

## 1. 从 CVE 重新追溯源码

1. 下载 [CVE 官方结构化记录](https://raw.githubusercontent.com/CVEProject/cvelistV5/main/cves/2018/17xxx/CVE-2018-17111.json)，其 reference 指向 TEAM-C4B 的原始披露。
2. 下载原披露的固定提交版本 [`6c3ddcb735af820511855dcd33a4292c47078be0`](https://github.com/TEAM-C4B/CVE-LIST/blob/6c3ddcb735af820511855dcd33a4292c47078be0/CVE-2018-17111/README.md)。其 Explorer 引用的正是候选地址，未发生地址错配。
3. 重新下载该地址的 [Etherscan 验证源码页面](https://etherscan.io/address/0xe81d72d14b1516e68ac3190a46c93302cc8ed60f#code)，提取完整 Solidity 源码及 ABI，而非只读取原数据集中的代码片段。

重新获取的完整源码：[Coinlancer.etherscan.sol](sources/Coinlancer.etherscan.sol)，124 行；ABI：[Coinlancer.abi.json](sources/Coinlancer.abi.json)。源码在统一 CRLF/LF 后与数据集 `source_code/Coinlancer.sol` 完全一致；数据集 `MainContractFlattened.sol` 在文件头添加编译声明后包含同一份源码。此次没有发现需要以另一份合约源码替换候选的证据。

原始页面、CVE JSON、仓库提交记录及披露原文保存在 [retrieval](retrieval/)；下载 URL、文件大小与 SHA-256 见 [downloads.json](retrieval/downloads.json)。本仓库没有技能旧流程所指的 `datasets/datasets.xlsx`，已改用现有 `datasets/metadata/defi_hack_labs_cves.json` 核对条目 85，未将工作簿缺失误报成条目缺失。

## 2. 错误的条件为什么没有形成越权路径

新下载源码 L51–57 的注释要求只允许 owner，条件却是：

```solidity
modifier onlyOwner() {
    require(msg.sender != owner); {
    }
    _;
}
```

**如果某个操作使用该修饰符**，非 owner 会通过，owner 会被拒绝。这确实是与注释相反的授权谓词。但是，对完整源码排除注释后，`onlyOwner` 标识符只出现一次，即 L52 的定义；不存在修饰符应用位置。

修饰符不是可通过 ABI 独立调用的函数。攻击者不能直接发送一次 `onlyOwner()` 调用，再把“通过检查”的结果用于调用其他函数。没有使用该修饰符的操作，就没有由这个反向谓词放行的敏感效果。

完整实现只有构造函数及六个显式 ERC-20 函数；继承的 `ERC20Interface` 仅声明接口，没有额外管理逻辑。

| 实际代码位置 | 操作 | 与调用者有关的约束或效果 |
|---|---|---|
| L60–63 | `Coinlancer()` 构造函数 | 部署时初始化 owner，并把固定供应量分配给 owner；没有使用错误修饰符。 |
| L65–72、L121–123 | 供应量、余额、allowance 查询 | 只读；没有敏感管理效果。 |
| L75–86 | `transfer()` | 扣减 `balances[msg.sender]`，不依赖 owner 管理员身份。 |
| L94–111 | `transferFrom()` | 检查并扣减 `allowed[_from][msg.sender]`，没有通过错误修饰符跳过 allowance。 |
| L115–119 | `approve()` | 只写 `allowed[msg.sender][_spender]`，授权主体绑定当前调用者。 |

ABI 包含六个显式 ERC-20 函数及 `name`、`symbol`、`decimals`、`owner` 四个公开变量 getter。**不存在 `setOwner()`、`transferOwnership()`，也没有任何使用 `onlyOwner` 的增发、提款或配置入口。**完整源码亦没有低级动态分发、代理委托或额外实现合约可补足这条利用路径。

因此，不能从“鉴权谓词写反”直接推导“非 owner 已经获得某项管理权限”，也不能声称实际 owner 已被该条件锁死。当前合约没有执行该条件的业务路径。

## 3. 原披露明确说明不可利用

原披露 [Exploit 段落](retrieval/disclosure.README.md#L33) 明确写道：

> This bug is not exploitable, because the code does not use this modifier.

其后讨论的是未来其他代币复用并实际应用该修饰符时的风险。CVE/NVD 的摘要使用了潜在风险表述，但旧模型报告丢失了这一限制。

旧报告中的利用步骤假设攻击者调用 `setOwner`、`transferOwnership` 等管理函数；这些函数既不在源码中，也不在 ABI 中。因而这不是一个已经由真实代码支持的 PoC。报告将 2018-09-18 称为“攻击日期”也缺少事件依据；该日期对应 CVE 发布记录，不能据此声称发生了实际攻击或资产损失。

## 4. 分类与修复判断

- 代码层面：存在错误但未被使用的授权修饰符，属于潜在代码缺陷和复用风险。
- 当前部署合约层面：没有建立该错误到敏感效果的可达执行路径，不成立为已确认可利用的权限提升漏洞。
- GroundTruth 建议：剔除该正样本，而不是强行归入某个现有 Pattern。原始 CVE、源码、模型材料应保留用于追溯。
- 防御性处理：移除未使用代码，或者在将来应用前把条件改为 `msg.sender == owner`。此处是源码推导建议，未核验项目方补丁，不宣称存在已确认事件修复。

本次不证明合约没有其他缺陷，也不否定该反向条件在其他实际使用它的合约中可能构成权限漏洞。

## 5. 验证与边界

[extract_and_verify.py](extract_and_verify.py) 从原始 Etherscan HTML 提取源码和 ABI，并保存函数头清单、修饰符出现位置、源码比较及授权约束检查。[verification.json](verification.json) 记录 15 项检查通过及原有目标文件校验和。

执行方式：

```sh
UV_CACHE_DIR=/private/tmp/asymmetry-uv-cache uv run --offline python docs/analysis/2026-10-22-coinlancer-cve-reanalysis/extract_and_verify.py
```

本次采用完整源码人工阅读及词法清单核验，没有声称执行编译器 AST 分析、字节码重编译、历史 RPC 模拟或攻击 EVM 复现。充分结论是此特定错误修饰符在该份完整合约中未被使用；并不需要构造一个不存在的管理入口来“复现”它。

冻结数据、旧模型报告、候选身份和网站分类均保留，未发布。
