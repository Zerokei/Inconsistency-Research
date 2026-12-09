# 实验 43：授权 IR v3 的表达式与有限数据流恢复

实验 42 的 v2 Gate 1 冻结失败后，本实验另开 v3，以四个已暴露案例开发四项通用能力：源码实参恢复、state-rooted l-value WRITE、局部函数值有限分派，以及 modifier 依赖证据上限。四案 development 为 4/4。

随后冻结生产文件、Oracle 与 14 个未参与开发的 ACTaint 严格漏报，一次性运行 10 个合法近邻。不可变结果为：

- validation finding：13/14；
- 合法近邻：7/10；
- 双跑字节一致：14/14；
- 专案字段与 dynamic-payload 专用字段：均为 0；
- 模型调用：0。

唯一 finding 缺口是 storage 局部别名成员写入仍未归一化为 WRITE。三个合法近邻失败中，一个是真实的旧式 inline `throw` guard 缺口，另两个分别是 Oracle 等式方向和重复 frame 唯一性造成的评分问题。v3 结果保持冻结；这些通用缺口在实验 44 的 v4 中处理。

详见[最终报告](REPORT.md)与[接续说明](CONTINUE.md)。生产编码仅读取登记 buggy Solidity 与中性静态事实，不读取 fixed、报告、GT 或评估 Oracle。
