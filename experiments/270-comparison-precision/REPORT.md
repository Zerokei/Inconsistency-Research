# 实验 270 · Scanner 与对照工具的独立误报和 Precision

在 registry 254 的 117 个案例、191 条案例 finding、171 个独立 GT 根因上，分别归并四组已有报警。Scanner 使用覆盖矩阵选定的 12 个 Detector，其冻结选版对齐 registry 247，命中的 132 个根因已与本轮清单逐项核对。各组复用已有输出，本轮新增检测和 Judge API 费用为 0 美元。

| 工具 | 命中 GT | 独立 FP | 待裁主张 | 已裁决 Precision | 观察到的 Recall |
|---|---:|---:|---:|---:|---:|
| Scanner | 132 | 26 | 5 | 132/158（83.54%） | 132/171（77.19%） |
| ACTaint | 83 | 81 | 0 | 83/164（50.61%） | 83/171（48.54%） |
| TRACE 原始 GPT-4o | 16 | 47 | 1 | 16/63（25.40%） | 16/171（9.36%） |
| TRACE Luna 裸 JSON 兼容 | 30 | 34 | 1 | 30/64（46.88%） | 30/171（17.54%） |

各工具分别去重。重复命中同一登记 GT 只计一个 TP。同项目、同版本的多份报警须指向同一作用对象、授权缺陷和后果才合并为一个 FP。同份报告中的独立主张分别裁决，保留原块、行或候选的对应关系。Precision 分母为已命中的独立 GT 加已裁决的独立 FP。GT 外确证、范围外及待裁主张分别记录。若当前待裁主张全部成为新的独立 FP，Scanner、TRACE 原始 GPT-4o、TRACE Luna 的 Precision 分别为 80.98%、25.00%、46.15%。这些敏感性数值只适用于已输出的报警。

## 重复发生在哪里

- **Scanner** 的 38 条已裁误报记录，在各 Detector 内归并后为 27 组。跨 Detector 只有 B2、B3 都把 NFTX 同一子金库的工厂初始化报告为可被其他人抢先调用，合并后为 26 组。5 项待裁来自 C1 的 2 项及 E2 的 3 项。另有 1 项历史条件性范围外主张和 3 个 GT 外确证根因。[12 个 Detector 的来源与裁决](scanner.json)
- **ACTaint** 的旧总表记有 136 条 FP。本轮按新清单筛选，补回早期评测已结案的主张，拆开复合报告，区分仅打印规则名的诊断和具体越权主张，再按同版源码与后果归并。例如 Vader 三份同源报告中的赎回主张现已命中 M-17，其余主张分别裁决。部分裁决继承自历史 Judge 或当时的人工结案，来源见对应表。[逐主张对应表](actaint.json)
- **TRACE** 原始 GPT-4o 有 75 条案例报警，复核后其中 53 条归入 47 个 FP 组。兼容裸 JSON 的 Luna 有 101 条案例报警，其中 57 条归入 34 个 FP 组。重复来自跨案例复用同一输入、多份展平文件包含同一接口，以及多个入口依赖同一授权条件。两组各有 1 项 Behodler 的 GT 外确证，各有同一项 Multichain 主张因缺少底层签名实现而待裁。Luna 另有 1 项测试替身范围外主张。[GPT-4o 对应表](trace-4o.json) · [Luna 对应表](trace-luna-json.json)

各组的检测范围和有效输出沿用其冻结实验。Scanner 包含按 Detector 预设范围开展的评测。TRACE 两组各有运行缺口，表中 Recall 记录实际取得的 GT 命中占全部 171 个根因的比例。原始 Luna 的作者解析器跳过了全部识别结果，未产生报警，Precision 分母为零。[实验 268](../268-trace-repo-corpus/REPORT.md) · [实验 269](../269-trace-luna-json/REPORT.md)

## 复核

在仓库根目录运行以下只读命令。第一条校验哈希清单所列文件、冻结来源哈希、根因身份、重复记录不改变指标以及最终分数。后两条从原有裁决重新生成内存中的对应表，逐项对比本轮归档。工作台构建时还将四组 TP 的完整身份集合与网站的 171 行逐根比对。

```sh
uv run --offline python experiments/270-comparison-precision/verify.py
uv run --offline python experiments/270-comparison-precision/actaint_precision.py
uv run --offline python experiments/270-comparison-precision/trace_precision.py
```

实验清单记录选版、输入和口径。各组逐项结论和汇总均保存在本实验目录。[清单](manifest.json) · [冻结分数](results.json) · [整体对比](https://scanner-detector-progress.chritch.chatgpt.site/coverage?table=overall)
