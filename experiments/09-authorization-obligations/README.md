# 授权证明义务：独立研究

本目录独立于用户原漏洞分类。B1–B7 为可迭代研究定义，研究判断不回写网站、冻结数据或历史实验。

当前六小时运行因额度耗尽未完成验证。主集已资格核验为43个项目名称、40项目族、45目标、22真实配对与23仅buggy案例；开发10族，验证30族。

- [本轮报告](runs/20261022T143552Z-paired-pilot/REPORT.md)：实际结果、限制、六个研究问题和未完成项。
- [接续说明](CONTINUE.md)：有效版本、完整性核验与后续边界。
- [案例/真实版本清单](runs/20261022T143552Z-paired-pilot/evaluation/study-registry.draft.v3.json)：配对证据、规则和输入来源。
- [最终冻结](runs/20261022T143552Z-paired-pilot/protocol/final-model.freeze.v1.json)：在验证输出开放前固定模型、输入与评分。
- [开发主集结果](runs/20261022T143552Z-paired-pilot/results/development-primary.metrics.v2.json)：两组已知目标各10/12，配对各4/6，修复目标误报各0/6，未知保留。
- [验证中断记录](runs/20261022T143552Z-paired-pilot/results/validation-closeout.v1.json)：94次尝试，10成功、84额度失败；没有同一输入两组均完成，不能作效果比较。
- [原文件保护核验](runs/20261022T143552Z-paired-pilot/results/protected-files.closeout.v1.json)：捕获的2690个原文件全部未变。

验证19个候选全部待决；自动记账中的0检出是未裁决下界，不是实测0%召回。不能由开发结果代替验证结论，也不能把修复目标误报比例当全项目FPR。

定义仍见 [model-v1.md](docs/model-v1.md)，原始参考快照仍见 reference/。运行内保存所有输入、请求、原始事件/输出、评审及失败；大型下载仓库未纳入Git，完整中性输入和来源清单已保存。副集、旧Pool探索和环境探针单独标记。

所有Python使用 `uv run`。只读核验命令及补跑不能覆盖旧结果的约束见接续说明。
