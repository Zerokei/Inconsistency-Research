# 实验 30 接续

## 当前状态

实验已完成，不存在运行中的模型任务。

- 静态闭包：v1=2/4、v2=2/4、v3=4/4；
- Luna High：4/4 回合有效，0 工具事件，0 重试；
- 严格结果：MIMO H-04 hit；BendDAO H-07、TIME/ERC2771 V-1、Holograph M-01 miss；
- 总候选 9；50,125 input、12,209 output、6,632 reasoning tokens；
- 5 项定向测试通过。

## 关键结论

Holograph 与 TIME 的决定性源码已由通用规则补齐，三条 miss 不能再归因于 evidence ceiling。当前缺口是：大闭包中比较对象没有被确定性枚举，模型会选择其他结构相似关系；BendDAO 还需要状态角色/受益主体关系，不属于纯 caller-context 运输问题。

## 后续建议

另开新实验实现原子关系任务生成器，不回写本实验：

1. producer/transport 差异 × consumer/effect；
2. authorization-read bytes × dispatch bytes；
3. recorded authority/owner/beneficiary × effect subject；
4. 保持源码为语义主体，关系包只负责提出中性比较问题；
5. 先在四个 development case 做零模型覆盖与数据量审计，再决定是否授权新的 Luna 回合。

## 离线复核

```sh
uv run --offline python experiments/30-caller-context-authorization-closure/tools/evaluate_evidence.py
uv run --offline python experiments/30-caller-context-authorization-closure/tools/evaluate_model.py
uv run --offline pytest -q experiments/30-caller-context-authorization-closure/tests
```
