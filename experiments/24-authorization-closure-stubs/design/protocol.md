# 实验 24 协议：授权影响闭包与轻量关系候选

## 研究范围

这是 development-only 快速诊断。主项目选择当前候选量较大、关系结构不同的 Holograph、Maia、Vader 和 TraitForge；四个低成本回归案例分别保护 alias identity、P404 virtual dispatch、Ethena virtual dispatch 和 constructor lifecycle entry。

生产侧只读取实验 22 已保存的 focus-free 项目事实库、其中登记的源码及本实验通用配置。不得读取 GT、报告、分类、fixed、实验 19 known focus、实验 23 evaluator 或任何目标函数列表。GT 导航只能由独立 evaluator 读取。

## 阶段一：通用事实修复

- 精确 alias：函数规范名、函数种类及源码 span SHA-256 相同，才建立跨 compilation-unit alias；保留实例到 canonical implementation 的双向映射。
- virtual dispatch：同一 compilation unit 中，基函数源码含 `virtual`、派生同签名函数含 `override`，且派生合约继承基合约时，给非 `super` 调用增加保守 dispatch candidate。
- lifecycle entry：implemented、target-scope、external-entry 的 constructor、fallback、receive 与普通 function 统一进入入口集合。

任何规则不得包含项目名、case ID、目标函数名或漏洞模式专案分支。

## 阶段二：授权影响闭包

种子函数包括敏感效果、guard、modifier、lifecycle facts，以及被上述影响函数读取状态的 writer。敏感效果为 `state_write`、`external_call`、`low_level_call`、`delegate_call`、`contract_creation`、`asset_send`、`selfdestruct`。

在修复后的调用图上反向闭包；若影响函数读取状态，则通过 state writer/reader 关系加入 writer，并再次做调用祖先闭包，直到固定点。

入口状态：

- `relevant`：能够到达影响闭包；
- `uncertain`：未证明相关，但可达路径包含 unresolved fact 或保守 dispatch ambiguity；
- `certified_filtered`：既不在影响闭包，也没有 unresolved/dispatch ambiguity，附带 `no_authorization_influence_path` 证书。

未证明无关的入口不得删除。

## 阶段三：Relation Stub

对保留入口按 `(entry, effect kind, protected-object candidate)` 聚合轻量关系。对象、授权 profile 与 relation family 使用共享字典；stub 只保存入口、关系、主体引用、最近 sink、距离、边界摘要、不确定性和可重建 evidence handle，不保存完整调用路径。

每个 stub 可从同一项目事实库按需重建精确函数路径、调用边、guards、effects 和状态关系。Relation Stub 不包含 `expected_authorization`、漏洞结论或 GT 标记。

## 开发评价

- 基础图：四个回归 focus 是否获得 call-connected lifecycle/external root；
- 路径保留：主项目 GT roots 是否位于 relevant/uncertain 集，且存在可展开 stub；
- 过滤安全：任何 GT root 不得获得过滤证书；
- 压缩：规范入口、闭包入口、stub 数、stub payload bytes、完整展开引用与共享引用；
- 稳定性：正常与反转 shard 输入的生产语义输出逐字节一致；
- 隔离：生产产物不得含 oracle、known focus、finding、category 或 expected authorization 字段。

本阶段没有独立验证集。规则若根据这 9 案调整，只能称开发迭代；扩大样本前必须先冻结版本。

