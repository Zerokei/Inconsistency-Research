# Protected Object / Role Contrast 审计协议 v1

## 1. 形式化单位

对每条 GT finding `g`，审计下列关系：

```text
ObjectPolicy(g) = <O, K, T, P_bad, G_bad, P_cmp, G_cmp, Evidence>
```

- `O`：受保护的具体状态对象或确定的外部状态效果；
- `K`：mapping key、受影响主体、beneficiary、tokenId、配置槽等对象实例键；
- `T`：实际或应有的状态转换；
- `P_bad` / `G_bad`：buggy 路径的有效主体及路径约束；
- `P_cmp` / `G_cmp`：同一对象另一条路径的有效主体及约束；
- `Evidence`：登记 buggy source 的精确位置与 evidence ceiling。

## 2. 第一阶段：对象锚定

`anchor_kind` 只允许以下枚举：

- `local_storage`：登记源码中可定位的具体 storage slot、mapping、array 或结构体字段；
- `external_state_effect`：可确定目标对象与主体槽的外部状态效果，例如 ERC20 balance/allowance、NFT ownership、mint/burn；
- `authorization_decision`：根因落在来源、身份或资格判断，不能把下游任意效果偷换成一个确定变量；
- `workflow_capability`：根因是流程、调用上下文或动态执行能力，缺少单一稳定对象；
- `blocked_transition`：合法转换被阻断，buggy 执行没有实际写入该对象。

主问题“是否涉及关键变量权限”只把 `local_storage` 与 `external_state_effect` 计为 `anchored=true`。其他类型仍保留形式化结果，但不计入严格对象锚定分子。

## 3. 第二阶段：同对象对照

`comparison_kind` 只允许以下枚举：

- `strong_same_object`：部署后源码内存在另一条外部可达路径、可区分分支或被显式授权谓词约束的内部路径，作用于同一具体 `O/K` 或同一确定外部效果槽，并具有不同角色、guard 或状态条件；
- `weak_policy_only`：只能从 role declaration、其他对象的管理入口、注释、部署语义或业务含义推断预期政策；
- `none`：登记源码内没有可负责地建立的对照。

以下情况不得记为 `strong_same_object`：

- 只因两个函数名相似；
- 只因项目中存在 `owner`、`admin` 或某个 modifier；
- 比较的是不同变量或不同效果对象；
- 一条路径只写角色/白名单/配置槽，另一条漏洞路径只读取该槽并造成另一种业务效果；“受限 setter + 错误 consumer”只能证明政策线索，除非还能找到对同一业务效果的安全生效路径；
- 所谓对照只是同一变量的读取或权限消费，而没有第二条写入、删除或同类外部状态效果路径；
- 唯一“对照”只是 constructor/首次初始化写入，而没有源码角色或运行期授权谓词支持；这种生命周期差异只能算弱提示；
- 对照路径只存在于报告、fixed source、部署脚本或未登记源码；
- 需要把未知动态 payload 猜成某个具体效果；
- 两条路径的条件实际相同，只是参数符号或源码位置不同。

## 4. Detector 适用等级

- `direct`：`anchored=true` 且 `comparison_kind=strong_same_object`，并能由静态分析与有界符号执行恢复主体、guard、对象键和转换；
- `conditional`：对象可锚定，但只有弱政策提示，或强对照仍依赖部署、跨交易、动态 payload、外部协议语义；
- `route_other`：没有具体对象锚点、属于 blocked/coverage 问题，或根因必须由 workflow、temporal、provenance、deployment 等其他 Detector 表达。

`direct` 是本实验对初始 Object/Role Contrast Detector 的唯一主适用分子。

## 5. 复核程序

1. 固定 `datasets/manifest.json` registry 203 与 `misc/writing/semantic-preclassification.json`；
2. 对 173 条 stable finding identity 建立形式化种子；
3. 三个同模型 Max 子专家按 ordinal 分片，逐条核对 evaluation reference 与 buggy source；
4. 主线程复核全部 `strong_same_object`、所有复合 finding、重复投影与分歧项；
5. 输出 173/173 逐条矩阵，同时按 finding、语义去重机制、anchor kind、comparison kind 和适用等级计数；
6. 运行确定性身份、引用、哈希、枚举和计数核验。

本实验不把人工 Oracle 当作未来 Detector 输入，也不把可形式化性冒称为自动检出率。

