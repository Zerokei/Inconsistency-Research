# 实验 22 协议：项目级共享事实库与按需授权路径扩图

## 研究问题

实验 20 已冻结候选入口与顺序；实验 21 证明候选局部 capsule 不能当作封闭世界。本实验只研究下一项工程问题：

> 在不改变候选顺序、不读取 GT 或预期授权的条件下，能否先构建一次项目级共享静态事实，再从候选入口按真实程序关系逐步恢复足以审查授权路径的局部视图？

生产层输出入口 caller、地址主体候选、protected-object candidates、guard、effect、调用帧、caller-context、参数绑定、数据流、状态读写关系、unresolved、continuation 与精确源码引用。它不恢复 expected authorization，不比较实际与预期关系，不判断漏洞，也不测 Detector precision/recall。

## 冻结生产输入

- `datasets/manifest.json` registry 203；只使用其中 117 个 `classified` 案例登记的 buggy Solidity 与 `target_scope`；
- 实验 20 的 `neutral-plan-index-v1.json` 与 `candidate-lanes-v3/run-index.json`；候选 Top-10 顺序保持不变；
- 编译器、source tree、plan 与源码哈希逐项校验；
- 生产实现禁止读取 GT、finding 报告、fixed、分类、已知 focus、实验 21 的验证答案或评估锚点；
- GT 与 known focus 只由独立 evaluator 读取。

当前 117 个纳入案例均已参加实验 20/21。因此 development 26 案和 `context_neutral_validation` 82 案都属于已暴露回归集，9 个 context-conditioned 案例只作补充。当前 registry 没有真正未暴露的新项目，不能宣称盲测或 90% holdout 已通过。

## 项目级共享事实库

每个 neutral plan 只编译、分析一次，然后保存完整项目事实：

- 完整函数索引与逐函数事实分片；
- 变量分片；
- reverse-call 索引；
- state reader/writer 关系；
- guard、effect、call edge、argument binding、data edge、lifecycle 与 unresolved；
- source、compiler、plan、extractor 与每个分片的 SHA-256。

逐函数分片使查询可以精确加载目标函数及其关系；变量与状态关系使用稳定小桶。事实库没有 candidate focus，也不做 candidate capsule 投影。

## 按需扩图

查询从冻结候选的准确 `function_ref` 开始，以确定性的优先队列展开：

1. modifier、internal、library 等 caller-preserving 边成本最低；
2. delegate、external、low-level、send/transfer/create 等边界随后展开，caller-context 变化提高优先级；
3. 对已选函数读取的状态补充 writer，对写入状态补充 reader；
4. 参数绑定、guard、effect、call destination 与状态变量作为数据流闭包种子；
5. 预算耗尽时保存完整 continuation frontier，不把当前视图冒充封闭世界。

该机制没有固定 BFS 深度。`max_functions`、call/data/variable 上限和状态邻居上限只控制单次载荷；continuation 可在同一事实库上继续。静态帧表示 may-reach over-approximation，不冒充唯一运行时 trace。

## 开发、冻结与评估

先在 26 个 development 案例上开发和调参。开发结果通过结构核验、typed obligations、数据量和双跑稳定性后，冻结 retrieval config、Schema、store extractor、query、runner、evaluator 及其哈希；随后一次性运行 82 案旧验证回归，不根据结果回调 v1。

评估侧沿用实验 21 的 typed obligation 定义：从 GT-linked 正确入口向前可达，并与 required source anchor 相交的 function/guard/effect/call/data/lifecycle/unresolved/variable 类型必须进入匹配候选视图。只用于 sibling policy 或合法近邻、且不在该入口可达闭包内的锚点不是第二层义务。

## 验收门槛

- 旧回归集 Top-10 已命中路径的 typed obligation 覆盖至少 95%；
- 跨文件、跨合约或 caller-context 变化子集至少 90%；
- entry caller、源码/图引用闭合、development 双跑字节稳定性均为 100%；
- 单候选按需输出相对完整项目事实库的字节比中位数不超过 15%；
- 实验 20 的 11 个 Top-10 外案例继续记为排序缺口，不由本层回调排序；
- 真正新项目级 holdout 的路径事实覆盖目标为至少 90%。当前无可用 holdout，因此该项必须记为 `unavailable`，不能以旧集替代。

typed fact coverage 只表示静态证据进入结构化载荷，不表示系统理解预期授权或检出了漏洞。
