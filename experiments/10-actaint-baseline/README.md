# ACTaint 权限漏洞检测基线

本实验准备在当前 `datasets/test_cases/` 上评估 ACTaint。基础环境、API/CLI 单 case 入口及一次真实检测已完成；按用户选择使用 `GPT-6 Luna High + Codex harness`，检出 `owned()` 无权限覆盖 `owner`，事后核对根因匹配。上游源码与提示词文件未修改，CLI 有效消息结构及运行环境变化单独记录。

2026-10-30 已用 `GPT-6 Astra High + Codex` 对该报告完成一次真实 Judge：strict/lenient 均匹配，TP=1、FN=0、FP=0，无额外发现或待裁决分歧；使用 4/5 个获准 CLI 任务，未重跑检测器。[完整结果与调用记录](evaluation/judge-runs/20261030T005422Z-v9-judge-d8cf28/README.md)已保存。当前 120 条 GT 的 reader/source-binding/snapshot 检查全部 ready；这不代表 120 案完成检测或编译，也不能据单例推算总体效果。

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

ACTaint 已完成一个真实 case 的流程试跑；批量检测前仍需逐案记录依赖、根文件、编译入口和预算。检测器仍是原版 ACTaint + Luna High，下面的 Judge 评估版本变化不改变已有检测结果。

## Judge v9：精简元数据 v3 读取入口

Judge v9 使用 [tools/llm_judge_v9.py](tools/llm_judge_v9.py) 与 [evaluation/protocol-v9.json](evaluation/protocol-v9.json)，读取 `metadata_schema_version: 3`。`case.json.evaluation_reference.judge` 只含 `id` 与 `description`；完整位置、限定、证据和审核信息从 `assets/evaluation-reference.json` 恢复。源码入口只保留 `path`、`sha256`、`line_count`，`assets/source-records.json` 以 `{metadata_schema_version: 3, records, sources}` 保存原始来源记录及完整源码索引。`source_records`、`fixed_version` 与 reference 的所有规范详情文件都在 prepare 时逐字节冻结。

捕获和离线重建均核对 manifest 登记的 SHA-256/字节数、inline Judge 事实与 reference 详情一致性、compact sources 与完整源码索引一致性，以及源码/证据位置对检测输入的绑定。完整 `locations`、`qualifications`、`evidence` 仍进入 Judge 的参考投影；模型 payload、prompt、评分语义和 v8 相同。v9 的 metadata helper 单独冻结在 `tools/judge_v9_helpers/`；v1–v8 的代码、协议、prepared 输入和结果不迁移、不修改。

合成 metadata/reader/portable verify 定向检查为 9 项通过。170 案 v3 迁移阶段，已有单 case 检测结果的 [v9 冻结输入](evaluation/judge-inputs/20261029T154334Z-v9-prepared-408f4d/prepared.json) 离线准备与仓库外 portable verify 通过；当时 120 条参考 reader 检查通过，其中 119 ready、1 withheld，准入参考投影与迁移前完全一致。该阶段未调用 Judge 模型或 detector；当前实跑与全部参考就绪状态见本文开头。新输入使用独立 v9 输出目录准备和验证：

```sh
uv run --offline --no-cache python experiments/10-actaint-baseline/tools/llm_judge_v9.py prepare \
  --detector-run <completed-detector-run> \
  --accepted-review-status source_checked \
  --accepted-review-status human_reviewed \
  --output /private/tmp/actaint-v9-prepared

uv run --offline --no-cache python experiments/10-actaint-baseline/tools/llm_judge_v9.py verify \
  --prepared /private/tmp/actaint-v9-prepared
```

## Judge v8：紧凑元数据读取入口

Judge v8 使用 [tools/llm_judge_v8.py](tools/llm_judge_v8.py) 和 [evaluation/protocol-v8.json](evaluation/protocol-v8.json)，支持 `metadata_schema_version: 2` 的紧凑 `case.json`：Judge 事实索引内嵌，完整 `evaluation_reference`、来源记录与修复版本详情由规范路径指向 `description/assets/`。prepare 时检查 manifest 的 asset 路径、字节数和 SHA-256，核对 inline Judge facts 与完整参考逐值一致，并冻结 compact `case.json`、所有声明的元数据详情、引用证据、manifest 和 detector source binding。冻结 runner 中包含 v8 metadata helper 与 v1 reference helper；portable verify 不访问可变数据集。

评分流程、strict/lenient 语义和模型 payload projection 沿用 v7；v8 的版本差异只在元数据展开和快照格式。历史 v1–v7 代码、提示词、协议、prepared 输入、结果和 review 保持冻结；v8 只接受 v2 compact metadata，不迁移旧 prepared 包。布局迁移已完成，现有单 case 检测结果的 [v8 输入](evaluation/judge-inputs/20261029T151647Z-v8-prepared-9da0d8/prepared.json) 已离线 prepare 且 portable verify 通过；120 条参考 reader/snapshot 检查也通过，112 ready、8 withheld。**未调用 Judge 模型或做新的 detector 运行**。七项 v8 定向测试见 `tools/test_judge_inputs_v8.py`；合成 reader 检查不代表批量检测/编译覆盖。

```sh
uv run --offline --no-cache python experiments/10-actaint-baseline/tools/llm_judge_v8.py verify \
  --prepared <v8-prepared-directory>
```

数据集应用 v2 compact metadata 后，prepare 入口沿用 v7 参数，但必须使用 v8 reader 和独立的新输出目录；不覆盖任何 v7 输入。

## Judge v7：冻结评估入口

以下保留 v7 的历史入口 [tools/llm_judge_v7.py](tools/llm_judge_v7.py) 和 [evaluation/protocol-v7.json](evaluation/protocol-v7.json) 说明；当前入口见上方 v9。模型配置为 GPT-6 Astra High + Codex 订阅 harness；**实现和验证没有调用模型，也没有完成人工校准**。旧 Judge v6 文档、代码、输入、裁决和检测结果保持原样，完整说明见[冻结归档](provenance/README.judge-v6.md)；v1–v5 历史也未迁移。

v7 直接读取冻结的 `case.json.evaluation_reference`，不把旧 `summary/reason` 或参考卡当兜底。prepare 冻结完整数据 manifest、case JSON、引用证据和源码，并逐项核对参考所指源码是否与这次 ACTaint 检测输入的文件路径和 SHA-256 完全对应。引用格式、元数据或证据完整性校验失败时停止准备；有效参考中审核状态未准入或必要源码与检测输入不符的 finding 留在程序端 registry 中并标为 withheld。打包后的 runner 和 reference helper 自包含，离开仓库也可验证冻结包；运行和人工复核必须显式指定冻结包之外的 `--output`。代码或协议有任何变化，都要重新 prepare，旧包不迁移。

准备时须在查看检测结果前显式设定可纳入的审核状态。当前 CLI 只允许 `source_checked` 与 `human_reviewed`，例如：

```sh
uv run --offline --no-cache python experiments/10-actaint-baseline/tools/llm_judge_v7.py prepare \
  --detector-run experiments/10-actaint-baseline/runs/20261029T085326Z-detect-807382 \
  --accepted-review-status source_checked \
  --accepted-review-status human_reviewed \
  --output /private/tmp/actaint-v7-prepared
```

模型只接收 `id`、漏洞事实描述和递归白名单的部署上下文、位置、必要证据及 qualifications；审核状态、审核者、哈希、分类和评分信息留在程序侧。strict/lenient 分别对完整检测报告独立匹配。报告归一化只看报告，源码初筛只看报告主张与检测源码；align 可使用前面已完成匹配的 reference ID 和报告引文来区分已知/额外主张，但不会收到 GT 描述或其他 GT 事实。校准示例仅以裁决教学字段进入匹配阶段，审核者和来源哈希不进入模型。

若部分 GT 未就绪，Judge 只匹配准入子集，单独列出 `ready_subset_metrics`；全案例 `known_recall` 和 `precision` 留空，暂停归一化、对齐和额外发现初筛。withheld 参考既不算 FN/FP，也不计额外发现。若所有参考均未准入，不产生模型调用；真正完成的空检测报告只会让准入子集得到漏检结果，不能据此推断 withheld 项。

```mermaid
flowchart TD
    A[检测报告与冻结源码] --> B{GT readiness}
    B -->|ready| C[strict/lenient独立逐条匹配]
    C --> D[报告单独归一化]
    D --> E[仅以已命中ID和报告引文做归属]
    E --> F[对未匹配根因做源码初筛]
    B -->|partial| G[只匹配准入GT]
    G --> H[仅报告ready subset指标]
    H --> I[全案recall/precision空；暂停额外发现流程]
    B -->|not_ready| J[不调用模型]
```

prepare 与校验均不推理。当前 v7 冻结包为 [evaluation/judge-inputs/20261029T130309Z-v7-prepared-c8be3a](evaluation/judge-inputs/20261029T130309Z-v7-prepared-c8be3a/prepared.json)，离线验证记录见 [llm-judge-v7-verification-final.json](results/integration/llm-judge-v7-verification-final.json)。人工 `review`、`review-matches`、`resolve-disagreements`、`review-findings` 都追加新结果并保留父哈希；partial GT 仅允许复核已有匹配/分歧，不能通过补 finding 恢复额外发现或 precision。

```sh
uv run --offline --no-cache python experiments/10-actaint-baseline/tools/llm_judge_v7.py verify \
  --prepared experiments/10-actaint-baseline/evaluation/judge-inputs/20261029T130309Z-v7-prepared-c8be3a

uv run --offline --no-cache python experiments/10-actaint-baseline/tools/llm_judge_v7.py run \
  --prepared experiments/10-actaint-baseline/evaluation/judge-inputs/20261029T130309Z-v7-prepared-c8be3a --max-tasks 5 \
  --output /private/tmp/actaint-v7-run
```

实际运行必须显式设置任务上限；一般预算为 `2 × 准入 GT 数 + 报告归一化 + 对齐 + 未匹配根因初筛`。未就绪 GT 或空报告会减少调用数，且始终遵守协议阶段门槛。v7 实现阶段没有真实 Judge 推理结果；当前 v9 单例实跑见本文开头，不要引用离线测试作为模型准确率证据。

v7 初次准备时的数据侧共有 120 条 `test_cases` 参考：106 条 `source_checked`、8 条 `disputed`、6 条 `insufficient_evidence`，均为 agent 核验、`human_reviewed` 为 0。这是历史快照；当前状态见 v9 接续。其 120 条 adapter smoke 使用合成 reader 审核输入兼容性，并非对 120 个合约进行 ACTaint 检测或编译覆盖评估；真实检测仍只有上述一个 case。历史验证记录包括 33 项 v7、65 项 v6、47 项旧宿主检查，以及 120 条 reader smoke（106 可接纳、14 withheld）。

[calibration-plan-v1.json](evaluation/calibration-plan-v1.json) 中的独立人工配对校准计划尚未执行。单 case v9 自动 Judge 已完成；批量前仍需逐案完善 ACTaint 的依赖、入口和编译预检，并明确新的运行预算。不得把 agent 参考审查或合成 reader smoke 称为人工校准或批量检测。
