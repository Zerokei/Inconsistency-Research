# 实验 25 接续

## 当前状态

- 研究问题、文献边界、开发样本、4k/8k 预算、三种输入表示和停止规则已经预注册；
- 当前状态为 `deferred_by_user_after_design`；
- 尚未实现输入构造器，尚未生成 prompt pack，模型调用为 0；
- 数据集、GT、分类、实验 14–24 和网页均未修改；
- 五个 finding 全部参与过既有实验，只能作为 development。

## 下一步

本实验没有自动下一步。实验 26 已完成 Static-to-LLM Handoff 静态层验收；只有用户重新决定研究 source-only、structure-only、hybrid 的等预算差异时，才从 Gate 0 恢复。恢复时还需要重新确认使用 Decision API、`gpt-6-luna/high` 或其他模型，旧的 `gpt-6.1-sol/high` 设计不构成运行授权。

不得把 Gate 0 的证据覆盖称为漏洞检测率，也不得使用 GT 来选择生产输入中的具体函数或路径。
