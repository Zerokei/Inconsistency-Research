# 实验 31 报告：原子授权关系任务拆分

## 结论

在实验 30 的四个 development 项目上，推荐拆分结果是 **28 个关系 atom，打包为 10 个 Luna task**。若每个 atom 都单独调用模型，则会是 28 次；当前方案让最多 4 个高度共享源码的 atom 共用一次调用，因此实际建议调用数是 10。

四条已暴露 GT 必要关系均能完整落入单个 atom，且该 atom 完整落入单个 packet：`4/4`。本实验没有调用模型，所以这只是输入充分性与任务规模结论，不是检出率。

## 项目源码规模与任务数

以下“项目规模”固定为本实验实际可见的 `datasets/test_cases/<case>/buggy/` 登记 Solidity 源码，不包含 fixed、报告附件或完整上游仓库。`有效代码行` 是词法移除行注释和块注释后仍非空的行；`C/I/L` 分别表示去重后的 contract、interface、library 名称数量。

| 项目 | 物理源码文件 | 总行数 | 有效代码行 | C/I/L | callable 声明 | 静态函数节点 | atoms | Luna tasks |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BendDAO H-07 | 6 | 6,733 | 3,666 | 5 / 8 / 19 | 332 | 894 | 7 | 3 |
| TIME/ERC2771 V-1 | 7 | 1,333 | 684 | 8 / 2 / 1 | 80 | 416 | 7 | 2 |
| Holograph M-01 | 1 | 17,231 | 5,569 | 39 / 36 / 4 | 835 | 871 | 13 | 4 |
| MIMO H-04 | 1 | 697 | 287 | 4 / 1 / 2 | 33 | 33 | 1 | 1 |

这里物理文件数不能单独代表规模：Holograph 的一个文件是 720,369 B 的扁平化源码，包含 79 个具名 Solidity 类型；BendDAO 的主要文件同样是 flattened，并另有 5 个跨合约补充文件。`静态函数节点` 来自实验 22 事实库，BendDAO 和 TIME 存在多个 compilation unit，因而可能高于登记源码中的 callable 声明次数。

从规模看，当前拆分没有简单地“每若干行一个 task”：任务边界由授权关系数量决定。Holograph 是最大输入，得到 4 个 task；BendDAO 次之，且跨阶段 storage 关系导致 3 个 task；TIME 虽较小，但仍有 7 个独立关系 atom；MIMO 的单一 payload-boundary 关系只需 1 个 task。

## 逐项目任务数据量

| 项目 | relation atoms | atom 构成 | 推荐 Luna tasks | 累计源码估算 tokens | 最大单 task 源码估算 tokens |
|---|---:|---|---:|---:|---:|
| BendDAO H-07 | 7 | consumer/effect 3；route 2；stored-principal 2 | 3 | 8,511 | 4,298 |
| TIME/ERC2771 V-1 | 7 | consumer/effect 5；route 2 | 2 | 1,772 | 968 |
| Holograph M-01 | 13 | consumer/effect 5；route 8 | 4 | 6,375 | 2,571 |
| MIMO H-04 | 1 | payload-boundary 1 | 1 | 474 | 474 |
| **合计** | **28** | — | **10** | **17,132** | **4,298** |

这里的 token 是按源码字节除以 4 的离线估算，不是模型账单 token。实际渲染的 10 个输入合计 102,403 B，没有超出 48 KiB 硬上限的 task。

完整可复算规模快照见 [`results/project-size-v1.json`](results/project-size-v1.json)。

## 为什么不是 28 次模型调用

atom 是“必须独立回答的关系问题”，packet 才是“实际发送给 Luna 的任务”。同一 packet 中：

- 最多 4 个 atom；
- atom 必须属于同一上下文关系族；
- 优先合并源码重叠最高的 atom；
- Solidity 函数体只放一次，输出仍按 atom 分栏。

这样保留逐关系分析强度，同时避免同一 producer、parser 和 effect helper 被重复发送。

## 两轮拆分的差异

首次机械试验把任意 address-like 字段与任意敏感 effect 配对，并把 sibling route 与每个可达 effect 分开。结果是 180 个 atom、47 个 packet；Holograph 单项目就达到 152/38。这个结果说明“字段 × effect”的边界仍然是笛卡尔积，不适合作为任务定义。

v2 使用四个通用关系域：

1. 每个有效主体 consumer 的有界 forward effect slice；
2. 每条 sibling route 及同规范化合约域的身份 producer/parser/consumer；
3. 每个 payload reader 的鉴权 bytes 与 dispatch bytes；
4. 每个明确 `storage` alias 的 address-like 写入与同 alias effect。

相对 v1，v2 的 atom 从 180 降至 28（-84.4%），packet 从 47 降至 10（-78.7%），累计源码估算从 88,605 降至 17,132 tokens（-80.7%）。

## 与实验 30 大任务的关系

实验 30 是每项目一个大任务，共 4 次调用，渲染输入合计 109,133 B；v2 是 10 个聚焦任务，合计 102,403 B（-6.2%）。因此这次拆分的主要收益不是把总字节压到极低，而是把竞争关系隔离开：调用数从 4 增至 10，但每次只要求 Luna 对少量明确关系逐项作答。

BendDAO 因跨阶段 storage 关系需要重复携带较长源码，项目总量反而增加；Holograph 从一个 60,923 B 大包拆成四个包，合计 40,000 B，且最大单包约 2,571 个源码估算 tokens。后续真实 Luna 测试应重点验证这种“少量增调用、显著降低单回合关系竞争”的交换是否值得。

## 证据完整性

独立 evaluator 在生产结果生成后读取实验 30 的冻结 requirements：

- BendDAO：`lastBidder` 记录、caller transport/parser、liquidation recipient effect 同 atom；
- TIME/ERC2771：Forwarder suffix、Multicall delegatecall、`_msgSender()`、burn effect 同 atom；
- Holograph：正常 fallback suffix、`msgSender()`/`onlyOwner`、直接 hook route 同 atom；
- MIMO：permission writer、selector read、delegatecall dispatch 同 atom。

结果为单 atom `4/4`、单 packet `4/4`；生产输入隔离违规为 0，模型调用为 0。

## 限制与下一步

- 四案全部是已暴露 development data，不能说明 fresh-project 泛化。
- 同合约域目前依赖规范化名称与 ERC 标准词，不同命名体系可能需要更结构化的类型/interface 关系。
- `stored_principal_effect` 只接受显式函数内 `storage` alias，降低误配但可能漏掉 assembly slot、mapping 直写或跨函数 alias。
- `4/4` 只说明决定性源码共处于一个任务，不说明 Luna 能作出正确安全判断。

合理的下一步是只运行这 10 个 packet，以逐 atom 结构化输出比较实验 30 的 1/4 严格命中；在看到真实命中增益前，不应扩大到更多项目或继续增加关系族。
