# 实验 33：代表性授权 Detector 开发分层

## 当前决定

开发集从四案扩为“六案快速循环 + 两案阶段门槛”。这样每次修改不必重跑全部复杂关系，同时最终门槛能覆盖更多典型授权问题。

| 阶段 | 案例 | 代表问题 | ACTaint 对照 |
|---|---|---|---|
| 快速循环 | RabbitHole H-01 | `onlyMinter` 只比较、不阻断，已有授权检查未落实 | TP 控制案 |
| 快速循环 | Basin H-01 | 公开升级入口缺少调用者约束 | FN |
| 快速循环 | Ethena M-01 | 提款检查 caller/receiver，却遗漏实际份额 owner | FN |
| 快速循环 | Vader M-01 | 公开底层子步骤绕过 Router 完整流程 | FN |
| 快速循环 | BendDAO H-07 | 已记录权利主体与后续资产受益主体不一致 | FN |
| 快速循环 | MIMO H-04 | 鉴权 payload 与实际 delegatecall payload 不一致 | 此冻结基线不作断言 |
| 阶段门槛 | Olas H-02 | 两个入口对同类奖励指令执行不同的可信来源认证 | FN |
| 阶段门槛 | Wildcat H-03 | Market 只信任 Controller，但 Controller 缺少合法主体可触发的入口 | FN |

六个 ACTaint FN 用于验证增量覆盖；RabbitHole 是 ACTaint 已命中的基础控制案，避免新 Detector 只适配难例却退化常规权限检查；MIMO 保留 payload-boundary 多样性。

Holograph M-01 不删除，移动到 `conditional_framework_extension` 专项。登记源码可以证明 hook 路径遗漏 caller suffix，但完整权限绕过还需要假设项目后续实现一个同时使用 virtual hook、`onlyOwner` 和敏感效果的扩展，因此不适合作为首轮确认漏洞门槛。

TIME/ERC2771 V-1 保留在 `advanced_caller_context_integrity` 专项。它依赖运行时 `req.to.call`、self-delegatecall、ERC2771 suffix parser 和 trusted-forwarder 部署绑定的组合。

## 分阶段理由

- 六案核心覆盖：无效 guard、公开敏感入口、资产 owner 遗漏、流程子步骤绕过、持久主体/效果绑定、鉴权/执行对象边界。
- Olas 需要明确保留“普通用户能否通过桥触发回调”的环境前提，因此只在 checkpoint 运行。
- Wildcat 是 `blocked` 方向及跨文件缺失路径证明，与其余 `escape` finding 不同，也只在 checkpoint 运行。

## 选择边界

`escape` 案例必须在登记 buggy 源码中闭合：

```text
外部入口 → 已存在的授权缺陷 → 已存在的敏感效果
```

`blocked` 案例则必须在完整登记的权限持有合约和控制器表面中形成可复核的缺失路径证明。未来继承、缺席的 override 和假设性集成不能用于闭合 witness；外部状态或集成前提必须显式列出，不能冒充源码已证明的 exploitability。

## 边界

- 这是已经暴露过的 development cohort，不是 checkpoint、blind test 或 fresh holdout。
- 实验 27、30、31、32 的输入、输出、裁决和统计保持冻结。
- 当前只冻结选择与顺序，模型预算为 0；没有生成新任务、调用模型或重算历史命中率。
- 下一步先为六案核心建立 witness 和合法近邻并设计统一候选接口；通过快速循环后，再用 Olas/Wildcat 做一次 checkpoint。未经新预算授权不调用模型。

当前选择见 [development-v3.json](selection/development-v3.json)；原 [development-v1.json](selection/development-v1.json) 与 [development-v2.json](selection/development-v2.json) 作为被替代的零模型快照保留。
