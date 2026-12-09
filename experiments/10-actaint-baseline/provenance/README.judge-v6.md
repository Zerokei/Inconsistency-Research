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

LLM Judge 当前入口为 [tools/llm_judge_v6.py](tools/llm_judge_v6.py)，协议为 [evaluation/protocol-v6.json](evaluation/protocol-v6.json)，默认 **GPT-6 Astra High + Codex 订阅通道**。ACTaint 检测器继续保持原版代码与 Luna High 配置。旧 v5 入口、提示词、历史输入和裁决全部保留；此前说明见 [provenance/README.judge-v5.md](provenance/README.judge-v5.md)。

## Judge v6 的判断与统计

主匹配逐条读取完整原始报告和一条冻结 GT，strict 与 lenient 各自独立新会话，不依赖抽取 finding，也不看对方当前结论。strict 是根因命中的主指标；lenient 是函数定位和 AC 家族覆盖指标，两者不假定嵌套。两份新提示词保留旧 rubric 的完整前缀，只追加 v6 接口和权限漏洞解释；字节哈希在 [legacy-reuse-v3.json](evaluation/prompts/legacy-reuse-v3.json)。报告无需提供修复代码，不要求修复文本相同；不能从 GT 补齐报告未提出的主张。

另一分支独立提取原子报告主张、按根因去重，再与 strict 命中的原文证据对齐。相同报告块或函数本身不足以认定同一根因；混合已知与额外根因的 finding 必须拆分，归属不清的项保持待复核。抽取遗漏或失败不会改变已完成的已知 TP/FN；若已命中 GT 的主张没有被抽取/对齐，会记录 coverage gap，使额外发现和 precision 未完成。

```mermaid
flowchart TD
    A[完整最终检测报告] --> B[逐条 GT：独立 strict 匹配]
    A --> C[逐条 GT：独立 lenient 匹配]
    B --> D[已知 TP/FN 与 recall]
    B --> E[双尺度分歧，人工明确结案]
    C --> E
    A --> F[独立抽取原子主张并去重]
    B --> G[已知命中证据与报告主张对齐]
    F --> G
    G --> H[未匹配的独立根因]
    H --> I[源码真实性与严重危害初筛]
    I --> J[保留所有初筛状态，人工最终裁决]
```

程序验证 report block ID、原文引用和源码原始行号。跨 GT 引文重叠产生重复给分风险时保留 raw/candidate 指标并要求更精确的人审，不静默重复计 TP。一次 GT 最多计一个已知 TP；同一已知根因的重复描述不另计额外发现。

每个指标有独立状态：`known_recall_status`、`extra_findings_status`、`precision_status`。正常空报告可判已知 FN；执行失败、格式/引用错误不能变成 FN。抽取/筛查失败不会抹掉已完成的 strict recall。strict 模型匹配和人工生效匹配分别保留；原始响应与错误历史不覆盖。

未匹配项由独立 Astra 调用对照完整冻结源码，检查授权边界、有效守卫、路径、前提与具体危害；不接收 GT、校准示例或修复版。支持严重危害只进入 `extra_pending_review`，不自动计 TP/FP；否定、非严重、证据不足项也全部保留并可人工复核。最终 precision 要求范围内未匹配项都已裁决，不能只审核初筛通过的候选。新增漏洞不修改冻结 GT、已知 recall 分母或用户分类库。

## 离线准备与真实运行

冻结已完成的单 case 输入，并附加独立参考卡（不调用模型）：

```sh
uv run --offline --no-cache python experiments/10-actaint-baseline/tools/llm_judge_v6.py prepare \
  --detector-run experiments/10-actaint-baseline/runs/20261029T085326Z-detect-807382 \
  --reference-cards experiments/10-actaint-baseline/evaluation/reference-cards/ercdda-v1.json
```

参考卡从独立的 CVE CNA 描述摘录及检测时源码核实，原文证据、摘录 SHA 和来源说明独立冻结。当前卡明确标为 `agent_source_review`，不是用户或独立专家的人审结果。没有参考卡时保留冻结 `summary/reason` 并标记 `summary_only`。卡只进入 GT 匹配侧；原始参考描述不被覆盖。`reference-template --detector-run ... --output ...` 可生成草稿，但草稿不能用于评分。

prepare 保存源码/报告身份、项目、split、参考卡、校准示例、schema、全部运行依赖和哈希。旧 prepared 输入不迁移；v6 必须新建目录。代码变化后重新 prepare，不修改历史快照。结果保存在 `evaluation/judge-inputs/`；当前包见 manifest 的 `evaluation.judge_prepared_input`。

实际推理命令（本轮未执行）：

```sh
uv run --offline --no-cache python experiments/10-actaint-baseline/tools/llm_judge_v6.py run \
  --prepared <v6-prepared-directory> \
  --max-tasks 5
```

默认 `--model gpt-6-astra --reasoning-effort high`；`--max-tasks` 必填，不沿用检测阶段剩余额度。通常任务数为 `2 × GT 数 + 抽取 + 对齐 + 每个未匹配根因的初筛`：当前一个 GT、一个报告根因约需 4–5 个任务。空报告可不调用模型。每个任务默认超时 300 秒、最多 500000 输入字符，不截断、不自动重试。`uv --offline` 不阻止实际 Codex 推理联网。

每阶段使用 `codex exec --output-schema`，schema 在 [evaluation/schemas-v6/](evaluation/schemas-v6/)。仍保留 Python 原文、引用、行号和统计规则校验；JSON 格式约束不等于语义正确性。CLI 以 ChatGPT 登录，API key 不传入子进程；新临时会话禁用工具、搜索、记忆、项目指令及子代理。记录 requested model、effort、CLI 版本、完整请求/回答、schema/hash、事件、失败及可观测 usage；不声称等价于裸 API，也不能独立核实后端模型快照或内部 HTTP 次数。

输出包括 `result.json`、`review-queue.json`、`matching-disagreements.json` 和 `execution.json`。部分完成时保留有效指标；失败不会伪装成正常漏检或零额外发现。

## 人工复核

所有人工输入显式标记 `review_type: human`，另存新结果和父结果哈希，不调用模型。

额外 finding 的决定文件：

```json
{
  "review_type": "human",
  "reviewer": "chritch",
  "decisions": [
    {"finding_id": "F-2", "decision": "extra_tp", "reason": "具体源码与危害依据"}
  ]
}
```

使用 `review --evaluation <result.json> --decisions <human.json>`。决定可为 `extra_tp`、`fp`、`out_of_scope`、`unresolved`；只有确认的额外 TP/FP 进入相应统计。

`review-matches` 修改某一尺度的人工有效结论，每条包含 `reference_id`、`rubric`、`decision`、`reason`、`report_evidence`、`source_evidence` 和 `category`。匹配引文使用 `{block_id, quote}`，不再依赖 finding ID；resolved 判断必须引用冻结源码。`gt_issue` 必须保持 unresolved，等待新 GT 版本。

修改一侧结论不会自动关闭分歧。`resolve-disagreements` 接收以下文件，`digest` 从当前 `matching-disagreements.json` 复制：

```json
{
  "review_type": "human",
  "reviewer": "chritch",
  "decisions": [
    {"reference_id": "V-1", "digest": "<current-digest>",
     "category": "rubric_difference", "reason": "核对双方后确认属于合理尺度差异"}
  ]
}
```

结案绑定双方当前有效判断；后续改判使旧 digest 失效。可以在保留两种不同结论的情况下确认合理尺度差异，无需强迫一致。

`review-findings` 用于补漏、拆分混合根因或修复归属。文件包含 `review_type`、`reviewer`、`reason`、完整 `extraction` 和 `alignment`，字段与对应阶段 schema 一致。只有完全相同的 finding 身份才继承原初筛/人审，新增或修改的根因必须重新审核，不会暗中调用模型。

## 校准与验证边界

默认 [calibration-examples-v2.json](evaluation/calibration-examples-v2.json) 为空。prepare 可用 `--examples` 冻结新库，必须拒绝同 case、同项目、相同源码 SHA 或去注释/格式后的 Solidity token 指纹重合。项目名优先于 audit，避免同协议不同审计期被误当作独立项目；名称别名无法可靠自动统一，使用 `--project-id` 提供统一身份。共享组件相同会保守拒绝，需清楚记录项目切分，不能静默放行。

新校准案例在 prepare 时用 `--split calibration` 单独分配；只有这类结果的最新显式人工 matching review 可以由 `export-examples` 导出。test 结果禁止导出；最新 unresolved/GT 问题会压掉旧 resolved 裁决。agent 参考卡不能作为人工校准标签。同一轮检测器比较统一使用 Judge、effort、协议、参考卡与示例版本/hash；新版本另存并统一重判，历史分数冻结。

[calibration-plan-v1.json](evaluation/calibration-plan-v1.json) 记录后续 30–50 配对的初步人工校准计划，包括等价分析、不同根因、合法管理员操作、复合主张和提示注入；目前未执行、未捏造人工标签。除了分歧，也需要抽查双方一致命中和一致未命中，避免共同错误漏过复核。

离线检查：

```sh
uv run --offline --no-cache python -m unittest discover \
  -s experiments/10-actaint-baseline/tools -p 'test_*v6.py' -v
```

旧版宿主检查另用 PYTHONPATH=experiments/10-actaint-baseline/tools 运行 test_run_case、test_codex_transport 和 test_llm_judge；test_container_runner 依赖容器中的 Slither/上游路径，不在宿主检查范围。历史和新版的定向检查涵盖输入隔离、原文证据、独立指标、人工复核、示例切分、真实冻结输入准备及合成 CLI 全链路。结果见 `results/integration/llm-judge-v6-verification-final.json`。本轮没有真实 Judge 推理，离线检查不能证明 Astra 的判断准确率；本次单 case 仍以原人工事后核对为准。
