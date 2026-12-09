# 实验 20 协议：自动授权候选生成

## 研究问题

在不读取 GT、漏洞报告、分类、finding ID 或已知漏洞位置的前提下，能否从 Solidity 源码稳定地完成三件事：

1. 枚举所有外部可达、属于生产目标的函数入口；
2. 用与项目业务类型解耦的授权相关结构特征，把 GT 对应入口排到一个可控的 Top-k；
3. 对自动候选按需恢复实验 19 的 lane-only 证据子图，并保留足以继续做语义判断的源码证据。

本实验不恢复“预期授权条件”，不判断候选是否为漏洞，也不把 GT 外候选记作误报。

## 固定总体与上下文分层

总体为实验 19 的 117 个已登记 buggy 案例，绑定 `datasets/manifest.json`。`public-reproduction` 源文件只参与依赖或评估，不作为生产目标。117/117 案的全部合格登记目标源码均被计划覆盖。

历史编译上下文不能笼统称为盲测，因此先做来源审计并固定三层：

| 分层 | 数量 | 用途 |
|---|---:|---|
| development | 26 | 这些上下文曾参与实验 16 的扩张开发，只用于选择候选策略 |
| context-neutral validation | 82 | 78 个 registry-wide 冻结上下文，加 4 个仅修复编译基础设施的版本化上下文；主验证集 |
| context-conditioned | 9 | 历史上因已知 navigation 缺失而补入 registered-source root；只作补充压力测试 |

“context-neutral”只表示编译根没有因为该案例的已知漏洞位置而补入，并不表示案例、GT 或代码对研究者完全不可见。9 个 conditioned 案例不得并入主验证指标。

## 信息隔离

生产链只接受：

- 中性计划中的 compilation units、精确编译器和 `target_scope`；
- 登记源码及确定性 import/编译上下文；
- 完整函数索引和从源码提取的聚合结构事实。

生产链拒绝或不读取：

- `focus`、finding ID、GT、报告、分类、root cause；
- 实验 19 的 focus capsules；
- 函数名、合约名、源码路径和行号作为评分特征。

`build_neutral_plans.py` 从历史 active plan 中移除 focus，并逐案保存新计划。`extract_candidate_index_v2.py` 遇到任何含 `focus` 的计划直接失败；它会编译全部单元、分析全部函数，再只输出聚合索引，`focus_count` 固定为 0。

GT 只在生产结果完成后由 `evaluate_candidates.py` 读取。对于外部 focus，oracle 是该入口本身；对于内部函数或 modifier focus，oracle 是冻结的完整源码图中反向可达的生产目标外部入口集合。这个集合是路径候选 oracle，可能包含合法 caller，不能当作漏洞标签。

## 自动候选表示

候选全集满足：

- `external_entry == true`；
- 函数有实现，且 `target_scope == target`；
- 类型为 `function`、`fallback` 或 `receive`；
- 有精确源码位置。

同一源码 SHA-256、字节区间、合约和签名的编译别名合并为一个候选，但保留全部 function refs。候选特征只来自静态结构：

- mutability、状态写和效果类型；
- 外部调用、低级调用、delegatecall、创建合约、selfdestruct 等边界；
- `msg.sender` 是否被读取、参与 guard 或被转发；
- modifier/guard 是否形成显式 caller policy；
- 外部调用目标是否受参数控制；
- wrapper、unresolved 和有限计数统计。

没有函数名关键词、项目白名单、DeFi 类型或 GT 专案规则。

## 排名策略与冻结

先在 26 个 development 案例比较两个预先声明的 v3 策略：

| 策略 | Top-1 | Top-5 | Top-10 | 最差已恢复排名 |
|---|---:|---:|---:|---:|
| 单一分数排序 | 4/26 | 18/26 | 20/26 | 72 |
| 授权 lane 轮询 | **6/26** | **19/26** | **21/26** | **25** |

因此在查看 82 案主验证结果前冻结 `authorization-lanes-v3`。它在以下通用 lane 间轮询，每个候选只进入最终队列一次：

1. 缺少显式 caller constraint 的可变入口；
2. 已有显式 caller policy 的入口；
3. 危险外部边界；
4. 直接状态修改；
5. 可变 wrapper；
6. 基础结构分数。

这是一条自然的统一候选队列，不是为特定 GT 并集多个 Detector 输出。所有配置、生成器、静态结果、development 结果和 evaluator 的哈希记录在 `validation-freeze-v3.json`；验证后不调参。

## 评估指标

- candidate universe recall：GT 对应的至少一个合法外部入口是否存在于候选全集；
- Top-1/5/10 candidate recall：最佳 GT 入口的排名；
- candidate burden：每项目候选数及长尾；
- matched evidence：只看已命中的 GT 候选 lane 是否覆盖既有源码锚点；
- union evidence：Top-k 全部自动候选 lane 的联合锚点覆盖；
- 数据量：轻量索引、候选目录、联合 facts 和独立 capsule 的字节分布。

`matched/union evidence` 只表示下游可读取相应源码片段，不表示下游已经识别授权漏洞。

## Lane 物化协议

冻结排名后，每案最多取 Top-10。候选的 function ref 被转换为新的 focus，仅用于调用已经冻结的 lane-only 提取器；这个 focus 来自候选队列，而不是 GT。117 案共生成 1,143 个候选 focus，全部成功物化。

正式架构应按需物化：先取 Top-1；语义层证据不足或需要对照时再扩到 Top-5/Top-10。本实验为了测量上界一次性保存 Top-10，但不建议把这些 capsule 全部同时发送给模型。

## 结论边界

本实验可以支持“自动候选生成层已经建立，并在主验证集测得候选召回和数据成本”。它不能支持：

- Detector recall、precision 或优于 ACTaint；
- 候选之外一定安全；
- Top-k 中每个候选都是漏洞；
- 仅凭静态聚合特征即可恢复项目授权政策；
- 9 个 context-conditioned 案例的结果属于主验证泛化率。

