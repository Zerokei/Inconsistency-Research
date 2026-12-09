# 正式库 Code4rena 原审范围

`scope-specifications.json` 依据固定比赛仓库的 `scope.txt` 或 README 范围表展开 Solidity 目标。同一比赛与快照的多条正式案例合用一份输入。范围内外的判断由原审资料确定；发现位置用于评估端匹配。Git 子模块保留原提交，npm 依赖使用锁文件或提交中的准确版本。发布后的说明提交只有在核对 Solidity Git blob 后才能作为同源码版本。原审中的测试辅助与非 Solidity 文件记录在范围证据里。

每个任务的 `evidence/` 子目录保存原始范围定义、规范化路径、构建配置，以及带 SHA-256 和出处的源码清单。压缩源码归档能离线恢复 Scanner 所读的输入。缺失历史源码和导入分别记录，`index.json` 的 `complete` 表示原审 Solidity 目标范围齐备，`imports_complete` 表示已找到可锁定的导入。两者都不代表整个项目已被编译为带类型的 AST。

- Decent 的原审范围同时覆盖比赛仓库 UTB 和锁定的 Bridge 子模块。
- Axelar 的审计说明对 AxelarGateway 只列函数和修饰器级范围。其余目标可独立核验，AxelarGateway 留出并标为局部范围。
- Maple 原审说明列出多个仓库与发布版本，当前输入只覆盖原审贷款子范围。
- Tapioca 的公共比赛仓库提供范围表和六个子模块的锁定提交。GitHub 对这些历史子库的读取要求认证。Software Heritage 恢复了 YieldBox、tap-token-audit 和 tapioca-bar-audit 的 35 个原审目标，剩余 33 个目标和导入闭包未取齐。原始 Git blob 指纹、SHA-256 及限流取证均已保存。
- Superposition 的原审还包括 Rust，Scanner 输入记录两份 Solidity 目标。
- Vader 2021-04 同提交的三个测试辅助合约由测试脚本和既有范围复核确认。正式任务 `formal-c4-vader-2021-04-production-v2` 保留 20 份生产合约，前一版本的 23 份原始输入另存。两个版本均保留 `hardhat/console.sol` 缺失记录。[范围修正证据](evidence/vader-2021-04-production-v2/scope-correction.json) [前版索引](evidence/vader-2021-04/previous-index-entry.json)
- 配置与历史 pragma 冲突时，溯源文件记录采用的兼容 EVM 参数以及原值。Ethena 的源码要求 solc 0.8.19，因此 AST 构建从 Shanghai 回退到 Paris。没有唯一历史编译器配置时，按整个可恢复闭包的 pragma 选择本机可用版本。此类构建用于源码分析，不能作为历史部署字节码复现证据。

41 个输入覆盖 60 个正式案例及 982 个范围内 Solidity 文件。38 个输入的原审 Solidity 范围完整，对应 57 个正式案例。31 个完整范围的导入闭合，对应 46 个案例。独立 solc AST 预检中有 30 个完整范围的全部目标通过，对应 42 个案例。Maia 2023-05 的独立 solc 0.8.18 全闭包预检出现 WASM 内存错误，Scanner 初跑另行记录了 190 个编译单元和零条编译诊断。具体 Detector 覆盖采用 Scanner 初跑及终审记录。[独立编译预检](ast-check.json) [Scanner 实验报告](../REPORT.md)

从仓库根目录执行以下只读核验。

```sh
uv run --offline python experiments/284-scanner-audit-scope/formal-c4/verify.py
```

可加 `--compile` 验证 solc AST 覆盖。若临时源码目录已清除，用 `--restore` 从归档恢复后核验。重新取证需要精确 Git/依赖缓存，可运行 `prepare.py`。该命令会重建输入索引和证据，仅在建立新输入版本时使用。核验和重建均不会运行 Scanner 或发送模型请求。
