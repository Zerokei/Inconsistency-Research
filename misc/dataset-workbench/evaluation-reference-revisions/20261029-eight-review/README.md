# 剩余八条 evaluation_reference 复核

用户要求逐条判断原来的疑问是否会改变漏洞成立的结论，没有实质争议时修订参考。复核与事务日期：2026-10-29。审核身份全部为 `agent_source_review`，不是人工审核；未调用检测器或 Judge 模型，未编译或执行 PoC。

八条均未留下必须阻塞漏洞事实判断的实质争议。七条转为 `source_checked`；LAND NFT 保留 `insufficient_evidence`，原因改为**根因原始 Solidity 缺失、源码评估未就绪**，而不是把已有行为证据重新当成漏洞存疑。全库当前为 119 source_checked、0 disputed、1 insufficient_evidence；test_cases 120、excluded_cases 50、human_reviewed 0。

| 案例 | 复核依据及原疑问处理 | 最终参考 |
| --- | --- | --- |
| Carrot V-1 | 原始 token 源码明确提供任意 calldata 转发；研究者原始成功轨迹显示经该入口改写 Pool owner。Pool 未恢复原始 Solidity、历史状态未独立读取，限制下游源码完整性及历史实证，不否定 Carrot 的借权入口。修正源码实际合约名为 `token`，不把重建 Pool 升级为原始实现。 | [r2 / source_checked](dc-bsc-0xcff086ead392ccb39c49ecda8c974ad5238452ac-01-report/applied.json) |
| Decent M-02 | UTB 收费路径与 Router 公开入口可对照；[原始 issue](https://github.com/code-423n4/2024-01-decent-findings/issues/647) 标记 sponsor confirmed。没有独立收费规范不再自动构成争议；部署是否启用收费器另作限定。修正内部桥接函数签名。 | [r3 / source_checked](decent-bridge-m2/applied.json) |
| Gondi M-10 | 注册机制明确区分 loan 与 liquidator，但 `validateOffer` 只检查获准集合。原始 [issue #41](https://github.com/code-423n4/2024-04-gondi-findings/issues/41) 为 sponsor acknowledged。具体获准清算器能否主动调用属于利用条件；不能把“已有角色”解释成可以执行全部敏感操作。 | [r3 / source_checked](gondi-m10/applied.json) |
| Malt M-05 | B 调 `bondToAccount(A, amount)` 时写 `lastBlock[B]`，仓位却记给 A；A 可按自身 `lastBlock` 同区块解押。原疑问来自 caller/account 路径误读。快照及奖励影响由源码说明，精确收益未验证。[原报告裁判](https://code4rena.com/reports/2021-11-malt#m-05-_notsameblock-can-be-circumvented-in-bondtoaccount) 认可该保护可绕过。两合约是原子攻击示例，不是全部变体的必要条件。 | [r3 / source_checked](malt-m5-scope-r3/applied.json)；[本批初版 r2](malt-m5/applied.json) 保持冻结 |
| MIMO H-02 | 两个配置入口和代理映射有原始源码；[维护者确认及官方修复复核](https://code4rena.com/reports/2022-08-mimo#h-02-automation--management-can-be-set-for-not-yet-existing-vault) 共同支持未创建 vault owner 返回零的前提，并记录管理入口补充修复。依赖实现未入包不再机械阻塞；保留未来 ID 被使用、manager 白名单及费用上限条件。原修复报告部分函数名笔误未复制进参考。 | [r3 / source_checked](mimo-h2/applied.json) |
| PoolTogether M-06 | 严格绑定原 finding 指向的 `4bc8a12b` 审计快照及登记 SHA-256，setter 无调用者检查；后续含 creator 检查的文件不属于该 finding 的源码范围。[官方修复 PR #31](https://github.com/GenerationSoftware/pt-v5-prize-pool/pull/31) 进一步佐证。保留零地址初始化窗口条件。 | [r2 / source_checked](pooltogether-prize-m6/applied.json) |
| Rubicon M-31 | 源码注释、公开四参数 offer / insert 路径和[最终审计裁判](https://code4rena.com/reports/2022-05-rubicon#m-31-lack-of-access-control-for-offeruint-erc20-uint-erc20-and-insertuint-unint) 共同支持撮合绕过问题；项目方曾称其为 feature 的意见已在审计中裁定。仍要求 matchingEnabled，订单仍需资产托管，外部集成损失不作必然断言。 | [r2 / source_checked](rubicon-m31/applied.json) |
| LAND NFT V-1 | 尊重既有反编译地址/历史代码确认、正常发行与攻击交易记录及公开 PoC。任意发行行为没有实质冲突；但根因整个 Minter 只有重建文本，下游 NFT 原始源码不能替代它。未知项由 validity 改为源码映射/定位限定，状态保留原始源码评估未就绪。 | [r2 / insufficient_evidence](landnft-v1/applied.json) |

每个 run 保存当前父 manifest、父参考摘要、旧新 ID 映射、冻结 evidence、完整新 reference、integrity seal 及事务前文件。内容通过统一 `revise-evaluation-references` 入口同步到 case.json 精简索引、完整参考附件、HTML 与 manifest。更新的是当前参考；历史实验快照和分母没有变化。Malt 的最终条件措辞通过独立 r3 事务修订，没有回写 r2。

进入本批集成时 manifest 已完成布局 v2 迁移（registry 98）；最初只读基线为迁移前 97。该布局迁移不属于本批事实修订。后续记录分别保留两个基线，避免把布局变化当成其他案例事实变化。

验证结果见 [checks.json](checks.json) 与 [reader-checks.json](reader-checks.json)。reader 检查使用明确标为 synthetic 的源码包，验证准入状态及冻结快照，不是新的 ACTaint 检测或 LLM 裁决。分类、215 份登记源码和 290 份历史文件的完整性按已保存哈希检查。网页仅本地构建，没有发布。

最终检查：10 项 reader 检查通过（包括 PoolTogether 漏洞版/受保护版的独立输入对照）；9 个版本化参考事务封存验证通过；87 份网页镜像附件与 canonical 字节一致；全仓 `uv run --offline --no-cache pytest -q` 为 218 passed。数据工作台校验及本地构建通过。

构建期间另发现与本次八条参考无关的一个 case.json 被原样写回旧布局。通过迁移封存、完整 case row 和展开语义比对确认没有事实改动后，统一恢复入口恢复了精简布局；[恢复记录](../../metadata-layout-repairs/20261029T152854.768682Z-dc-bsc-0x129f4ac88b0446f9b46b176c93531e6cf4687657-01-report/applied.json) 保存了旧文件及哈希。恢复工具已允许全局 manifest 在其他案例更新后继续恢复未变案例，同时保留目标 case row、输入封存及并发哈希检查；相关回归测试包含在上述 218 项中。
