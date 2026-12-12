# 实验索引

[当前工具与 Scanner 各 Detector 成绩](RESULTS.md)按 registry_version 412 清单修订 2 的 123 个操作级越权根因汇总。[实验 306](306-scanner-retire-b1/REPORT.md)保存移出 B1 后的逐项结果和复算依据。

[Scanner 0.3.7 完整项目复测](303-scanner-037-full-rescan/REPORT.md)使用实验 301 冻结的 154 个正式根因，另报新窗待复核区。正式库为 113 个 TP、136 个已裁独立 FP，逐项表见[实验 303](303-scanner-037-full-rescan/ROOTS.md)。

每个编号目录保存一项研究的实现、输入、输出、评估及说明。共用代码放在 [_shared/](_shared/README.md)。原始语料与样本复核证据见 [datasets/](../datasets/README.md)。

| 编号 | 研究内容 | 保存状态 |
|---|---|---|
| [01](01-baseline/README.md) | 多模型访问控制检测基线 | 已保存；统计、漏报/误报分析及原始设计集中在本实验 |
| [02](02-astra-medium-pilot/README.md) | Astra Medium 试验 | 已保存；包括终态拒绝 |
| [03](03-astra-high-pilot/README.md) | Astra High 试验 | 已保存 |
| [04](04-astra-ultra-pilot/README.md) | Astra Ultra 及三种 effort 比较 | 已保存 |
| [05](05-source-rule-recovery/README.md) | 完整源码授权规则恢复 | 已保存；Ethena 前期规则探索位于 provenance/ |
| [06](06-graph-authorization/README.md) | 完整语义图推理 | 已保存；原始 Ethena 图与构建证据位于 provenance/ |
| [07](07-compact-graph/README.md) | 完整图的可逆精简编码 | 已保存 |
| [08](08-benddao-graph/README.md) | BendDAO AST、建图与独立检测 | 已保存 |
| [09](09-authorization-obligations/runs/20261023T021245Z-adjudication-closeout/README.md) | 授权证明义务与通用基线比较 | 已完成现有 Astra 输出的补充裁决；两个父运行的中断/停止记录保留 |
| [10](10-actaint-baseline/README.md) | ACTaint 权限漏洞检测基线 | 单 case Luna High + Codex harness 实跑完成，根因匹配；累计 3 个 CLI 任务，10 项定向检查通过 |
| [11](11-actaint-buggy-batch/README.md) | ACTaint 全量测试案例检测 | 检测 120 案/173 入口均完成；120 案均已执行 Judge；60 案人工队列已交付准备（121 条可能 TP、5 案结论分歧、23 案引文差异、9 案归因/证据问题，重叠）；模型已结束，见实验 CONTINUE |
| [12](12-relational-authorization/README.md) | 关系型授权检测器 v10 与 Quick-5 开发回归 | v10 已冻结；五组已知开发样本，不作为盲测或泛化证据 |
| [13](13-general-authorization/README.md) | 通用授权事实图、语义策略恢复与分阶段验证 | 正在开发；静态层只抽取通用事实，Quick-5 用于已知开发回归 |
| [14](14-authorization-path-representation/README.md) | 统一授权路径表示与源码恢复验证 | 已完成；Schema 表达 26/26，通过；Luna High 严格恢复 3/18、跨边界 3/8，整体验收失败 |
| [15](15-authorization-path-representation-v2/README.md) | 第二层控制路径事实原型 | 已实现；13/13 提取、98/98 事实锚点及双跑 13/13 字节稳定性通过，0 模型调用 |
| [16](16-gt-evidence-sufficiency-audit/README.md) | GT 证据充分性审计与定向优化 | 已完成；26/26 案例、99/99 锚点证据完整，但 validation 参与缺口修补，不是泛化率 |
| [17](17-generic-expansion-validation/README.md) | 通用扩张规则的全余集验证 | 已完成；无专案分支审计通过，91 条完整余集 87 条提取、复核后 78/91 证据完整；PoolTogether H-02 后完成上下文修复已另存，历史指标保持冻结 |
| [18](18-evidence-lane-expansion/README.md) | 授权证据分通道扩张与数据量权衡 | 已完成；lane-only 302/320、86/91，约 12% 中位 capsule 增量；portfolio 303/320、87/91但累计数据约翻倍 |
| [19](19-lane-only-unified-replay/README.md) | lane-only 117 案统一静态回放 | 已完成；117/117 提取，418/419 锚点、116/117 案例完整；唯一缺口为 ALP Router 效果锚点 |
| [20](20-automatic-candidate-generation/README.md) | 无 GT focus 的自动授权候选生成 | 已完成；82 案主验证 Top-1/5/10 为 32/55/71，117 案候选全集 117/117，1,143 个候选 lane 全部物化 |
| [21](21-on-demand-path-facts/README.md) | 候选路径事实恢复与按需补图 | 已完成；117/117、3,429/3,429 结构通过，82 案 Top-10 已命中路径事实 806/943（85.47%），低于冻结 90% 主门槛 |
| [22](22-shared-fact-store/README.md) | 项目级共享事实库与按需授权路径扩图 | 已完成但冻结主验收失败；117/117 事实库、1,143/1,143 首屏视图，主评分 819/943（86.85%）；事后 recovered-root 敏感性为 699/720（97.08%），无 fresh holdout |
| [23](23-static-screening-feasibility/REPORT.md) | 静态授权候选筛选的架构可行性审计 | 已完成；117/117 运行，v1 入口路径可表示 113/117；已映射 179/179 roots、1,374/1,374 obligations、64/64 跨边界路径完整。支持事实索引与保留尾部的排序，拒绝 v1 不可逆硬过滤；无 fresh holdout |
| [24](24-authorization-closure-stubs/REPORT.md) | 授权影响闭包与轻量关系候选 | 已完成小样本开发诊断；9/9 案、10/10 focus、19/19 roots 保留且可展开，0 根误过滤；v2 相对同组实验 23 表示字节减少 17.5%，无 fresh holdout |
| [25](25-ai-input-representation-budget/README.md) | AI 漏洞挖掘输入表示与数据预算 | 设计已冻结并按用户决定延后；未构造 Gate 0 输入、未调用模型，不因实验 26 通过而自动恢复 |
| [26](26-static-to-llm-handoff/REPORT.md) | Static-to-LLM Handoff 静态层交付验收 | 已完成；117/117、6,704 个完整入口、195/195 root trace、1,374/1,374 obligations、1,065/1,065 跨边界 obligations，0 模型调用 |
| [27](27-semantic-authorization-detector/REPORT-v2.md) | Portfolio 三接口与 Semantic Direct Detector micro-development | v2 已完成 6 项目冻结运行；2 hit / 1 miss / 7 unknown，5 条 canonical 候选中 4 条 validation-ready，checkpoint gate 失败 |
| [28](28-source-first-authorization-tasks/REPORT.md) | 源码优先的授权任务编排与程序化求证接口 | 已完成零模型证据验收；6 项目、214 任务、113/113 入口、10/10 已暴露 GT 证据完整、601/601 源码范围有效；不等同 Detector recall |
| [29](29-source-first-luna-smoke/REPORT.md) | 源码任务的 Luna 成对测试 | 已完成 6/6 回合；源码与查询增强均为 2 hit + 1 evidence-limited unknown，查询增强 input tokens 2.08× 且无命中增益；另纠正 Holograph 证据闭包与 oracle 方向 |
| [30](30-caller-context-authorization-closure/REPORT.md) | Caller-context 授权闭包与关系级证据验证 | 已完成；静态关系证据 v1/v2=2/4、v3=4/4；4 个 Luna High 回合有效但严格仅 1/4 hit，瓶颈转为原子关系聚焦与 consumer/状态角色枚举 |
| [31](31-atomic-authorization-relations/REPORT.md) | 原子授权关系任务拆分与数据量审计 | 已完成零模型开发；失败基线 180 atoms/47 packets，关系域 v2 为 28 atoms/10 packets，四条已暴露关系单 atom/packet 均 4/4；尚未运行 Luna |
| [32](32-atomic-relation-luna-validation/REPORT.md) | 原子关系 packet 的 Luna High 检出验证 | 已完成；10/10 packet、28/28 atom、0 failure，严格命中从实验 30 的 1/4 升至 2/4，但 input tokens 为 1.664×；需修复端到端 identity/effect 与动态 hook 关系边界 |
| [33](33-representative-authorization-development/README.md) | 代表性授权 Detector 开发分层 | v3 已冻结“6+2”零模型开发集：六案快速循环、Olas/Wildcat 两案 checkpoint；含 6 个 ACTaint FN、1 个 TP 控制案及 1 个不据绑定基线断言状态的 MIMO；Holograph/TIME 保留专项，历史结果不回写 |
| [34](34-general-relation-retest/REPORT.md) | 扩展代表集上的通用关系重测 | 旧调度器迁移上限2/6；通用关系层证据完整6/6，13/13 Luna High任务、29/29 atoms有效，严格命中5/6；Vader工作流子步骤漏报，尚无干净对照与precision |
| [35](35-fixed-detector-validation/REPORT.md) | 固定 Detector v1 的扩展验证 | 已完成并在模型前静态门槛停止；16 条验证 finding 仅 4 条单 packet 证据完整（25%），两个 checkpoint 为0/2，12条合法对照为3/12；24项目、100 atoms、44 packets、隔离违规0、模型调用0 |
| [36](36-adaptive-authorization-scheduling/REPORT.md) | 按授权复杂度自适应调度完整候选队列 | 已完成全部117个GT项目；113案可评价，Adaptive 102/113、Top-20 99/113；冻结迁移99案为84/95对85/95，证明预算转移但未证明未调参recall更高；0模型调用 |
| [37](37-top40-packet-replay/REPORT.md) | Top40 与冻结任务包衔接回放 | 已完成零模型回放；16案中14案根入口入选、仅4案保留经复核完整旧任务包，不能替代重新构包 |
| [38](38-equal-budget-evidence/REPORT.md) | 三种历史候选方案的同预算证据回放 | 已完成两个 development case、每案每组4096 tokens、0模型调用；揭示预算边界与构造器/声明证据缺口，不推断普遍优劣 |
| [39](39-source-role-inventory/REPORT.md) | Luna 从完整登记源码梳理角色与状态 | 已完成两案2个 Luna High 回合；模型补充业务语义，静态索引补回写入口，但未做同预算或下游检出验证 |
| [40](40-summary-evidence-replay/REPORT.md) | 冻结摘要是否改善同预算源码选择 | 已完成离线配对；Curves目标证据不变，PoolTogether关键relayer证据仍未入包；摘要成本147,988 tokens，0新增推理 |
| [41](41-authorization-ir-comprehension/REPORT.md) | 授权中间表示与同范围源码理解对照 | 已完成4/4 Luna High回合；IR输入tokens减少7.81%，但冻结事实为8/20对源码10/20；定位guard、低级call caller与return payload三类表示缺陷 |
| [42](42-authorization-ir-v2-check-semantics/README.md) | 授权 CHECK 语义 IR v2 | 零模型 Gate 1 已完成但未通过：development 4/4、validation 11/14、合法近邻 9/10、结构与双跑稳定 18/18；模型调用 0，详见 [报告](42-authorization-ir-v2-check-semantics/REPORT.md) |
| [43](43-authorization-ir-v3-expression-dataflow/REPORT.md) | 授权 IR v3 的表达式与有限数据流恢复 | 已完成并冻结：development 4/4、validation 13/14、合法近邻 7/10；定位 storage alias WRITE、legacy inline throw 与两项评分问题，模型调用 0 |
| [44](44-authorization-ir-v4-storage-alias-guards/REPORT.md) | storage alias 与旧式 guard 归一化 | 零模型 Gate 1 已完成：已见回归 18/18 finding、10/10 合法近邻；新 14 案原始查询 13/14、source-to-IR 审计 14/14，全部确定性重建，模型调用 0 |
| [45](45-luna-authorization-capability-ceiling/README.md) | Luna 授权漏洞检出能力上限 | smoke v2.1 九个逻辑回合已完成；S/H 121次只读调用、0工具错误，J三项输出从误判失败的已完成事件流无损恢复。development 严格命中2/9；动态 J 闭包、arm判定与查询策略未过门槛，正式运行未启动 |
| [46](46-j-only-authorization-judgment/README.md) | Luna J-only 授权判断能力 | 已完成24/24个无工具 Luna High 回合；finding严格5/14、合法对照8/10正确拒绝且0误报。后验复核另定位3条关系包欠闭包与3条源码/政策上限，主分母不变 |
| [47](47-actaint-closure-consumption/REPORT.md) | ACTaint 式 Sink/Taint 对结构化授权闭包的消费验证 | 已完成96个 Luna High 回合；SOURCE 与 CLOSURE 均严格8/14，闭包增加1条完整路径和1个control TN但增加0 TP，输入tokens为2.43×；两臂均有1个Wallet FP |
| [48](48-oracle-focused-two-stage/REPORT.md) | 人工任务组织下的 Sink/Taint 判断上限 | 已完成48个 Luna High 回合；手工单关系 focus 将严格命中从8/14增至9/14、Sink覆盖14/14，但 focus-solvable 仅8/11，主门槛失败；合法对照5 TN/4弃权/1 FP |
| [49](49-expanded-oracle-focused-two-stage/REPORT.md) | 扩展人工聚焦 Sink/Taint 验证 | 已完成新增18 finding/10 control；新增严格5/18、Sink覆盖17/18、对照0 FP；与实验48合并14/32（43.75%），主要缺口落在Taint关系判断而非证据送达 |
| [50](50-taint-evidence-query-closure/REPORT.md) | Taint 按需证据查询与授权闭包增强 | 已完成27条pipeline；17/17历史证据任务、23/23 obligations可查询，正式24/26输出有效；8条finding严格1/8、正确机制3/8，10条稳定对照7 TN/3弃权/0 FP，判断层仍是瓶颈 |
| [51](51-authorization-risk-contract-freeze/README.md) | 授权风险流水线接口冻结与既有预分类复用审计 | 零模型设计已冻结；9项机器接口、15份既有成果哈希绑定通过，registry 203 的173条 finding 与旧预分类173/173身份一致；未重分类、未运行 Detector/Taint |
| [52](52-principal-binding-preclassification/ROADMAP-v5.md) | Atomic Binding Replacement 的逐步覆盖路线 | 用户确认 v5：当前关系级E2E为4家族，未来Replacement路线为8家族/6项目/12条记录；Ethena与Malt分别转交Coverage Omission、Workflow/Temporal Detector，均保留GT且不是负例 |
| [53](53-principal-binding-detector-staged/REPORT.md) | Principal Binding Detector 分阶段开发 | 已在PB-0首个失败门停止；静态候选3/3，Luna High目标恢复2/3，TraitForge M17暴露Claim原子性与关系定界缺口；剩余33 Claim及PB-1至PB-3未运行 |
| [54](54-binding-replacement-detector/REPORT.md) | 原子 Binding Replacement Detector | 零模型静态路径已完成；BR-0 2/2、BR-1累计5/5原子tuple进入候选集，184条候选、单项目最大70、无overflow；Ethena coverage omission延期但未移出GT，尚未测语义确认与precision |
| [55](55-binding-replacement-taint-gate/REPORT.md) | Binding Replacement 到 Taint 的聚焦集成门 | 已完成10个Luna High单回合；目标机制与方向2/5、完整确认0/5，合法近邻5/5且0误报，验证记录8/10，gate失败；下一步先拆分target path与policy witness path并扩展通用effect closure |
| [56](56-role-capability-effect-alignment/REPORT.md) | Role–Capability–Effect Alignment 判断门 | 已完成10个Luna High单回合；严格目标3/5、目标授权状态4/5，合法近邻5/5且0误报，任务一致10/10、activation 9/10；Lens为方向超集；Malt冻结失败后经用户复核路由到Workflow/Temporal Detector，历史gate保持失败 |
| [57](57-binding-direction-predicate-reprojection/REPORT.md) | Binding 方向谓词离线重投影 | 0次模型调用；当前四个Replacement目标关系4/4命中、四个合法近邻4/4正确排除、0误报；冻结实验56仍为3/5，100%仅表示已知Oracle选中关系的聚焦检出率，不是自动全项目recall |
| [58](58-abr2-effect-subject-detection/REPORT.md) | ABR-2 效果主体—权益主体检测 | 16条无GT预选生产候选全部进入18个Luna High回合；静态目标2/2、E2E GT关系2/2、效果分支2/3，合法近邻0/2误报且无额外confirmed；同时定位辅助枚举硬契约仅3/18有效 |
| [59](59-abr3-origin-subject-detection/REPORT.md) | ABR-3 环境 origin—效果主体检测 | 4条无GT Top-K生产候选进入6个Luna High回合；静态目标2/2、E2E家族2/2并投影6/6登记记录，合法近邻0/2误报；Pools被排除，Synth额外confirmed待独立复核 |
| [60](60-atomic-binding-replacement-detector-v1/REPORT.md) | Atomic Binding Replacement Detector v1 统一冻结 | 三条lane对7个IR单元统一运行，生成1,120条未截断候选；development家族8/8、登记记录12/12，历史语义归一8目标/8对照且0误报；0新模型调用，Vader宽lane的867条候选作为后续调度缺口保留 |
| [61](61-atomic-binding-replacement-task-builder/REPORT.md) | Atomic Binding Replacement Task Builder v1 | 1,120条Candidate无损聚合为85个共享关系组并剥离成565个单decision-unit Taint Task；8/8 development家族与12/12登记记录保留，0模型调用 |
| [62](62-protected-object-role-contrast-audit/REPORT.md) | Protected Object / Role Contrast 全量 GT 审计 | 173/173逐条复核；145条具体对象锚、81条同时有强同对象对照、31条direct；去重153机制为125/77/27，0 Detector/Taint调用 |
| [63](63-authorization-rule-union-audit/REPORT.md) | 同对象对照与授权依据写入两条规则的并集 | 固定 registry 203，两条规则可解释 107/173 条 finding、93/153 个去重机制。并集外有 66 条 finding、60 个机制。 |
| [64](64-residual-gt-classification/REPORT.md) | 实验 63 并集之外的机制分类 | 将全部 60 个机制（66 条 finding）按主类归入 9 类，其中业务配置占 14 个机制、20 条 finding。分类使用已知 GT 和评语。 |
| [65](65-config-decision-audit/REPORT.md) | 业务配置的决定权 | 复核实验 64 的全部 14 个业务配置机制。修正 R1 漏计后，扩展 R2 独立增加 5 个机制、5 条 finding。主口径合计可解释 99/153 个机制、115/173 条 finding。 |
| [66](66-shared-scalar-frequency/REPORT.md) | 公开入口写共享标量的出现率 | 88 个入样项目，1,046 个可变入口。313 个直接写入，212 个直接选值。固定结构体字段令已知组的保留数由 8/14 变为 10/14。 |
| [67](67-public-substep-frequency/REPORT.md) | 公开非只读子步骤的候选工作量 | 83 个在研项目，目标声明平均 0.53 个候选，纳入基类实现后 0.82 个。旧类 12 个运行期 GT 中有 3 个带出登记父子路径。 |
| [68](68-public-substep-gt-scope/REPORT.md) | 公开非只读子步骤对全部在研 GT 的覆盖 | 120 个机制中，8 个有可直接解释根因的源码父子关系。实验 67 冻结的 68 个候选带出其中 7 个，Malt 另需后续状态使用证据。 |
| [69](69-token-debit-census/REPORT.md) | 第三方代币扣款候选的全库工作量 | registry 203 的 100 个项目全部入样。94 个在研项目产生 154 个宽候选、67 个优先入口，6/6 个已知直接扣款机制匹配到实际账本写入；10 条合法对照中 4 个入口仍需核查。 |
| [70](70-delegated-payer-census/REPORT.md) | 既有额度下由业务入口参数指定付款人 | registry 203 的 100 个项目共 26 个候选入口，94 个在研项目平均 0.28 个。7/7 个目标机制的 8 个入口均带出付款证据。签名订单及受信 Router 也会入选，本地构造订单可丢失付款人。 |
| [71](71-forwarding-census/v5/REPORT.md) | 入口输入可选择下游普通调用的函数 | v5 重扫 registry 204 的 94 个项目，固定选择器证明将候选从 92 条路径、37 个入口降至 82 条、30 个。SMT v2 同批实跑保留 56 条、30 个入口及 15 条保留对照。逐条执行流复核未发现新增必然回滚，5 个具名入口转发固定选择器，审计投影为 51 条、25 个入口。[56 条执行流矩阵](71-forwarding-census/v5/smt/v2/execution-audit/REPORT.md) · [SMT v2 复跑报告](71-forwarding-census/v5/smt/v2/REPORT.md) · [v4 跨合约补测](71-forwarding-census/v4/REPORT.md) · [056 裁决：Jar 身份缺失，实验 71 命中 0 条](71-forwarding-census/decisions/056-pickle/README.md) |
| [72](72-decision-local-properties/REPORT.md) | Decisions API 单函数属性选择与旁路反馈 | 人工备选的属性答对 32/32，值与证据同时答对 30/32。原版程序出题值答对 4/8，值与证据同时答对 3/8。[Vader 分支题面修订后值与证据答对 2/2](72-decision-local-properties/branch-wording-v2/README.md)。Yield 第二实参[引入编号示例后值答对 1/2、值与证据同时答对 0/2](72-decision-local-properties/argument-wording-v2/README.md)，[展开来源选项后分别为 2/2、1/2](72-decision-local-properties/argument-options-v3/README.md)。[证据选项从 12 个减到 3 个，两轮均引用正确 1/2](72-decision-local-properties/evidence-options-v4/README.md)。[把变量与使用点给定后，只问赋值行，两种顺序都命中 L12](72-decision-local-properties/definition-line-v5/README.md)。 |
| [73](73-smt-path-feasibility/REPORT.md) | 用 Solidity SMTChecker 检查实验 71 的冻结路径 | registry 204 的 92 条路径中，26/26 条已知不可达路径得到证明，15/15 条保留对照均未误删。余下 38 条局部相容、28 条未知，覆盖 37 个入口。[94 个项目的耗时](73-smt-path-feasibility/run-3/project-times.md)。[registry 205 补齐 Centrifuge 接口后，5 条均可编译，依赖造成的未知降至 7 条](73-smt-path-feasibility/centrifuge-imports/REPORT.md)。[在合成合约的入口正常返回后核对整条路径](73-smt-path-feasibility/examples/normal-exit/NormalExit.sol)。 |
| [74](74-smt-normal-return/REPORT.md) | 展开修饰器，检查指定调用及最外层业务入口的正常返回 | registry 205 同一批 92 条路径中，26 条已知不可达全部排除，15 条保留对照均未误删。61 条组合了直到入口的返回条件，项目样本新增排除 0 条。Centrifuge 的 5 条均恢复了调用后检查。[逐路径对照](74-smt-normal-return/run-1/matrix.md) · [94 个项目耗时](74-smt-normal-return/run-1/project-times.md)。 |
| [75](75-authority-slot-writes/REPORT.md) | 鉴权地址写入的实例、调用者与初始化分流 | registry 204 的 94 个项目有 43 个直接复核入口。旧 33 条构造错连全部退出，16 个已知机制的 17 处入口与赋值全部保留。 |
| [76](76-post-smt-decision-screen/REPORT.md) | SMT v2 保留路径上用 Decisions 识别入口身份条件 | 56 条路径、30 个入口中，固定选择器规则先排除 5 条。对余下 51 条，树形与中缀两组共 60 次请求，预定门槛下额外分流 0 条。静态身份条件可标注 11 条，直接删除会损失 2 条保留对照。 |
| [77](77-external-contract-identity/REPORT.md) | 外部合约身份候选的全量静态筛选与抽查 | 94 项目宽筛 197 个入口，聚焦筛 96 个，保留 6/10 个已知机制。[96 个入口主因复核](77-external-contract-identity/candidate-cause-review.md)中，57 个可解释为该规则的误选，33 个待核。 [v2](77-external-contract-identity/v2/REPORT.md) 同批重跑后为 126 个入口，候选保留 8/10。 |
| [78](78-decider-path-smoke/REPORT.md) | Perplexity Decider v1.3 路径级直接分流 | 10 条冻结路径实测，5/5 条 GT 送审，分流 2/5 条噪声，队列从 10 降至 8。 |
| [79](79-decider-path-census/REPORT.md) | Decider 路径级全量分流 | 380/380 实测。保守策略保留 8/8 个静态命中根因，分流 21/57 个已知噪声，126 个入口剩 102 个。 |
| [80](80-decider-zh-pattern-smoke/REPORT.md) | 中文五选一模式分流小测 | 同源码的 10 条路径，GT 送审从 5/5 降为 1/5，已知噪声分流从 2/5 升为 5/5。 |
| [81](81-decider-pattern-boundaries/REPORT.md) | 四个误剪的模式边界核对 | 核对局部源码事实与实际效果，只改三项正常模式定义复测 10 条。四个误剪均保持原选项，10 条路由均未改变。 |
| [82](82-external-identity-taint/REPORT.md) | 外部合约身份候选的 Taint 确认 | 66 回合，完整根因 4/8、端到端 4/10，另 1 个部分命中。57 个对照中 1 个报警、24 个弃权、2 个未完成。 |
| [83](83-identity-task-builder/REPORT.md) | 外部身份候选的分支、地址与效果配对复核 | 66 个入口实测；完整根因 4/8→5/8，57 个对照中 2 个报警、36 个排除、17 个弃权、2 个未完成。 |
| [84](84-family-taint-replay/REPORT.md) | 六类授权关系的 Taint 配对复核 | 24 份源码、48 回合。运行期两臂均严格确认 5/10；合法对照报警 3/12→0/12，第二臂仍有 6 项弃权。 |
| [85](85-detector-e2e/REPORT.md) | 五项目六个运行期 Detector 的 E2E | 24 个任务全部完成。严格报警命中 9/10，适用机制 6/6，项目全部运行期机制 6/8。 |
| [86](86-full-detector-e2e/REPORT.md) | 六个运行期 Detector 的全量 E2E | 94 项目，360 个任务。严格 Precision 46/98，家族 Recall 39/47，运行期全库 Recall 39/120。[⑥ 的 registry 238 重评](86-full-detector-e2e/role-finding-rescore-r238.json)确认 13 个非目标 GT（含 Maple M-02）、1 项 FP、0 项待定。[② 的 registry 241 重评](86-full-detector-e2e/substep-finding-rescore-r241.json)为 6 TP、2 个非目标命中、1 FP、3 FN。 |
| [87](87-output-budget-replay/REPORT.md) | 两个截断任务独立提高输出上限 | 16,000 上限，两次均完成；025 实耗 1,508，078 实耗 1,578，严格确认 0/2。 |
| [88](88-relation-taint/REPORT.md) | 外部合约身份候选逐关系裁决 | 126 个入口生成 352 项关系；056 单入口实测 21/21 项作答，入口从排除转为确认。 |
| [89](89-delegated-payer-trust/REPORT.md) | 代扣业务指令 Taint 增加可信执行者假设 | 26 项配对实测，严格 Precision 8/14，机制 Recall 7/7。原 13 项报警全部保留，新增命中 008。 |
| [90](90-entry-parameter-taint/REPORT.md) | 入口内按地址复核 | 126 个入口合并为 138 个地址判断；056 由 21 项减至 2 项，仍确认两端 Jar 身份问题。 |
| [91](91-full-entry-parameter-taint/REPORT.md) | 按入口复核地址的全量验证 | 126 个入口均完成；严格 Precision 8/30，机制 Recall 7/8；57 个冻结合法对照中 4 个报警。 |
| [92](92-authorization-effect-review/REPORT.md) | Taint 授权边界与修饰器校准 | 限定适用范围后，126 个入口报警 30→26；严格 Precision 8/26，Recall 7/8，冻结对照报警 4/57→0/57。 |
| [93](93-evidence-judgment/REPORT.md) | 分开核对授权来源、范围和效果 | 126 个入口全部重新推理，严格 Precision 6/12，机制 Recall 5/8，对照误报 1/57。证据记录保留供复核，默认裁决沿用 92。 |
| [94](94-taint-prompt-calibration/REPORT.md) | 在冻结证据上迭代 Taint 的判定问题 | 外部合约身份认证家族最终选用 [v28](94-taint-prompt-calibration/v28/manifest.json)。实验 94 原冻结结果为严格入口 Precision 8/16、机制 Recall 7/8。[实验 97 的最终 finding 级裁决](97-generic-taint-replay/v28-registry213-fp-review.md)为 Precision 9/11、Recall 9/10。 |
| [95](95-identity-prompt-holdout/REPORT.md) | v26 / v28 冻结后项目留出对照 | 5 项目、10 入口、26/26 回执；严格 Precision 4/4 → 3/4，入口 Recall 4/5 → 3/5，机制 Recall 均为 3/4。 |
| [96](96-direct-argument-ablation/REPORT.md) | direct-argument 追问的配对消融 | 3 对合成、3 个留出项目的 4 个真实入口，40/40 完成。首次两臂 10/10 机制均正确，重复时追问臂漏判 1 个委托方向，真实入口两轮均 4/4。 |
| [97](97-generic-taint-replay/REPORT.md) | 通用 Taint 对 Task Builder 全入口回测 | 通用版 126/126 实测。v28 → 通用严格 Precision 8/16 → 8/22，机制 Recall 均为 7/8，对照报警均为 0/57。14 个入口翻转，另 1 个仅参数翻转。[registry 212 的 finding 级复算](97-generic-taint-replay/vader-registry212-finding-rescore.md)中，两版分别命中 Vader H-11、H-13，总计均为 9/10。[H-19 复核](97-generic-taint-replay/vader-h19-registry213-review.md)将 v28 的领取计时判断单列为家族外命中。 |
| [98](98-babyswap-mining-evidence/REPORT.md) | BabySwap 事件版本计奖源码配对回测 | 18/18 完成。补入计奖端证据后通用版严格命中 9/9，v28 为 7/9；原来两版均为 0/9。 |
| [100](100-carrot-blinded-evidence/README.md) | Carrot 下游局部证据盲化 | 036 仅给实例绑定时两次均为 unresolved。registry 216 加入一次归档授权观察后，Taint 严格命中 V-1（1/1）；具体放行分支仍未知。 |
| [99](99-initialization-audit/REPORT.md) | 初始化抢跑的部署前审计 | 100 个项目、116 个候选入口、119 份任务全部完成。源码层严格命中 28/33 个机制，[逐条复核](99-initialization-audit/primary-review.md)后 finding Precision 44/69、Recall 44/49。119 份模型部署裁决均为未知。 |
| [101](101-creation-evidence-delivery/REPORT.md) | 初始化创建路径直接附证与主动查询 | 6 个配对入口，两组均排除 3/3 条规范路径；3 个 GT 均无误删，各有 1 个明确保留、2 个待核。TIME 部署交易单列。 |
| [102](102-init-taint-verdict/REPORT.md) | 初始化 Taint 条件性裁决 | 冻结 101 首轮，对四份待核答复另行终审。两组均保留 3/3 个 GT，沿用 3/3 条创建路径排除。 |
| [103](103-init-full-replay/REPORT.md) | 初始化 Taint v3 全量 E2E | 100 个项目、119 份自动任务。对比实验 99，Precision 从 63.8% 升至 67.2%，Recall 从 89.8% 降至 79.6%。 |
| [104](104-yield-pool-evidence/REPORT.md) | Yield 173 模拟地址绑定与下游源码 | 只补绑定仍待核；补入下游源码后，4,000 输出上限截断，提高上限单独复测后按 LP 额度根因命中 1/1。 |
| [105](105-bound-implementation-task-builder/REPORT.md) | 按模拟绑定自动组装下游实现 | 对 173 的同一归档入口自动选取 762 行源码，一次 Luna High 复核按 LP 额度根因命中 1/1。 |
| [106](106-init-task-evidence/REPORT.md) | 初始化 Task Builder 的依赖与权限使用证据 | 119 份冻结任务中 40 份增加实质证据，5 个目标机制的缺失证据均已带出。仅测证据交付。 |
| [107](107-init-evidence-full-retest/REPORT.md) | 初始化证据增强后的全量 E2E | 119 份任务全部实测。严格 Precision 43/63，Recall 43/47，5 个目标机制全部恢复，另有 1 个原命中机制转为待核。 |
| [108](108-forward-recall-retest/entry-result-r220.md) | 受托执行 30 个冻结入口的端到端复测 | 已定版，2026-11-22 结束本轮调优。registry 220 确认 10 个报警入口中 7 个有效，入口 Precision 为 70%，5 个预先冻结的直接目标全部命中，入口 Recall 为 100%。 |
| [109](109-init-configuration-uses/REPORT.md) | 初始化配置写入及用途的配对回测 | 119 份任务完成。Precision 71.4%、Recall 95.7%，机制 29/31。Vader Utils 恢复，EtherCartel 和 PoolTogether M-06 转为待核。  [合并 Vader Utils 后](109-init-configuration-uses/canonical-scores.json)为 43/45，Precision 70.5%。 |
| [110](110-init-review-principles/REPORT.md) | 首次配置的条件性源码终审 | 固定 119 份首判，复测 82 份终审。原评估命中 45/45、18 FP。[registry 231 重评](110-init-review-principles/finding-rescore-r231.md)按 finding 计 50 TP、11 FP、1 FN，Precision 82.0%、Recall 98.0%。 |
| [111](111-forward-verdict-calibration/REPORT.md) | 受托执行 Taint 确认门槛的配对回测 | [registry 220 入口对照](108-forward-recall-retest/entry-result-r220.md)中，108 与 111 已核实入口 Precision 分别为 7/10、4/7，目标入口 Recall 为 5/5、3/5。当前采用实验 108。 |
| [112](112-init-opportunity-review/REPORT.md) | 配置机会的统一裁决 v1 | 119 个冻结入口版本组成 118 份审计任务，64 份有新增阶段关联。两份 Behodler 快照带出关闭配置期的入口。离线取证与接口核验通过，模型调用为 0。 |
| [113](113-init-opportunity-replay/REPORT.md) | 统一初始化裁决全量回测（保留版本） | 118 份任务实测，115 份有效、3 份截断。[registry 235 部署前源码评估](113-init-opportunity-replay/family-results-r235.json)为 52 TP、7 Other_TP、3 FP、0 FN，Precision 94.5%、Recall 100%。 |
| [114](114-counterparty-pairing-gt-scope/REPORT.md) | 跨合约调用的对端实例配对 | registry 235 全部 165 个机制中，3 个可解释运行期根因，另 1 个可解释复合 GT 的身份分支。4 项中 3 项已有⑦命中，Curves H-04 是尚无确认命中的选题。 |
| [115](115-cross-contract-public-substep-scope/REPORT.md) | 跨合约公开子步骤绕过上游流程 | registry 235 的 165 个机制中，20 个可直接解释运行期权限或状态问题。另有 2 个流程影响、1 个模板初始化、3 个复合分支，合计 26 个，其中 16 个尚无七家族确认命中。 |
| [116](116-cross-contract-source-authorization/README.md) | 跨合约来源授权 Detector、TaskBuilder、Taint | 7 个开发项目产生 101 个任务包；11/11 个目标带出生产边、入口及指定源码证据。模型裁决与留出效果待测。 |
| [117](117-source-authorization-triage/README.md) | 来源授权候选的首轮分流 | 同一批 101 个接收入口中 59 个首轮组包，42 个暂缓，保留 11/11 开发目标及其证据。 |
| [118](118-source-authorization-screening/README.md) | SMTChecker 与 Perplexity Decider 的候选筛选对照 | 6 份任务上的 3 项局部源码义务可证。Decider 取得 3 份有效回执，建议暂缓 1 个有配置前提的入口。新增可核实的整包削减为 0。 |
| [119](119-source-authorization-workload/README.md) | 跨合约来源授权的全库送审工作量 | registry 235 的 99 个源码包共生成 374 个候选，249 份首轮 Taint 请求构造成功。开发集外贡献 190 份，零模型调用。 |
| [120](120-source-authorization-address-relation/README.md) | 按 A/B 地址关系筛选首轮任务 | 同一全库队列 249 → 167 份，暂缓 82 份。11/11 个开发 GT 在原始生产调用点取得证据，8/8 对组件保留。 |
| [121](121-receiver-storage-profile/README.md) | 接收入口的 storage 写入 | 167 份中，追加、参数写标量或按地址参数扣减／清零共 38 份，含 8 个目标。再优先复核仅观察到外调而未见本地写的 26 份，合计 64 份含 11 个开发目标。 |
| [122](122-unenforced-identity-predicate-scope/REPORT.md) | 限权修饰器丢弃身份谓词的 GT 范围 | registry 235 的 165 个机制中，3 项符合，均尚无七家族确认命中。 |
| [123](123-mixed-sender-frequency/REPORT.md) | 直接调用者与还原身份共现的频率 | 99 包中，同一函数或修饰器混用有 4 包 10 处；同一合约混用有 12 包 14 份声明。TIME 两档均漏。 |
| [124](124-receiver-caller-gate/README.md) | 接收端调用者身份与配置写入 | 167 份中识别 39 个前置调用者检查，9 份取得受保护配置证据并暂缓，保留 158 份和 11/11 个开发目标。 |
| [125](125-receiver-control-sample/README.md) | 随机候选的 caller 鉴权对照 | 从 156 个非目标候选等概率抽 24 个，人工核实 19 个入口有显式身份门；124 识别其中 6 个，暂缓 0 个。 |
| [126](126-receiver-gate-triage/README.md) | 接收端身份检查的首轮与配置复核分流 | 167 份中首轮 112，二批 36，暂缓 19；11/11 开发目标在首轮。随机样本的 19 个鉴权识别 14 个。 |
| [127](127-receiver-manual-audit/README.md) | 首轮 112 个接收入口逐项源码复核 | 189 条候选调用边。65 项可直接排除，27 项有条件，20 项保留，含全部 11 个开发 GT。 |
| [128](128-receiver-exclusion-proofs/README.md) | 在 TaskBuilder 前验证接收端授权与账户隔离 | 首轮 112→87，自动恢复 25/65 项人工排除，覆盖 9 个项目；11 个开发 GT、27 个有条件入口及其他 9 个保留入口均仍在首轮。 |
| [129](129-post-builder-decider/online-v1/README.md) | TaskBuilder 之后的 Perplexity Decider 分流 | 87/87 份取得答复。按规则暂缓 27 项，其中 14 项有排除依据、13 项仍需复核。11/11 个开发 GT 保留，默认继续送审 87 份。 |
| [130](130-receiver-task-builder/README.md) | 跨合约接收入口 TaskBuilder 取消依赖条数上限 | 87 份首轮任务中，完整包由 47 增至 72；7 份有部分源码，7 份遗漏片段，1 份上游调用上下文截断。 |
| [131](131-receiver-context-budgets/README.md) | 补全跨合约入口任务的上下文增量 | 三项预算同时放宽后，完整包从 72/87 增至 87/87。源码增加 82,306 字符（6.99%），Decider 请求正文增加 93,759 字节（5.31%）。离线测量。 |
| [132](132-receiver-context-defaults/README.md) | 跨合约接收入口 TaskBuilder 采用放宽后的默认预算 | 正常入口重建的 87/87 份首轮包完整，11 个开发 GT 均保留。逐项校验了与实验 131 联合配置的 Decider 请求哈希。 |
| [133](133-receiver-evidence-sufficiency/README.md) | 完整任务包与 Decider 的证据不足判断 | 87 份均有有效答复，0 份 insufficient。人工复核有 27 项待证前提，其中 15 项被模型建议暂缓。 |
| [134](134-receiver-decider-apply/README.md) | 跨合约公开子步骤 Detector 的 Decider 默认 apply | 从源码重建 87 份首轮任务，32 份进入 Taint 输入队列，55 份暂缓，11/11 个开发 GT 在队列中。 |
| [135](135-always-passing-auth/REPORT.md) | Detector A · 鉴权恒放行 | registry 235 的 99 个生产源码包产生 13 份 Taint 请求。四个开发 GT 全部入队且按根因命中；5 份有效确认、3 份排除、4 份未决、1 份无效。 |
| [136](136-receiver-taint-evaluation/README.md) | 跨合约公开子步骤 Detector 的端到端复核 | 32 项均取得回执，命中 6/11 个开发 GT，2 个 FP、1 个 Other_TP。家族 Precision 75.0%，Recall 54.5%。 |
| [137](137-smt-encoding-gaps/REPORT.md) | Detector A 的 SMT 未编码原因 | 逐包重放 3,930 条未编码检查。地址和简单读取合用可新增 1,033 条，连同整数上下界、环境标量可新增 1,371 条完整公式。 |
| [138](138-always-passing-auth-v2/REPORT.md) | Detector A v2 · 地址和简单读取 | 全库成功编码 2,645/5,542 条，恒放行 6→8，Taint 候选 13→15。新增的两项定长数组断言均排除，原 4 个开发 GT 保留，新增 GT 0。 |
| [139](139-receiver-effect-verdict/README.md) | 跨合约公开子步骤 Taint 按效果裁决 | 相同 32 项只换提示词，开发 GT 6→10/11，原 4 个证据不足补回 3 个；FP 2→1，旧两项均截断，新出现 1 项。 |
| [140](140-detector-a-unencoded-examples/REPORT.md) | Detector A v2 未编码检查案例 | 从 99 个源码包核对全部 2,897 条未编码检查，按失败子表达式提供源码索引，并对照本地身份函数、嵌套权限表及外部角色查询。 |
| [141](141-detector-a-residual-profile/REPORT.md) | Detector A v2 未编码检查的功能与分布 | 2,897 个位置中调用和成员读取为首因的占 62.3%。按位置抽 80 条，8 条直接检查调用者或消息来源，另 4 条检查参与者资格。 |
| [142](142-receiver-taint-output-budget/README.md) | 跨合约公开子步骤 Taint，本轮最终选用版本 | 10 项升至 20k，22 项复用。32 项全部有效。冻结版家族 Precision 55.6%。[registry 237 重评](142-receiver-taint-output-budget/finding-rescore-r237.json)纳入独立的 Vader 冷却 GT，按当前家族边界为 10 TP、6 FP、1 FN、3 Other_TP，Precision 62.5%，Recall 10/11。 |
| [143](143-receiver-fp-gt-review/REPORT.md) | 跨合约公开子步骤 8 个 FP 漏标复核 | 可直接补录 0 项，优先核查 Vader 赎回的输出资产 1 项，条件未证 4 项，有反证或既有裁决 3 项。 |
| [144](144-paired-function-authorization-scope/REPORT.md) | 相近业务函数能否给出直接授权修复 | registry 235 的 165 个机制中，22 项有直接参照（已有覆盖 12 项，未覆盖 10 项），29 项有条件，114 项未找到合格参照。10 项中有 2 项为合法调用被拒。 |
| [145](145-pair-retrieval/REPORT.md) | 相同预算下从源码检索授权参照 | 十份案例源码每臂各取前 5 对，论文重建基线找回原参照 0/10，对象与主体对齐 1/10（INIT）。两臂各选中三个案例的目标入口；共同复核 62 个不同候选。 |
| [146](146-chiral-path-retrieval/REPORT.md) | 对照 ChiralDetector 修正路径与事实提取 | 同十份源码每案取五对，以整个入口打分找回直接参照 1/10，按局部路径最高分为 0/10。取前十时分别为 3/10 和 1/10。已核验逐对语义请求的生成与分流，未运行模型。 |
| [147](147-vader-synth-redemption-spec/REPORT.md) | Vader 同版本 Synth 兑付语义核对 | 区分底层付 BASE 与用户最终可收到普通代币。11 个原测试无直接 burnSynth 用例；建议重开输出资产主张的人工复核，新增 GT 0。 |
| [148](148-receiver-origin-authority/README.md) | 收紧接收入口的来源授权判据 | 同一开发队列，旧版按新家族重评为 9 TP、7 FP；只换来源裁决后为 8 TP、7 FP。Gondi 清算通知转为待证。 |
| [149](149-receiver-declaration-evidence/README.md) | 补入接收端声明和继承接口的授权依据 | 32 项全部有效。registry 236 冻结结果为 9 TP、3 FP、3 Other_TP、1 FN。[registry 237 重评](142-receiver-taint-output-budget/finding-rescore-r237.json)为 9 TP、3 FP、3 Other_TP、2 FN，Precision 75%，Recall 9/11。 |
| [150](150-receiver-upstream-obligations/README.md) | 逐项核对上游义务并绑定独立裁决 | 同 32 项回测，Decent 收费单列待证。补全后有效 20 项，6 TP、5 FP、2 Other_TP、4 FN。默认继续采用 149。 |
| [151](151-pair-evidence-levels/REPORT.md) | 已覆盖与未覆盖 GT 的函数对证据分层 | 22 个给定参照中，19 项有源码配对证据，16 项可对应权限，12 项可沿用显式谓词，9 项适用范围有直接支持。六项 owner 结构合并后最严格层为 4/17。 |
| [152](152-receiver-claim-review/README.md) | 来源报警的独立逐效果复核 | 保守策略在 32 项上为 9 TP、1 FP、3 Other_TP、1 FN；Precision 和 Recall 均 90%。 |
| [153](153-pair-level3-census/REPORT.md) | 全库重找第③层的授权参照 | registry 236 的 166 项中有 16 项达到③或④，12 项已有覆盖，4 项未覆盖。相比上轮，余集仅增加 Centrifuge；TraitForge 为②。 |
| [154](154-receiver-omitted-duty/README.md) | 未报入口的遗漏义务复核 | 18 项有效，未补回 Decent，按根因新增 2 FP；沿用 152 保守策略为开发首选。 |
| [155](155-receiver-project-controls/README.md) | 7 个调优项目以外的接收入口对照 | 两版均无报警，5 个有排除依据，2 个有未证条件；无确认阳性，无法衡量家族 Recall。 |
| [156](156-receiver-entitlement-review/README.md) | 待证命题的权益归属复核 | 4 次复核仍为 9 TP、1 FP，并丢失一个家族外已知发现；沿用 152。 |
| [157](157-receiver-right-before-effect/README.md) | 从操作前的状态核对权益 | 二次待证退出报警后得到 8 TP、0 FP、2 Other_TP、2 FN，Precision 100%、Recall 80%；与 152 保守版各有取舍。 |
| [158](158-receiver-policy-repeat/README.md) | 同输入重复提交 152、157 | 二审 26 项有 18 项分类一致。152 复测 8 TP、3 FP；157 复测 8 TP、2 FP。两版首轮增益均未完整复现，默认继续用 149。 |
| [159](159-receiver-storage-partition/README.md) | 核对全部持久写入的调用者分区 | 39 项中 1 项取得完整证明，两次判词分歧，9 TP、3 FP。 |
| [160](160-receiver-project-positive-controls/README.md) | 两个调优项目外的来源授权阳性分支 | 两项目原始候选均为 0，端到端 Recall 为 0/2。 |
| [161](161-receiver-partition-entitlement/README.md) | 记录分区与业务权益的读取证据 | 一对源码对照各两次均判对。Twab 两次权益待证，原保守策略保留 3 FP。 |
| [162](162-receiver-partition-pending/README.md) | 分区已证明时分流重复待证效果 | 冻结前回放与新提交均为 9 TP、2 FP、3 Other_TP、1 FN，Twab 先后为待证和排除。 |
| [163](163-receiver-normal-tests/README.md) | 同版本正常测试与断言范围 | 11 个入口可绑定原始测试。7 项双审，11/14 份有效，9 TP、2 FP。 |
| [164](164-receiver-asserted-state/README.md) | 测试实际读取的接收状态 | 9 TP、1 FP。两个 Vader 根因转待证，但把正常 UTB 收费误报为授权缺陷。 |
| [165](165-receiver-duty-scope/README.md) | 收费事实与独立路径的适用义务 | 9 TP、0 FP、3 Other_TP、1 FN。32 份有效初判，11/14 份有效二审回执。 |
| [166](166-receiver-project-source-context/README.md) | 两个项目外阳性的同版本调用方补源 | RabbitHole 从 0 个原始候选恢复到 1 个。TrustPad 仍为 0。 |
| [167](167-receiver-project-source-verdict/README.md) | 补源后实测默认 Decider | RabbitHole 判 compliant，Taint 未收件。两个历史项目端到端 0/2。 |
| [168](168-receiver-test-review-eligibility/README.md) | 在送审前检查能否引用相关状态断言 | 4 个入口双审，8/8 有效。32 项复得 9 TP、0 FP、3 Other_TP、1 FN。 |
| [169](169-receiver-deferred-taint-control/README.md) | 单测被暂缓的 RabbitHole 入口 | 冻结的同一包独立送 Taint 后命中 1 个根因，默认端到端仍为 0/2。 |
| [170](170-receiver-decider-confidence/README.md) | 回放暂缓所需置信度与新增审查量 | 0.50 下，历史 Taint 队列 32→46，其中新增 6 个人工应保留项。新队列精度未测。 |
| [173](173-receiver-virtual-implementation/README.md) | 为 142 的 Taint 补充抽象内部调用的候选具体实现 | Decent M-02 新增 8 条证据，10k 截断后 20k 有效。收费效果仍待证，批量回测未触发。 |
| [174](174-uncovered-gt-caller-gates/REPORT.md) | 未覆盖 GT 的调用者鉴权复核 | Scanner 的 61 项中，33 项入口无调用者准入，25 项已有身份或权益约束，3 项依赖分支或分析层次。 |
| [175](175-unguarded-effect-obligations/REPORT.md) | 无调用者准入时的风险效果与授权规格 | 对实验 174 的 33 项逐案标出风险操作、授权或结果约束、合法公开路径及证据。 |
| [176](176-common-write-pairs/REPORT.md) | 共同写入的源码盲筛 | 16 份开发快照的 31 个合约平均 18.71 对。前一、前二完整找回 3/16、7/16；四个历史未覆盖机制为 0/4、1/4。 |
| [177](177-unguarded-critical-writes/REPORT.md) | 第一类关键状态写入的 GT 适配范围 | registry 237 的 167 个根因中 99 项匹配，其中 19 项尚未覆盖，6 项待证。 |
| [178](178-dualsvd-ac-rule/REPORT.md) | DualSVD 公开 AC 规则回放 | 19 个 GT、21 个入口。原样脚本在 19 份 AST 均遍历报错；两项兼容诊断均筛中 0/21。 |
| [179](179-trace-sc/REPORT.md) | TRACE 单合约问题入口回放 | 19 个 GT 命中 7 个，21 个入口命中 8 个；6 个入口未入选、5 个返回 Secure、2 个编译失败。 |
| [180](180-business-config-address/REPORT.md) | ⑥-B 业务配置地址写入 v1 | registry 237 的 4 个开发 GT 全部筛中，涉及 5 个地址字段。独立样本精度待测。 |
| [181](181-business-config-e2e/REPORT.md) | ⑥-B 首次端到端审阅 | 四个开发项目、五个完整回执，3 TP、0 FP、1 FN。模型把 EtherCartel 的普通函数认作构造函数。 |
| [182](182-business-config-compiler-facts/REPORT.md) | ⑥-B 编译器入口证据复测 | 同批五个任务全部重跑，4 TP、0 FP、0 FN，一个带角色约束的对照弃权。 |
| [183](183-business-config-corpus/REPORT.md) | ⑥-B 182 版全库端到端验证 | 99 个项目、59 份新回执。家族 Precision 21/26，全范围实际检出 21/36；相对 106/167 净增四个原开发 GT，其余 95 个项目净增零。 |
| [184](184-external-call-target/REPORT.md) | ⑥-B 外部调用目标静态对照 | 133 个本地候选；相对 182 新增 92 个入口，四个既知业务 GT 恢复候选。模型调用 0。 |
| [185](185-aggregate-address-writes/REPORT.md) | ⑥-B 整体地址写入静态复测 | 142 个候选，保留全部 133 个既有入口，新增 9 个；#19、#40 均恢复。模型请求 0。 |
| [186](186-business-config-decider/REPORT.md) | ⑥-B Decider 分组预筛 | 两组各排除 27/28、17/47；保留 31 个入口，保住 21/22 个参考 GT，误删 #113。终审 0。 |
| [187](187-caller-independent-write/REPORT.md) | ⑥-B 写入与正常返回的 SMT 证明 | #113 从源码证明在固定有效条件下所有 caller 都能完成写入，10 项对照通过。模型调用 0。 |
| [188](188-business-config-taint-single/REPORT.md) | ⑥-B 单入口 Taint 终审 | #113 携带 187 的 SMT 证明直送 Taint，单次 confirmed，入口和授权根因匹配。 |
| [189](189-business-config-smt-corpus/REPORT.md) | ⑥-B 全库 SMT 与两级模型回测 | 99 项目，32 份终审。21 TP、2 独立 FP、3 Other_TP、10 FN。当前家族 P 91.3%、R 67.7%；22 个已入选 GT 全部送审，#50 引用无效。 |
| [190](190-business-config-transfers/REPORT.md) | ⑥-B 常见转账用途的五例静态回归 | 189 的五项指定漏报恢复 5/5，匹配 6 个入口。另有 3 个带调用者门槛的候选。模型请求 0。 |
| [191](191-business-config-transfer-corpus/REPORT.md) | 190 版⑥-B 的全库端到端回测 | registry 237，25/31 家族根因命中，2 独立 FP、2 Other_TP、6 FN。五例全部命中，#113 终审改判，#50 未收到终审答案。 |
| [192](192-business-config-project-ast/REPORT.md) | ⑥-B 两项目多文件 AST 编译 | registry 237 的 GymVaultsBank、TokenERC20 分别取得 14 和 38 个文件的类型化 AST，跨文件声明与 190 静态入口已核验。 |
| [193](193-repaired-project-e2e/REPORT.md) | ⑥-B 两个 AST 修复目标的端到端回测 | 两个登记初始化入口均在静态阶段漏报。GymVaultsBank 另有 4 个候选，3 个通过 owner 证明排除，1 个经 Decider 排除，终审 0。 |
| [194](194-struct-constructor-writes/REPORT.md) | ⑥-B 结构体构造赋值 | GymVaultsBank.initialize 恢复终审命中，单项目 1 TP、0 FP、0 FN。190 的五份回归样本静态输出逐项一致。 |
| [195](195-business-callee-gt-scope/REPORT.md) | ⑥-B 业务合约目标 GT 复核 | registry 237 的原 31 项有 25 项应检出，6 项范围外。191 同回执窄口径 21 TP、4 FN、2 FP、6 Other_TP。 |
| [196](196-guarded-write-pairs/REPORT.md) | 四份快照中的写入权限参照 | 前二完整找回从 1/4 升至 2/4，yAxis 仅一个入口入选，Centrifuge 缺本地共同写。 |
| [197](197-taint-authorization-evidence/REPORT.md) | ⑥-B Taint 终审核对授权依据及其来源 | 38 份冻结请求离线比对通过，唯一变化为终审指令，模型调用 0。 |
| [198](198-vader-bound-substep/REPORT.md) | ② 公开子步骤的已绑定实现复测 | Vader LP 根因在同一入口由 0/1 变为 1/1。使用竞赛借贷测试实例绑定与下游实现，沿用 86 的模型及预算。 |
| [199](199-taint-retry/REPORT.md) | ⑥-B Taint 传输重试与中断恢复 | 按请求记录尝试并恢复，可安全重试的故障自动退避。17 项离线测试通过，模型调用 0。 |
| [200](200-taint-orphan-recovery/REPORT.md) | ⑥-B Taint 中断自动补跑 | 发送进程退出后自动补跑一次，连续中断转入排查。12 项新增及 17 项既有离线测试通过，模型调用 0。 |
| [201](201-bound-delegate-context/REPORT.md) | ② 公开子步骤的历史委托执行上下文 | Phoenix #78 的原候选补入历史配置与目标源码，单案从 unresolved 到 confirmed。模型及预算沿用 87。 |
| [202](202-intercontract-guarded-writes/REPORT.md) | 共享账本的跨合约写入权限参照 | 四案前二完整找回 3/4、目标入口 5/6。Centrifuge 两入口入选，yAxis 增策略列第三。 |
| [203](203-guarded-write-pair-volume/REPORT.md) | 权限参照函数对全库候选量 | registry 247 的 117 案生成 17 对，每合约前二为 12 对；四个开发案例以外为 6 对。 |
| [204](204-fixed-slot-call-targets/REPORT.md) | ⑥-B 解码地址与固定槽调用目标 | 静态恢复 #88 的初始化入口。该归档文件由 0 个候选入口增至 12 个，6 个既有开发样本静态输出一致。终审未运行。 |
| [206](206-business-config-full-e2e/RELEASE.md) | ⑥-B 正式版 · 全库 E2E | 117 案，静态 172 个入口，Decider 放行 32/86，终审确认 39/41。家族召回 25/25、2 项独立 FP，Scanner 净增 4 个根因。[评测报告](206-business-config-full-e2e/REPORT.md) |
| [208](208-public-substep-scan/REPORT.md) | ② 公开子步骤从登记源码枚举合约 | registry 247 的 117 案生成 136 个有编译器证据的静态候选，保留旧版全部 68 个，新增 Spartan 的 SynthVault 入口。 |
| [209](209-substep-decider-shadow/REPORT.md) | ② 公开子步骤 Decider 影子回放 | 136 个入口中建议暂缓 96 个，50 个人工负例筛中 43 个。9 个家族 GT 全保留，[4 项人工复核](209-substep-decider-shadow/deferred-four-review.md)支持跳过 2 项、保留 2 项。 |
| [210](210-pair-task-builder/REPORT.md) | 函数对 Task Builder 的角色映射与状态来源 | 51 份新终审全部有效。仅补状态来源命中 3/4 GT、0 FP，角色组 1/4、合并组 2/4。 |
| [211](211-substep-decider-e2e/REPORT.md) | 同合约公开子步骤 Decider v1 → Taint | Scanner 正式选定版。40 项终审完成。命中 9/9 个家族 GT，2 Other_TP、3 FP，Precision 75.0%，0 FN。Vader Vault 代存计时为未确认观察。 |
| [212](212-pair-verdict-repeats/REPORT.md) | Centrifuge 角色映射与追问的重复对照 | 32/32 份有效。四组分别确认 2、1、2、4 次；未复现合并组稳定劣于状态组。 |
| [213](213-pair-separate-criteria/REPORT.md) | 函数对权限差异与业务适用性分判 | 17 份请求已冻结，九种判据组合通过离线验证。模型效果待测。 |
| [214](214-pair-split-evaluation/REPORT.md) | 双判据函数对终审的单轮模型评测 | 单轮 17 份回执、15 份有效。确认 12 对实现差异，报警 2 TP、0 FP，可达 GT 命中 2/4。 |
| [215](215-entitlement-credit/REPORT.md) | 缺少依据的权益增记 | 62 个入口双评完成。六个开发目标均入队，终审命中 #65（1/6），0 FP、13 项待证；全库离线计数 510 个候选。 |
| [216](216-substep-effect-binding/REPORT.md) | 公开子步骤的父路径授权复核 | 提示词对照版。全盘 40 项收齐，36 项判定完整。8 TP、1 Other_TP、2 FP、1 FN，另 1 项报警待核。Precision 暂定 80.0%，Recall 88.9%。 |
| [217](217-mint-entry-census/REPORT.md) | 直接铸造与受托铸造的静态入队 | 510 → 124 个，直接 118、受托 6，保留 4/6 个开发 GT，零模型调用。 |
| [218](218-function-semantics/REPORT.md) | 面向三类账本授权问题的函数语义 | 五个冻结的生产函数，逐条配对 Solidity 源码、调用上下文、约束和账本操作。评估单位为源码事实。 |
| [219](219-ir-authorization/REPORT.md) | 共享 IR 上的账本授权检测 | 五个开发入口 3 TP、2 FN，未报警的两项待核。六个合法对照均有依据，报警 0。 |
| [220](220-direct-debit/REPORT.md) | ③ 单家族候选接口与回归 | 7/7 个目标入口的指定扣款入队；授权报警命中 4/7 个入口、3/6 个机制。10 项合法动作零报警、6 项待核。 |
| [221](221-debit-taint/REPORT.md) | ③ IR 静态候选接原版 Taint | 15 份新回执。6/6 个机制、7/7 个目标入口命中；10 项合法动作零误报，1 项清算待核。 |
| [222](222-debit-taint-handoff/REPORT.md) | ③ 逐效果初判与 Taint 终审 | 15 份真实回执，6/6 个目标机制、7/7 个目标入口命中。10 项合法对照零误报、1 项清算待核。 |
| [223](223-order-ir-shared-taint/REPORT.md) | ③④共用授权终审与专用提示配对 | registry 247，51 次新请求已完成。③通用 / 专用 3/6、6/6；④通用 / 专用 0/7、5/7。 |
| [224](224-encoded-payment-ir/REPORT.md) | ④ 固定编码代扣的 IR 恢复 | #8、#55 静态及专用终审均 2/2，Bancor 自付对照未入队。 |
| [225](225-bound-authorization-taint/REPORT.md) | ③④从静态规则填充同一授权核验模板 | 35/35 有效回执，③ 6/6、④ 7/7，已核 FP 为 0，另有 2 个④报警待裁。 |
| [225](225-pair-consequence-prompt/REPORT.md) | 函数对 Taint 提示词后果推理 | 同一批 17 对全部有效，命中 INIT、Maia，去重 2/4；RootPort 新增 1 FP。保留为对照。 |
| [226](226-pair-state-reachability/REPORT.md) | 函数对授权资格的共同可达性 | 同一断言在两份手工资格切片上排除 Wildcat 的市场资格差异，保留 Maia 的 token 资格差异。 |
| [227](227-credit-obligation-taint/REPORT.md) | 权益增记接入 225 共用授权模板 | 6/6 静态覆盖，终审 5/6。#65 由命中变待核；四项合法对照零误报、一项待核。 |
| [228](228-pair-reportability/REPORT.md) | 权限不一致的报告价值与独立危害评级 | 17/17 有效，Centrifuge 与 yAxis 各找回一个入口，根因 4/4。新增 2 FP、保留 1 FP，对级 precision 4/7。 |
| [229](229-pair-gt-census/REPORT.md) | 171 个 GT 根因的权限差异函数对反查 | 按业务键确认 8 项含 228 实报 4 项，放宽到单例共 18 项。叠加 228 后剩余 51 项中确认两处静态漏筛，均为持有人限制检查不完整。 |
| [230](230-credit-full-source-replay/REPORT.md) | #65 增记终审的源码范围复测 | 一次 127 行完整源码复测由待核变为错误排除，仍为 FN。编译器确认为普通公开函数。 |
| [231](231-taint-function-declarations/REPORT.md) | 共用 Taint 输入增加编译器函数声明 | 三个 Pattern 的 46 份证据包、376 个不同函数声明通过离线绑定；#65 明确为普通 public 函数。 |
| [232](232-credit-declaration-retest/REPORT.md) | #65 编译器声明单次终审 | 与 230 配对，refuted → refuted，仍为 FN。模型仍将普通 public 入口解释为构造函数。 |
| [233](233-compiler-authoritative-taint/REPORT.md) | 共用 Taint 的编译器声明优先规则 | 232 的相同输入、仅系统提示变化；一次复测 #65 从错误排除变为同根因命中。 |
| [234](234-economic-taint-regression/REPORT.md) | 三类经济效果共用 Taint 完整回测 | 45 个标准任务及 1 个配对任务，18/19 个目标根因，#99 截断，未发布。 |
| [234](234-a-first-pair-replay/REPORT.md) | 从 A 的按键写入查找 B | 四案 102 个入口先留下 38 个 A，再生成与旧版证据一致的 11 对，其中 8 对匹配目标权限。 |
| [235](235-a-first-pair-corpus/REPORT.md) · [V1 冻结版](235-a-first-pair-corpus/v1/RELEASE.md) | 先找 A 再找 B 的全库回放 | 3,734 个入口保留 801 个 A，14 个找到 B，完整 17 对的方向、位置和权限证据与旧版一致。 |
| [236](236-holder-policy-a/REPORT.md) | 代办操作的持有人检查 · 先选 A | 两个开发项目 30 个入口，新分支选中 3/3 个目标入口，两个分支合计 6 个 A。 |
| [237](237-holder-policy-pairs/REPORT.md) | 代办持有人检查的独立参照 | 两个开发项目从 30 个入口生成 8 对，合并为 3 项待审，静态找回 2/2 个目标根因。 |
| [238](238-economic-taint-budget-replay/REPORT.md) | 三类经济效果共用 Taint 的截断项补测 | 20,000 上限复测 3/3 有效。#99 命中，两个对照排除；与 234 合并为 19/19，[越权经济操作 V1 已定版](238-economic-taint-budget-replay/v1/RELEASE.md)。 |
| [239](239-holder-policy-taint/REPORT.md) | 代办持有人策略终审 | 沿用 228 提示，三个开发入口均有效报告，去重命中 Ethena M-01 与 LensHandles M-08（2/2）。 |
| [240](240-pair-corpus-evaluation/REPORT.md) | 权限参照函数对的全库评测 | [V2 定版](240-pair-corpus-evaluation/v2/RELEASE.md)。117 个纳入案例，20 项终审、10 条报警、6 个目标根因。[229 按键语义范围](240-pair-corpus-evaluation/scope-review.md) Recall 6/8，根因 Precision 6/9，逐报警 7/10。 |
| [241](241-authorization-false-rejection/REPORT.md) | 鉴权误拒的自动放行证据 | 三个开发输入均抽出独立证据。#100、#129 直接报，#128 缺少公开入口到换代点的前缀见证。 |
| [242](242-receiver-interface-copies/REPORT.md) | 跨合约重复接口声明解析 | 两案找回 2/2 条生产边，1/2 进入正常终审，确认 0/2。全库接收入口新增 9 个，静态分流后新增 1 个。 |
| [243](243-receiver-registry-role-evidence/REPORT.md) | 登记结果的业务使用与动态接收者角色名单 | 两案均正常进入 Decider，MIMO 入终审，Gondi 暂缓，确认 0/2。全库初筛后 88 → 91。 |
| [244](244-modifier-candidate-continuation/REPORT.md) | 复杂 modifier 后继续追踪候选 | #128 两个 mint 入口均追到目标 guard，保留待证前提。三案仍为 2 个直接报、1 个候选。 |
| [245](245-uncovered-economic-authorization/REPORT.md) | 经济操作授权在 Scanner 余集中的适用性 | 44 个根因逐项复核，4 项直接适用、5 项条件性重叠；8 份源码复放 E3，另列既有仓位处分的 4 项线索。 |
| [246](246-uncovered-denied-call-edges/REPORT.md) | 调用边恒拒绝的未覆盖 GT 复核 | 44 项中仅 #128 有局部必拒证据，其他 43 项新增 0 个。 |
| [247](247-economic-credit-targets/REPORT.md) | E3 三个新增开发目标 | #35、#168、#11 按序各一次有效 Taint，三个登记根因全部确认。以发布矩阵为基线投影 130/171。 |
| [248](248-economic-credit-corpus/v2/RELEASE.md) | E3 V2 定版与矩阵发布 | 510 → 513 个候选，另有 19 个旧候选首次组包。20 份新增终审产生 8 条报警，归并为 2 个 FP；已审根因 Precision 9/11，目标 Recall 9/9。 |
| [249](249-receiver-followup-availability/REPORT.md) | 跨合约子步骤与后续合法操作 | #109 同根因 1/1。漏登记导致管理和自动化设置失败获确认；原报告的杠杆和清空路径未直接验证。 |
| [250](250-inline-encoded-order/REPORT.md) | E2 内联编码代扣 | Anyswap 静态候选 0 → 1，原 E2 提示单次终审 confirmed，命中 AC-PERMIT-ORDER-01。 |
| [251](251-order-corpus/v2/RELEASE.md) | E2 V2 定版与矩阵发布 | 生产候选 24 → 27，新增 Anyswap 一个根因。已裁决 Precision 8/10，预设 Recall 8/8，另有 3 条历史报警待裁。Scanner 覆盖 131/171。 |
| [252](252-authorization-operation-reachability/REPORT.md) | 授权业务操作的全路径复核 | 原 44 项中，已知三案外，#11 的真实 ERC1155 入金无法触发对应铸币；#109 仅原报告所举功能待证。 |
| [253](253-receiver-normal-replay/REPORT.md) | 249 正常流程回放 #80 和 #144 | 静态 2/2，正常终审 1/2。Decent 收费绕过待证，Vader 在 Decider 暂缓，原 GT 命中 0/2。 |
| [254](254-call-identity-reachability/REPORT.md) | 调用身份不可达最小版 | 3 个源码包自动定位全部 4 个目标操作，业务级直接报 0 个；#128 的局部身份冲突得到 UNSAT。 |
| [255](255-call-identity-final-review/REPORT.md) | 调用身份不可达终审复核 | 相同三个开发根因，给定业务阶段的直接报警由 0/3 提升到 1/3。#128 有公开前缀与唯一写点回滚证明。 |
| [256](256-receiver-paired-corpus/REPORT.md) | 跨合约 91 候选双臂回测 | 34 项正常送审。243 命中 10/13，249 命中 11/13，新增 #109，#80、#144 仍为 FN。两版各 8 个 FP，新版有 2 份截断。 |
| [257](257-airdrop-owner-binding/REPORT.md) | #130 所有权绑定复测 | 同版 Detector 识别 NFT 持权，直接报 0/1。接收实例的额外绑定也未排除全部替代路径。 |
| [258](258-holder-forwarding-proof/REPORT.md) | 持权合约转发终审 | 同一配置与业务阶段下，三个开发根因直接命中 2/3。#130 从候选升为直接报警。 |
| [259](259-public-forwarding-authority/REPORT.md) | C1 公开可控转发的选择权与受托权限 | 30 个历史入口中静态保留 24 个，旧报警全数保留。新终审只命中 #36，目标根因 1/5，旧终审为 4/5。 |
| [260](260-wildcat-controller-binding/REPORT.md) | #170 标准 Controller 绑定复测 | 两个操作均识别到正式绑定。原输入缺少 Controller 的库实现，直接报警 0/2。 |
| [261](261-wildcat-controller-closure/REPORT.md) | #170 补齐 Controller 的库实现 | 两处部署库调用均已解析。转发、必经鉴权和结构体效果仍缺证明，直接报警 0/2。 |
| [262](262-forward-authority-direction/REPORT.md) | C1 终审的授权方向与调用归属 | 在 8 个开发入口上将 #24 独立归因，目标根因命中 #18、#173（2/5）。#23 在同源码接口补证后仍待核。 |
| [263](263-call-identity-taint/REPORT.md) | 调用身份不可达的 Taint 终审 | 8 条候选全部复核，3/3 个开发根因、4/4 个目标操作。额外确认的 token 配置 setter 缺少交权后仍需使用的依据。 |
| [264](264-actaint-gt-rescore/REPORT.md) | ACTaint 对当前 GT 的覆盖 | registry 254 的 191 条 GT 全部重标。按 171 个根因去重，ACTaint 命中 83 个，其中 5 个为其独有；18 条新增 GT 中命中 Vader M-17。 |
| [265](265-call-identity-corpus/REPORT.md) | 调用身份不可达全库评测 | 研发线已归档。117 案产生 13 条候选，7 条确认去重为 3 TP、1 FP。家族 Precision 75%，预设开发根因 Recall 3/3。98 个留出项目无确认。[归档记录](../misc/planning/history/2026-12-02-execution-path-rejection.md) |
| [266](266-trace-benchmark/REPORT.md) | TRACE 仓库模式端到端试跑 | registry 254 两案，30 次 GPT-4o 调用，23 个候选均为 Secure。两项 GT 分别漏在候选识别和修饰器判断。 |
| [267](267-forward-holder-context/REPORT.md) | C1 从正常业务判断持有人授权 | 8 个配对入口得到 7 份完整回执。目标根因 0/5，262 为 2/5。#23 待核、#18 转待核、#173 截断，#24 独立计一次。 |
| [268](268-trace-repo-corpus/REPORT.md) | TRACE 仓库模式全库比较 | registry 254。作者 GPT-4o 组合已跑完 117 案，75 条案例报警中 20 条命中，根因去重 16/171。Luna 组的 163 份裸 JSON 均被原解析器跳过，报警 0。 |
| [269](269-trace-luna-json/REPORT.md) | TRACE 裸 JSON 兼容敏感性实验 | 复用 Luna 原始识别回执。3,699 个候选、101 条案例报警，命中 30/171。与原始 GPT-4o 共同命中 13 个，三组合计约 35.17 美元。 |
| [270](270-comparison-precision/REPORT.md) | Scanner、ACTaint 与 TRACE 独立误报归并 | 四组按登记 GT 与独立误报计算已裁决 Precision。Scanner 的 38 条误报记录在各 Detector 内归为 27 组，跨 Detector 合并 1 组后为 26 个独立误报。 |
| [271](271-pending-precision/REPORT.md) | 四组 Precision 的待裁复核 | [最终裁决](271-pending-precision/alp-claim-decision.json)将 ALP claim 计为 FP，6 项全部结案。Scanner、ACTaint、TRACE GPT-4o 与 TRACE Luna 的已裁决 Precision 为 81.99%、50.61%、25.00%、46.15%。只读复算用 `uv run --offline python experiments/271-pending-precision/close_alp.py`。 |
| [272](272-e2-gt-rescore/REPORT.md) | Visor、Quixotic 两项 E2 发现准入后的统一 GT 重评 | Registry 256，四组按 173 个根因评分，Scanner 命中 134 个，Precision 134/163；E2 预设目标 8/8，新增发现 2 个。 |
| [273](273-authorization-definition-review/REPORT.md) | 操作级授权不一致定义的全量正反例复核 | Registry 256 的 173 个独立根因中，164 个符合、6 个条件成立、3 个定义外；53 个排除案例独立复核，其中 3 个符合定义。 |
| [274](274-authorization-scope-rescore/REPORT.md) | 按 164 个确认根因重算 Precision 和 Recall | Scanner 命中 129 个，Precision 81.65%，Recall 78.66%。ACTaint 和两组 TRACE 分别命中 81、16、30 个。 |
| [275](275-overgrant-distribution/REPORT.md) | 148 个纯过授根因的工具效果及抢跑占比 | 业务首设 29 项，其中 26 项来自补录；Scanner 全集命中 119/148，在独立于操作顺序的子集命中 84/110。 |
| [276](276-overgrant-cohort-audit/REPORT.md) | 论文越权范围与全部排除理由 | Registry 256 的 173 个根因保留 156 个，逐项说明其余 17 个，并复核历史排除目录 53 案；Bean 建议恢复准入。 |
| [277](277-bean-tool-comparison/REPORT.md) | Bean V-1 单案补测 | Scanner（E1 家族外命中）、ACTaint 命中根因；TRACE 原始两组无最终报警，Luna 兼容组报对入口但未报对根因。该次运行未预设家族归属。 |
| [278](278-e1-bean-target-set/REPORT.md) | E1 目标集加入 Bean V-1 | 复用 277 的同根因回执，Bean 计目标 TP。原开发集命中 6/6，扩展后命中 7/7。 |
| [279](279-paper-overgrant-evaluation/REPORT.md) | Registry 257 论文主评测 | 157 个越权根因，五组工具、十二个 Detector 的重评分数与逐项对照。 |
| [280](280-public-overgrant-expansion/REPORT.md) | 2024-10 至 2026-10 的公开越权数据集扩充 | 1,241 条来源已裁决，窗内候选清零。registry 403 确认 148 个窗内根因（147 新增、1 已在原库），实验合并清单为 304 个。registry 405 将全部新增材料（另含旧窗 Union Finance M-03）移至[待人工复核区](../datasets/pending_review/README.md)，论文正式样本仍为 157 个根因。 |
| [281](281-scanner-source-readiness/REPORT.md) | Scanner 0.3.1 的数据集源码审计 | registry 405。23/118 个正式案例的本案目录无法完全生成类型 AST；用本地历史依赖重编，172/172 个生产或依赖文件通过。待复核区 146/147 案有本案无法解析的导入。[逐项目清单](281-scanner-source-readiness/PROJECTS.md) |
| [282](282-scanner-source-intake/REPORT.md) | 历史源码拉取与生产范围验收 | 补齐正式库 23 案的编译依赖及 2 案的下游实现。23 个待复核事件通过验收。124 个 Code4rena 案例中，113 案完整可用、3 案局部可用。[源码入口](../datasets/scanner_inputs/README.md) |
| [283](283-scanner-r405-evaluation/REPORT.md) | 独立 Scanner 0.3.1 对正式库和扩充候选的重新检测 | registry 405，267 个生产输入包已测试。正式库命中 106/174（论文主集 101/157），窗内扩充候选匹配 5/147，旧窗补录 0/1。[逐根因核对](283-scanner-r405-evaluation/ROOTS.md) |
| [284](284-scanner-audit-scope/REPORT.md) | Scanner 0.3.2 按独立的历史审计范围复测 | registry 405，265 案、191 个构建。论文 92/157，正式库整体 98/174，窗内待复核 7/147。 |
| [285](285-target-gt-alignment/REPORT.md) | 120 个家族目标的开发成绩与审计范围复扫对照 | 87 项两轮命中，30 项仅开发阶段命中，3 项两轮未命中。逐原命中 Detector 核对范围、候选和裁决。 |
| [287](287-scanner-auxiliary-evidence/REPORT.md) | 历史 Scanner 分析实际使用的源码外证据 | registry 405。可验证 8 个项目，其中 6 个使用实例指向；逐项区分选源、检测、二审与事后复核。 |
| [288](288-scanner-instance-state/REPORT.md) | Scanner 0.3.4 的实例状态读取与组包验收 | 9 个案例目录，10 个场景；12 条原有依据、4 条未知、1 条显式假设。旧 Yield 回放指纹保持一致。 |
| [289](289-target-static-recovery/REPORT.md) | 30 个旧命中 GT 的静态候选恢复 | 28 个审计构建，问题入口由 6/30 增至 18/30。GFA 的构造关系恢复 3 个 GT，5 组实例状态开关对照的候选位置均相同。 |
| [290](290-a2-scope-state/REPORT.md) | GYM 的审计角色和实例指向对照 | 同一源码上，Pool 仅作依赖时 0/0 个候选，同属生产范围时 1/1 个，两次都通过接口兼容性定位同一入口。 |
| [291](291-project-audit-scope/REPORT.md) | 按项目组织独立核验的部署构建 | 101 个构建归入 81 个项目、84 个场景。GYM 的两份原始部署源码分开时 A2 均无对应候选，合并后两份编译配置都恢复 #13 的同一静态候选。 |
| [292](292-preaudit-miss-triage/REPORT.md) | 重审前的漏报归因与离线对照 | 在原审范围补编译依赖，Connext 和两版 Vader 的 3 个 GT 恢复静态候选。另验证 #115 的组件导入歧义、#173 的证据交付缺口和 #131 的引用编号问题。 |
| [293](293-foundry-project-inputs/REPORT.md) | 多个 Foundry 子项目的原审依赖修复 | PoolTogether 七月原审的 14 份生产文件和 56 份依赖全部可编译，177 条导入经 solc 核对。E3 恢复 #168 的静态候选。 |
| [294](294-target-candidate-review/REPORT.md) | 23 个静态候选 GT 的定向终审 | 18 个项目产生 29 份候选，正常终审后同根因命中 17/23。修复后才出现候选的命中 15/17，原有候选命中 2/6。 |
| [295](295-project-input-recovery/REPORT.md) | 审计范围、历史源码与原编译器复核 | 八项中五项在登记问题函数恢复静态候选。#115 定位到 A2 的地址关系筛选，#116 另有七月原审候选，LAND 缺原始源码。 |
| [296](296-overgrant-evaluation-r407/REPORT.md) | registry 407 的越权数据集与成绩 | 排除 LAND #91 后共 156 个根因。用既有裁决复算，Scanner 命中 127 项。 |
| [297](297-pooltogether-direct-instance/REPORT.md) | PoolTogether #115 的同链部署与 A2 对照 | 两次均使用八月审计的 17 份生产源码。实例状态可解出 Direct，A2 在有无配置时均有 3 个候选，目标入口均为 0。 |
| [298](298-overgrant-evaluation-r409/REPORT.md) | PoolTogether 重复登记清理后的评测 | 109 案、155 个根因。使用冻结裁决复算，Scanner 命中 126 项。 |
| [299](299-recovered-candidate-review/REPORT.md) | 五个恢复静态候选的 GT 的定向终审 | 9 份候选命中 4 个根因。四个历史目标全部恢复，DODO 由 B2 检出。另测的 Vader H-19 在 C2 终审未决。 |
| [300](300-scanner-downstream-context/REPORT.md) | A1、C1 下游实现的组包验收 | Vader 和 Yield 在各自场景下取到下游权限或账本源码，移除绑定时两个入口均停在送审前。 |
| [301](301-overgrant-evaluation-r412/REPORT.md) | 排除 Carrot #36 后的操作级越权评测 | 108 案、154 个独立根因。按冻结裁决复算，Scanner 命中 125 项，C1 命中 4 个目标中的 3 个。 |
| [302](302-downstream-context-retest/REPORT.md) | A1、C1 补齐下游实现后的定向终审 | Vader V1 的 LP 抵押经分流后命中，Yield #173 未决。当前 27 个历史漏报累计恢复 22 个。 |
| [303](303-scanner-037-full-rescan/REPORT.md) | Scanner 0.3.7 全项目范围复测 | 169 个场景复测完成。正式库命中 113/154，已裁 136 个独立 FP，Recall 73.38%、已裁 Precision 45.38%。新窗命中 7/147。 |
| [304](304-b1-fp-attribution/REPORT.md) | B1 的 56 个正式库 FP 与开发选版逐项对照 | 50 项来自扩大后的源码范围，5 项开发时已报，1 项 NFTX 子金库因创建证据缺失而改判。含[逐项回执及裁决](304-b1-fp-attribution/MATRIX.md)。 |
| [305](305-initialization-scope-review/REPORT.md) | 从当前 GT 清单移出 30 个初始化抢跑根因及 EtherCartel #60 | 104 案、127 条 finding、123 个根因。沿用冻结裁决，Scanner 论文选版命中 94 项，B1 命中保留的 5 个目标。 |
| [306](306-scanner-retire-b1/REPORT.md) | Scanner 0.3.8 移出 B1 | 11 个 Detector 在 123 个根因上的论文选版命中 88 项，完整项目扫描离线投影命中 77 项。 |
| [307](307-scanner-037-scope-fp-comparison/REPORT.md) | 0.3.7 的 136 组误报与历史源码范围及 0.3.2 逐组对照 | 80 组的所有报警入口在两套旧范围均缺实现，80 组均在 0.3.2 全项目扫描中出现。0.3.2 合计已报过其中 126 组。 |
| [308](308-b3-initialization-filter/REPORT.md) | B3 首次初始化静态筛选 | 重测 91 个项目场景，B3 家族 TP 保持 5/5，4 个 Other_TP 均保留，独立 FP 从 34 降至 11。 |
| [309](309-b3-atomic-initialization/REPORT.md) | B3 工厂原子初始化证明 | 同范围内排除 NFTX 两组独立误报，FP 从 11 降至 9，保留 5/5 个家族目标和全部 4 个 Other_TP。 |
| [310](310-finite-role-graphs/REPORT.md) | 四类角色授权图的精确判定边界 | 编译反例区分政策缺失与参数合并。显式政策的等值守卫子语言每种效果绑定穷举 1,218 张图，另核对五个正式根因的生产源码。 |
| [311](311-production-role-graphs/REPORT.md) | 从生产源码核对角色图上的授权范围 | 五个原项目 12 组对照得到 6 个绑定缺口、4 个已绑定和 2 个待核，缺口对应 5 个已知根因。另验证了签名绑定实际收款人的三方代交。 |
| [312](312-role-graph-coverage/REPORT.md) | 五种受保护决定在全部现有 GT 上的表达能力 | 123 个根因中 57 个直接表达、25 个部分表达、41 个超出范围。七个新增场景的 7 条 GT 路径和 7 条合法对照经编译和二值求解均符合预期。 |
| [313](313-role-graph-project-solve/REPORT.md) | 五种决定从完整项目输入自动编译、构图与求解 | 91 个场景、100 份编译配置，实际执行 7,276 次 Z3 检查。按登记配置执行宿主字节码及同根因证据命中 32/123，其中先前直接项为 32/57，含仅类型命中为 33/57。 |
| [314](314-role-graph-local-account-index/REPORT.md) | 从同帧配对划拨识别权益账本的账户索引 | 全部 91 个场景重编译、求解后，Vader #133 按 member 扣减命中，反向扣 caller 自有份额判无风险。原有 32 个严格命中全部保留，本轮为 33/123，E1 直接项为 7/12。 |
| [315](315-role-graph-regression/REPORT.md) | 真实合法扣减与触发规则的误报回归 | 36 笔真实扣减中消除 3 个原误报，8 笔合法构造中新增 2 个并消除 2 个。88 个项目入口的日常回归中位 0.85 秒，全部源级 IR 的求解与全编译结果逐入口一致。 |
| [316](316-scanner-0310-system-rescore/REPORT.md) | Scanner 0.3.10 完整项目成绩复算 | Registry 412 修订 2，77/123 个 GT 命中，92 组独立 FP，19 组待核。B3 消除的两组 NFTX FP 仍由 B2 报出。 |
| [317](317-credit-decider-panel/REPORT.md) | 权益增记局部二分类与同候选静态对照 | 两种上下文各判对 13/13。补齐 push 后两组都命中 #13、#31；Decider 在 9 笔合法写入中增加 1 笔 FP，涉及的误报入口数仍为 2。 |
| [318](318-role-only-credit-funding/REPORT.md) | 按付款与收款角色匹配增记依据 | 回放 13 笔写入，保留 2/2 个增记 GT，9 笔合法操作上的 FP 从 3 减至 1。 |
| [319](319-credit-external-payee-survey/REPORT.md) | 出资去向与记账合约分离的频度 | 10 个直接 E3 根因中 1 个有该正常路径；同库至少 6 个协议、8 种同笔业务出现角色分离。 |
| [320](320-credit-bound-payee-regression/REPORT.md) | 具备源码绑定的外部收款专项回归 | 4 个入口的 E3 报警位置 11 → 9、有报警入口 4 → 3；仅手续费不能放行本金，既有回归根因 35/35 保留。 |
| [321](321-source-payee-extraction/REPORT.md) | 从源码恢复两处外部收款绑定 | 枚举两个开发项目 253 个生产函数定义，两处目标均自动匹配，只有 Vader 检查付款返回值。 |
| [322](322-e3-auto-payee-regression/REPORT.md) | E3 自动绑定外部收款方 | 两处 FP 自动消警，外部手续费不能单独放行本金，保留 35/35 个既有 TP。 |
| [323](323-decision-coverage-graph/REPORT.md) | 依据覆盖具体决定的最小图 | 同一匿名图规则命中五族各一处原缺陷，7 个真实受覆盖决定与 6 个图对照均符合预期。 |
| [324](324-scanner-authorization-graph/REPORT.md) | Scanner 默认五族授权–操作图 | 55 次项目扫描，五处开发根因和七个合法决定均符合预期，保留 35/35 个严格 TP。36 笔合法扣账仍有 10 笔误报。 |
| [325](325-direct-root-baseline/REPORT.md) | 57 项直接根因回归基线 | 45 场景 51 配置；严格 36 项，加入部署实例 37 项，另有类型命中 1 项。 |
| [326](326-account-clear-probe/REPORT.md) | E1 账户清零与权益语义 | 局部结构恢复 #34，也误报公开统计计数器，作为实验对照保留。 |
| [327](327-redeemable-account-use/REPORT.md) | 从实际兑现用途抽取账户权益 | 默认 E1 恢复 #34，纯源码严格 37/57。68 次项目扫描逐图回归。 |
| [328](328-instance-evidence-ablation/REPORT.md) | 跨合约实例事实与调用帧角色 | 3 对项目扫描、263 项决定均无变化。独立抽取区分了同一扣减账户在两个外层入口的来源。 |
| [329](329-cross-frame-account-decision/REPORT.md) | 布尔返回与跨帧账户决定 | Vader 成员抵押取得普通测试条件见证，本人借款受覆盖。默认 68 次扫描保留 3,906 项既有判定。 |
| [330](330-custody-asset-choice/REPORT.md) | 配置收款人与资产处置权 | #12、#52 新增纯源码实验见证，6 个真实合法入口中公开归集误报 1 个。 |
| [331](331-scalar-claim-transfer/REPORT.md) | 独立提款依据与标量权益转记 | Maple #105 新增源码见证。真实修复版本仍有 2 个入口误报，余额和应付额的一致性分别消融。 |
| [332](332-collection-path-semantics/REPORT.md) | 集合校验与受保护效果的成功路径 | #35 新增纯源码见证。10 个真实空批次对照没有生成决定，3 个改名鉴权对照通过不可变身份关系恢复。 |
| [333](333-reserve-asset-identity/REPORT.md) | 储备与兑付资产身份 | Vader 新增一个纯源码根因，两个正常提款入口受覆盖，部署登记替代资产的构造策略仍有一类 FP。 |
| [335](335-unified-extraction/REPORT.md) | 四项语义抽取进入同一默认扫描管线 | 同版重测 42/57，37 项保留，5 项新增。68 次扫描与对照，合法入口按证据单列。 |
| [336](336-authority-source-and-use/REPORT.md) | 以登记、结算和实际交付恢复权限依据 | 已有 68 份扫描按源码同根因复核为 45/57。报告列出剩余 12 项的证据与优先级。 |
| [337](337-full-cohort-graph/REPORT.md) | 同一授权图覆盖论文全量 GT 的实际结果 | 复用 66 份同版配置并补跑 34 份，严格覆盖 45/123，开发集外新增 0/66。 |
| [338](338-full-decider-replay/REPORT.md) | 补齐全部 Decider 回执后重跑论文全量 GT | 656 份新回执已验证，45/123 全部保留，开发集内、外均新增 0 项。 |
| [339](339-ledger-authority/REPORT.md) | 额度消费、扣账与入账的授权关系 | 同口径报告行 3231 → 2848，同根因覆盖 45/123。 |
| [340](340-claim-funded-payout/REPORT.md) | 以已入金账户权益的扣减授权本次兑付 | 两个真实宿主快速重放 9 个决定，阶段验收总报警 2848 → 2847，同根因覆盖 45/123。 |
| [341](341-scoped-transfer-authority/REPORT.md) | 单项所有权与委托对实际转记的授权 | 8 份配置专项 449 → 383，面板内 6 个同根因 GT 全部保留。 |
| [342](342-transfer-credit-authority/REPORT.md) | 从同账本的已授权扣款解释转账增记 | 179 条目标消掉 32 条，25 份配置 1343 → 1294，20 个原根因全部保留。 |
| [343](343-account-field-use/REPORT.md) | 从兑付与提现条件识别账户字段 | 面板命中 11 个 GT，保留 9 个，新增 #7、#110，限定角色的对照有 1 个 FP。 |
| [344](344-dev10-full-retest/REPORT.md) | dev10 论文全量复测与 FP 复核基线 | 100 份配置报出 2742 条，命中 47/123，原有 45 个全部保留。[全量排名](344-dev10-full-retest/RANKING.md) |
| [345](345-maia-dev10-fp-review/REPORT.md) | Maia DAO 的 208 条 dev10 报警逐项复核 | 179 条明确 FP，6 条消警依赖实例绑定，22 条证据不足，1 条人工匹配 #99。本人领取解释其中 52 条 FP。 |
| [346](346-account-quota-settlement/REPORT.md) | 从本次额度消费与付款识别本人领取 | Maia 消除已裁 52 条 FP，208 → 156。38 份配置 1451 → 1399，47 个既有 GT 全部保留。 |
| [347](347-cross-project-quota-review/REPORT.md) | Maia 以外的本人额度兑付 FP | 98 份配置共 2502 条报警，复核 435 条。19 条同量兑付、47 条需份额或奖励等语义，占 19 个项目标签。 |
| [348](348-stratified-authorization-review/REPORT.md) | 按项目和决定分层复核剩余报警 | 2,099 条中复核 278 条。188 条明确 FP、18 条已知 GT 报警、72 条证据不足。持有人指令解释 41 条，其中 22 条涉及账户额度。 |
| [349](349-account-write-decider/REPORT.md) | 账本写入何时需要 Decider | 三个真实文件有 23 个写入，8 个辅助调用归并为 4 个静态可解实现。Backd 仅 1 处可确认当前余额扣减，图重编 63 → 63。共用上下文的双问题用量 410 → 302 输入 token。 |
| [350](350-snapshot-debit-writeback/REPORT.md) | 默认抽取同一账户旧值的扣减写回 | Backd 第 168、230 行改判为扣减，第 169 行有同量关联，仍报风险。Backd 63 → 63，BancorNetwork 7 → 7，#55 保留。 |
| [351](351-ledger-transfer-instruction/REPORT.md) | 来源账户能否指定转记的收方 | Backd 第 168、169 行在本人、合法代理路径均消警，63 → 61；#55 同根因保留。 |
| [352](352-transfer-rule-scope/REPORT.md) | 已裁转账误报的实际覆盖范围 | dev13 在 12 份配置、15 条已裁转账 FP 中消掉 1 条。Backd 剩余 61 条中 37 条来自奖励检查点。 |
| [353](353-committed-transfer-authority/REPORT.md) | 成功路径上的转账指令权 | dev14 在同组 15 条中累计消掉 5 条。13 份配置 587 → 581，无新增，面板内 12 个 GT 保留。 |
| [354](354-shared-operation-facts/REPORT.md) | 五族共享操作事实及权益结算 | Backd 126 个入口单开与合开一致，报警 61 → 51。旧面板 12/12 个 GT 与额外的 #13 保留。 |
| [355](355-checkpoint-holdout/REPORT.md) | 两种独立奖励结算的留出回归 | HPAY 与 TrustPad 两处结算起点均未被 dev15 识别。开启或关闭规则，5 + 10 条目标 E3 误报全部保留。 |
| [356](356-account-claim-checkpoint/REPORT.md) | 同账户可领额与结算基准 | 开发目标误报消掉 6/15，两个不同源留出消掉 0/8，45 份配置保留已知 47 个 GT。 |
| [357](357-decision-and-basis-review/REPORT.md) | 授权图已裁 FP 的逐决定复核 | 六个项目各复核一条。三条建错受保护决定，三条遗漏已有依据，后者逐项绑定后原规则均可消警。 |
| [358](358-decision-influence/REPORT.md) | caller 影响受保护决定的源码门槛 | 三个指定 FP 决定全部消除，三个项目 56 → 48，12 份配置保留预选的 10 个独立 GT。 |
| [359](359-three-project-alert-review/REPORT.md) | 三项目 dev17 剩余 48 条逐决定复核 | 41 条明确 FP、2 条完整 GT、1 条部分根因、1 条登记外来源风险、3 条证据不足。 |
| [360](360-scoped-authorization-bases/REPORT.md) | 入口身份、出资及本人兑付的授权依据 | 默认 dev18 三项目报警 48 → 30，消除 18 条已裁 FP，12 份配置保留 10 个同根因 GT。 |
| [361](361-other-project-fp-review/REPORT.md) | 其他项目的 dev18 误报及签名授权复核 | 9 份配置匹配 15 条历史 FP。7 个项目的 11 条签名额度误报中，8 条缺签名依据，3 条误识别操作。 |
| [362](362-principal-and-operation-scope/REPORT.md) | 全库授权主体、作用域与匿名图可区分性 | 100 份配置 2,580 → 2,578，47 个 GT 均保留，7 条已裁 FP 在同一效果处消警。 |
| [363](363-semantic-first/REPORT.md) | 语义提议前置与图求解 | 20 个真实入口 37 → 31 条报警，预选 FP 消掉 1/14，3 个同根因 GT 命中。 |
| [364](364-owner-and-payment/REPORT.md) | owner 权限域与付款人的受益人选择 | dev20 同一面板默认 37 → 33，语义先行 31 → 24，7 条同根因报警、3 个独立 GT 保留。 |
| [365](365-semantic-write-decisions/REPORT.md) | 账户写入的语义裁决与 caller 影响证据 | 语义先行模式在五个入口消掉 P404NFT L129 的误报，#31、#72、#133 的五条原报警保留。 |
| [366](366-scoped-transfer-checks/REPORT.md) | 代扣额度、NFT 转移批准及账户选择 | 九个入口 14 → 9，Backd 的账户选择保警，Talos 及 P404NFT 五条误报消失，三个 GT 保留。 |
| [367](367-typed-authorization-graph/REPORT.md) | 两类节点、七种有向边的正式构图与求解 | 九个已审入口的 17 项决定、9 条报警及三个 GT 保留，另以两个协议的五份配置检查真实图重放。 |
| [368](368-authorization-rule-alignment/REPORT.md) | 六项授权规则的实现对齐与同口径复测 | 七配置 269 → 280，旧报警全部保留，三个 GT 原根因及 Talos L97 取证经重编和匿名图重放复核。 |
| [369](369-role-operation-authority/REPORT.md) | 角色维护、守卫支配与操作级 Decider | 九个入口报警 10 → 9。Stax L216 生成 B，收费对照与三个 GT 保留 |
| [370](370-dev25-full-backtest/REPORT.md) | dev25 全库离线基线与七配置回执补齐 | 全库离线 99 份报告、1,945 条报警、31/123 个 GT。七配置补齐 1,481 份回执后有 463 条报警、8/19 个 GT；142 条已裁 FP 中消警 37 条。 |
| [371](371-control-plane-declarations/manifest.json) | 控制面声明用途的在线分类 | 15 份配置共 617 份有效回执。583 份有二元参照，548 份相符，34 份暂缓裁决。T4 报警指标尚未测量。 |
| [372](372-q1-minimal-auth-graph/README.md) | Q1 单路径资金流与授权覆盖 | 冻结回归 23/23。r412-v4 的 28 个 Q1 GT 中 26 个判为可疑。单函数盲抽完成 5/6，五份产物均与预期相符。 |
| [373](373-q1-blind-astra-eval/REPORT.md) | Q1 两套语义单函数全盲抽评测 | 48/48 完成，43/48 与预期吻合。GT 召回 25/28，修复与标准协议特异度分别为 7/8、11/12，其中 OpenZeppelin 8/8。合并负例 FPR 2/20（10.0%）。 |
| [374](374-q1-cross-contract-paths/README.md) | Q1 跨合约执行流与独立上下文建模 | 已合并 48 项冻结案例与 5 条独立上下文部分模型。默认闭合时 1 条路径不可行、4 条已编码出边由 R0 覆盖；开放名单仅改变第 1 条的判定。 |
| [375](375-q1-blind-reval-full-context/README.md) | Q1 完整生产上下文独立重抽 | 第二轮 14 条部分模型逐条复算，6 SAFE、8 SUSPICIOUS；与 373、374 合并为 67 项展示。 |
| [376](376-q1-unified-blind-eval/REPORT.md) | Q1 统一规格与三案定向复验 | R1 命中 39/42；R2 三案均报警，实派命中 42/42，GT 25/25、修复与对照误报 0/17。联合主基准 47/47，另 2 包暂挂。 |
| [377](377-q1-mainstream-lowfp-eval/README.md) | Q1 主流协议误报留出集 | 9 个家族的 12 个生产入口，案例级误报 R1 4/12、R2 1/12。四包复验 19 条路径，合并主基准 58/59。[复核报告](377-q1-mainstream-lowfp-eval/REPORT.md)；[R2 冻结验收](377-q1-mainstream-lowfp-eval/R2.md#冻结验收结果) |

## 实验 09 的有效入口

实验 09 顶层 README、manifest 和 CONTINUE 是早期父运行的历史记录；本次不覆盖它们。最新交付入口：

- [最终报告](09-authorization-obligations/runs/20261023T021245Z-adjudication-closeout/REPORT.md)
- [最终状态与限制](09-authorization-obligations/runs/20261023T021245Z-adjudication-closeout/CONTINUE.md)
- [离线复算说明](09-authorization-obligations/runs/20261023T021245Z-adjudication-closeout/REPRODUCE.md)
- [与已保存历史基线的比较](09-authorization-obligations/comparisons/20261023-historical-baselines-v1/README.md)

研究裁决不回写用户分类库。固定版本只对其核验目标作为负例；未知、证据不足和范围排除不能当作正确拒报。

## 新实验的数据入口

新实验从 [`datasets/manifest.json`](../datasets/manifest.json) 和 `test_cases/<case_id>/buggy/` 中登记的源码构建输入。只读入口 `PYTHONPATH=experiments/_shared uv run --offline python -m src.detection.curated` 默认选取测试案例；加 `--all-statuses` 才包含排除案例。它会校验 manifest 关联的元数据、HTML 与源码 SHA-256，不调用模型。输入仅包含登记的源码及中性上下文，不保证是可编译项目或完整 import closure；缺源码案例不能生成检测输入。

每个新实验需保存数据 manifest 的固定快照，记录其 SHA-256、稳定样本身份、筛选条件和每个实际输入源码的 SHA-256。历史 V1 登记和原布局保留在冻结归档中，核验时仅在临时目录恢复；历史实验 01–09 的输入和结果保持冻结。`fixed/` 中的版本只有完成目标与范围核验后才可作为对应实验的修复负例。

## 只读核验

在仓库根目录只读核验历史 checkpoint 和实验 05–09：

```sh
uv run --offline python experiments/_shared/verify.py
```

核验范围包含实验 09 时，先按[冻结产物归档说明](../misc/archives/frozen-artifacts-2026-12-09/README.md#实验-09)恢复其运行文件。

可加 `--experiment 05` 等参数单独选择。核验器依赖原先获取的源码归档，缺少时会报错。所需旧布局只在临时目录构造。根目录的 `uv run --offline pytest -q` 运行 [testpaths 指定的测试](../pyproject.toml)。

其他编号按本表链接进入对应报告或运行说明。只读检查 63–65 时，可将清单登记的输入文件 SHA-256 与实际文件比对，按需查阅报告对应的矩阵。63 和 65 的 `build.py`、64 的 `classify.py` 都会写回实验产物，如需复算，使用独立副本。实验 25 的冻结材料只有设计和样本配置。
