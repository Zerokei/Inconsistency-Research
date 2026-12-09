# 实验 63 · 两条授权风险定义的 GT 覆盖

登记的 173 条 finding 中，107 条能用至少一条规则表达（61.85%）。沿用实验 62 的机制去重后是 93/153（60.78%）。增加第二条规则后覆盖过半，但旧规则遗漏的 76 个独立机制中，只有 16 个能由第二条解释，其中 1 个本来也满足第一条。

## 计数方法

评估单位是固定 registry 203 的 finding。主审读取实验 62 的逐案编码及登记 GT 说明，对 153 个机制逐项判读，回查涉及赋权、边界与版本分歧的登记源码，继承 20 条重复投影。R1 沿用实验 62 的具体对象锚和强对照判定，并单记本次查到的一处修正。未对每份源码从零枚举所有 writer。此次属于已知 GT 的语义适用性复核，无盲测、模型检测、误报或召回率测量。登记源码的完整文件哈希和结果见 [manifest](manifest.json)；逐项理由和冻结身份见[复核矩阵](matrix.md)。

- **R1 同对象对照**要求两条在同一实例键上写入或产生同类效果的路径，授权或阶段条件存在与 GT 相关的差别。强对照可提供风险证据，发现两条不同路径本身不能裁定漏洞。
- **R2 授权依据的越权写入**要求同一状态和实例键串起实际写入与后续有效鉴权。欠缺相应权限的主体能决定该写入；固定其他事实，受控操作的可执行主体集合因而改变。这包括指定受信地址、按对象设置代理、通过被改写的依赖解析治理者、按个人状态授予或暂停资格。只影响执行金额、收款人或一般业务阶段，不计入 R2。缺失应有写入或清除也不计入该版。
- “成立”表示登记源码及 GT 可建立这项授权关系。“部署”“语义”也可表达，但分别需要特定实例/时序/身份域条件或政策解释。两个条件同时出现时在主要证据缺口下计一次。“待证”表示读写链不完整，“部分”表示配置与鉴权确实相关、但不足以解释该 GT 的主问题。仅覆盖复合 finding 时，要求可解释一个登记的主要风险分支，矩阵标出限制。

## 并集

| 复核后的归属 | finding | 去重机制 |
|---|---:|---:|
| 仅 R1 | 50 | 46 |
| 仅 R2 | 25 | 15 |
| 二者均可 | 32 | 32 |
| 并集 | **107/173** | **93/153** |
| 并集外 | 66 | 60 |

117 个案例目录中，72 个至少有一条 finding 可表达，60 个目录的所有 finding 均可表达。多 finding 目录和同一源码的重复投影使目录级命中不能代替 finding 级覆盖。

### 与实验 62 的差额

- 原 R1 是 81/173（77/153）；按原标签，R2 能解释原来遗漏的 26/92（16/76）。其中 20 条需要部署、首次配置或跨链身份条件，1 条依赖项目语义，5 条的关系在源码中可确认。按机制去重对应 10、1、5。去重增量中有 5 个不同的 Vader 初始化机制，各自有 3 条登记投影。
- XBridge V-1 的 listToken 写入 token 级 _tokenOwner，withdrawTokens 读取它。另有 migrateData 受 onlyOwner 保护，其相同 token 键分支写入同一个映射。前一实验只记录了提款 reader。这一项应从“仅 R2”移至“两者均可”，R1 修正为 82/173（78/153）。修正后，R2 独立增加 25/91（15/75）。历史文件保持冻结。[受限 writer](../../datasets/test_cases/dc-eth-0x354cca2f55dde182d36fe34d673430e226a3cb8c-01-report/buggy/MainContractFlattened.sol#L1582)
- 上一轮特别讨论的 49 条“本地状态可锚定但无强写入对照”中，R2 能解释 25 条，1 条待证，23 条不满足。按原机制去重是 15/33。其余一条旧 R1 遗漏、现在由 R2 覆盖的是 Maia 2023-09 H-02，原锚点在跨链身份判定。
- 在修正后独立新增的 15 个机制中，4 个可直接从源码建立 R2 关系（ERCDDA、IDXM、余额导入案例、Decent Bridge），10 个需要部署或上下文条件，1 个依赖 Guardian 对持有人的保护语义。即使先剔除集体投票授权的 Vader DAO 机制，finding 并集仍为 104/173，机制并集为 92/153。

### 增量从哪里来

| 机制 | 源码关系 | 限定 |
|---|---|---|
| Decent Bridge H-01 | setRouter 写 router，onlyRouter 决定谁能 mint/burn | 单一运行期 writer 足够表达。[DcntEth](../../datasets/test_cases/decent-bridge-h1/buggy/DcntEth.sol#L2182) |
| PoolTogether Prize M-06 | 首次 setDrawManager 写入管理者，withdrawReserve/closeDraw 只接受该管理者 | 固定 4bc8a12b 版本需要零值且非原子配置的窗口。同目录另一版本限制 creator。[旧版 setter](../../datasets/test_cases/pooltogether-prize-m6/buggy/PrizePool.4bc8a12b.sol#L299) · [含 creator 的版本](../../datasets/test_cases/pooltogether-prize-m6/buggy/PrizePool.sol#L8034) |
| Lens M-08 | approve 改写单 token 的批准，后续转移承认该批准；写入端查 operator 的 Guardian | 需要确认 Guardian 保护 token 持有人对外授权的意图。[approve](../../datasets/test_cases/lens-m8/buggy/LensHandles.sol#L3087) |
| Vader Router/USDV/Vault | 三个模块各自的 init 写 VADER，DAO() 经该地址解析身份，各自的 onlyDAO 消费结果 | 依赖未初始化的正式实例。Vader Factory 直接用 POOLS 做比较；DAO 通过 VAULT 读取投票者权重与集体门槛。Pools、Utils、Vader 三个 init 的已知主效果落在资产、计算、路由或奖励，未按身份授权写入计入。[Router 身份解析](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L2879) · [DAO 权重](../../datasets/test_cases/vader-h14/buggy/Pools.sol#L334) |
| Maia 2023-09 H-02 | bridge agent 为错误解析的账户写入 router 批准，VirtualAccount.call 对同一批准进行检查 | 需要不同链上同址由不同主体控制，且受影响账户已存在。[批准写入](../../datasets/test_cases/maia-2023-09-h2/buggy/RootPort.sol#L2855) · [读取](../../datasets/test_cases/maia-2023-09-h2/buggy/RootPort.sol#L2069) |

### 仍在并集之外

66 条中，60 条不满足 R2，5 条待证，1 条只能解释伴随效果。典型边界：

- **授权依据正确，使用时判断错误。** Gro H-03 是来源谓词的逻辑连接错误。Superposition H-02 的旧批准在写入时合法，转手后遗漏清除。二者都无需发生一次未经授权的资格写入。
- **合法路径缺失。** Wildcat H-03 的 Market 只接受 Controller，但 Controller 没有提供 borrower 所需的入口，没有第二条同效果写入路径或不当赋权事件。
- **改的是业务依据。** Curves H-04 的 curves 是费用核算的数据源，DrugDealer 的 ceoAddress 是被动收款人。把“金额变零后不能领取”或“收款人变了”也算作主体权限改变，会抹去授权与资产核算之间的区分。
- **证据待补。** MinterProxy 与 LevErc20 两案都可写外部 token 的 allowance。若把标准 ERC20 的转移授权作为明示外部假设，可再解释两案，并集为 109/173（95/153）。主表要求定位有效消费关系。另三条待证为 Carrot 的重建下游、Lybra H3 的资格表消费者、MIMO H-02 的按 vaultId 设置 manager 后的业务消费端。
- **只有伴随赋权。** Yield M-07 能解释第三方取得新 Join 的 ROOT，但登记的资产接入失败来自确定性部署地址被占用；新 ROOT 无须被使用，故未计入并集。

