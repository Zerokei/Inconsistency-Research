# Ethena 源码语义图：阶段二

输入为同目录 `facts.json`。建图器只读取该文件及其中保留的源码片段，不读取漏洞报告、修复或先前规则恢复输出。没有调用模型。本阶段只组织源码事实关系。

产物：`semantic-graph.json` 为完整机器可读图；`graph-validation.json` 为保存后的只读校验结果。`build_graph.py` 和 `validate_graph.py` 保留构建与校验入口。

包含 1518 个节点、2430 条边，保留全部 90 条输入事实、47 处原始调用绑定。modifier 实例化后有 61 个调用位置节点；这些是结构展开计数，不是新事实或检测成果。


## 关系的含义

| 关系 | 说明 |
|---|---|
| `reads_storage` / `writes_storage` | 显式写入或表达式／已记录访问器的状态读取 |
| `storage_family` / `storage_address_operand` | 连接存储声明及索引、基址依赖；不证明两个符号地址相等 |
| `references_storage` | 取得 storage 引用，区别于读取该位置的值 |
| `initialized_from` / `uses_symbol` | 局部变量来源与作用域内的值依赖 |
| `binds_argument` | 按调用帧、位置绑定实参与解析后形参；保留原声明的形参引用 |
| `binds_modifier_argument` | 将宿主参数／常量绑定到独立 modifier 实例 |
| `control_flow` | 条件分支、正常完成、return、revert，以及 modifier 前缀／函数体／后缀 |
| `invoke` / `return_from_call` / `propagate_revert` | 调用、同帧返回及异常传播；遍历时必须匹配调用栈 |
| `accessor_result` / `operand` | 有源码返回表达式的访问器摘要，以及保留短路条件的操作数关系 |
| `has_unexpanded_call` / `opaque_failure` | 未展开实现的调用边界及其可能失败出口 |
| `annotates` | 源码原注释；不作为可执行检查或推导出的规则 |

每个节点和每条边都引用 `evidence`。证据保存输入 JSON Pointer、源码文件 ID、行号及原文；可由 `source_files` 定位原始 Solidity 文件及哈希。

## 调用关系摘要

下图仅是完整图中的调用关系投影，不表示各条调用都必然发生或图中的左右位置代表执行顺序。条件、modifier、返回匹配及具体参数依赖以 JSON 图为准。

```mermaid
flowchart TD
    U0["ERC4626.redeem"]
    U1["StakedUSDe._withdraw"]
    U2["ERC4626._withdraw"]
    U3["ERC20._spendAllowance"]
    U4["ERC20._burn"]
    U5["StakedUSDe._beforeTokenTransfer"]
    U6["SafeERC20.safeTransfer"]
    U7["StakedUSDe._checkMinShares"]
    U0 -->|"B33"| U1
    U1 -->|"B35"| U2
    U2 -->|"B40 / caller != owner"| U3
    U2 -->|"B41"| U4
    U4 -->|"B26"| U5
    U2 -->|"B42"| U6
    U1 -->|"B37"| U7
```

| 输入调用 ID | 声明调用位置 → 当前已记录继承关系下的目标 | 位置绑定 |
|---|---|---|
| B33 | `vault.redeem` → `staked.withdraw` | caller ← _msgSender(); receiver ← receiver; _owner ← owner; assets ← assets; shares ← shares |
| B35 | `staked.withdraw` → `vault.withdraw.internal` | caller ← caller; receiver ← receiver; owner ← _owner; assets ← assets; shares ← shares |
| B40 | `vault.withdraw.internal` → `erc20.spend` | owner ← owner; spender ← caller; amount ← shares |
| B41 | `vault.withdraw.internal` → `erc20.burn` | account ← owner; amount ← shares |
| B26 | `erc20.burn` → `staked.before` | from ← account; to ← address(0); $unnamed_2 ← amount |
| B42 | `vault.withdraw.internal` → `safe.transfer` | token ← _asset; to ← receiver; value ← assets |
| B37 | `staked.withdraw` → `staked.minShares` |  |

原始参数名属于各自函数作用域。即使两个函数的参数都叫 `owner`，图也不会自动将它们合并；只有相应调用帧上的实参绑定才连接二者。`caller`、`receiver` 等地址既不被预设为相等，也不被预设为不同。

## 读取和执行时的边界

- 图是输入事实范围内的部分语义图。语句片段解析器支持本次保存的 block、if/else、unchecked、require、return、revert 和 modifier 占位符；没有使用 Solidity 编译器 AST。
- 虚函数目标只在已保存声明与继承关系中选择唯一更具体的定义；这不替代完整编译器的 C3 线性化。`super` 与明确的库调用保留输入的声明目标。
- 同一存储声明下的两次访问，只有在索引、作用域、调用帧等条件匹配时才可能指向同一位置。本轮没有求解地址别名、状态版本或写入到读取的可达性。
- `normal_return_summary_only` 边只能在被调用函数正常返回时使用；它们不能与展开模式混用来跳过被调用函数中的检查。`unbound_modifier_template` 是模板占位，不是实际函数体路径。
- `||` 与 `&&` 的右操作数保留短路激活条件。没有合并成协议预期约束，也没有求解完整路径可行性。
- 未展开调用及所缺实现列在 `frontier` 中。没有为其补造返回语义、外部状态变化或回调目标。基类构造调用 B47 保留参数绑定，但没有完整构造顺序 CFG。

复建及只读复核（在仓库根目录执行）：

```sh
uv run --offline python docs/analysis/2026-10-19-ethena-source-facts/build_graph.py
uv run --offline python docs/analysis/2026-10-19-ethena-source-facts/validate_graph.py
```

输入 facts SHA-256：`c0b3cc840e4b22221f92f62646e6676b215512c468551db7af41369d000c8cdf`。
