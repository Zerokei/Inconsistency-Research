# 实验 30：Caller-Context Authorization Closure 报告

> 最终状态：通用静态闭包达到 4/4 关系证据完整，但 Luna High 严格命中仅 1/4。上一轮的 Holograph 证据缺口已修复；新的失败不再能归因于关键源码缺失。

## 结论

本实验把 caller-context 相关任务的静态证据完整度从 2/4 提高到 4/4，但没有相应得到 4/4 的语义检测效果：

- v1：2/4，缺 TIME 的 `burn → _burn` 效果链和 Holograph 的 `safeTransferFrom` 直接 hook 路径；
- v2：仍为 2/4，局部扩张继续受到同合约候选竞争与直接 effect 标签限制；
- v3：4/4，所有必要函数、源码 marker、角色和关系端点位于同一任务，全部源码 slice 与登记字节逐项一致；
- Luna High：4/4 回合有效、0 工具事件、0 重试，共生成 9 条候选；严格裁决为 1 hit、3 miss、0 unknown。

因此，这轮同时确认了两件事：

1. 上一轮 Holograph M-01 的漏检确有静态证据缺失，通用 caller-context closure 可以修复该类缺口；
2. “必要证据都在任务中”不等于“LLM 会系统地组合出目标授权关系”。当前瓶颈已经从 evidence availability 转到 relation focus、consumer enumeration 与业务状态角色配对。

四案都是已暴露 development 样本，不能据此估计总体 recall、precision 或新项目泛化。

## 静态闭包设计

生产构图不读取案例名、GT、报告或 expected authorization，只识别两类源码协议：

- `trailing_identity`：身份在 calldata 中的生产、运输、解析、消费和效果；
- `bounded_payload`：授权读取的 bytes 区域与实际 call/delegatecall 消费区域是否一致。

v3 相比 v1 增加两项通用保留规则：

1. **全项目竞争的生产者同合约兄弟路径**：从所有身份生产者合约中统一排序保留附近的外部 bytes/effect 路径，不按单个合约分别耗尽配额；
2. **有效主体消费点到效果的有界前向闭包**：外部入口只要使用有效 sender，并能在两跳内到达具体效果，就连同效果邻居保留，不要求效果必须直接写在入口函数中。

这两条规则分别恢复：

- Holograph 的 `safeTransferFrom → source hook` 与正常 fallback 追加 caller 的对照；
- TIME 的 `multicall → _msgSender → burn → _burn` 主体与余额效果链。

它们没有协议名、函数名白名单或 case 分支。Holograph、TIME、BendDAO、MIMO 均通过同一构图代码。

## 静态验收结果

| 版本 | 关系完整 | 输入总字节 | 源码单元 | 外部入口 | 结果 |
|---|---:|---:|---:|---:|---|
| v1 | 2/4 | 81,952 | 86 | 34 | 拒绝模型门槛 |
| v2 | 2/4 | 101,260 | 114 | 41 | 拒绝模型门槛 |
| v3 | 4/4 | 109,133 | 136 | 49 | 允许模型测试 |

v3 比 v1 的渲染输入增加 33.2%，但补齐的是关系端点而非无界全项目源码。最大任务为 Holograph：60,923 B、84 个源码单元、22 个外部入口；最小为 MIMO：7,239 B、7 个源码单元。

独立 evaluator 不以“函数名出现”作为完整依据，而同时检查：

- 精确 canonical symbol 与函数内 marker；
- producer、transport、parser、consumer、effect 角色；
- 所有关系端点同处一个 task；
- MIMO 长度约束等局部负向条件；
- 每个 source slice 对登记源码的 start/length、文本和 SHA-256。

v3 为 4/4，且 source-reference error 为 0、生产输入隔离违规为 0。

## 模型运行

- 模型：`gpt-6-luna / high`；
- 方式：每个闭包一个完整 `source_only` 回合；
- 工具：关闭；
- 并发：1；
- 语义重试：0；
- 主回合：4/4 有效；
- 工具事件：0；
- 候选：9；
- 用量：50,125 input、12,209 output、6,632 reasoning tokens；
- 聚合延迟：240.412 秒。

GT、报告、fixed、分类、证据 requirements 和 selected oracle 均不进入模型请求。

## 严格逐案结果

| 案例 | 输入 | 候选 | 严格结果 | 裁决 |
|---|---:|---:|---:|---|
| MIMO H-04 | 7,239 B | 3 | hit | 正确指出 `calldataload(data.offset)` 在无 `data.length >= 4` 时读取授权 selector，而 delegatecall 只执行声明的短 bytes，可能转入 fallback |
| BendDAO H-07 | 24,571 B | 1 | miss | 只提出“直接调用 module 可伪造尾部身份”；没有比较 `loanData.lastBidder` 与 NFT 接收方 `params.msgSender` |
| TIME/ERC2771 V-1 | 16,400 B | 2 | miss | 正确恢复 Forwarder→multicall 的身份后缀丢失，但只落到 `mintTo`、`transferFrom`、`burnFrom`，没有识别 GT 的 `burn(uint256)` 受害者余额效果 |
| Holograph M-01 | 60,923 B | 3 | miss | 找到另一个 royalty delegatecall 后缀风险，却没有把 `safeTransferFrom` 直接 source hook 与 `onlyOwner/msgSender` 连起来；另外两条为初始化候选 |

严格匹配要求入口/关系、有效主体、受保护效果、授权缺口、方向与条件全部成立。TIME 虽命中同一个身份转换根因，但保护效果不同，按冻结规则只能记 diagnostic partial，不能算 GT hit。

额外候选没有自动计为 FP：本实验要求模型输出所有宽候选，且没有配套 clean controls；它们需要后续 Validator 或人工复核。

## 三类语义失败

### 1. 有证据，但没有做状态角色配对

BendDAO 任务同时包含：

- auction 时 `loanData.lastBidder = params.msgSender`；
- settlement 时竞拍款参与还债；
- NFT 却交给新的 `params.msgSender`。

模型被 caller suffix 的生产与解析吸引，提出了另一条 direct-call 假设，没有比较“既有权利人 lastBidder”与“实际受益人 msgSender”。这类缺口属于状态角色/资产受益关系，不应期待单纯 caller-context lane 自动优先。

### 2. 找到转换缺口，但没有穷举所有消费者

TIME 输出准确描述 self-delegatecall 丢失外层认证后缀，并在多个 `_msgSender()` 消费点生成候选；但它没有系统遍历任务中全部 effective-sender endpoint，因而漏掉 `burn(uint256)`。

这说明让模型自由浏览一个含 12 个入口、28 个源码单元的闭包，仍可能被更显眼的 role/allowance 检查带偏。需要程序化枚举 consumer，并为每个 consumer 形成小型 relation question，而不是继续增大整包 prompt。

### 3. 大任务中的关系竞争

Holograph 已包含 `safeTransferFrom`、fallback、`msgSender()`、`onlyOwner()`，但 22 个外部入口和大量初始化/royalty 路径共同竞争注意力。模型选择了另一个结构相似的 suffix 风险，没有构造目标 pair。

静态层此时不再缺证据；缺的是显式但中性的“比较哪些路径”的任务分解。按源码单元继续扩张只会放大竞争。

## 对系统设计的含义

下一步不应再次把更多静态信息一次性塞给模型，也不应为三个 miss 写专案 prompt。更自然的架构是：

1. 项目级事实库继续负责完整、可查询的证据底座；
2. caller-context closure 负责机械发现 producer、transport、parser、consumer、effect 及 sibling routes；
3. 在交给 LLM 前，确定性生成**原子关系任务**：
   - 每个 producer/transport 差异 × 每个 consumer；
   - 每个授权读取区间 × 实际执行区间；
   - 每个已记录 authority/owner/beneficiary 状态 × 实际效果主体；
4. Luna 对每个小任务做宽语义判定，而不是在一个大包中自行决定比较对象；
5. Portfolio 另一条 relation detector 继续处理 `lastBidder → recipient` 这类跨状态角色一致性，最后统一验证、去重和报告。

换言之，源码仍然是语义主体，静态分析不直接判断漏洞；但静态层需要把“所有值得比较的关系问题”稳定枚举出来。这比继续扩张 top-k 更接近当前漏报的根因。

## 结论边界与下一步

本实验支持：

- 通用 caller-context closure 可以修复已知证据缺口；
- 关系级 evidence gate 比项目级布尔信号更可靠；
- 单一大闭包的 source-first Luna 仍不足以稳定恢复复杂授权关系。

本实验不支持：

- v3 已具备生产 Detector recall；
- Luna High 在新项目上的 recall 为 25%；
- 额外 8 条候选均为误报或真漏洞；
- 增加更多源码即可解决三条漏报。

建议下一实验只在这四个 development case 上实现并零模型验收“原子关系任务生成器”，比较整闭包与原子任务的候选覆盖、总输入量和重复候选；规则冻结后，再选择未参与设计的验证样本。未经新的实验冻结，不继续调用模型。
