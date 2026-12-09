# Finding 级语义直判预分类：第 B 段

本文件及同目录 `semantic-preclassification-part-b.json` 仅为研究草案，不是用户分类决定，也未回写正式 GT、历史实验或网站。判断单位为 `(case_id, finding_id)`，同案多个 finding 分别判断。`old_categories` 只记录原有 case 级上下文。

## 枚举与核验

- 以当前 `datasets/manifest.json` 中 `status == "classified"` 的 cases 原顺序，读取各 `case_json`，再依 `evaluation_reference.judge` 原数组顺序枚举。
- 全局 finding 总数：176；本段：ordinal **60–118**，连续 **59** 条，涉及 **51** 个 case。
- 起点：60，`dc-eth-0x8c069c70e265a36738753e1707a8999111f655db-01-report / V-1`。
- 终点：118，`pooltogether-prize-m6 / M-06`。
- manifest SHA-256：`ad394b1e9648922487739209e1515fb9d4cd70cb65d74b08ba9296618e8275e7`。
- `ac_categories.json` SHA-256：`c539536be488460b4491c670949c04c90bcb207beeeda8ce7b21146349dc24bd`。
- 已验证 JSON 可解析、条数恰为 59、ordinal 无缺口、每条身份与枚举结果一致、旧标签与当前分类库一致、字段完整且枚举值有效。
- 事实依据为本地 `description/case.json`、其 details 指向的 `assets/evaluation-reference.json` 中描述、限定、源码证据及必要的 `buggy/` 上下文。判断不以旧标签直接映射。

## Primary 统计

| primary | 数量 |
|---|---:|
| governance_control | 24 |
| ownership_consent | 10 |
| trusted_source | 8 |
| issuance_credential | 6 |
| delegated_execution | 6 |
| relation_only | 3 |
| outside_authorization | 2 |
| uncertain | 0 |
| 合计 | 59 |

置信度：high 46，medium 13，low 0。方向：escape 55，blocked 2，none 2，uncertain 0。置信度评价的是给定事实及其明确前提下的语义归类，不代表已经证明历史可利用窗口、损失或攻击交易。

## 全部 medium / low 判断

| ordinal / finding | 预分类 | 边界与保留条件 |
|---|---|---|
| 60 / EtherCartel V-1 | governance_control | `ceoAddress` 是项目级手续费收款配置；应由项目方设置的意图来自字段用途与收费路径，当前引用未给出独立部署规范。不是因手续费最终流向攻击者而倒推权属类。 |
| 79 / leveragedPool V-1 | delegated_execution | 任意 calldata 可在池的上下文委托到固定库，已经跨越执行流程边界。具体资产效果依赖 `phxSwapLib` 的可达逻辑与池配置，不能仅凭 wrapper 宣称必然盗取。 |
| 81 / Decent Bridge M-02 | relation_only / escape | 用户自带桥接资产与执行费，仅省去 UTB 协议费，未见五类中其他受保护对象独立逸出。此条明确标为“五类语义对象未覆盖：服务准入／收费流程控制”，不是合法路径受阻，也不是经济损失自动等于权属控制。 |
| 82 / Decent UTB M-03 | trusted_source | `receiveFromBridge` 的可信桥／适配器来源约束由回调用途及普通收费签名路径支持。未冻结具体部署期适配器地址，资产影响仍需余额、配置和下游指令条件。 |
| 83 / Ethena M-01 | governance_control | owner 已给代理有效 allowance，owner 同意本身没有缺失；被绕过的是按实际 owner 生效的主体禁入政策。没有改写治理配置，暂归治理控制的执行效力，可能暴露独立的“资格／政策约束控制”语义缺口。 |
| 84 / Gondi H-03 | trusted_source | 任意调用者可让自报贷款、tranche 与支付资产被视为真实清算输入；不是合法数据下的结算算术错误。真实记录及资产一致性约束依赖结算设计推断，转账来源是调用者自己的资产。 |
| 88 / Holograph M-01 | delegated_execution | 未附加真实 caller 的 hook 调用使用户可控尾部被当作 source owner 身份。具体敏感行为仍需已注册 hook 实现支持；不由抽象 `onlyOwner` 字样自动推导配置接管或资产盗取。 |
| 91 / JPEG'd M-09 | issuance_credential | 未白名单合约仍以真实资金入金，缺失的是参与受限存款和取得份额所需身份资格。暂按发行资格处理，明确不是虚假资产背书；这也是资格约束与五类对象之间的边界。 |
| 94 / Lens M-04 | governance_control | 只有在全局暂停应覆盖全部 unfollow 状态变化的协议约定下，NFT 替代路径才侵犯管理方的暂停效力。没有覆盖 `Paused` 存储值；与 83 一样标为“执行时暂停政策／资格约束”的潜在独立语义缺口。 |
| 95 / Lens M-08 | ownership_consent | operator 身份真实，但检查了 operator 的 Guardian，未尊重 token owner 启用保护的选择。结论保留 Guardian 应覆盖代理发起新增授权这一协议语义前提。 |
| 98 / Maia May H-01 | delegated_execution | 已登记策略仍是真实策略，但停用 token 后原委托资产范围应被收回。新增取款应停止的含义依赖治理接口及协议约定；不把偿还入口同时过严的伴随行为变成另一条根因。 |
| 103 / Maia September H-02 | trusted_source | 来源链身份在消息层验证后又在账户解析时被丢弃；另一域同址主体因此可能命中原账户。须实际存在异链同址、不同主体控制及其他桥接校验成功，不声称来源链本身被伪造。 |
| 106 / Maple H-01 | ownership_consent | `makePayment(0)` 能用现有 drawable funds 代还，只有在该未提余额及偿还时点属于借款人应控制的权益时构成越权。不能把所有公开代还或第三方自有资金代还概括为权限漏洞。 |

本段无 low confidence，也没有因分类边界而将已接受的条件性 GT 删去或改成排除样本。

## 其他关键边界

- **直接状态变化与后续管理能力分开。** 62、63、74、112 的入口同时直接写 owner 和 caller 发行余额，所以 primary 为治理控制、secondary 为发行控制。62 的 `ToOwner` 使用非零 `totalSupply`，74、112 的 `totalDistributed` 初值也为非零。余额赋值不会清空其他账户。64、65、72、76、80 等只在接管后才可调用 mint、burn、uploadBalances 或提款，因此不加下游发行／权属 secondary。
- **66 的发行与元数据配置均直接发生。** `EAI_TokenERC20()` 无 owner 接管，但能自选供应并写 caller 余额，故 primary 是发行；同一入口独立写全局名称和符号，secondary 才是治理配置。
- **伪凭证与一般来源分开。** 67 的假 restaked token、70 的假钱包入金证明、73 的假旧 staking 迁出证明，都直接制造新的提款权、份额或仓位，归发行／凭证控制。未认证外部合约是这条凭证路径的机制，没有再把同一根因重复作为 trusted_source secondary。
- **身份执行上下文优先于下游损失。** 69 的 Forwarder signer 后缀与 88 的 Holographer caller 后缀都涉及受托身份上下文。102 的 VirtualAccount 开放任意外部调用、108 的 envoy selector 检查与真实空 calldata 执行不一致，也归委托执行。burn、转账或目标 fallback 的资产效果不自动再加权属标签。
- **来源事实的影响权。** 85 的清算角色虽在接受列表内，仍不是贷款已成立输入的正确来源；87 的未登记地址不应拥有策略盈亏报告权。99 的跨链消息真实不代表用户提交的 hToken 地址确由指定工厂创建；115 的真实本地 token relayer 不证明实际远端发起者；116 的 RNG 结算应由配置 relayer 提供。这些以输入／身份来源为根，不按其下游记账、发行或储备支付结果倒推其他 primary。
- **具体对象权属并不限于钱包转出。** 86 重组 lender 债权分层、90 改他人订单条件、96 强制兑换并把 LP 仍退给原账户、111 延后已有锁仓解锁，都实际改变 rightful controller 的对象控制。100 的 Pool 存款有真实资产背书，根因是第三方支配 Router 内他人暂存资产。107 控制的是未来特定用户金库的管理安排，因此按 vault owner 的对象控制分类，不作为全局治理配置。
- **纯受阻授权路径保留 relation_only。** 93 是已获关注使用授权者无法解除关注；101 是注释明确允许的到期第三方续押被阻断。110 经二次复核改为 `outside_authorization / none`：工厂创建并把代理交给指定 owner，只少 Registry 登记；reference 没有纳入可证明具体授权门禁错误拒绝合法 owner 的 action 路径，单纯 pair function／登记不完整不足以构成授权关系问题。
- **104 为授权范围之外。** 操作者 B 自有出资、A 持有并解押自己的仓位，身份分离规避同区块防护；`diff == 0` 导致历史快照失真。没有借用他人资产控制权、伪造可发行凭证或冒充可信外部来源。故将它与同 case 105 的首次治理角色抢占明确分开。
- **初始化前提全部保留。** 61、68、89、105、109、114、117、118 只在实际业务实例尚未完成可信初始化、且存在可抢先成功调用的非原子窗口时成立。一次性保护仍有效；Holograph 标准 Genesis/Factory 路径已核实原子初始化，Astrid 实现自身已锁定。分类 high 指条件成立时管理信任根清晰，不能当成所有历史部署都曾暴露窗口。117 来源于送测扁平依赖的扩充 GT，不把它说成该轮原比赛正式 scope 的官方发现。

## 验证范围

这是说明与 JSON 草案，未变更 Python 代码、共享接口或数据集内容，因此只运行定向解析、枚举、身份、字段和计数核验，没有启动推理实验或全量历史核验。输出仅为本段 JSON 与本 notes 两个文件。
