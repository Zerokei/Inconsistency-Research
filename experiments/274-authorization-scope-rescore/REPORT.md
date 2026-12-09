# 实验 274 · 164 个操作级授权不一致根因上的工具对比

Registry 256，沿用 117 个案例的冻结检测输出。实验 273 对原有 173 个独立根因逐项复核，确认 148 个过授、8 个误拒、8 个双向问题。其余 6 个依赖额外假设，3 个属于其他问题。这里以确认的 164 个根因为统一 Recall 分母，各工具沿用同一套根因身份和已裁误报。新增模型调用为 0。[定义裁决](../273-authorization-definition-review/included.md) · [173 个根因的原评测](../272-e2-gt-rescore/REPORT.md)

| 工具配置 | TP | 独立 FP | FN | 移出的原命中 | Precision | 观察到的 Recall |
|---|---:|---:|---:|---:|---:|---:|
| Scanner（12 个 Detector 合并去重） | 129 | 29 | 35 | 5 | 129/158（81.65%） | 129/164（78.66%） |
| ACTaint | 81 | 81 | 83 | 2 | 81/162（50.00%） | 81/164（49.39%） |
| TRACE · GPT-4o，原始解析器 | 16 | 48 | 148 | 0 | 16/64（25.00%） | 16/164（9.76%） |
| TRACE · Luna，裸 JSON 兼容解析 | 30 | 35 | 134 | 0 | 30/65（46.15%） | 30/164（18.29%） |

同一工具的多条报警命中同一根因只计一次。Precision 分母为目标 TP 加上实验 272 已裁决的独立 FP。原来正确识别、此次移出目标集的根因另列。这延续了冻结评测对 GT 外主张单列的约定。若将这次移出的原命中也保留在评分分母，Scanner 为 129/163（79.14%），ACTaint 为 81/164（49.39%），两组 TRACE 数值不变。两种计算都沿用既有 FP 裁决。[误报归并与裁决方法](../270-comparison-precision/REPORT.md)

Scanner 的 5 个移出命中是 Basin 的 AC-INIT-WELL-V2-01、UERII #51、EtherCartel #59（均需额外假设），以及 Vader H-11、H-13（均为定义外）。ACTaint 的两项是 EtherCartel #59 和 Vader #155（均需额外假设）。Holograph #87、Malt #103、Vader #144 在四组中均无原命中。[逐根因命中与评分分数](results.json)

## 哪类授权问题更难检出

| 工具配置 | 过授（148） | 误拒（8） | 双向（8） |
|---|---:|---:|---:|
| Scanner | 119/148 | 2/8 | 8/8 |
| ACTaint | 74/148 | 0/8 | 7/8 |
| TRACE · GPT-4o | 16/148 | 0/8 | 0/8 |
| TRACE · Luna，裸 JSON 兼容解析 | 29/148 | 0/8 | 1/8 |

方向沿用实验 273 的根因分类。双向项命中表示工具报对了该根因；历史评分没有分别验证工具是否指出过授和误拒两种后果。[逐根因判断](../273-authorization-definition-review/included.md)

各工具实际完成的检测范围沿用历史运行。TRACE GPT-4o 有 37/117 个案例仅部分完成，Luna 兼容组有 40/117 个。另有一组 Luna 使用作者原始解析器，163 份识别输出均被跳过，未产生报警；该配置观察到的 Recall 为 0/164，Precision 分母为零。上述结果属于既有数据上的回顾性重评。[TRACE 原始运行](../268-trace-repo-corpus/REPORT.md) · [兼容解析对照](../269-trace-luna-json/REPORT.md)

从仓库根目录运行 `uv run --offline python experiments/274-authorization-scope-rescore/rescore.py`，可核对冻结输入指纹、173 个根因的全部登记身份、原 TP 集合指纹和 FP 归并清单，并重算表中指标。[实验清单](manifest.json)
