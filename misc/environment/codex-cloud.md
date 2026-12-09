# Codex Cloud 接入

## 准备好的内容

代码、冻结数据和实验结果通过 GitHub 仓库同步。`experiments/_shared/src/artifacts.py` 从保存的评估 index 识别历史 checkout 前缀，在读取时映射到当前仓库；显式指定的外部目录保留原义。新生成的仓库内路径保存为相对路径。路径转换只涉及文件位置字段，不改写 prompt、instructions、schema 或原始证据。

旧的 requests、responses、results 和 sample 文件继续保留原始字节。与历史请求等价的 `prepare` 不重写原请求；内容发生变化时会报错。历史 runtime summary 中的 `source_sha256` 继续代表当时的代码版本，可移植化后的代码版本由新的 Git 提交记录。

## 创建环境

1. 将可移植化分支及实验历史推送到 `Zerokei/Inconsistency-Research`。
2. 在 Codex 中选择 **Work in → Cloud → Select environment → Create environment**，连接该仓库。环境准备时检出包含本次修改的分支。
3. 安装 Python 3.12+ 和 `uv`，将安装命令设为 `sh misc/environment/cloud_setup.sh`。该脚本安装 lockfile 中的依赖、验证保存的检查点并运行离线测试。
4. 为 Python 包下载开放所需网络。仅分析已有结果不需要模型凭据。
5. 验证成功后发布环境。在新云任务中先阅读 `CONTINUE.md`，再次执行 `uv run --offline python experiments/_shared/verify.py`。

新任务从发布的环境开始，已有任务使用自己的保存状态。官方说明默认任务 VM 状态可在最后启动轮次或恢复任务后最多七天内恢复；重要工作仍需提交并推送。[环境与保存状态](https://learn.chatgpt.com/docs/environments/cloud-environments)

## 执行新推理前的检查

实验 02–04 的订阅登录 CLI 与 Cloud 任务自身的登录是两项独立检查。使用实验要求的 CLI 版本，并在该 VM 内确认：

```sh
codex --version
codex login status
codex exec --help
codex debug models
```

历史 CLI 版本是 `0.160.0`。检查 `gpt-6-astra` 的可用性和目标 effort、`--strict-config`、`--ignore-user-config`、`--ephemeral`、JSON 事件输出、schema 输出及禁用功能参数的兼容性。模型目录只能说明声明的能力，不能独立验证服务端行为。需要时通过 `codex login --device-auth` 完成自己的登录，不把本机凭据提交到仓库。

runner 按 **`--codex-bin` → `CODEX_BIN` → PATH 中的 `codex`** 选择程序；`CODEX_HOME` 可指定登录状态目录。新环境没有可用的订阅 CLI 时，仍可验证、分析和编写实验；新增推理保留原后端要求，待登录及兼容性验证完成后运行。

Cloud 环境不会自动获得本机文件、运行进程或登录。API 地址及认证服务需要在网络配置中单独放行；以实际连接测试确认。[本机与 Cloud 的区别](https://learn.chatgpt.com/docs/environments/modes)

## 云端验收提示词

```text
阅读 CONTINUE.md 和 experiments/04-astra-ultra-pilot/CONTINUE.md。
确认当前分支包含 experiments/_shared/src/artifacts.py、experiments/_shared/verify.py 和 misc/environment/cloud_setup.sh。
运行 sh misc/environment/cloud_setup.sh，验证冻结输入、结果哈希及重建评分。
仅使用已有结果，不发起新推理，不重写历史实验文件，不发布工作台站点。
报告 Python、uv、Codex CLI 版本、检查结果，以及新增推理是否具备订阅登录和参数兼容条件。
```
