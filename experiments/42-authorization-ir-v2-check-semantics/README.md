# 实验 42：授权 CHECK 语义 IR v2

## 研究问题

在不依赖 dynamic payload、arbitrary call、selector 拼接或 caller 尾缀传播的前提下，`authorization-program-ir-v2` 能否忠实表达权限检查是否真正阻断执行，以及检查约束的主体是否与敏感效果的主体一致？

本实验接续实验 41，但不修改其冻结输入、输出和裁决。实验 41 使用的 Curves H-04 与 PoolTogether Draw H-02 不再作为 v2 的验证 GT。最终可执行 revision 4 使用 18 个 ACTaint 冻结基线 FN，并固定为 4 个开发 finding、14 个验证 finding 和 10 个合法近邻。

当前状态：Gate 1 已完成但未通过。development 为 4/4，frozen validation 为 11/14，合法近邻为 9/10，结构与双跑稳定性均为 18/18，模型调用为 0。详细结果见 [REPORT.md](REPORT.md)。

## 扩展验证集

| 层次 | 数量 | 案例 | 用途 |
|---|---:|---|---|
| 主开发集 | 4 | Curves H-05、Lybra H3、Ethena M-01、Vader M-01 | 迭代 CHECK、主体绑定及公开子步骤表示 |
| 冻结验证集 | 14 | Axelar M-06、空签名 V-1、JPEG’d M-09、MIMO H-02、Lens M-08、Olas H-02、Revert Lend H-04、Basin H-01、Rubicon M-31、Lens M-04、Decent Bridge M-02、TraitForge M17、Tapioca H-19、Behodler M-13 | 规则冻结后的一次迁移验证 |
| 合法近邻 | 10 | 分布于 Curves、Ethena、Axelar、MIMO、Olas、Revert、Rubicon、Decent、Lens | 验证真实 guard、合法 caller 与正常流程不会被弱化或误报 |

18 个 finding 在 ACTaint 冻结结果中均为 0 TP / 1 FN，且根因均不要求解释任意动态调用载荷。冻结验证集不能反向影响字段、枚举或编码规则；如果某案要求增加专案字段，v2 判定失败。全部案例都是历史已暴露样本，不声称 blind holdout。

覆盖的机制包括：检查结果未落实、提前放行与空集合、默认零值、运行时身份误判、caller/owner/receiver 主体错配、真实消息源认证、公开子步骤与替代入口、跨合约收费流程、执行链限制及跨交易配置主体约束。

revision 2 因 Wildcat 后补接口未进入旧事实库而在评分前中止；revision 3 又在执行前发现 TraitForge H6 的重复源码别名未绑定。两次失败均保留，未缩小分母后伪装成通过。revision 4 用 Lens M-04 和 Decent Bridge M-02 替换这两个输入不兼容 checkpoint，27/27 源码绑定预检通过后才运行；语义编码器和 Schema 仍保持 development freeze 的原哈希。

## 暂缓范围

- PoolTogether Draw H-02 暂缓。其根因是 `rngComplete` 缺少 relayer 认证，但恢复预期授权需要重建 `encodeCalldata -> RngAuctionRelayerDirect.relay -> rngComplete` 的跨组件正常路径。
- MIMO H-04、Holograph M-01、TIME/ERC2771、任意 target/calldata 执行器及 selector/length 错位等 dynamic-payload/caller-transport 案例不进入本轮验收。
- 暂缓只表示不阻塞 CHECK v2，不表示这些 GT 被删除或系统已经覆盖。

## v2 必须表达的事实

1. `require`、`assert`、显式 `revert` 与 `if (condition) revert` 的失败边、成功 continuation 和条件方向；
2. 裸布尔表达式不会阻断执行；
3. modifier 中 `_` 是否在所有未回滚路径上可达，以及检查是否支配受保护效果；
4. 内部或外部授权函数的返回值是否被 `require`、分支或赋值消费；
5. 检查中的 caller、receiver、owner、参数主体与最终写入、burn、transfer 等效果主体的绑定；
6. 真实安全近邻与漏洞路径必须能同时表达，不能仅凭 modifier 名称推断权限有效。

## 分阶段门槛

### Gate 0：输入与基线冻结

- 只读取 registry 203 登记的 buggy Solidity；
- 绑定 18 案、27 个登记源码文件的 SHA-256 与 ACTaint 冻结裁决；
- GT、报告、fixed、先前裁决和 case/sample 身份不进入待测模型输入。

### Gate 1：source-to-IR witness

不调用模型。先只在 Curves、Lybra、Ethena、Vader 四案开发；必需 CHECK、continuation、return-consumption、主体、效果与跨入口事实必须全部由源码逐项映射到 IR。`onlyTokenSubject` 必须被证明为真实阻断，不能再输出 `stop=inspect`。

字段与编码规则冻结后，对 14 个 validation finding 只运行一次迁移审计。验收要求 4/4 开发 witness、14/14 验证 witness、10/10 合法近邻、18/18 双跑字节一致，且专案字段和 dynamic-payload 专用字段均为 0。

### Gate 2：模型理解对照

只有 Gate 1 通过后才另行冻结 Prompt、Oracle、模型与预算。模型评价必须继续区分表示正确性与漏洞检出率。当前阶段模型预算为 0。

Gate 1 实际失败，因此 Gate 2 未启动。三个 validation 缺口是 Revert Lend 的结构体接收人绑定、Basin 的实现槽 WRITE、Rubicon 的局部函数指针分派；Lens M-04 合法近邻还暴露登记源码缺少继承 modifier 实现的问题。

## 研究边界

- 本实验首先验证表示保真度，不直接声称 Detector recall 或 precision；
- ACTaint FN 只用于选择有增量价值的开发案例，不进入模型输入；
- 实验 41 的四个模型回合及其 8/20、10/20 结果保持冻结，不因换样重算。

最终选择增量见 [config/selection-v4.json](config/selection-v4.json)，源码快照见 [config/source-snapshot-v4.json](config/source-snapshot-v4.json)，最终实验清单见 [manifest-v4.json](manifest-v4.json)。revision 1–3 的选择、清单、失败和部分产物均保留为历史，不回写。接续入口见 [CONTINUE.md](CONTINUE.md)。
