# 实验 42 接续

实验 42 的零模型 Gate 1 已完成并冻结，结果为失败，不进入模型阶段。

## 最终结果

- 18 个 ACTaint 严格漏报：4 个 development、14 个 frozen validation；
- development witness：4/4；
- validation witness：11/14；
- 合法近邻：9/10；
- 结构检查与双跑字节一致：18/18；
- 专案字段：0；dynamic-payload 专用字段：0；
- 模型调用：0。

失败不是由 token 排序或模型判断造成，而是 Gate 1 直接发现 IR 仍缺少三种通用源码语义：

1. `Revert Lend H-04`：结构体字段 `instructions.recipient` 没有绑定到外部调用的 `to`；
2. `Basin H-01`：`StorageSlotUpgradeable.getAddressSlot(...).value = newImplementation` 没有编码为 WRITE；
3. `Rubicon M-31`：局部函数指针经三元表达式赋值后调用，没有解析到 `_offeru` 分派边。

`Lens M-04` 的 finding witness 已通过，但合法近邻失败：登记源码闭包保留了 `whenNotPaused` 的使用，却不包含继承 modifier 的实现，因此只能记录 `implementation=null`，不能证明 guard 真正阻断执行。

## 有效入口

- 最终报告：[REPORT.md](REPORT.md)
- 最终实验清单：[manifest-v4.json](manifest-v4.json)
- 最终选择：[config/selection-v4.json](config/selection-v4.json)
- 源码冻结：[config/source-snapshot-v4.json](config/source-snapshot-v4.json)
- Gate 结果：[evaluation/gate1-result-v4.json](evaluation/gate1-result-v4.json)
- Oracle：[evaluation/oracle-v4.json](evaluation/oracle-v4.json)

revision 2 和 revision 3 的预检失败均保留：前者因 Wildcat 后补接口不在冻结事实库中中止，后者因 TraitForge H6 的重复源码别名未绑定而中止。revision 4 在 27/27 源码预检通过后执行，不掩盖这两次失败。

若继续，应新开 IR v3 或新实验，修复上述通用表示缺口，并先解决合法近邻所需源码闭包的输入契约。不得回写 v2 编码器、Oracle 或结果，也不得在 Gate 1 通过前启动模型阶段。
