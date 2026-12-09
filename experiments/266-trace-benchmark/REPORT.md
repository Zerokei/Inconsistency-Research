# 实验 266 · TRACE 仓库模式端到端试跑

TRACE 完成两个完整案例的检测，23 个候选均输出 `Secure`，两项已知 GT 均漏报。单文件案例的漏报发生在候选识别，多文件案例的已知受影响入口通过筛选后，被静态判定为已鉴权。样本是两个分层中源码最小的案例，适合验证工具链和定位失效阶段。论文全库召回率仍待测量。

| registry 254 根因 | 识别 / 提取 / 最终判定数 | TRACE 根因命中 | ACTaint 冻结结果 | Scanner 冻结结果 | GPT-4o 调用 |
| --- | ---: | --- | --- | --- | ---: |
| #64 · ERCDDAToken / DDQ V-1 | 5 / 4 / 4 | 漏报 | 命中 | 命中 | 6 |
| #96 · Lybra H3 | 20 / 19 / 19 | 漏报 | 漏报 | 命中 | 24 |

识别列按作者返回的函数名条目计数。两个案例各有一个独立根因。入口定位按每项 GT 是否有最终报警指向其登记的问题入口或受影响操作统计。按入口定位和按根因匹配，试跑均命中 0/2。流程失败 0，未知 0，报警 0，FP 0，Precision 分母为零。ACTaint 和 Scanner 两列取自同一 GT 根因在当前冻结矩阵中的记录。[逐候选判定](results.json) · [ACTaint 重标](../264-actaint-gt-rescore/REPORT.md)

## 漏报发生在哪一步

- **DDQ。** 阶段一返回五个名字，其中没有 GT 入口 `owned()`。作者的标准函数过滤又排除了 `transfer`。其余四个候选全部完成分析，未产生报警。此次漏报在补全与静态分析之前已经发生。[阶段产物](p01.json.gz) · [GT 证据](../../datasets/test_cases/dc-eth-0x9b481067ef9773d52efd0fb5b665a5dc0c8e1a68-01-report/description/assets/evaluation-reference.json)
- **Lybra。** 两份源码都进入模型。受影响操作 `setProtocolRewardsPool` 被选中并成功编译。原合约的 `checkRole` 调用外部角色查询后忽略布尔结果，本次生成的独立合约却为同名修饰器补出了会阻断执行的 `require`。运行时还可观察到，19 个候选中有 16 个在作者 `vul_detect.py` 第 168 行返回。仓库模式在调用图中遇到修饰器便返回已鉴权，该分支没有核查修饰器是否真正执行了拒绝。这解释了这些候选得到的静态结果。单独改变补全或静态判据会带来多少检出增益仍待对照实验。[生成代码、运行分支及原始判定](p02.json.gz) · [原始受影响函数及修饰器](../../datasets/test_cases/lybra-h3/buggy/Configurator.sol#L153) · [作者判定实现](https://github.com/BugmakerCC/Trace/blob/4260215b5330293db7739d9fadeecf014ef97816/src/vul_detect.py#L164-L168)

为核查全零结果，另取实验 179 已经产生写入报警的 `setCurves` 作为静态阶段阳性对照。同一仓库模式分类器仍输出原写入报警。该对照未调用模型，单列在两案统计之外。[对照回执](control.json)

## 数据、工具与成本

从 registry 254 的 117 个测试案例冻结生产源码，去掉公开复现文件。两个带有仅依赖源码段的案例需要单独处理，余下单文件组 87 案、多文件组 28 案。每组按生产源码总字节数取最小的一案，同大小按稳定案例 ID 排序。两个输入分别为 2,151 和 18,792 字节，模型只接收作者提示、对应源码片段或编译器诊断。分层、源文件、哈希、预算及计分口径见[冻结清单](manifest.json)。

上游版本为 `4260215b5330293db7739d9fadeecf014ef97816`，按作者仓库模式依次执行识别、提取、补全、自修正和静态分析。保留作者提示和模型别名 `gpt-4o`，传输改用 OpenAI 官方 Responses，回执为 `gpt-4o-2024-08-06`，每请求输出上限 4,096 tokens。静态阶段按候选分别留存结果，以便区分工具失败与无报警。工具链使用 Python 3.10.18、Slither 0.10.4、crytic-compile 0.3.7、solc-select 1.0.4。23 份补全合约均指定 solc 0.8.0，所用 macOS 二进制 SHA-256 为 `c7c3ff484d2dd69350fc182d44ecf6057ff2885b96a1c3990ca362e9c8325335`。

共 3 次候选识别、23 次补全、4 次编译修正，30 次均有完整回执。合计输入 10,338 tokens、输出 8,271 tokens、缓存命中 0。按每百万输入 2.50 美元、输出 10 美元估算，两案约 0.109 美元。115 个可按当前范围准备的案例中，39 案至少有一份源码本身超过本次每请求 100,000 字节上限。全库预算需另按文件大小和实际候选数估算。[模型定价](https://developers.openai.com/api/docs/models/gpt-4o) · [原始请求和响应](receipts/)

实验 179 在 19 个开发 GT 的已知入口上测试单合约模式。本次从完整登记源码开始，覆盖模型筛选和补全，两组分母分别报告。[实验 179](../179-trace-sc/REPORT.md)

## 核验与回放

首次静态运行受沙箱内 solc-select 的 Rosetta 探测影响。改为让 Slither 和编译命令直接调用同一已安装的对应版本 solc，再从原始回执重放全部阶段。两次成功运行的候选、生成合约和最终输出逐文件一致。第二次额外记录了分类器的返回位置。试跑中相同模型请求仅付费一次。

从仓库根目录执行只读核验：

```sh
uv run --offline python experiments/266-trace-benchmark/verify.py
```

[p01](p01.json.gz) 和 [p02](p02.json.gz) 是按上游相对路径索引的压缩 JSON，保存筛选输出、函数片段、补全合约、最终判定和阶段日志。只读核验检查源码、回执、阶段计数、静态结果及归档哈希。需要重新执行作者代码时，使用实验 179 的固定上游 checkout 与 Python 环境，设置 `TRACE_UPSTREAM`、`TRACE_VENV` 并将 `TRACE_WORK` 指向空目录。当前依赖分别在 `/private/tmp/trace179-upstream` 与 `/private/tmp/trace179-venv`。对每案按以下顺序离线回放，无需模型密钥。

```sh
for sample in p01 p02; do
  for stage in identify complete reflect static; do
    uv run --no-project --offline --python "$TRACE_VENV/bin/python" python experiments/266-trace-benchmark/run.py "$stage" "$sample" || exit 1
  done
done
```
