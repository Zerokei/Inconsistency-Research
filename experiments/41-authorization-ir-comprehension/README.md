# 实验 41：授权中间表示与源码理解对照

## 研究问题

在相同登记源码范围、相同中性问题和相同 `gpt-6-luna / high` 配置下，一个由静态事实确定性编码的授权中间表示，是否能：

1. 比行号源码更紧凑；
2. 保留角色、状态、检查、调用参数和跨合约 caller 关系；
3. 帮助模型更准确地恢复权限相关程序事实。

本实验使用两个已暴露 development case：Curves H-04（`project-a`）与 PoolTogether Draw H-02（`project-b`）。模型输入不含 case/sample 身份、GT、报告、fixed、先前摘要或裁决。本实验不是盲测，不报告漏洞 recall 或 precision。

## 中间表示

`authorization-program-ir-v1` 从实验 22 的共享事实库和登记源码确定性构建：

- `STATE`：持久状态、类型、声明与紧邻 NatSpec；
- `FRAME`：函数/修饰器、可见性、参数、返回值与修饰器实现引用；
- `CHECK`：条件和静态分析能够证明的停止语义；
- `CALL`：调用种类、目标、参数绑定、动态解析状态与 callee 所见 caller；
- `WRITE/EFFECT`：持久写入与外部效果；
- `UNRESOLVED`：需要部署、运行时或人工证据的边界。

渲染时，同一源码位置只出现一次；逐次 READ、普通 SSA BIND、重复 external-call effect 和普通 return effect 被压缩。精确设计、编码步骤与 v1 失真点见 [DESIGN.md](DESIGN.md)。

## 冻结协议

- 两案各运行一次 source 与 IR，共 4 个独立回合；
- 固定 `gpt-6-luna / high`，872k context，工具关闭，单并发，零语义重试；
- 运行顺序为 A/source、B/IR、A/IR、B/source；
- 五个问题固定为角色状态、入口效果、检查范围、跨帧关系和不确定性；
- Oracle 在模型运行前冻结，每案 10 条事实、3 条禁止断言及必需源码区间；
- 每个事实由两位独立复核者初判，再按统一严格口径协调；引用本身不能补足模型没有陈述的语义。

## 结果

| 项目 | Source bytes | IR bytes | Source input tokens | IR input tokens | Source facts | IR facts |
|---|---:|---:|---:|---:|---:|---:|
| Curves | 90,806 | 83,398 | 32,288 | 29,584 | 5/10 | 5/10 |
| PoolTogether | 550,781 | 516,814 | 185,892 | 171,553 | 5/10 | 3/10 |
| 合计 | 641,587 | 600,212 | 218,180 | 201,137 | 10/20 | 8/20 |

IR 使总输入 token 减少 7.81%，但冻结事实得分下降 2 分；四个回合均成功，0 工具事件、0 重试、0 frozen forbidden claim。IR 的 3 条额外事实错误可追溯到表示层失真，而不是上下文超限。

结论不是“结构化表示无效”，而是 v1 尚不能替代源码。它已证明紧凑结构载体可行，也保留了 `RngRelayAuction -> PrizePool` 的 caller 转换与真假 owner modifier 对照；但在进入 Detector 前，必须先修复 guard 阻断语义、低级调用 caller 语义与授权相关 return payload 的保留规则。完整裁决见 [REPORT.md](REPORT.md)。

## 核验

以下命令不调用模型：

```sh
uv run --offline pytest -q experiments/41-authorization-ir-comprehension/tests
uv run --offline python experiments/41-authorization-ir-comprehension/tools/evaluate.py
```

历史输入、请求、响应、用量和裁决均由哈希绑定；已有模型结果后不得重建或覆盖 v1 输入。
