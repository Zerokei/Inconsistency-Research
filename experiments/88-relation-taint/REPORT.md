# 实验 88 · 同一入口的逐关系 Taint 复核

实验 86 的外部合约身份家族使用了入口级裁决。这里沿用该家族的授权问题和源码包，由 Task Builder 单列地址表达式、操作位置、地址在该操作中的作用。Taint 在一次请求中逐关系作答。判决接口和入口汇总适用于其他家族，本版接入外部合约身份家族。

## 构建与裁决

registry 204，40 个有候选的项目，126 个冻结入口，共生成 352 项关系，最大入口 21 项。每个入口仍只附一份原始源码包。Task Builder 从实验 77 和 79 已冻结的观察恢复地址、效果和证据，按入口、源码、地址、效果行与作用生成稳定编号。同一命题的多个证据合并在 evidence 中。对于已选中操作中的实参，只有与本入口参数声明匹配或明确为 msg.sender 才标为直接实参。静态记录只有行号的效果沿用行级定位；同一行的多个操作仍需对照源码核实。66 项线索只表明先后顺序，prompt 要求单独核实因果。

响应保留各 relation_id 的判断、理由和文件行号。入口存在一项有效 confirmed 即报警；全部有效且均 refuted 方可排除。完整回答仍有 unresolved 时保留待核。缺项、重复或引用超出提供的源码会标为不完整；已确认的同入口关系仍可报告。未知 ID 拒绝计分。程序校验引用位置，语义归属需要模型或人工复核。

## 056 开发样本实测

Luna High 在一次请求中返回 21/21 个唯一编号，有效引用均在原包内。13 项 confirmed、1 项 refuted、7 项 unresolved。转交转换器执行的顺序关系被排除，理由是入口对白名单中的转换器有独立检查；来源 Jar 对策略提款金额的影响、目标 Jar 获得代币额度均被确认。实验 86 将这个入口整体排除。原始回执和离线汇总分别见 [模型输出](receipts/80907581bfb71de9a142.json) 和 [按编号裁决](pickle-score.json)。

13 项是模型输出的确认数，同一机制可涉及多项。第 1195 行直接实参关系的回复正确认出了 spender，但把扩展方法的接收者 IERC20 误称为调用处的第 0 个显式实参；源码中该位置实际是 _toJar。模型还将 1194 行的额度清零单独标为 confirmed，单凭清零不能证明授予了非零额度。因此本次入口级匹配不代表 13 项均为严格命中。

输入 4,764 tokens，输出 11,045 tokens（含推理 7,816）。为容纳最长入口的逐项答案，输出上限从实验 86 的 4,000 提至 16,000。056 是已参与设计的样本，同时调整了任务格式与输出预算；本实验未测其他 125 个入口的判断结果，不能据此估计总体 Precision 或 Recall。

## 复核入口

从仓库根目录运行。构建命令重算冻结索引并核对已有产物。可通过 AUTHORITY_AST_CACHE 指定已保存的编译器 AST 缓存。show 生成完整待发送请求，score 从已保存的回执重新校验和汇总，run 会对指定入口实际调用模型一次。

```sh
node experiments/88-relation-taint/build.cjs
uv run --offline pytest -q experiments/88-relation-taint/test_review.py
uv run --offline python experiments/88-relation-taint/review.py show 80907581bfb71de9a142
uv run --offline python experiments/88-relation-taint/review.py score 80907581bfb71de9a142
```
