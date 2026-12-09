# 实验 56：Role–Capability–Effect Alignment

实验 56 接续实验 55，但不修改其 Claim、Prompt、请求、响应或评估。它验证一个更明确的 Taint 判断接口：不仅比较两个地址表达式，还要求模型分别恢复执行者、授权持有者、受影响主体、受益人、可信来源及其 delegation/provenance，再判断这些角色是否与敏感效果一致。

```text
实验 55 冻结原子 Claim
  + target execution path
  + policy witness path
  + role/capability/delegation/provenance hypotheses
  + protected effect closure
  -> gpt-6-luna / high
  -> authorization alignment + activation status
```

## 实验边界

- 复用实验 55 的五个目标和五个合法近邻，均为已知 development 样本；
- 目标关系仍由隔离 Oracle 选中，不测自动 Detector recall；
- 角色包是 Oracle-assisted 的中性候选政策表达，不包含案例名、finding、target/control 标签、期望方向或最终结论；
- `authorization_status` 与 `activation_status` 分开，部署条件不能抹去已经由源码确认的授权错位；
- RA-0 先检查十条角色包是否完整且不含专案 Schema 字段；RA-0 通过后才运行 RA-1；
- 不修改 GT、分类、数据集、实验 55 或网页。

## 冻结门槛

- RA-0：10/10 role packet 完整，10/10 source refs 有效，0 标签泄漏；
- RA-1：目标授权错位与方向 5/5，合法近邻排除 5/5，误报 0，task consistency 10/10；
- 每任务一个 Luna High 回合，单并发，零语义重试。

## 完成结果

RA-0 为 10/10；RA-1 冻结 Gate 失败。目标授权状态与精确方向为 3/5，授权状态本身为 4/5；五条合法近邻全部 `refuted / none`，0 误报，10/10 保持同一任务关系，activation status 为 9/10。Lens 的严格失败是 `mixed` 包含 Oracle 的 `escape`。Malt 的冻结结果为 `conditional / unknown`；后续用户复核确认它需要跨入口时间不变量，已从未来 Principal/Binding Detector 范围移出，历史 Gate 不回写。详见 [REPORT.md](REPORT.md)。
