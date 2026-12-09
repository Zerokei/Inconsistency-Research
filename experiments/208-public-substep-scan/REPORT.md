# 公开子步骤的全范围静态扫描

② 的静态入口为 [scan.py](scan.py)。默认读取当前 `datasets/manifest.json` 的全部 `test_cases`，核对每份 buggy 源码的字节哈希，按登记范围枚举文件内每个可作目标的 `contract` 声明。仅依赖段可提供编译上下文，复现和重建源码按登记标记排除。项目名、文件名和历史候选都不参与选择。[输入范围](r247/manifest.json)

在每个入选声明内，沿用实验 67 的条件：从一个公开非只读入口出发，经同一声明的函数或 modifier 到达另一个公开非只读入口。能解析到具体声明的调用进入[静态候选](r247/inventory.json)。只有语法树时，按名称和参数个数得到的可能调用进入[待核清单](r247/syntax-review.json)。两种结果均保留来源案例、父函数与行号。[逐文件记录](r247/sources.json)

| registry_version 247 的范围 | 结果 |
|---|---:|
| 在研项目 / 案例 | 100 / 117 |
| 登记文件次数 / 排除复现或重建 / 实际处理 | 175 / 4 / 171 |
| 能解析类型 / 仅语法 / 无语法树（文件次数） | 131 / 40 / 0 |
| 不同源码哈希 / 不同目标声明（源码哈希、名字、位置） | 160 / 857 |
| 有编译器调用关系的候选（跨案例按项目、声明名及函数源码哈希去重） | 136 |
| 其中旧版已有 / 新增 | 68 / 68 |

7 个候选身份在只具备语法信息的输入中出现，其中 1 个在另一份可解析输入中也有编译器证据。两份清单保留各自的证据，不将两种计数直接相加。

Spartan 的 `Dao.sol` 共选入 10 个合约声明。编译器确认同一个 `SynthVault` 内的 `deposit`（2490 行）调用 `depositForMember`（2495 行），#124 因而进入静态队列。过去只选了 `Dao` 及其基类。全库模型调用为零，新增入口的 TP、FP 与家族 Recall 尚待端到端评估。

对新增 68 个子入口的[逐项源码复核](new-candidate-review.md)按同一具体效果比较父路径和直调路径，排除 50 项，2 项有源码支持，16 项待核。其中 Spartan SynthVault 对应已登记的 #124。Vader Vault 的代存计时仅为源码观察，未找到对应的公开攻击事件或同版本审计 finding，漏洞状态待确认。冻结复核表中的“支持”描述源码与 Pattern 的吻合程度。

## 复核

正常运行时省略 `--registry` 即使用当前登记源码。以下命令在新目录重建本版扫描并逐文件比对；运行目录为仓库根目录。

```sh
uv run --offline python experiments/208-public-substep-scan/scan.py --registry experiments/208-public-substep-scan/registry-247.json.gz --out /tmp/substep-208-replay
diff -qr experiments/208-public-substep-scan/r247 /tmp/substep-208-replay
```
