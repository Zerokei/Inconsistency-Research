# 实验 14：统一授权路径描述与源码恢复验证

## 结论

本实验得到两个彼此独立的结论：

1. **`authorization-path-v1` 作为表示层成立。**冻结 Schema 无需增加专案字段，即可完整表达 26/26 个 canonical GT、共 28 条原子授权命题，包括跨文件、跨合约、代理、delegatecall、可信来源、blocked 与 escape 两个方向。
2. **当前 `gpt-6-luna / high` 的单回合源码恢复方案不成立。**18 条冻结验证 GT 中严格恢复 3 条、遗漏 12 条、机械 unknown 3 条；跨边界子集恢复 3/8。它没有达到 15/18 和跨边界至少 80% 的验收线。

因此，失败的是当前 source-only recovery protocol，而不是统一描述本身。这个结果也不说明既有五类表示失效；五类仍是有用的人工语义投影，统一描述增加的是精确主体、调用帧、效果、条件与合法边界。

## 固定协议

- 数据 registry：202。
- `datasets/manifest.json` SHA-256：`4a254ccd751206e818b2992c5771aadbaa277bc6b5a65dc6a70a25cb1085bb2a`。
- 当前预分类快照 SHA-256：`b7d3a211b2b64b1a4cb6e6d3d3d16634b51b7e8d491242dfa0d0c3f73dac6b0c`。
- 验证冻结记录 SHA-256：`12661ac58f00ca1da67554d3cc34745c1c14196fe9c8234726735b0b82716170`，共绑定 198 项协议、输入、Oracle、Prompt、请求、最终 smoke 和实现文件。
- 模型：`gpt-6-luna`。
- reasoning effort：`high`。
- Prompt：`recovery-v6.md`。
- 模型输出：`authorization-path-recovery-wire-v3`；确定性展开为 `authorization-path-v1`。
- 模型可见输入：登记 buggy Solidity、`target_scope`、中性源码轮廓和确定性 name-resolved call-site index。
- 模型不可见输入：case/finding 身份、GT、报告、fixed、部署脚本、项目规范、预分类和实验 12/13 输出。
- 工具关闭、单并发、零自动语义重试。
- 冻结后的 18 条验证各运行一次，无重采样、无 retry。

协议开发期间保留了 Sol/Max、Luna/Max 及 Luna/High v3–v5 的全部历史尝试。经用户确认模型与 effort 调整后，总预算上限随历史尝试扩为 31 个 CLI 任务；实际保存 29 个模型尝试，其中最终冻结验证固定为 18 个主任务、0 个 retry。历史尝试不参与验证得分。

## 换用 High 后的速度变化

慢速根因不是 Solidity 输入本身，而是 Max reasoning、直接生成完整冗长 canonical 对象、重复引文和“输出全部候选”叠加：

- `gpt-6.1-sol / max` 的 Decent 首次 smoke 用时 1477.238 秒，输出 69,707 tokens，最终仍因 frame order 校验失败而记 unknown。
- `gpt-6-luna / max` 同一 smoke 在 388.684 秒时仍未完成，用户要求更换 effort 后中止。
- 最终 `gpt-6-luna / high` 的 18 条验证总用时 1688.464 秒，平均 93.804 秒，中位数 78.018 秒，范围 33.729–216.296 秒。
- 18 条验证合计输入 1,313,582 tokens、输出 88,433 tokens，其中 reasoning output 27,168 tokens。

High 明显解决了单回合时延和输出膨胀，但没有解决候选选择、完整调用链恢复和证据上限判断。因此不能把速度改善解释为实验目标已经达成。

## 验收结果

| 验收项 | 门槛 | 结果 | 判定 |
|---|---:|---:|---|
| Schema 表达验证集 | 18/18 | 18/18 | 通过 |
| Schema 表达全部 Oracle | 26/26 | 26/26，28 条原子命题 | 通过 |
| 源码恢复 | ≥15/18 | 3/18 | 失败 |
| 跨合约/跨文件恢复 | ≥80% | 3/8，37.5% | 失败 |
| 合法对照误报 | ≤2/12 | 0/12 | 通过 |
| 整体验收 | 全部通过 | 否 | **失败** |

验证分母固定为 18 条 canonical GT。3 条机械 unknown 不从分母中删除，也不伪装成普通 FN；计数为 3 recovered、12 missed、3 unknown。

## 逐案严格匹配矩阵

记号：`P` 为 pass，`F` 为 fail，`U` 为 unknown。五个维度依次为：

- D1：入口与必需调用帧；
- D2：地址主体与绑定；
- D3：受保护对象与具体效果；
- D4：预期/实际授权关系；
- D5：方向、前提与条件；
- EC：evidence ceiling 处理。

| Sample | Canonical GT | 状态 | D1 | D2 | D3 | D4 | D5 | EC | 严格结果 | 主要原因 |
|---|---|---:|:---:|:---:|:---:|:---:|:---:|:---:|---:|---|
| 09 | Lens M-03 | ok | F | F | F | F | F | F | Miss | 找到 FollowNFT initializer，而非 Hub→FollowNFT 的 unfollow 使用权路径 |
| 10 | Malt M-05 | unknown | U | U | U | U | U | U | Unknown | 重复证据范围未复用 evidence ID，canonicalization 失败 |
| 11 | MIMO M-06 | ok | F | F | F | F | F | F | Miss | 找到 Proxy initializer，而非 Registry/Factory 注册绕过 |
| 12 | TraitForge M17 | ok | F | F | F | F | F | F | Miss | 两个候选均未命中 global approval 的 owner/operator 绑定 |
| 13 | TraitForge M8 | unknown | U | U | U | U | U | U | Unknown | 重复证据范围未复用 evidence ID，canonicalization 失败 |
| 14 | JPEG’d M-09 | ok | F | F | P | P | P | F | Miss | 找到 constructor deposit 绕过，但漏 noContract 身份解析帧和 whitelist authority，并过度降级为项目语义 |
| 15 | Lens M-04 | ok | F | F | F | F | F | F | Miss | 找到 initializer，而非 paused unfollow 替代入口 |
| 16 | Rubicon M-31 | unknown | U | U | U | U | U | U | Unknown | 模型 frame order 不唯一递增，canonicalization 失败 |
| 17 | BendDAO H-07 | ok | F | F | P | P | P | F | Miss | 找到 lastBidder/recipient 错配，但漏 Proxy→PoolManager→delegatecall 身份链，并过度降级证据 |
| 18 | Revert Lend H-04 | ok | P | P | P | P | P | F | Miss | 路径完整，但把源码中 paired entry 已支持的 owner 指令约束降为 requires_project_semantics |
| 19 | Basin H-01 | ok | P | P | P | P | P | F | Miss | 升级路径完整，但把缺少 upgrader caller 检查降为项目语义/部署条件 |
| 20 | Stader H1 | ok | F | F | F | P | F | F | Miss | 只恢复首次 config/owner 设置，未恢复 shared implementation→fallback→delegatecall 效果 |
| 21 | Tapioca H-19 | ok | F | F | F | F | F | F | Miss | 报告 reward-token index，未命中非主链发行与 tokenId 冲突 |
| 22 | RabbitHole H-01 | ok | P | P | P | P | P | P | **Recovered** | Receipt 与 Tickets 两条原子命题均恢复，modifier 语义完整 |
| 23 | Olas H-02 | ok | F | F | F | F | F | F | Miss | 返回零候选，未恢复 AMB 与 actual messageSender 双层来源认证 |
| 24 | PoolTogether H-02 | ok | P | P | P | P | P | P | **Recovered** | 两个互补候选共同覆盖 relayer、RNG data、closeDraw 与 reserve reward |
| 25 | Holograph M-01 | ok | F | F | F | F | F | F | Miss | 返回零候选，未恢复 hook 对用户数据尾部的 owner context 伪造 |
| 26 | TIME/ERC2771 V-1 | ok | P | P | P | P | P | P | **Recovered** | 完整恢复 Forwarder→multicall→delegatecall→_msgSender→burn 主体漂移 |

RabbitHole 含两个 frozen atomic claim；两者必须同时通过，该 canonical GT 才计 recovered。PoolTogether 的一个 Oracle 原子命题被模型拆成随机数与 reserve reward 两个互补命题，联合满足严格匹配。

完整裁决及理由保存在 `evaluation/adjudication-v1.json`，机器复算结果保存在 `evaluation/results/scorecard-v1.json`。

## 跨文件/跨合约专项结果

验证集中固定 8 条跨边界 GT，至少需恢复 7 条才能达到 80%：

| Sample | 结果 | 边界表现 |
|---|---|---|
| 09 Lens M-03 | Miss | 未选择 Hub→FollowNFT 路径 |
| 10 Malt M-05 | Unknown | 输出在证据目录规范化阶段失败 |
| 11 MIMO M-06 | Miss | 未选择 Registry→Factory→Proxy 路径 |
| 15 Lens M-04 | Miss | 未选择 Hub pause 与 FollowNFT 替代入口 |
| 17 BendDAO H-07 | Miss | 识别业务错配，但漏 Proxy/dispatch/delegatecall 帧 |
| 22 RabbitHole H-01 | Recovered | modifier 与 mint effect 完整表达 |
| 24 PoolTogether H-02 | Recovered | relayer、listener、PrizePool 边界完整表达 |
| 26 TIME/ERC2771 V-1 | Recovered | Forwarder、multicall、delegatecall、context parser 完整表达 |

结果为 3/8（37.5%）。这说明统一 Schema 能承载长路径，但仅提供完整源码和 name-resolved call-site index，仍不足以让单回合模型稳定选择正确边界并逐帧恢复身份变化。

## 合法对照

12 个固定合法近邻全部未被模型当成未授权，误报为 0：

| Control | 合法场景 | FP |
|---|---|:---:|
| C01 | MIMO Registry 正常部署与登记 | 否 |
| C02 | JPEG’d 真实 EOA 或白名单合约 deposit | 否 |
| C03 | Lens 未暂停时的授权 Hub.unfollow | 否 |
| C04 | Rubicon 指定 keeper 合法 insert | 否；该样本无有效 canonical 输出 |
| C05 | BendDAO lastBidder 结算并取得抵押品 | 否 |
| C06 | Revert Lend owner 使用 executeWithPermit | 否 |
| C07 | Tapioca 主链发行、其他链只传输既有 ID | 否 |
| C08 | RabbitHole 配置 minter 正常铸造 | 否 |
| C09 | Olas 正确 AMB 与 actual sender | 否 |
| C10 | PoolTogether 配置 relayer 提交 canonical RNG data | 否 |
| C11 | Holograph 正确保留 original sender | 否 |
| C12 | ERC2771 非嵌套正常转发 burn | 否 |

0 FP 不能单独证明方案有效，因为 recall 只有 3/18；它只说明最终输出中的合法边界表达没有把这 12 个固定近邻直接误判为漏洞。

## 条件性案例

冻结 Oracle 中有四条 evidence ceiling 不是 `source_confirmable`：

| Sample | Oracle ceiling | 结果 | 说明 |
|---|---|---|---|
| 09 Lens M-03 | requires_project_semantics | Miss | 输出的是 initializer，不是目标路径 |
| 11 MIMO M-06 | requires_project_semantics | Miss | 输出的是 initializer，不是 Registry/Factory 差异 |
| 13 TraitForge M8 | requires_deployment | Unknown | canonicalization 失败，不能评估路径恢复 |
| 15 Lens M-04 | requires_project_semantics | Miss | 输出的是 initializer，不是 pause 替代路径 |

当前协议没有成功恢复任何一条冻结的条件性 GT。相反，模型在多条 `source_confirmable` GT 上过度使用 `requires_project_semantics` 或 `requires_deployment`。其中 Revert Lend 与 Basin 已通过五个路径维度，却仅因把源码可见的授权关系降级为外部语义而未计 recovered。

PoolTogether 和 ERC2771 的裁决没有机械要求模型 ceiling 字符串必须等于 Oracle 字符串：模型列出的 live drawManager、trusted forwarder、signature 等条件只限制具体实例能否达到下游效果，没有替换或否定源码已经显示的 relayer/suffix 授权关系，因此符合冻结 rubric 对 `source_confirmable` 的规则。

## Schema 与恢复协议的失败点

### Schema 表示层

`authorization-path-v1` 对 26 个 Oracle 全部通过结构校验，没有新增项目名、DeFi 业务类型或专案字段。它统一表示：

- escape 或 blocked 方向；
- caller、有效主体、authority holder、affected subject、beneficiary、callee、intermediary 等地址角色；
- 受保护对象和具体 before/after effect；
- 有序 expected/observed/shared/context 调用帧；
- 每帧 caller/callee、参数绑定、guard 和效果；
- expected/observed authorization 及准确差异；
- transaction boundary、主体演化、前提、合法边界、证据上限和缺失事实。

因此 v1 的表示充分性验收通过。

### Wire 与 canonicalization

3/18 回合已经完成模型推理，却因输出协议的机械约束变成 unknown：

- Malt：同一 `Bonding.sol:1512-1528` 范围被重复声明，而不是复用 evidence ID；
- TraitForge M8：同一 `NukeFund.sol:4478-4488` 范围被重复声明；
- Rubicon：一个 claim 的全局 frame order 不唯一递增。

这三项并非 Schema 无法表达，而是把证据去重和序号规范化责任交给模型造成的协议损失。v2 应由确定性 normalizer 去重相同 source range、重排全局 frame order，并继续对 path order、主体引用和引文精确性做硬校验。冻结 v1 结果不能回写或重跑。

### 语义恢复

剩余主要失败可分为：

- 5 条选择了同一源码中的邻近候选，而不是 canonical 路径：09、11、12、15、21；
- 5 条捕获部分或大部分授权关系，但遗漏帧、主体、对象或证据等级：14、17、18、19、20；
- 2 条有效返回零候选：23、25；
- 3 条机械 unknown：10、13、16；
- 3 条完整恢复：22、24、26。

最有信息量的失败不是零候选，而是 Revert Lend 与 Basin：模型已经找到正确路径、主体和效果，却无法稳定接受 paired function、owner 状态或明确结构检查所提供的源码级授权依据。这说明下一轮需要改进“授权依据强度判断”，而不只是增加调用图信息。

## 与五类语义表示的只读对照

五类预分类不是待击败的 Detector，本实验只比较表示信息：

| 信息 | 五类预分类 | `authorization-path-v1` |
|---|---|---|
| 人类可读业务语义 | 强；直接给出权属、治理、发行、可信来源、委托执行或 relation-only | 不要求业务类型，保持通用 |
| 保护对象 | 有自然语言描述 | 结构化 object kind、controller、before/after effect |
| 主体 | 有 rightful controller 与 effective actor | 拆分 caller、有效主体、authority holder、affected subject、beneficiary、callee、intermediary |
| 调用路径 | 通常只描述关键关系 | 有序逐帧表示文件、函数、call kind、caller/callee、参数和 guard |
| 预期/实际差异 | 自然语言 authorization basis | 两套授权关系与 exact violation 分离 |
| 合法近邻 | 不固定 | 必填 benign boundary 与区分条件 |
| 条件和证据上限 | confidence 为主 | preconditions、assumptions、uncertainties、missing evidence、evidence ceiling 分离 |
| 泛化方式 | 依赖五类及 relation-only 的语义抽象 | 依赖地址、状态转换、调用上下文和授权关系，不穷举 DeFi 功能 |

统一描述增加了路径、主体、效果和合法边界的可核查信息，但没有自动解决“从源码中恢复哪条预期关系”的难题。合理的系统结构是：以统一授权路径作为中间表示，五类语义控制对象作为可选的人类解释或候选优先级，而不是二选一。

## 后续建议

本实验不修改 GT、分类、实验 12/13 或网页，也不实现正式 Detector。下一版应另开实验或 v2，不能覆盖 v1：

1. 将 evidence range 去重和 frame renumbering 移到确定性 normalizer，避免机械 unknown。
2. 将“候选枚举”和“完整路径恢复/排序”拆成两个受限阶段，减少 initializer 等邻近高频候选挤占目标路径。
3. 为 expected authorization 建立与业务类型无关的证据强度层级：显式 modifier/require、paired path、source comment、同对象邻近入口、部署事实、纯项目语义。
4. 用静态层提供代理、delegatecall、callback 与参数绑定的候选调用帧；模型负责关系解释，不负责从海量源码中独立重建全部边界。
5. 保留合法近邻与 evidence ceiling，因为这两项确实抑制了无依据的漏洞断言；但不能用过度保守的 ceiling 替代源码中已经存在的授权证据。

## 可复核入口

- `manifest.json`：样本、预算、模型和协议历史。
- `evaluation/frozen/freeze-record.json`：验证前冻结哈希。
- `evaluation/frozen/authorization-path-v1.schema.json`：统一接口。
- `evaluation/frozen/oracles/`：26 个双遍人工 Oracle。
- `evaluation/adjudication-v1.json`：逐案人工裁决。
- `evaluation/results/scorecard-v1.json`：机器复算得分。
- `results/raw/validation-sample-*-v6/`：18 条原始验证结果、usage、错误与哈希。
- `tools/verify.py`：只读离线核验，不调用模型。

