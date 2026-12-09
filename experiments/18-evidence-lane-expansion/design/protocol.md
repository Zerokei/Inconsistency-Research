# 实验协议

## 问题

在不加入案例、合约或函数专名规则的前提下，按授权证据义务分通道选择函数，能否以可控的数据增量减少实验 17 的必要证据漏失？

## 开发与比较

- development：实验 17 的 9 个 required-witness-gap 案例；
- regression：实验 17 中其余成功提取案例；
- infrastructure failures：原 4 个失败继续保留在总体分母，不用近似编译器替代；
- Oracle：沿用实验 17 的 325 个登记 span 及 5 个 invalid/redundant 裁决，得到 320 个有效锚点；Oracle 不进入提取器。

每次编译同时生成冻结 v2 capsule 与 v3 lane capsule。由同一份事实输出分别物化：

1. v3 lane-only：只合并 v3 capsule；
2. v3 portfolio：合并 v2 与 v3 capsule。

v2 比较直接读取实验 17 保存结果，不重新解释历史输出。

## 通用性约束

- 禁止 case ID、finding、报告、分类、Oracle、源码行号或项目专名参与候选选择；
- 所有案例使用同一配置；
- 关系通道固定为 comparison、authorization、effect、principal_boundary、cross_root；
- 函数选择只使用编译事实、控制/数据关系、合约结构和弱词法相似度；
- 任何开发调整必须统一重跑 9 案，冻结后才运行完整 91 案。

## 指标

- 有效源码锚点覆盖与完整案例数；
- 9 个 development 缺口恢复数；
- 既有完整案例回退数；
- facts 字节数；
- 单 capsule 字节数；
- 每案全部 capsule 的总字节数；
- emitted functions、guards、effects、calls、data edges、variables。

覆盖仍只表示已知 focus 后的证据保留，不表示漏洞检出。
