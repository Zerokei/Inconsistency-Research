# 实验 134 · 跨合约公开子步骤 Detector 默认采用 Decider 分流

当前来源授权 Detector 从[实验 149 构建入口](../149-receiver-declaration-evidence/build.cjs)调用本实验的默认分流，补入接收端声明后交给[实验 148 Taint](../148-receiver-origin-authority/README.md#运行入口)。

从源码调用 `build(projectId, sources)` 时，TaskBuilder 组包后即执行 `apply`。`result.packets` 是 Taint 的首轮输入，`result.decider.deferredPackets` 保存完整的暂缓任务。调用方可用 `{mode: 'shadow'}` 查看全部首轮任务及分流建议。显式启用的配置复核队列由 `result.secondaryPackets` 单独返回。[构建入口](build.cjs)

| registry_version 235 的首轮队列 | 入口数 |
|---|---:|
| TaskBuilder 交给 Decider | 87 |
| 交给 Taint 请求构造器 | 32 |
| 暂缓 | 55 |
| 32 项中包含的开发 GT | 11 / 11 |

逐项目读取冻结清单并校验源码哈希，从 25 个源码包重跑默认入口。逐项对照全部 87 个请求哈希与 Decider 答复，再用 Taint 请求构造器处理返回的队列。55 项暂缓包括 51 项 `compliant` 和 4 项 `out_of_scope`。核验止于构造请求，本次在线推理次数为零。[两组入口和 11 个 GT 的身份](results.json) · [协议](manifest.json)

默认离线复用实验 133 核验过的模型答复。只有任务身份和当前请求的 SHA-256 同时匹配，且当前任务包完整，暂缓才生效。调用方可通过 `receipts` 提供本地回执，或通过 `live: true` 为尚无答复的请求调用原 Decider。证据不完整、答复不足或没有有效回执的任务进入 Taint 队列。[回执来源与模型版本](../133-receiver-evidence-sufficiency/README.md)

在仓库根目录离线核验默认构建、逐项分流、GT 去向和 Taint 输入。成功时结果与冻结清单逐字节一致。

```sh
set -o pipefail
UV_CACHE_DIR="$(mktemp -d)" node experiments/134-receiver-decider-apply/verify.cjs | diff - experiments/134-receiver-decider-apply/results.json
```
