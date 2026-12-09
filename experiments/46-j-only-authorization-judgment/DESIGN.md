# 设计

实验 45 的三组 J smoke 暴露了两个混杂因素：一是正式 J 尚未运行，二是旧包只保证 IR requirement 可命中，不保证调用关系对安全判断完整。实验 46 因此把研究问题收窄为 J，并在模型运行前增加独立的证据充分性门槛。

## 闭包算法

以冻结 Oracle 所匹配的 frame 为种子，构造器执行以下通用闭包，不写任何案例专用规则：

- 连接种子 frame 之间六跳以内的最短静态调用路径；
- 对每个内部种子，加入六跳以内最近的外部入口路径；
- 对种子及入口 frame，沿同合约 internal call 向前分别展开两层和一层；
- 加入所有已选 frame 的 modifier 实现；若种子本身是 modifier，则加入应用该 modifier 的外部入口；
- 加入与已选 frame 直接关联的状态声明；
- 只把已选 frame 之间的边记录为 `call_edges`，并保留 caller context、callee-visible caller 与参数 binding。

该算法只使用源码派生的 IR 图和 evaluator-side locator。模型可见包不包含 requirement claim、case id、报告标题、预期 verdict 或修复建议。

## 评分

先按输出 verdict 形成自动汇总，再由 evaluator 对 finding 做严格机制复核。单纯在同一包中报告另一个问题不算命中目标 GT；合法对照中报告漏洞计为误报。接口失败、模型弃权和严格机制不匹配分别保留，不能缩小分母。

