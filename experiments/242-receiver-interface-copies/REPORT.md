# 实验 242 · 重复接口声明的跨合约调用边

修复前，MIMO M-06 和 Gondi M-10 的目标调用边都未被解析。修复后找回 2/2 条，按默认分流有 1/2 个入口进入终审，终审确认原 GT 0/2。全库新增 9 个静态接收入口，其中 1 个通过既有静态筛选。[冻结协议](manifest.json) · [逐案裁决](adjudications.json) · [全库配对差异](corpus.json)

## 调用边解析

调用方编译降级为语法树时，两个源码包都包含同名的接口副本。旧解析器需要在本文件或项目中唯一确定声明。这次在原有解析失败后，按接收变量声明或显式类型转换定位导入接口，核对副本的接口声明原文以及编译器给出的 selector 集合。仅在副本一致、无继承、调用可对应单一接口方法时，生成显式实现此接口的生产合约候选；同一调用点的多个可能接收实现都保留。具体部署绑定仍须另行取证。[版本化解析器](detector.cjs) · [未修改的下游规则及组包参数](build.cjs) · [重复声明与冲突对照测试](detector.test.cjs)

## 两个开发根因

| GT | 生产边 | 正常分流 | 终审对登记根因的判断 |
|---|---|---|---|
| #109 MIMO M-06 | Registry 的 factory 字段 → MIMOProxyFactory.deployFor | 地址关系通过，Decider 选择 concern，送 Taint | 模型指出直达 Factory 绕过 Registry 的已有代理检查与 current 映射写入，判 unresolved。材料未建立下游业务对该登记的依赖。另一个关于部署并转移代理所有权的效果判 excluded。 |
| #84 Gondi M-10 | MultiSourceLoan 的报价处理 → Pool.validateOffer | lender 来自本笔报价，实验 120 未找到持久组件地址或反向配置证据；止于静态地址关系筛选 | 用同一组包器单独送 Taint 作诊断。模型识别获准 caller 可能脱离贷款流程写 outstanding，判 unresolved。任务包有 onlyAcceptedCallers，缺少将贷款与清算角色一并纳入、再写入 isLoanContract 标志的登记逻辑；未确认 GT 的角色子集错误。 |

两份 Taint 回执均完成并通过任务身份、证据引用和效果格式校验，沿用实验 139/142 的提示与模型 gpt-6-luna/high，按共享预算使用 20,000 输出上限。MIMO 的正常分流和 Gondi 的诊断各消耗一份 Taint 回执，另有一份 MIMO 的真实 Decider 回执。两案事先已知，评估要求同根因 confirmed。Scanner 选定版仍为 142。[MIMO 原始回执](receipts/7e8b774552a3f8ffb2596f1ae407158db1c623036d0d210efefdf61d3ffb4a7b-taint.json) · [Gondi 原始回执](receipts/03e9efe19c5b7678ed1cd126dcf5985a68f9e1a2fc34b49c49b55266abac4c70-taint.json) · [Gondi 的角色登记](../../datasets/test_cases/gondi-m10/buggy/Pool.sol#L4253)

## 全库候选

在 registry_version 235 的 117 个案例、99 个源码包中逐包运行新旧静态规则，再与当前 registry_version 252 核对。两个清单的案例身份相同，98 个包的登记源码输入相同；对补入源码的 Phoenix 项目使用当前源码与原目标范围重新运行两版。两种清单下的结果一致。[历史全库结果](corpus.json) · [当前全库结果及清单哈希](current.json)

| 按项目去重的单位 | 修复前 | 修复后 | 新增 | 移除 |
|---|---:|---:|---:|---:|
| 原始接收入口 | 374 | 383 | 9 | 0 |
| 调用点至接收入口的边 | 715 | 731 | 16 | 0 |
| 通过静态筛选进入 Decider 的接收入口 | 87 | 88 | 1 | 0 |

新增原始入口分布为 MIMO 1、Gondi 2、Maia 2023-05 版 4、Maia 2023-09 版 2。唯一新增到 Decider 的入口是 MIMO 的 deployFor。全库比较止于静态队列；在线模型调用限于上述两案。

## 只读核验

在仓库根目录运行以下命令。第一条验证同名接口副本、多个实现、源码调用点与冲突副本对照；第二条校验冻结实例的输入、模型回执及逐案裁决；第三条复算 99 个旧版源码包；第四条核对当前数据登记的变化。

```sh
node --test experiments/242-receiver-interface-copies/detector.test.cjs
uv run --offline python experiments/242-receiver-interface-copies/score.py
uv run --offline python experiments/242-receiver-interface-copies/corpus.py --verify
node experiments/242-receiver-interface-copies/current.cjs | diff - experiments/242-receiver-interface-copies/current.json
```

开发入口为 build.cjs 的 build(project, sources)，返回全部候选及静态筛选后的中性任务包。pilot.py freeze 从源码重建两个目标包并核对已存字节；pilot.py verify 离线读取终审。实验未上线。
