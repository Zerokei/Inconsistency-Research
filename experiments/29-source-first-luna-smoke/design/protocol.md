# 实验 29 冻结协议

## 1. GT-neutral 调度

调度器只读取实验 28 的生产任务和任务规模，不读取 finding、GT、评价、报告或分类。三个固定 lane 依次选择一个任务，并要求项目互异：

1. `enforcement_anomaly`：存在未被控制流消费的比较表达式；
2. `caller_context_boundary`：caller-context 任务且包含跨文件或跨合约边界；
3. `multi_entry_relation`：至少两个入口的 relation 任务。

每个 lane 使用固定机械特征评分；并列时优先较小渲染输入，再按 task id。选择结果生成后冻结，不按 GT 命中情况回调。

## 2. 成对输入

每个任务产生两个 arm。两者使用完全相同的源码任务和候选生成指令：

- `source_only` 不附加查询结果；
- `query_augmented` 按固定优先级查询 modifier body、entry callee、effect caller、完整 effect trace、关键 guard 极性和地址型状态 writer。

查询按完整结果计入 120 KiB 上限；超过上限的整项查询被记录为 skipped，不截断源码或 JSON。查询服务只返回登记 buggy 源码与机械观察事实。

## 3. 模型与输出

模型固定为 `gpt-6-luna / high`，工具关闭，单并发，零语义重试。输出只要求简单候选结构，不要求模型维护实验 27 的复杂 wire object。确定性 validator 检查：

- task id 与 arm 身份；
- 所有任务入口恰好被 review；
- 候选入口和 evidence handle 均来自输入；
- 候选数不超过 12；
- 不存在工具事件或缺失 usage。

任何已经开始的失败回合记为 unknown，不重采样。只有 turn 开始前的传输失败可以使用最多两个预留任务，并且请求必须逐字节一致。

## 4. 评价

模型运行前冻结严格匹配规则。一个候选命中 GT 必须同时恢复：入口、受保护对象或具体 effect、关键主体关系、授权差异假说，以及不矛盾的方向和前提。只提到 public、modifier 缺失或敏感名称不算命中。

额外候选不自动记 FP；与所选任务内冻结合法近邻冲突的 unsupported claim 单列。分别报告每个 arm 的有效输出、候选数、GT hit/miss/unknown、合法近邻负担、输入/输出/reasoning tokens 与延迟。

