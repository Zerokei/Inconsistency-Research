# 统一研究清单草稿 v1

这是待根代理冻结的研究清单。它只合并本轮指定的源码评审和输入构造元数据，不修改既有分类，也没有读取检测、裁决或验证结果。清单尚无 `final_requests`，不能将它视为已经冻结的执行计划。

| 范围 | 目标案例 | family | 案例 × 版本记录 | 独立源码快照 | 独立中性输入 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 主集 | 44 | 41 | 66 | 65 | 64 |
| 次级集 | 2 | 2 | 4 | 4 | 4 |
| 主集与次级集合并 | 46 | 42 | 70 | 67 | 66 |
| 排除项 | 12 | 10 | 17 | 15 | 未绑定 |
| 全部已登记评审 | 58 | 52 | 87 | 82 | 66 个已绑定 |

各范围不能直接相加：MIMO 次级目标与主集共用 family 和源码快照。主集 44 个目标包含 22 个真实配对、22 个仅 buggy 案例；开发集为 10 个目标、9 个 family，验证集为 34 个目标、32 个 family。独立快照按仓库、固定 revision 与根路径识别；中性输入按实际输入 ID／完整文本哈希去重。同一个输入被多个目标引用，不增加模型请求数或项目数。

## 选择与排除

- DC：保留先前冻结的 AurumNodePool、FLIX / LinearVesting、Aurora IDXM、NETM 四个开发案例；保留 v1/v3 中二十个已核实 buggy 的验证案例，再加 GYM。Bancor、DODO 以原稳定案例 ID 升级为真实配对，未重复入组。
- C4：纳入指定索引中的合格真实配对，并补充 PoolTogether Prize。Prize 与 Draw 保持同一个 `pooltogether` family。
- Maia 三个目标的完整输入均超过预设 1,500,000 **字符**上限；四个独立版本完整保存，不截断，不安排检测。
- MIMO M6 为工作流支持义务尚未确定的次级目标；Superposition H2 为第一方 Rust 实现未进入 Solidity 检测输入的组件次级目标。它们的 `eligibility` 为 `secondary`，不会误入主统计。
- Asymmetry M7 的配置与权限规范仍有争议；Insure H1 的特定永久烧毁命题被回滚语义反驳。两者仅保留证据，不作为主集正例、干净项目负例或项目误报率样本。
- 其余六个 DC 开发候选因不属于先前冻结的四个开发案例而排除；UERII 因发行权限规范证据不足而排除。Insure H7 只在独立范围评审中出现，尚无这里要求的配对，不新增为登记案例；H1 的反驳也不推出 H7 为假。

完整逐案例理由见 `study-registry.selection.draft.v1.json`。原评审资格保存在 `source_review_eligibility`；只有 `cohort=primary` 才沿用 `verified_pair`／`verified_buggy_only`，供聚合器主表识别。

## 输入来源与限制

所有安排检测的版本均绑定 `final-inputs-dc.v1.json` 或 `final-inputs-c4.v1.json` 所指明的 **明确 `origin_manifest`**。`mapping.json` 不是唯一来源真值：不同源码版本可能生成相同的中性内容，但仍需分别保留其来源清单。Olas 采用既有资格评审确认的同包边界，buggy 根下的 `tokenomics` 与 fixed 包根比较；Stader 全部版本采用相同历史 EVM 环境文字，并保留可核验的父来源清单。

构造完成不等于全项目依赖或语义完整。草稿保留逐版 unresolved imports 与原范围评审；DODO 的非目标缺口和已核实目标闭包分开记录。C4 的 MIMO、Revert Lend、Lens、Maple、Decent 仍有构造诊断，根代理须在冻结时明确资格或限制，不能从这个草稿推断为全仓可编译。任何后续资格变更都应另存版本并说明，不能依据检测成败选样。

独立完整性核对检查了全部 70 条入选版本记录、66 份中性文本、67 份明确来源清单：来源哈希、输入 ID、限定包根、文本哈希、字符数与文件数一致；Stader 的环境文字及父来源哈希一致。该检查没有调用模型、网络、编译器或 EVM，不代表检测效果已验证。

草稿 SHA256：`18c16675cb221c53dfa2f783c7957627ef67f7b03d759a37718d3f5c861087a5`。

相关文件：

- `study-registry.draft.v1.json`：统一案例、源版本、目标命题、来源评审、输入绑定与 cohort。
- `study-registry.selection.draft.v1.json`：逐案例选择／排除理由。
- `study-registry.validation.draft.v1.json`：范围、拆分、路径与主统计资格检查。
- `study-registry.integrity.draft.v1.json`：逐记录来源及完整中性文本哈希核对。
- `build-study-registry-draft-v1.py`：离线草稿生成器；相同版本输出存在时拒绝覆盖。
