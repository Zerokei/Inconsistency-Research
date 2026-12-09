# 实验 164 · 用测试撤回报警前，核对断言读了哪个状态

在 163 的固定队列上，给每个已有报警增加一项必要条件。两份有效复核都必须引用一个测试断言，该断言在相同接收合约上读取了原报警明确提到的状态字段，才可将该效果转为待证或排除。原待证义务仍以两次均获确认作为晋升条件。静态提取限于支持的 JS 测试语法、可识别的接收实例和 Solidity 字段或简单 getter。命名及语法的限制会漏掉有效证据。同字段断言本身也不能证明所有余额的归属。[规则](rule.py) · [断言提取](reads.cjs) · [预登记](manifest.json)

| 32 个开发入口，按根因 | 家族 TP | FP | Other_TP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|
| 162 | 9 | 2 | 3 | 1 | 81.82% | 90% |
| 164 两份裁决且断言读取相关字段 | 9 | 1 | 3 | 1 | 90% | 90% |
| 相同回执去掉读取条件 | 7 | 1 | 2 | 3 | 87.5% | 70% |

14 份新回执中 12 份有效。两个 Vader FP 转入人工待证。取消读取条件还会撤下两个家族 GT 和一个家族外真阳性。164 新增的一个 FP 源于把 UTB 正常路径收费晋升为授权缺陷，第二份答复明确将义务限定于 UTB 路由，两份都未证明独立路径受同一收费规则约束。按根因核对后没有命中 Decent M-02。7 个项目对照的报警集合无变化。[逐效果裁决](decisions.json) · [新增报警的人工归因](adjudications.json) · [消融和完整评分](results.json)

```sh
# ACORN_PATH 指向本地 acorn@8.15.0 模块目录
node experiments/164-receiver-asserted-state/reads.cjs verify
node --test experiments/164-receiver-asserted-state/reads.test.cjs
uv run --offline python experiments/164-receiver-asserted-state/trial164.py verify | diff - experiments/164-receiver-asserted-state/decisions.json
uv run --offline python experiments/164-receiver-asserted-state/score164.py | diff - experiments/164-receiver-asserted-state/results.json
```
