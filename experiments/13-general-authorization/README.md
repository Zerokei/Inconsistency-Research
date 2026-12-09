# 实验 13：通用授权事实图与分阶段验证

本实验验证一种不以已知漏洞 pattern 作为静态入口的权限控制检测策略。静态层对所有登记源码抽取通用操作、guard、效果、调用帧、身份上下文与直接数据流事实；模型阶段依次完成策略恢复、关系差分假设和证据验证。

五个项目组与实验 12 相同，共 7 个案例身份、8 条 canonical GT。这些样本已参与架构设计，只能作为 development regression，不能作为盲测或泛化证据。

## 流程

1. `prepare`：从固定数据 manifest 生成只含登记 buggy 源码、范围与确定性轮廓的中性输入。
2. `facts`：零模型提取全部可解析操作、guard、效果、调用与上下文事实；不输出漏洞候选。完整事实保存到本地，模型视图仅去除同 ID、同 payload 的结构性重复，并保留所有独有事实和精确引文。
3. `policy`：Luna 对每个 operation/effect ID 给出短覆盖结论，只对确实承载授权关系的操作稀疏恢复主体、资源、显式约束、业务依据与不确定性；wrapper、callback、身份映射和跨域命名空间仍必须审查。
4. `hypothesis`：Luna 按通用关系差分提出可反驳假设，并为每个目标 operation 给出覆盖结论。
5. `validation`：当前使用 validation-v5。Luna 对每条 hypothesis 完成 scope、reachability、controllability、prestate、effect、policy、authority absence、impact 和 counterevidence 证明义务；对身份或资源关系，还检查实体是否已建立、缺失状态是否与有效关系混淆，以及这些状态在给定证据下是否可达。v5 不对特定语言结构或取值预设漏洞结论。
6. `evaluate`：GT 仅在离线评估阶段出现；额外发现不自动判为 FP。

主模型固定为 `gpt-6-luna / high`，显式上下文窗口为 872,000 tokens，工具关闭、单并发、零自动重试。每次派发前同时执行 950,000 字符和 2,800,000 UTF-8 bytes 的保守软停线检查；它们是工程保护值，不冒充精确 tokenizer 计数。经用户确认，预算最多 22 个 CLI 任务：15 个主流程任务和 7 个故障或协议修订余量。validation-v5 是当前验证提示词；validation-v4 及其已保存请求和结果仍作为历史版本保留，不能计入 v5 的验证结果。`sample-02-policy-v1-luna7` 已进入模型回合后超时且无法恢复 usage；该原始记录仍计为用量未知，仅以请求、seal 和五项原始文件哈希全部绑定的一次性豁免允许后续任务，任何新的用量缺失仍立即停机。

## 研究边界

- 第一版事实提取器使用标准库轻量结构解析，不声称等价于 solc AST、CFG、SSA 或符号执行；无法解析的继承、动态调用、代理与汇编必须显式进入 diagnostics/unresolved。
- 程序覆盖保证只对成功解析出的 operation/effect 集合成立；解析器漏项不能被解释为安全。
- 模型生成的 witness 是源码级验证，不等价于成功执行的 PoC。若没有可执行证据，结果必须保留相应限制。
- 8/8 是开发集回归目标，不得用于声称未知项目上的 100% recall。

## 入口

```sh
UV_CACHE_DIR=/private/tmp/ac13-uv-cache uv run --offline --no-cache python experiments/13-general-authorization/tools/prepare.py
UV_CACHE_DIR=/private/tmp/ac13-uv-cache uv run --offline --no-cache python experiments/13-general-authorization/tools/facts.py --sample sample-01 --output experiments/13-general-authorization/results/facts/sample-01.json
UV_CACHE_DIR=/private/tmp/ac13-uv-cache uv run --offline --no-cache pytest -q experiments/13-general-authorization/tests
UV_CACHE_DIR=/private/tmp/ac13-uv-cache uv run --offline --no-cache python experiments/13-general-authorization/tools/run.py prepare
UV_CACHE_DIR=/private/tmp/ac13-uv-cache uv run --offline --no-cache python experiments/13-general-authorization/tools/verify.py
```
