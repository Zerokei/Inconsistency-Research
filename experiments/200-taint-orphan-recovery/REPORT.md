# Taint 终审中断后的自动补跑

实验 200 已将中断自动补跑接入 ⑥-B 的常规 `taint` 命令。下次运行同一个终审请求时，若发送进程已退出，只剩 `started` 或 `dispatching`，入口会自动补跑一次。当前运行器与 199 共用按完整请求 SHA-256 分开的锁和日志。模型、终审提示词和结果校验沿用原版本。[当前入口](taint.py) · [恢复逻辑](recovery.py)

| 恢复时的观察 | 入口行为 |
|---|---|
| 原进程还持有发送锁 | 等待锁释放，再读取原进程最终留下的回执。兼容 197 的 manifest 锁和旧队列的 requests.json 锁。 |
| 同一请求已保存原始答复 | 复用答复并校验。旧运行器已写完、尚未改名的临时答复也按请求哈希核对。 |
| 发送进程退出，只留下首次发送记录 | 将上次尝试记为状态未知，在新尝试中先写入 `automatic_retry_of` 和新的请求 ID，再发送。服务端可能已执行上次请求，补发可能再次计费。 |
| 补跑也在发送途中退出 | 输出 `needs_review: true` 和 `repeated_interruption`，保留两次记录供排查。再次运行普通命令仍返回该状态。 |

已记录的读写超时及 HTTP 408/5xx 继续保留为执行状态未知。连接建立失败及可重试的限流沿用 199 的退避机制。同一请求跨重启合计最多尝试三次，自动补跑也占用这个额度。[实验 199 传输规则](../199-taint-retry/REPORT.md)

常规入口为 `uv run --offline python experiments/200-taint-orphan-recovery/taint.py taint --routed RUN_DIR ENTRY_KEY`，也支持从标准输入读取中性审阅包。将子命令换成 `request` 可只读构建请求体。恢复在执行同一请求时触发。

## 离线验证

在仓库根目录运行 `uv run --offline pytest -q experiments/199-taint-retry/test_retry.py experiments/200-taint-orphan-recovery/test_recovery.py`。新增 12 项与既有 17 项全部通过。子进程在模拟发送途中真实退出，普通 CLI 自动发起第二次尝试。连续两次退出后，多次重启均停在第二次。多个调用方同时等待原发送进程或补跑进程时，共享一次提交和同一答复。[测试](test_recovery.py) · [范围与输入哈希](manifest.json)

#50 仅用于离线核对请求字节。现行入口与 199 的请求逐字节相同，与实验 191 的旧请求哈希不同。本次模型调用 0，#50 在 191 的最后一条记录仍是 `started`，没有新的终审结论。[#50 的冻结回执](../191-business-config-transfer-corpus/taint/receipts/f9e53980b08f635ed26a8ccec5b68b2aed2775d093323ff2e92ef4ec04e3a6a6-taint.json)
