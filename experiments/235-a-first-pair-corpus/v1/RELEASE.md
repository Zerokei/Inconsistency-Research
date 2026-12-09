# 权限参照函数对 Detector V1

2026-11-26 冻结为持有人限制扩展的比较基线。静态规则取自实验 234，全库执行与评分取自 235，Task Builder 使用 210 的状态来源证据，终审使用 228 的报告价值判据及原始回执。版本单位是这一组组件与冻结数据。正式 Scanner 联合覆盖沿用既有选版。

| 环节 | 冻结内容 |
|---|---|
| 定位 A | 从可修改状态的公开入口提取按键写入，或受限跨合约调用中的持有人记录效果。全库 A 清单先落盘。 |
| 检索 B | 从独立入口提取权限证据，按本地记录单元或远端账本、主体角色与有序键对齐，排除已识别的等效约束，保留全部有向对。 |
| 终审 | 将两端的实现差异、权限不一致是否值得报告、严重程度分别判断。17 份历史请求逐份绑定原始回执。 |
| 静态基线 | registry_version 247，117 案、113 份不同输入、3,734 个入口、801 个 A、14 个有 B 的 A、17 对。当前 registry_version 249 纳入案例的源码范围已核对一致。 |
| 终审基线 | 17 份有效回执，7 个报警，4 TP、3 FP、0 Other_TP，对级 Precision 4/7。4 个可达开发根因命中 4 个，6 个目标入口命中 4 个。 |

[全库结果与 17 对清单](../REPORT.md) · [原终审](../../228-pair-reportability/REPORT.md) · [归档逐文件 SHA-256](files.sha256) · [本地冻结包](../../../misc/archives/pair-detector-v1.zip)

从仓库根目录运行以下只读核验。归档按仓库相对路径解压到空目录后，使用同一 Python 依赖环境可核验数据与回执。需要从源码重新跑静态层时，用归档里的两份 npm 锁恢复 16 和 17 的 solcjs 环境，再运行 235 的 run.py 并将输出指向新的空目录。

```sh
shasum -a 256 -c experiments/235-a-first-pair-corpus/v1/archive.sha256
shasum -a 256 -c experiments/235-a-first-pair-corpus/v1/files.sha256
uv run --offline python experiments/235-a-first-pair-corpus/compare.py
uv run --offline python experiments/228-pair-reportability/review.py verify
```
