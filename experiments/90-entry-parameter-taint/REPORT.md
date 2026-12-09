# 实验 90 · 按入口复核地址参数

在外部合约身份家族中，Task Builder 保留一个入口、一个请求及一份共享源码。每个由 Detector 指出的地址表达式只审查一次，同一地址的操作位置与证据行合并展示。表达式也可以是 msg.sender。Taint 针对每个地址回答谁决定它、涉及哪些敏感操作、检查实际约束谁。操作的授权依据或判断不同，可以在该地址的答复中分别说明。

## 冻结范围与接口

registry 204。实验 88 的全部 126 个候选入口、352 项观察按入口、来源文件和地址表达式归组。114 个入口只含 1 个待审地址，12 个含 2 个，总计 138。操作引用共享源码的原始行号；值、条件和调用参数联系作为证据，先后顺序单列为上下文。15 个地址只有顺序线索，仍保留在待审名单。冻结包包含原始源码，完整传播轨迹仍可按实验 88 的文件、地址及效果位置追溯。模型输入没有 GT、旧裁决或预期答案。

宿主按该入口的全部参数输出单一结论。任一有效回答确认可使入口报警，仍列出缺答项；全部参数有效且均排除才判入口排除。其余完整作答判待核。缺答、重复、无本参数相关位置引用均视为未完整作答。校验行号归属不能证明模型的语义判断正确。

## 056 Pickle 开发样本

两版均使用同一入口源码、Luna High、16,000 输出上限，实际各发送一次。新版完整返回 2/2 个地址的判断。模型指出来源 Jar 提供的数据参与策略选择及提款金额计算，目标 Jar 成为代币授权对象；两项均确认，汇总入口为 confirmed。模型的结论针对源码中允许的操作；这次复核没有验证具体交易的执行结果。[新版逐参数结果](pickle-score.json) · [旧版逐关系结果](../88-relation-taint/pickle-score.json)

| 指标 | 实验 88 | 实验 90 |
|---|---:|---:|
| API 请求 | 1 | 1 |
| 要求裁决的项目 | 21 | 2 |
| 输入 tokens | 4,764 | 2,886 |
| 输出 tokens（含推理） | 11,045 | 7,256 |
| 总 tokens | 15,809 | 10,142 |

其余 125 个入口只做了构建和证据位置校验。上述用量来自一个参与设计的样本，尚不能估计全库成本或家族 Precision / Recall。

## 复核

从仓库根目录运行。builder 可复算参数分组并核对冻结产物。show 打印完整请求，score 离线读取指定入口的已保存回执；run 调用模型一次，已有回执会直接复用。

```sh
uv run --offline python experiments/90-entry-parameter-taint/builder.py
uv run --offline pytest -q experiments/90-entry-parameter-taint/test_entry_review.py
uv run --offline python experiments/90-entry-parameter-taint/entry_review.py show 80907581bfb71de9a142
uv run --offline python experiments/90-entry-parameter-taint/entry_review.py score 80907581bfb71de9a142
```
