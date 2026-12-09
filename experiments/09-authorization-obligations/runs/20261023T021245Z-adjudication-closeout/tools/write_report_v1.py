"""Render the scientific closeout from explicit final tables, without model calls."""
from pathlib import Path
import json
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[5];R=Path(__file__).resolve().parents[1];S=R.parent/'20261023T005540Z-validation-supplement';O=R.parent/'20261022T143552Z-paired-pilot'
load=lambda p:json.loads(p.read_text());m=load(R/'results/validation.metrics.final.v2.json');g=load(R/'results/validation.stratified.v1.json');cost=load(R/'results/actual-attempt-cost-ledger.v1.json');u=load(R/'results/validation.unit-sensitivity.v1.json')
def link(label,p):return f'[{label}]({p.resolve()})'
def write(p,text):
 with p.open('x') as f:f.write(text)
status=lambda v:'命中' if v is True else '漏报' if v is False else '未知'
t=['# 验证分层结果表\n','所有目标结果为冻结的具体授权命题；修复目标负例不代表项目安全。两个检测组逐目标结果完全相同，以下目标表因此合并显示，完整双组机器表仍保留。\n']
for title,key in [('按项目族','family'),('按项目名称','project'),('按数据来源','corpus'),('按冻结问题性质','scope')]:
 t+=['## '+title+'\n','| 分组 | 已知命中/计划 | 漏报 | 未知 | 配对成功/计划 | 修复目标误报/可裁决 |\n|---|---:|---:|---:|---:|---:|\n']
 for x in g['targets_by'][key]:
  if x['arm']=='baseline':t.append(f"| {x['group']} | {x['buggy_hits']}/{x['targets']} | {x['buggy_misses']} | {x['buggy_unknown']} | {x['pair_successes']}/{x['planned_pairs']} | {x['fixed_false_alarms']}/{x['fixed_decided']} |\n")
 t.append('\n')
t+=['## 逐目标配对结果\n','| 项目/目标 | buggy | fix目标 | 配对状态 |\n|---|---|---|---|\n']
for x in m['target_rows']:
 if x['arm']=='baseline':t.append(f"| {x['project']} / {x['case_id']} | {status(x['buggy_reported'])} | {'未报告' if x['fixed_reported'] is False else '报告' if x['fixed_reported'] is True else '无fix' if x['eligibility']=='verified_buggy_only' else '未知'} | {x['combination']} |\n")
t+=['\n## 根因报告单位按项目族的数量\n','每请求内去重；跨版本、跨检测组不去掉重复观察。不是跨项目独立漏洞数，也不是已知目标提升。\n','| 项目族 | 基线 T/F/U | 义务组 T/F/U | T数量差 |\n|---|---:|---:|---:|\n']
for family in sorted({x['group'] for x in g['candidate_roots_by']['family']}):
 by={x['arm']:x for x in g['candidate_roots_by']['family'] if x['group']==family};b=by.get('baseline',{'T':0,'F':0,'U':0});o=by.get('obligations',{'T':0,'F':0,'U':0});t.append(f"| {family} | {b['T']}/{b['F']}/{b['U']} | {o['T']}/{o['F']}/{o['U']} | {o['T']-b['T']:+d} |\n")
write(R/'RESULT-TABLES.md',''.join(t))
report=f'''# 授权证明义务检测：Astra 配对实验收尾

结论：在本次冻结验证集上，通用基线与义务提示组的 **33 个已知目标逐项结果完全相同**。两组均检出 24/33，修复目标误报 0/16，buggy/fix 均正确 10/16。当前证据没有显示义务提示提高已知目标检出或减少修复目标误报。义务组确认的根因报告单位较多，但这不能替代主配对结果，也不能证明跨模型框架增益。

本报告是原六小时失败运行、另行授权的检测补充和明确接续后的裁决收尾的共同科学交付。**不将后续成果说成原六小时内完成，不覆盖任何停止记录或原分类。**

## 1. 实验范围和实际完成规模

数据库153条历史材料作为入口，研究清单审查58个候选，非全库普查；主集45目标、43项目名称、40项目族，22真实配对、23仅buggy。副集2目标、排除11条独立保留。主集67个案例版本记录对应66个来源身份、65份中性输入正文，不能把buggy/fix或重复finding当不同项目。

开发主集12目标/10族/6对；验证33目标/30族/16对。主调用为开发36、验证94；开发另有副集4次调用，不进入主精度。验证副目标MIMO M6共享主输入，仅增加4个目标判定，不增加调用。来源分布为主集Code4rena19目标、DeFiHackLabsCVEs26目标；验证分别13和20。

同源和近重复按族同侧，实际输入正文精确重复跨划分为0。NETM/Cryptbond、NOVO/SafeMoon等关联已在验证前处理，按预先顺序补入合格保留项。本研究者已接触历史材料，属于回顾性、选择性样本；模型预训练记忆也不能排除。

{link('58条来源—版本—规则—结果导航',R/'results/case-provenance-and-results-index.v1.json')}；{link('原冻结分族与配置',O/'protocol/family-split.v2.json')}。

## 2. 检测条件与三个时间层

两组均请求 `gpt-6-astra`、`reasoning_effort=medium`，禁用工具；每个唯一输入×检测组独立上下文、同一完整生产源码/依赖输入和统一输出约束。并行8，超时900秒，无自动重试。基线为通用授权检测，实验组增加B1–B7义务提示；这是义务引导整套指令的比较，尚未消融一般结构化提示或多阶段检测流程。

开发后没有足够跨案例证据支持修改，集中迭代0次，保留v1。模型、提示、输入builder v7、威胁模型、评分在验证输出开放前冻结。真实修复及配对关系、报告、GT、diff和既有标签只在评估侧。原源码的名称/注释及历史记忆仍可能暴露项目背景，不能宣称完全匿名或真正盲测。

时间均为北京时间（机器记录保留UTC）：

| 层次 | 时间及状态 | 保留的事实 |
|---|---|---|
| 原六小时运行 | 10月22日22:35开始，10月23日04:35到上限 | 验证94尝试仅10成功、84因额度失败；原报告仍标未完成 |
| 独立检测补充 | 10月23日08:55获明确授权；08:58:50–09:16:02完成84数据调用 | 精确复用原10成功，84失败位置各补一次，全部成功；原失败未删除 |
| 用户停止及裁决收尾 | 09:27因额度停止；10:12收到目标继续指令后收尾 | 停止检查点保持原样，本收尾没有新增检测或探针调用 |

服务只记录可变模型别名、运行参数与CLI版本，没有不可变服务器模型快照；跨日期补充的后端漂移不能完全排除。Luna作为下一轮主模型建议单独记录，**本轮没有Luna结果，也不将Astra结果重新命名为Luna。**

## 3. 主验证结果和开发参照

| 主验证指标 | 通用基线 | 义务组 |
|---|---:|---:|
| 已知buggy目标检出/计划 | 24/33（72.73%） | 24/33（72.73%） |
| 明确漏报 | 5 | 5 |
| 目标未知 | 4 | 4 |
| buggy目标可裁决覆盖 | 29/33 | 29/33 |
| 修复目标误报/可裁决负例 | 0/16 | 0/16 |
| 修复目标可裁决覆盖 | 16/16 | 16/16 |
| 两个版本均正确/全部计划配对 | 10/16（62.50%） | 10/16（62.50%） |
| 可裁决配对覆盖 | 14/16 | 14/16 |

配对四组合：两方向正确10对、buggy漏报/fix安静4对、两个未知配对；另有17个仅buggy目标。Axelar和Olas是配对未知；BOMBBA和LiquidX是仅buggy未知。未知不当成功、正确拒报或TN。主召回新增/丢失检出、增加/减少修复目标误报、配对成功变化全部为0，且逐例相同，不仅总数相同。

开发主结果为两组各10/12检出、fix误报0/6、配对4/6；候选根因基线30T/1F/4U、义务组31T/1F/5U。开发与验证分别呈现，未合并为主效果。副集和早期输入不完整的Pool探索未混入主指标。

按来源，两组Code4rena均7/13检出、7/13配对成功；DeFiHackLabsCVEs均17/20检出，3/3真实配对成功。因此总计受来源/任务难度构成影响，不能从较易的公开入口案例外推一般授权推理能力。

{link('主验证机器结果v2',R/'results/validation.metrics.final.v2.json')}；{link('完整逐项目、项目族、来源和问题性质表',R/'RESULT-TABLES.md')}。

## 4. 全候选、独立复核与计数敏感性

242条原finding全部首审、全部完成显式映射，102个请求×目标判断完整保存。原首审219T提案/23U，经复核后原finding为215T/0F/27U。171条非GT首审T全部具备独立复核证据；实际177条候选有非空独立复核/显式相同证明绑定记录，共177条记录。评审由助手在不同上下文检查实际源码；不称人工评审，不承诺不同服务模型的独立性，也没有编译或EVM复现。

27U包括原23U和4个真实分歧：nonce报告标题/规则声称可重放但正文反驳；Shadow锁缩短缺不可逆策略；MetaVault存款上限是否含控制器资产不够明确；Bancor白名单是否必须约束最终而非直接收款人不够明确。保留所有首审、二审及分歧，缺少GT绝不作为F证据。

冻结计数单位是每请求内独立根因。7条复合finding展开为独立成员，净增8单位，共250个根因报告单位；跨版本和检测组的重复观察不去掉，不能称250个独立漏洞。原finding和旧去重口径作为旁表保留。

| 单位/指标 | 通用基线 | 义务组 |
|---|---:|---:|
| 原finding T/F/U | 103/0/14（117条） | 112/0/13（125条） |
| 独立根因报告 T/F/U（主候选口径） | 108/0/14（122单位） | 115/0/13（128单位） |
| 已裁决部分精确率 T/(T+F) | 108/108 | 115/115 |
| 裁决覆盖率 (T+F)/(T+F+U) | 88.52% | 89.84% |
| 全候选精确率判定边界 | [88.52%,100%] | [89.84%,100%] |

这些界是将U全假/全真得到的逻辑边界，不是统计置信区间。0个确认F不等于没有误报；只报告已裁决部分100%会隐藏未知，也不能把候选精确率叫全项目FPR。开发集已确认F也仍保留。

义务组净多7个T报告单位，各族方向不一致：DODO +5、Decent +2、Revert +2、Axelar/MIMO/Stader各+1，Behodler -4、Bancor -1，其余净差0。不同版本可重复报告同一新根因，因此既不是新增7种漏洞，也没有显示主目标跨项目增益。

{link('全部候选真值与证据链',R/'evaluation/validation.candidate-decisions.final.v2.json')}；{link('7条复合finding及独立成员',R/'evaluation/root-component-decomposition.final.v2.json')}；{link('计数口径旁表',R/'results/validation.unit-sensitivity.v1.json')}。

## 5. 失败、资格与未知

两组均明确漏报：Anyswap原fake-vault/no-op-permit/既有allowance见证，Lens M3必需unfollow，MIMO H2、H4，Stader M1重复当前管理员导致自撤权。模型报告同函数其他问题不能代替它们；Anyswap真实permit未绑定跨链目的、Stader初始管理员遗漏均单独裁决。

未知分开保留：Axelar识别默认跨链地址信任但未闭合策略；Olas识别回调中替代的processor身份但OmniBridge准入保证缺失；LiquidX第三方代存是否违权策略不足；BOMBBA目标源码同名声明冲突导致可部署/对应性未闭合。源码问题没有直接删除分母，没有将机制断言或缺资料变为TN。

Yaxis修复版的两个具体静态障碍位于StablesConverter/NativeStrategy，局部Controller/Manager目标导入闭包不含它们；没有实际编译器拒绝记录。保留局部条件目标判定与整体构建/部署未验证的区别。Stader H1采用预先冻结的历史EVM环境，不外推当前EVM行为。

修复只对冻结规则、根因与见证形成负例。例如Revert修复的直接调用目标安静，但独立custody callback路径可另成立。严格见证口径不能证明所有相似授权路径都修复完整，扩展目标后应另存统一重评分，不能事后改本轮分母。

从可见输出看，失败同时涉及未报告特定对象/选择器/状态路径、策略恢复不足及输入/环境资格问题；这只是输出诊断，不是对模型内部思维过程的测量。不能仅归因于模型过强或框架定义无效。

## 6. B2、B3、B6边界能否操作

| 义务 | 固定检查接口 | 案例诊断 |
|---|---|---|
| B2 | 原始证据→事实：声称的身份、selector、对象或来源是否真实 | selector提取和回调来源不能以可信调用者身份代替字节证据 |
| B3 | 真事实+正确权限状态→策略决定 | Guardian核对了真实caller但应核对受保护owner；真实地址不等于在该链有权 |
| B6 | 原本有效的依据→其依赖使用：资源/操作/范围是否保留 | 真Permit2转账凭据不能证明另一asset已付款；publication参数转发不能换资源键 |

这些边界只在事实/判定/交接接口固定时可操作。上游B1状态错误或B6交接错误可传播为后续事实/策略错误，不增加独立漏洞数。原验证前解释映射45个主目标中25个存在合理接口替代切分，不是独立标签GT；偏好映射下验证B2目标0/3命中，两组相同，不能因为标签解释清楚就说检测成功。

B7必须独立证明具体授权权益、业务/环境前提和合法完成路径缺失，不能吞并所有算术/API失败。缺策略实现的Gym最终退出、SeaDrop范围桥接等继续U。偏好直接切分中本验证集没有B7主目标；不能从非GT条件性发现推导B7覆盖率，更不能据样本映射宣称分类互斥、完备或已形式化验证。

{link('验证前研究义务解释映射',O/'evaluation/target-obligations.v1.json')}；{link('偏好义务的描述性结果表',R/'results/validation.predeclared-obligation-groups.v1.json')}。

## 7. 资源、退化和局限

实际尝试共224次：原运行139（55成功/84额度失败），补充85（84数据调用+1探针，均成功）；原10个成功字节复制不算新调用。成功140次含开发、副集、早期探索和两次探针。本裁决收尾新增检测/探针0次。已记录输入12,289,481 token、输出296,478 token；84失败缺使用量，不推定零计费。根与评审助手的会话/编排用量未单独导出，订阅美元费用和额度扣减未知，故不能把这些数当整个任务的完整成本。

有效验证比较每组47次：基线输入4,255,456、输出99,031，义务组输入4,289,739、输出114,434。输出增加约15.6%，推理token和累计调用延迟亦较高；延迟之和不是墙钟时间，原/补充跨时段服务状态也可能影响速度，不能据此推出严格等算力或因果速度差。

一次辅助源码复核被服务端安全过滤中断，未形成的结论未计入；该服务失败单独保留，并不变更检测成功数。后续数据聚合任务使用纯合成输入测试，原候选由独立源码证据补齐。聚合v1曾将defaultdict空项误计为“已二审候选数”，v2仅更正该元数据为177，真值与指标未变，原文件及errata均保留。

主要限制：Astra单模型、单次采样；回顾性非随机选样；公开代码记忆；评审相关性和不可见服务快照；条件性组件证明与生产部署暴露分离；修复目标负例有限；未知比例非零；提示长度/一般结构化效应未消融；没有执行攻击复现或形式化覆盖证明。按项目族描述，未将finding当iid样本进行显著性检验。

{link('逐次实际调用与去重成本账',R/'results/actual-attempt-cost-ledger.v1.json')}。

## 8. 对最终六问的回答与下一轮

1. **提高检出并降低修复误报了吗？**本轮没有观察到；两组主验证逐例相同，候选数差不能替代配对效果。
2. **跨项目有效还是集中个案？**已知目标无任何跨族增益；额外T报告的净增主要受DODO等少数族影响，且存在反向退化，不能称普遍提升。
3. **主要失败来自哪里？**可见输出支持策略恢复、具体资源/状态路径遗漏及证据资格不足并存；当前实验不足以分离模型能力、提示设计与任务信息限制的因果贡献。
4. **B2/B3/B6可操作吗？**在固定接口下能帮助说明与复核；仍有粒度/重构依赖，分类适用不等于检测提升或解耦证明。
5. **代价和未决问题？**更多输出/复核工作，27U与4个真实分歧，条件性来源资格、有限负例及评审成本缺口；原六小时未按时完成的事实保持不变。
6. **下一轮最值得验证的三项？**
   - 按用户偏好，以Luna为预注册主检测模型，比较同模型/同证据/同预算的基线与义务组；既有Astra只作参照。有预算再加通用结构化对照。当前结果不证明“Luna一定更能体现框架”。
   - 将授权规则及证据恢复单独测量；对两组对称提供允许的业务规范，或做source-only/明确规范的消融，以区分信息不足与推理结构不足。不得把GT答案经规范摘要泄漏给检测器。
   - 用通用“事实—授权范围—实际效果”绑定记录与报告一致性检查，检验B2/B6具体资源匹配及B7权益门槛；只在开发材料上迭代，再冻结新评估。已开放的验证材料仍是回顾性，重新切分不恢复盲测。

下一轮建议未执行，未更换当前模型或覆盖现有分类。

## 9. 交付和复算

证据导航、分层表、原始/展开计数、全部真假及分歧、实际成本账、两个父运行的完整记录均已可追溯。{link('独立最终合并审计',R/'evaluation/validation.final-assembly-audit.formal-models.v1.json')}验证242候选、102目标、177独立证明及组件映射；{link('父目录与受保护文件完整性审计',R/'evaluation/parent-integrity-audit.formal-models.v1.json')}覆盖734个补充载荷、2550个原检查点载荷及2690个受保护原文件，均未变。该审计不声称未索引远端网站或不可见后端状态被验证。

复算入口见 {link('REPRODUCE.md',R/'REPRODUCE.md')}。统计复算无需模型或网络，来源完整审计使用本地已获取归档；缺归档的新环境应按冻结provenance恢复，不跳过失败。输入正文和原输出完整保留，模型后端与服务快照的限制仍然存在。
'''
write(R/'REPORT.md',report)
write(R/'REPRODUCE.md',f'''# 离线复算与核验\n\n在仓库根目录执行：\n\n```sh\nUV_CACHE_DIR=/private/tmp/authorization-obligations-uv-cache uv run --offline --no-sync python {R.relative_to(ROOT)}/tools/verify_final_checkpoint_v1.py\n```\n\n该入口只读，不调用检测器、评审模型或网络。它验证输入/裁决/父记录哈希、逐请求及目标覆盖、独立复核门槛、未知/分歧、原finding/独立根因单位，并重算全部最终结果与成本账。当前环境包含原本获取的源码；源归档缺失的新环境会明确失败，不能把缺文件当通过。\n\n当前权威数据为 `validation.*.final.v2.json`；v1及errata原样保留。单独重算主公式可导入 `tools/aggregate_root_components_v1.py` 的 `evaluate(study,raw,candidate_rows,target_rows,on_conflict='raise')`，不会修改参数或裁决。其70项内存fixtures证明数据管道行为，不证明漏洞成立。\n\n`assemble_validation_v2.py`、`summarize_final_v1.py`、`build_navigation_v1.py`、`write_report_v1.py` 记录生成方法，采用exclusive-create防覆盖；已存在的结果请用只读核验入口，不直接覆盖重跑。\n\n两个父运行及 `PROGRESS-AT-STOP.md`、用户停止快照保持历史原样；Luna没有执行结果。\n''')
write(R/'protocol/review-process.v1.md','''# 评审与计分记录\n\n检测器为已记录的gpt-6-astra/medium；评审由当前Codex助手及命名子代理的静态源码检查完成，精确评审服务器模型快照和会话token未独立导出，不声称不同模型/人工评审。独立指评审者与原首审者不同的分析上下文，已明确源历史接触限制。\n\n首审使用arm/request脱敏副本，保留原finding和uncertainties，逐条记录具体权限规则、事实/调用帧、源码SHA与行、完整路径、业务前提、下游保护、回滚和反证。先保存首审再打开当前包映射/GT；项目名称、源码历史和措辞仍可能揭示比较组，不能称完全盲法。新增非GT T、争议及关键差异需独立复核；真值不由是否匹配GT决定。\n\n原首审T与为等待二审而暂存的U分开读取。实际分歧保持U；同源码/同命题的既有独立证明须逐candidate显式绑定，并校验完整受影响文件或相关函数/修饰器一致，不能将一个输入的结论笼统复制给另一个版本。171个非GT首审T均有独立证明链。23个原U与4个新分歧保留。\n\n按每请求内独立根因计数，复合finding列独立成员及见证；不按标签或后果加数、不跨检测组删除重复。原finding旁表持续可查。目标命中要求同一规则、根因和受影响行为；修复只对该具体目标为负例。所有裁决是条件性源码命题，不替代实际部署、编译或执行验证。\n''')
print(json.dumps({'report':str((R/'REPORT.md').relative_to(ROOT)),'report_bytes':(R/'REPORT.md').stat().st_size,'tables_bytes':(R/'RESULT-TABLES.md').stat().st_size},ensure_ascii=False))
