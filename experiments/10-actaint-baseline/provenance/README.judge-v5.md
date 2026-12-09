# ACTaint 权限漏洞检测基线

本实验准备在当前 `datasets/test_cases/` 上评估 ACTaint。基础环境、API/CLI 单 case 入口及一次真实检测已完成；按用户选择使用 `GPT-6 Luna High + Codex harness`，检出 `owned()` 无权限覆盖 `owner`，事后核对根因匹配。上游源码与提示词文件未修改，CLI 有效消息结构及运行环境变化单独记录。

## 固定版本

- 上游：[Smart-Contract-Security/ACTaint](https://github.com/Smart-Contract-Security/ACTaint)，提交 `02cb5ee9aca44b3a435a19927b1153b0d2cfa32d`。
- 数据：`evaluation/dataset-manifest.snapshot.json`，来自当前 `datasets/manifest.json`；120 个测试案例、50 个排除案例。
- 中性源码索引：`inputs/source-index.json`。模型输入只允许使用协议源码，不包含分类、报告、PoC 或修复版本。
- 原论文模型：GPT-4o，temperature 0、top_p 0.9。本次流程试跑为 `gpt-6-luna`、High、Codex CLI 0.165.0，未应用 temperature/top_p，不作为原论文模型复现。

## 当前状态

按用户决定改用本地 Docker Desktop，在 macOS arm64 上运行 `linux/amd64` 容器。已构建镜像 `actaint-baseline:10-02cb5ee`；Python 3.12.4、Slither 0.11.3、solc-select 1.0.4、OpenAI SDK 1.37.2 的断网导入和 SDK 客户端构造检查通过。没有发送 API 请求。检查结果见 `results/environment/python-smoke.stdout.json`，精确镜像身份见 `results/environment/docker-image.inspect.json`。

`environment/requirements.txt` 保留作者的三个依赖版本，并补充 `httpx==0.27.2` 作为旧 OpenAI SDK 的兼容性约束；完整传递依赖已冻结在 `environment/uv.lock`。没有更改宿主机 Python 环境或修复全局 Homebrew solc。

用户已同意使用实验专用匿名 Docker 配置。`tools/docker.sh` 将该配置保存在被忽略的 `.runtime/docker-config/`，不读取原有 Docker 登录凭据；编译器文件保存在 `.runtime/solc-select/`，由容器调用。

编译器已准备完成。按用户确认的方案，从固定提交的 Solidity/Crytic 官方 GitHub 来源下载 40 个候选版本，逐个核验 SHA-256 和 Keccak-256；持久安装记录在 `results/environment/github-compiler-install-persisted.stdout.json`。当前下载清单为 `environment/compiler-download-plan.v2.json`，沿用 solc-select 1.0.4 的二进制来源与校验规则：0.4.10 使用 Crytic 文件及校验索引；0.8.18 从 Crytic 下载、按 Solidity 索引校验；其余来自 Solidity。

40 个版本全部通过断网合成合约检查：编译、Slither 分析、BuildCVGraph 关键变量提取、SinkAgent/TaintAgent 提示词构造均成功，结果在 `results/environment/all-compilers-smoke.stdout.json`。没有调用 Agent 的模型处理入口，不构成漏洞检测准确率结果。编译器保存在宿主实验目录 `.runtime/solc-select/`，使用时绑定到容器的 `/opt/actaint-env/.venv/.solc-select`；固定版本的 solc-select 在 `uv` 虚拟环境中使用此路径。

`environment/compiler-inventory.json` 按上游“读取第一个 pragma”的方式，给 155 个协议源码文件列出 40 个候选编译器版本。这不是逐案可编译性结论；目前只完成一个真实 case，批量样本的多重 pragma、完整导入依赖和编译入口仍需预检。

最初的下载站 HTTP 403、0.8.18 校验来源选错及首次存储挂载位置错误均已排除，原始清单和失败日志保留。当前有效记录与历史尝试的区别见 `results/environment/README.md`。

此前 `blocksec-pve` SSH 返回 `Host is down`；未在该主机上修改任何文件，后续不再依赖该入口。

## 本地环境入口

以下命令在仓库根目录执行。构建镜像需 Docker Desktop 已启动、上游固定版本已下载：

```sh
sh experiments/10-actaint-baseline/tools/environment.sh build
```

不调用模型的依赖检查：

```sh
sh experiments/10-actaint-baseline/tools/docker.sh run --rm \
  --platform linux/amd64 --network none actaint-baseline:10-02cb5ee
```

恢复编译器并复核全部哈希，随后断网验证完整的合成合约静态流程：

```sh
sh experiments/10-actaint-baseline/tools/environment.sh install-compilers
sh experiments/10-actaint-baseline/tools/environment.sh check
```

安装命令会核对固定提交的官方索引与每个文件的双哈希，已有文件仍重新校验；检查命令挂载编译器只读并关闭网络。历史结果文件不覆盖，重跑时另存结果路径。

上游固定提交和文件哈希见 `provenance/upstream.json`；容器只复制上游 `src/` 和环境检查脚本，不包含数据标签、报告或评估快照。上游下载副本被忽略，恢复时应稀疏获取 `src/` 和根文件，并检出上述固定提交。

## 输入规则

1. 只选择固定快照中的 `test_cases/`，不把 excluded 或未经核验的 fixed 当作干净负例。
2. 公开复现 PoC 文件不进入检测输入；重建源码单独标记，未决定其评测处理前不把它当原始实现。
3. 不依据已知漏洞位置切片或挑选入口；根文件、import closure 和 remapping 的准备过程需要记录。
4. 当前清单不保证完整编译依赖。编译失败、静态预筛选跳过、模型失败和正常未检出分别保存。
5. 同一案例的多个文件、多个标签不能重复计算检出案例。源码相同不自动表示案例相同。

## 单 case 入口

首次集成选用 `dc-eth-0x9b481067ef9773d52efd0fb5b665a5dc0c8e1a68-01-report`。选择规则是：固定清单内单个协议源码文件、无 import，按文件字节数再按 case_id 排序。没有使用分类或报告来挑选；这是流程试跑，不用于推算总体检测效果。

真实源码的断网预检已通过，最新记录为 [20261029T083815Z-preflight-e8cc15](runs/20261029T083815Z-preflight-e8cc15/manifest.json)。`ERCDDAToken` 成功编译，BuildCVGraph 提取到 `owner` 等关键变量，上游为 `owned`、`transfer` 生成静态候选，实际 Sink 提示词已保存。预检不调用模型，以明确标记的离线哨兵继续枚举合约；空的控制台报告不表示没有漏洞。

从仓库根目录运行（每次建立独立运行目录）：

```sh
uv run --offline --no-cache python experiments/10-actaint-baseline/tools/run_case.py \
  --case dc-eth-0x9b481067ef9773d52efd0fb5b665a5dc0c8e1a68-01-report \
  --mode preflight
```

模型服务选定后，将 `ACTAINT_API_KEY`、`ACTAINT_BASE_URL`、`ACTAINT_MODEL` 放入本实验被忽略的 `.env` 或进程环境变量，配置模板见 `.env.example`。随后可执行 API 检测：

```sh
uv run --offline --no-cache python experiments/10-actaint-baseline/tools/run_case.py \
  --case dc-eth-0x9b481067ef9773d52efd0fb5b665a5dc0c8e1a68-01-report \
  --mode detect --max-requests 4 --request-timeout 120 --wall-timeout 600
```

`--offline` 约束 uv 的依赖解析；API `detect` 模式的容器仍需连接模型服务。`preflight` 与 CLI 后端的容器关闭网络。多文件 case 需显式指定 `--entrypoint`，只复制登记的协议源码，不自动补全依赖或改变编译器版本。

运行器在内存中设置输入路径和传输配置，再执行原版 `analyze_smart_contract.py`。API 后端增加请求次数上限、单次超时和日志，关闭 SDK 隐式重试；保留原版的 temperature、top_p、消息角色和内容，不增加输出 token 上限。截断或不完整响应保留原文并记为失败，不作为正常未检出。请求次数上限并非美元费用上限。

每次运行保存源码副本、运行器代码快照、哈希、配置、原始 stdout/stderr、图元数据及传输记录；密钥经进程环境传递，不写入参数或结果。输入 4 项、API 传输 3 项、CLI 文件桥接 3 项，共 10 项定向测试通过；传输测试使用本地合成响应，不属于真实模型检测。

Codex 订阅通道已接入。需要宿主机 CLI 已登录 ChatGPT，账号可使用指定模型，无需配置 API key：

```sh
uv run --offline --no-cache python experiments/10-actaint-baseline/tools/run_case.py \
  --case dc-eth-0x9b481067ef9773d52efd0fb5b665a5dc0c8e1a68-01-report \
  --mode detect --backend codex-cli --model gpt-6-luna --reasoning-effort high \
  --max-requests 4 --request-timeout 120 --wall-timeout 600
```

CLI 在宿主机运行，断网容器通过文件桥接等待回答，账号凭据留在宿主机。每阶段独立临时目录和会话，关闭额外指令及工具能力；system 内容替换内置指令，原 user 与 assistant 格式指令合并为 CLI 输入。消息角色及有效上下文并不等价；temperature/top_p 未应用，内部 HTTP 尝试次数不可观测。CLI 的 `--max-requests` 计数单位为任务。

实跑见[结果说明](runs/20261029T085326Z-detect-807382/README.md)：Sink/Taint 两阶段成功，检出 `owned()`，与源码及事后参考根因匹配，未观察到工具调用。含首轮适配器误判在内累计 3 个 CLI 任务，未超过授权的 4 个。全部输入、事件、回答、失败和人工复核分开保存；结果记为 `ACTaint + Luna + Codex harness`。

## 后续阶段

单 case 检测及人工核对已完成。批量评估前仍需逐案记录依赖、根文件与编译入口，明确重建源码范围、依赖补全规则及预算；方法比较应统一模型和 harness 条件。后续检测另存运行，保留本次预检、失败和成功记录。

LLM Judge 已在本实验内实现，入口 [tools/llm_judge.py](tools/llm_judge.py)，统计与校验代码在 [tools/judge_core.py](tools/judge_core.py)，人工匹配复核与示例版本管理在 [tools/judge_calibration.py](tools/judge_calibration.py)。当前协议 [evaluation/protocol-v5.json](evaluation/protocol-v5.json) 使用 strict 主指标、lenient 辅助指标和分歧复核。v1–v4 协议、旧提示词、输入包和人工裁决保持冻结。流程为整理报告与根因去重、独立 strict/lenient 匹配、strict 未匹配项的真实性与严重危害初筛。

两个匹配提示词均完整复用 [旧版原文](../_shared/src/prompts/baseline_v1.py)，只追加当前 JSON 接口与已确认示例的用法。strict 使用 [match-strict-v1.txt](evaluation/prompts/match-strict-v1.txt)，判据仍是同一缺陷机制、同一代码路径、同一具体修复及攻击路径兼容，允许不同术语、分析视角、攻击场景和表述格式。lenient 使用 [match-lenient-v1.txt](evaluation/prompts/match-lenient-v1.txt)，判断“同函数或重叠位置 + AC 家族”，用于诊断定位覆盖，不把它当作漏洞真实性或精确根因命中。lenient 只报告参考覆盖与 recall，不另报 precision。原始 strict/lenient 原文与接口 SHA-256 见 [legacy-reuse-v2.json](evaluation/prompts/legacy-reuse-v2.json)，prepare/run 均校验原文未改写。

两次匹配在独立新会话中处理相同的完整报告、编号 finding 和 GT，不接收彼此当前结论；各自只接收与该尺度对应的已确认校准示例。模型可引用 finding 所属原报告块中的完整证据，程序核验原文和关联。两套规则均二选一 matched/not_matched。主 summary 的 known_tp、known_fn、known_recall 和后续 precision 全部以 strict 为准；lenient 命中不自动增加主 TP，也不跳过额外发现初筛。输出的 matching_metrics 分开保留 strict_raw、lenient_raw 以及复核后的 strict、lenient，初始复核前两者与各自 raw 相同。

分歧队列同时包含 strict_only、lenient_only 和 finding_set_difference（都命中但引用了不同 finding 集合）。两套规则不假定嵌套，不自动强迫任一方服从另一方。队列保存双方原始决定、理由和报告引文；人工可标记等价分析、工具推理错误、Judge 误判、GT 问题、跨函数报告、尺度本身差异等。复核后另存新结果，原始分数不变；GT 问题保持未解决，等待单独的新真值版本，不修改冻结分母。分歧未复核时主结果标为暂定。调用失败单列执行错误，不伪装成分歧或 FN；lenient 失败不抹掉已完成的 strict 分数。

未匹配的报告由 LLM 对照检测时的源码，检查授权边界、实际守卫、可达路径、前提和具体严重危害。符合条件的列为 `extra_pending_review`（额外发现待复核），暂不计 TP 或 FP，由用户结束后统一核实；确认真实且在范围内的记为 `extra_tp`，确认不成立的记为 FP。筛查否定、未证实严重危害和证据不足的项分别保留，不自动归为 FP。调用失败或格式无效仍记为评估未完成，不伪装为二选一的正常判定；若模型违反 schema 返回 uncertain，保留原文并记格式错误，不偷偷转换为 FN。

待核项不进入 precision 的分子或分母，必须同时披露待核数量及筛查状态；完成复核前不把该数值称为最终 precision。额外发现不改变冻结的已知漏洞 recall 分母，也不自动回写数据集。严重危害筛查仅适用于未匹配项，不改变既有参考的纳入范围。本次单 case 的人工裁决与原始结果保持冻结，未因制定协议启动新的模型调用。

报告全体样本与成功分析子集的结果，保留失败项及成本；没有完整负例真值时不报告总体 FPR、特异度或 accuracy。

## LLM Judge 流程与入口

```mermaid
flowchart TD
    A[程序校验已完成检测及冻结输入] --> B[LLM 1：提取最终漏洞报告并按根因去重]
    B --> C[独立 LLM：strict 主匹配]
    B --> N[独立 LLM：lenient 辅助匹配]
    C --> O[保存原始 strict 与 lenient 差异]
    N --> O
    O -->|有分歧| P[人工对照源码复核，另存有效裁决]
    P --> Q[导出新版本校准示例，后续各工具统一复用]
    C --> D[逐个 GT：命中记 known TP，明确未命中记 FN]
    C --> E{报告项是否匹配 GT？}
    E -->|是| F[按 strict 归入已知 TP，不重复计根因]
    E -->|否| G[LLM 3：对照源码核实真实性和严重危害]
    G -->|支持且严重| H[额外发现待复核，暂不计 TP 或 FP]
    G -->|不成立、非严重或证据不足| I[保留初筛状态，不自动计 FP]
    H --> J[用户统一核实]
    I -. 可回查 .-> J
    J -->|确认真实且在范围内| K[额外 TP]
    J -->|确认不成立| L[FP]
    J -->|范围外或无法确定| M[范围外或继续待定]
```

程序只使用最终 Taint 报告和上游直接输出的 tx.origin 告警，不把 Sink、静态候选当作漏洞。参考来自实验冻结 manifest 的 `ground_truth.summary/reason`，每个当前 case 对应一条已知参考；不读取后续变化的线上标签。源码来自检测运行的 input 快照。根因匹配阶段可以看到已知答案；报告提取与额外发现筛查阶段不接收已知答案。额外发现筛查得到候选报告、完整冻结源码和中性编译器信息，不引入 GT 说明、修复版或 PoC。

报告引文必须是原报告的连续原文；源码引文必须对应实际文件、原始行号和代码。程序检验这些引用与 JSON 结构，语义判断由 LLM 给出。未知引用、无效结构、调用失败、输出截断、超预算或输入过长记为评估未完成，无自动修复或重试；不静默截断输入。匹配失败不当作正常漏报。严重危害筛查通过也只是用户复核的候选，不等同于漏洞已被最终确认。

默认沿用 Luna High + Codex 订阅通道，每步新会话，禁用工具，保留 harness 差异。通常所需任务数为 `3 + strict 未匹配的独立根因数`（整理、strict、lenient、各额外初筛）；报告为空或无范围内 finding 时可少用任务。run 强制显式传入总任务上限，不自动沿用检测阶段剩余额度。每个任务的请求、实际 CLI 输入、原始回答、事件、耗时和 usage 均保存；内部 HTTP 尝试数仍不可观测。

先冻结待评估输入，不调用模型：

```sh
uv run --offline --no-cache python experiments/10-actaint-baseline/tools/llm_judge.py prepare \
  --detector-run experiments/10-actaint-baseline/runs/20261029T085326Z-detect-807382
```

返回目录位于 `evaluation/judge-inputs/`。本次 v5 最新输入为 [20261029T110511Z-prepared-6ef88b](evaluation/judge-inputs/20261029T110511Z-prepared-6ef88b/prepared.json)，含一个最终报告块、一份完整源码、一条冻结参考、双尺度来源记录和空的已确认示例库，未调用模型。旧输入包保留。选择任务预算后运行，例如最多 4 个 CLI 任务：

```sh
uv run --offline --no-cache python experiments/10-actaint-baseline/tools/llm_judge.py run \
  --prepared experiments/10-actaint-baseline/evaluation/judge-inputs/20261029T110511Z-prepared-6ef88b \
  --model gpt-6-luna --reasoning-effort high --max-tasks 4
```

该命令会消耗订阅额度；`uv --offline` 不阻止 CLI 联网。输出另存 `evaluation/judge-runs/`，包括 result.json、review-queue.json、matching-disagreements.json 和 execution.json。评估不完整时退出码为 2，保留有效的单尺度分数与失败记录。当前实现已通过 40 项离线检查，覆盖独立双尺度、两种方向的分歧、源码复核重分类、防重复计数、示例版本冻结及合成 CLI 全链路；尚未启动真实 Judge 推理，本次单例仍以原人工裁决为准。

用户复核后提供决定文件，格式如下；可对初筛通过、否定或不确定的未匹配项作决定：

```json
{
  "reviewer": "chritch",
  "decisions": [
    {"finding_id": "F-2", "decision": "extra_tp", "reason": "人工核实的具体依据"}
  ]
}
```

`decision` 支持 `extra_tp`、`fp`、`out_of_scope`、`unresolved`。导入后保存新版本及父结果哈希，原结果不覆盖：

```sh
uv run --offline --no-cache python experiments/10-actaint-baseline/tools/llm_judge.py review \
  --evaluation /absolute/path/to/judge-run/result.json \
  --decisions /absolute/path/to/human-decisions.json
```

## 匹配分歧复核与固定示例

`review` 处理额外发现真假；`review-matches` 处理已知 GT 的匹配裁决，二者分别保存历史。下面仅为匹配决定文件的格式示例，不代表当前 case 已有新的人工裁决：

```json
{
  "reviewer": "chritch",
  "decisions": [
    {
      "reference_id": "V-1",
      "rubric": "strict",
      "decision": "matched",
      "finding_ids": ["F-1"],
      "reason": "填写对照源码确认的等价分析依据",
      "report_evidence": [
        {"finding_id": "F-1", "quote": "owned is public and has no access-control check"}
      ],
      "source_evidence": [
        {"source_path": "MainContractFlattened.sol", "start_line": 19, "end_line": 21, "quote": "owner = msg.sender;"}
      ],
      "category": "equivalent_analysis"
    }
  ]
}
```

rubric 支持 strict/lenient。人工 decision 支持 matched、not_matched、unresolved；模型匹配仍只允许二选一。已解决裁决必须有实际源码引文；unresolved 不宣称命中。category 支持 equivalent_analysis、detector_reasoning_error、judge_misjudgment、gt_issue、cross_function_reporting、rubric_difference、other。gt_issue 只能保持 unresolved，不能借复核静默改变真值或分母。

```sh
uv run --offline --no-cache python experiments/10-actaint-baseline/tools/llm_judge.py review-matches \
  --evaluation /absolute/path/to/judge-run/result.json \
  --decisions /absolute/path/to/matching-decisions.json
```

新结果同时保留原始双尺度分数及复核后分数。原先的额外发现若被认定为已知命中，按同一根因归并，不再同时计额外 TP；原先的已知命中若改成未命中而从未做过额外初筛，则列为 screening_required，不虚构初筛结论。复核命令不调用模型，原始结果与决定文件另存并记录父哈希。

只有明确、已解决且带源码证据的人工匹配复核才能导出为校准示例；模型初筛或尚未解决的 GT 问题不能自动加入。默认库 [calibration-examples-v1.json](evaluation/calibration-examples-v1.json) 为空，未捏造人工确认。导出新版本：

```sh
uv run --offline --no-cache python experiments/10-actaint-baseline/tools/llm_judge.py export-examples \
  --evaluation /absolute/path/to/matching-review/result.json \
  --base-examples experiments/10-actaint-baseline/evaluation/calibration-examples-v1.json \
  --version calibration-v2 \
  --output experiments/10-actaint-baseline/evaluation/calibration-examples-v2.json
```

已有输出文件会被拒绝覆盖。后续用 prepare 的 `--examples` 指定新库，内容、版本和 SHA-256 一并冻结；每种尺度只接收对应尺度的示例，整理和额外发现初筛不接收示例或 GT。所有被比较的工具版本必须使用同一示例文件哈希及模型/协议条件。增加示例后需要统一另存重判结果，旧分数不回写；示例只进入评估侧，记录样本暴露，不声称盲评。

验证新 judge，不调用模型或 Docker：

```sh
uv run --offline --no-cache python -m unittest discover \
  -s experiments/10-actaint-baseline/tools -p test_llm_judge.py -v
```

接续入口见 [CONTINUE.md](CONTINUE.md)，机器配置见 [manifest.json](manifest.json)。
