# 实验 43 接续

`authorization-program-ir-v3` 已完成并冻结，不能再回写。

## 最终结果

- 四个已暴露 development regression：4/4；
- 14 个冻结 ACTaint 严格漏报 validation：13/14；
- 10 个合法近邻：7/10；
- validation 14/14 双跑字节一致；
- 生产 Schema 中 0 专案字段、0 dynamic-payload 专用字段；
- 模型调用 0。

未通过项已经分流：BendDAO 的 storage 局部别名成员写入和 Wallet 的旧式 inline `throw` 是生产表示缺口；TraitForge 的等式方向与 Maia 的重复等价 frame 是评分器问题。后继修复、18/18 回归和新 14 案独立验证均位于[实验 44](../44-authorization-ir-v4-storage-alias-guards/README.md)。

有效入口：

- [最终报告](REPORT.md)
- [validation 冻结](config/validation-freeze-v3.json)
- [validation 结果](evaluation/validation-result-v1.json)
- [validation 输入索引](results/validation-input-index-v1.json)

继续研究时直接从实验 44 接续；不要修改本实验的编码器、Oracle、请求集合或结果。
