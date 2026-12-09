# 开发合并完整性审计

最终审计结果为 `development-final.integrity-audit.final-v2.v3.json`。它针对 development 合并 v2 和 primary v2；40 个冻结请求全部通过源码/请求/输出 hash、完整 schema、工具隔离设置与 event、单次 fresh session、无自动重试、完成状态检查。读取 raw 的边界是 development freeze 的明确 ID 白名单，未枚举或访问验证输出，也未执行检测或新增候选裁决。

完整集合的 81 个 candidate、40 个 request×case 与 raw/计划一一对应，无重复或缺行；完整 metrics 的五张核心表均与冻结 aggregate_v2 内存重算结果一致。主集严格按预先冻结 cohort 过滤为 12 个 target、10 个 family、18 个 input、36 个 request、72 个 candidate。Superposition 的四个调用和九个 candidate 全部排除在主集之外。未因未知、失败或裁决结果删除原计划单位；主集 metrics 的五张核心表亦全部复算相等。

20 个唯一 input 对应 20 个 source root，primary 18、secondary 2。全候选裁决为 T67/F2/U12；primary T61/F2/U9。所有审查均由 assistant 完成，不是人类复核。隔离结论针对保存的命令、事件与产物，不能证明服务内部不可观察行为。

历史审计产物均保留。`premerge.v1` 的失败来自审计器一度把三类已知启动 warning 当作工具事件；修订将 warning 明确列出，未知 error 仍判失败。`final-v2.v1` 与 `final-v2.v2` 一度因审计器循环变量覆盖版本参数而查找错误的 metrics 文件名，故仅完成完整集合覆盖检查；该错误已修正，`final-v2.v3` 才是完成完整/primary 两份 metrics 对照的最终审计。这些是审计器问题，不代表模型运行失败或合并数据变化。
