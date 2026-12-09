# 接续说明 v2

根据用户“先 focus，不在家族中加入太多边缘情况”的决定，实验 52 新增聚焦 v2；v1 文件和哈希保持不变。

当前 active development 只含：

- Ethena M-01；
- Lens M-08；
- TraitForge M17。

它们都满足严格形式 `P(p_observed)` 对 `P(p_expected)`，且只替换同一授权谓词的主体参数即可修复。

Malt M-05 与 Olas H-02 冻结为 checkpoint，不参与调优。identity domain、caller-context transport、effect beneficiary、checked/effected object mismatch、authority-role replacement 和完全缺失主体关系全部延后。

下一步应先为 active 3 条构建精确 Oracle 与合法近邻，再设计这一窄类的 Detector/Taint 规则。只有 active 3/3 和三条 cross-class sentinel 均通过，才能揭示 checkpoint。
