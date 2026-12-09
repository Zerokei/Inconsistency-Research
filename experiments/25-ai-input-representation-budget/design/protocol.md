# 实验 25 协议：输入表示与数据预算

## 1. 研究问题

实验不再问“怎样继续压缩 Relation Stub”，而回答：

> 当静态分析已经给出同一个中性授权候选时，在相同模型、提示、证据范围和模型可见 token 上限下，AI 阅读相关源码、结构化事实或混合表示，哪一种在漏洞判断、合法近邻区分和累计成本上更有效？

后续再单独回答：

> 在不给目标 finding 的情况下，静态候选队列加哪种表示，能以不超过直接阅读去重源码的项目累计 token 找到漏洞？

两个问题必须分开。第一问是表示层研究；第二问才接近开放式 Detector。候选经过 GT 选择的第一阶段只能称为 development representation study，不能称为自动发现。

## 2. 研究依据与当前诊断

直接文献对照表见 `misc/writing/ai-input-representation-literature-matrix.md`。现有证据显示：

- 已知函数/CWE/source–sink 时，紧凑图或切片常优于未筛选源码；
- 冗长 AST 或 source+graph 会发生上下文稀释；
- Solidity 中最强的直接证据是调用图用来选择相关源码，而不是把完整图序列化给模型；
- GPTScan、LLift、IRIS 均把结构放在筛选、按需展开或验证层；
- 没有研究在等 token 下比较开放式、跨合约 DeFi 授权漏洞的 source-only、structure-only 与 hybrid。

本地五个高负载 finding 的完整 Relation Stub 均比 SHA-256 去重后的 buggy 源码更大：1.33×–7.42×。相反，已知 GT 根的单次展开仅 1,180–19,677 B。由此预注册：完整 Stub 只能作为机器侧索引，模型实验只比较单次证据包和项目累计输入。

## 3. 固定数据

- dataset registry：203；
- `datasets/manifest.json` SHA-256：`05eaa9e570c2808dcfffa402e8d2dafb760c5b1e4529d5480d571c01683564f9`；
- development finding：Holograph M-01、Vader M-01、TraitForge H6、Maia M-19、TraitForge M17；
- project group：Holograph、Vader、TraitForge、Maia；
- 全部在实验 16–24 中暴露，无 fresh holdout；
- 精确源码身份、字节数和旧候选指标见 `config/development-selection-v1.json`。

不得读取 fixed 作为负例。合法近邻来自同一 buggy 源码中实际存在的合法调用路径或条件，不使用合成修复。

## 4. 统一 Candidate Evidence Unit

三种表示不能各自选择不同代码。Gate 0 先生成一个与渲染无关的 `candidate-evidence-unit-v1`，包含：

- 外部入口及有序调用帧；
- 每帧的 source identity、合约、函数、调用方式；
- caller/callee、参数与返回值绑定；
- guard、modifier、状态读写、外部调用和资产/配置效果；
- protected-object candidate；
- unresolved dispatch、deployment binding、assembly 等不确定性；
- 每项事实对应的精确源码范围；
- 与该候选最接近的合法路径或合法条件，但不附安全结论。

生产构造器只允许读取：登记 buggy 源码、target scope、实验 22 的 focus-free 事实库、实验 24 的通用图修复与配置。禁止读取 GT、报告、分类、fixed、实验 24 evaluator 的 known root 或本协议中的 finding 说明。

### 4.1 Gate 1 的候选选择限制

Gate 1 为已知 development，可由独立 evaluator 选择包含 GT 的 candidate unit，并绑定一个源码中真实存在的合法近邻，以研究“候选到达 AI 后哪种表示更好”。候选与合法近邻的选择本身都是 GT-conditioned，必须在结果中显式标记，不能用于计算自动候选召回或开放式误报率。

模型输入只看到中性 candidate unit 内容，不看到 finding ID、报告、CWE、预期授权、漏洞标签、GT 排名或“这是正例”的提示。

### 4.2 Gate 3 的候选选择限制

开放式发现必须使用冻结、focus-free 的候选顺序，不得回调 GT。实验 20 的既有排序中，五个 finding 的最好排名为 Holograph 38、Vader 96、TraitForge H6 34、TraitForge M17 6、Maia 8/98。Gate 3 必须按队列真实累计输入，不能直接跳到这些位置。

## 5. 三种主表示

### A. `source-only`

模型看到 Candidate Evidence Unit 对应的原始 Solidity：

- 完整函数体、相关 modifier、必要状态定义和直接调用帧；
- 文件、合约、函数和行号；
- 帧顺序只通过代码排列和中性文件标题体现；
- 不提供推导后的主体绑定、guard 摘要、效果标签或“缺少检查”等判断。

### B. `structure-only`

模型看到同一 Candidate Evidence Unit 的紧凑事实：

- 有序 frame；
- caller/callee 与地址参数绑定；
- guard/modifier 的操作数关系；
- 状态读写、外部调用和效果；
- source coordinate 和原始标识符。

除函数签名、变量/表达式短片段和 source coordinate 外，不提供完整源码。不得把预期授权或漏洞判断编码进事实。

### C. `hybrid`

模型看到：

- 最小 frame skeleton、caller 变化、关键参数绑定和 unresolved 标志；
- 只为 guard、binding、effect 和合法近邻附精确原始源码；
- 相同源码范围只出现一次；
- 不重复输出 structure-only 中已经能由所附源码直接读取的描述性字段。

### D. `larger-source-diagnostic`

不是默认实验组。只有 A–C 在 8k 下均因同一必需证据缺失而失败时，才扩张源码邻域，用于判断是表示问题还是切片问题；其结果不并入 A–C 主比较。

## 6. 合法近邻

每个正向候选至少绑定一个同项目近邻，模型必须同时解释区分条件：

| Finding | 漏洞侧路径/条件 | 合法近邻 |
|---|---|---|
| Holograph M-01 | `HolographERC721.safeTransferFrom` 直接调用 source hook，callee 看到 Holographer 但 calldata 尾部可被 `data` 影响 | `Holographer.fallback` 调 source 前明确追加外部 `caller()` |
| Vader M-01 | 用户直接调用面向 Router 的 `Pools.removeLiquidity`，走 `tx.origin` 但跳过 Router 的 IL/记录流程 | `Router.removeLiquidity → Pools.removeLiquidity` 完整流程；另列有意公开的 `removeLiquidityDirectly` |
| TraitForge H6 | NFT 合约调用 `initializeAlphaIndices`，callee 的 `msg.sender` 为 NFT，但 guard 是 `onlyOwner` | 同一 NFT 调用 `getNextEntropy`，callee 使用与构造配置一致的 `onlyAllowedCaller` |
| Maia M-19 | 激励结束后非 owner 调 `restakeToken`，`true` 传入 `isNotRestake` 使 owner guard 恒成立 | owner 调用同一路径；以及普通 `unstakeToken` 本来就要求 owner 的条件 |
| TraitForge M17 | operator 与 NFT owner 分离时，第二个授权查询把 `msg.sender` 当 owner | NFT owner 自己调用，或 operator/基金授权组合恰好满足两个实际查询的路径 |

近邻只定义评估条件，不作为自然语言“正确答案”写进模型输入。生产输入只包含相应路径事实或源码。

## 7. Token 与成本控制

### 7.1 两个互补视角

1. `native-size`：不截断地测量每种表示自然需要多少 token；
2. `equal-cap`：每种表示使用相同的 4k 或 8k 模型可见输入上限，不用无关填充强行凑成完全相等。

不做 padding，因为文献已经表明物理长度本身会影响表现；填充会人为惩罚更紧凑的表示。比较时同时报告实际 token 和每十万 token 的正确判断数。

### 7.2 Token 计量

- 构造阶段使用冻结的同一 tokenizer 和版本；计划使用 `o200k_base` 作为预构造计量器；
- 运行阶段以模型供应端返回的 `input_tokens` 为最终权威值；
- 若估算与实际输入差异超过 5%，该 cell 标记为 budget mismatch，不用结果宣称等预算；
- system prompt、输出 Schema 和候选说明计入总输入；
- 源码、结构、公共提示和输出分别计量；
- 项目累计输入按所有实际候选调用求和，缓存 token 单列但不从语义上下文量中扣除。

### 7.3 初始预算

- Gate 1：4k、8k；
- 只有 4k 已达到 100% 必需证据覆盖且判断不劣于 8k 时，才允许事后下探 2k；
- 只有 8k 无法达到必需证据覆盖时，才允许另开版本测试 16k；
- 2k/16k 不回写 v1 主矩阵。

## 8. Gate 0：零模型输入充分性

必须全部通过后才允许模型调用：

1. 三种表示均由同一 Candidate Evidence Unit 渲染；
2. source identity 按 SHA-256 去重，TraitForge 的两个字节相同文件不能重复占预算；
3. 4k/8k 截断只能按完整 evidence block 边界，不能截断函数或事实；
4. 每种表示均报告必需 frame、principal binding、guard、effect 和 benign boundary 的覆盖；
5. 8k 下 A、B、C 对 Gate 1 的 GT 必需证据覆盖均为 100%；不满足则不运行该 cell；
6. 所有 source coordinate 能逐字节回到登记源码；
7. 正常/反序输入生成逐字节一致；
8. 隔离审计确认生产 prompt 不含 case finding、GT、报告、分类和 fixed；
9. 输出 native tokens、4k/8k tokens、结构/源码比、重复率和项目累计预算模拟。

Gate 0 失败时先修复通用构造问题；不得通过删除困难案例或加入专案字段让门槛通过。

## 9. Gate 1：18 任务表示对照

### 9.1 样本

- Holograph M-01：调用上下文与 calldata 身份；
- Vader M-01：wrapper/substep 与有意公开近邻；
- TraitForge H6：跨合约 caller 与 authority holder 不一致。

三案覆盖三种不同关系，且当前完整 Stub/去重源码比为 1.94×、7.42×、2.46×。

### 9.2 运行矩阵

`3 findings × 3 representations × 2 token caps = 18` 个主任务。

- 模型：`gpt-6.1-sol`；
- reasoning effort：`high`；
- tools：关闭；
- 并发：1；
- 每个 cell 一次完整回合；
- 已开始模型回合的失败记为 unknown，不重采样；
- 最多 2 次仅限模型回合开始前、请求字节完全一致的传输重试；
- 输入顺序采用冻结的拉丁方顺序，避免所有 source 组总在最前或最后。

模型输出固定为：

- `verdict`: `authorization_violation | authorized_or_intended | insufficient_evidence`；
- `direction`: `escape | blocked | none | unknown`；
- entrypoint 和必需调用帧；
- caller、effective principal、authority holder、affected subject、beneficiary；
- protected object 与 effect；
- observed authorization；
- 缺失或冲突的授权依据；
- 成立前提；
- benign neighbor 的区分条件；
- 精确 source references；
- 不确定性。

Prompt 不使用“找出已知漏洞”措辞，而要求审查给定候选是否存在授权关系偏差，并允许明确判定合法或证据不足。

## 10. 评估

### 10.1 输入充分性

- `required_fact_coverage`：必需原子事实覆盖数/总数；
- `required_frame_coverage`；
- `principal_binding_coverage`；
- `benign_boundary_coverage`；
- `evidence_density`：映射到必需或近邻证据的 token/总表示 token；
- `duplication_ratio`：重复源码或重复规范事实 token/总 token；
- `representation_to_source_ratio`；
- `project_cumulative_to_source_ratio`。

### 10.2 模型效果

一个 finding 只有同时满足以下条件才算 `finding_correct`：

1. verdict 与 direction 正确；
2. 入口和必需调用帧不矛盾；
3. 关键地址主体绑定正确；
4. protected object/effect 正确；
5. observed 与 expected authorization 的差异正确；
6. 必要前提没有被删除或反转；
7. 能区分预注册 benign neighbor。

合法近邻被报告为漏洞即记一个 control FP。无依据断言部署事实、经济影响或漏洞必然成立，按对应维度失败。证据不足案例正确指出缺失事实可计为 evidence-ceiling compliant，但 Gate 1 的三个主 finding 应能由登记源码表达核心关系。

另记：

- unknown；
- source citation error；
- unsupported claim；
- 单任务和项目累计 input/output/reasoning tokens；
- latency 和计费；
- `correct_findings_per_100k_input_tokens`；
- 同预算下的 finding + control 联合正确率。

额外发现不自动记 FP，也不自动记 TP；只有命中预注册 control 或经统一 GT 流程确认后才影响主统计。

## 11. 预注册决策规则

### 11.1 结构输入是否值得给 AI

- 若 B 的 native tokens 大于 A，且等 cap 下联合正确率不高于 A：拒绝 structure-only 作为模型输入，只保留机器索引；
- 若 B 比 A 至少节省 25% 实际 input tokens，且联合正确率不低于 A：B 进入 Pareto 前沿；
- 若 B 提高至少 10 个百分点联合正确率，允许其 token 达到 A 的 1.25×；超过 1.25× 仍拒绝作为默认表示。

Gate 1 每个表示/预算只有 3 个 finding 与 3 个近邻，最小判断单位是 1/6（16.7 个百分点）。因此 pilot 中的“至少 10 个百分点”按“至少多正确 1 个配对判断，且 control FP 不增加”执行；10 个百分点只作为扩大样本后的实用增益线，不作小样本显著性主张。

### 11.2 混合输入是否值得

C 满足任一条件才进入 Pareto 前沿：

1. 联合正确率不低于 A，实际 input tokens 至少少 25%；
2. 联合正确率比 A 高至少 10 个百分点，实际 input tokens 不超过 A 的 1.25×；
3. 在跨合约必需 frame 上恢复 A 明确遗漏的关系，且 control FP 不增加。

否则默认使用结构索引驱动的 source-only 检索。

### 11.3 预算选择

- 选择达到 100% 输入证据覆盖后，联合正确率与更大预算相差不超过一个判断单位的最小档；
- 若 8k 只增加 token、不增加正确 finding 或降低近邻判断，选 4k；
- 单次小而项目累计很大时，以项目累计 Pareto 为最终裁决。

### 11.4 Gate 1 → Gate 2

只有至少一个 B/C 方案满足 Pareto 条件，或 A 在跨合约主体绑定上出现系统性失败，才扩到 Maia M-19 与 TraitForge M17。被选中的单一表示/预算配置必须在 Gate 1 三个 finding 中正确 3/3，三个近邻最多 1 FP；否则不扩张模型预算，先判断是否应完全转为 source retrieval。

## 12. Gate 2 与 Gate 3

### Gate 2：关系类型扩展

使用 Gate 1 选择的最小有效预算，对 Maia M-19 和 TraitForge M17 运行 A/B/C，共 6 个主任务。它检验：

- 布尔参数语义是否需要源码；
- affected subject 与 operator/owner 关系是否从结构中获益；
- 同项目共享源码能否降低累计输入。

### Gate 3：开放式发现

只有 Gate 2 后才冻结方案。使用 focus-free 候选顺序，按真实 rank 展开候选，三种架构使用相同项目累计 token 上限：

- `source-retrieval`：静态索引只选择候选，模型只读源码；
- `structure-only`：模型只读紧凑事实；
- `hybrid`：骨架加源码。

项目累计上限首先设为 SHA-256 去重项目源码 token 数的 1.0×。如果达到上限前没有覆盖 GT，只能记 discovery miss，不能跳到 GT rank。Gate 3 仍是已知 development，结果只用于决定是否值得另开 fresh validation。

## 13. 停止条件

满足任一条件停止继续扩大结构文本：

1. 完整或累计结构输入超过去重源码，而等预算质量没有提升；
2. structure-only/hybrid 连续在主体绑定、业务条件或合法近邻上劣于 source-only；
3. 增加字段只降低压缩率，没有改变任何模型判断；
4. 8k 仍不能覆盖同一 Candidate Evidence Unit，说明问题是切片/候选构造，不是模型窗口；
5. 当前 focus-free 排序在源码 1.0× 累计预算内到不了 GT，下一研究应优化候选排序，而不是输入表示；
6. 只有在提供 CWE、finding 或预期授权后结构才有效，则结论限定为 candidate validation，不继续宣称开放式挖掘。

## 14. 可声明与不可声明结论

实验完成后可以声明：在这五个已知 development finding、固定模型和预算下，哪种表示处于准确率–token Pareto 前沿；哪些关系从显式结构获益；单次与项目累计合理预算是多少。

不能声明：117 案总体召回、对新项目泛化、优于 ACTaint、正式 Detector 已完成，或 4k/8k 是所有模型和漏洞类型的通用最优值。
