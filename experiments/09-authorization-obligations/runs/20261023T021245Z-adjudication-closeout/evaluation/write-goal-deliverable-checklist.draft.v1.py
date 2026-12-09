"""Requirements/evidence inventory only. Does not adjudicate or call a model."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

B=Path('experiments/09-authorization-obligations/runs')
OLD=B/'20261022T143552Z-paired-pilot'
SUP=B/'20261023T005540Z-validation-supplement'
CLOSE=B/'20261023T021245Z-adjudication-closeout'

def E(path,meaning):
    p=Path(path);assert p.is_file(),p
    return {'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'supports':meaning}

e={
 'goal':E(OLD/'protocol/goal-objective.md','Original eight sections and six acceptance questions; historical six-hour objective.'),
 'scope':E(CLOSE/'protocol/resumption-and-scope.v1.json','Authorized adjudication/reporting-only closeout; original and supplement immutable; Astra inherited; Luna future hypothesis.'),
 'original_failure':E(OLD/'results/validation-closeout.v1.json','Original 94 attempts:10 success/84 quota failure, no input completed both arms; incomplete historical outcome retained.'),
 'original_audit':E(OLD/'results/goal-requirements-audit.v1.json','Original historical goal not achieved; cannot replace this with supplemental completion.'),
 'registry':E(OLD/'evaluation/study-registry.draft.v3.json','Case/pair/source qualification inventory; actual request bindings superseded by frozen stages, despite draft filename.'),
 'selection':E(OLD/'evaluation/study-registry.selection.draft.v3.json','Evidence/resource-driven selected and excluded scope, not a census of all database cases.'),
 'families':E(OLD/'protocol/family-split.v2.json','Pre-validation lineage correction and family grouping; development exposure prevailed for related sources.'),
 'dev_freeze':E(OLD/'protocol/dev-final-v1.freeze.json','Frozen final development requests, input identities and reuse.'),
 'val_freeze':E(OLD/'protocol/val-final-v1.freeze.json','Frozen validation request/target/source identities.'),
 'model':E(OLD/'protocol/final-model.freeze.v1.json','Astra/medium, tools disabled, common-v1+obligations-v1, one call per input/arm, 0 prompt/model iterations and no post-validation tuning.'),
 'roles':E(OLD/'protocol/source-roles.v1.json','Independent source-role sidecar for production/dependency/test-support boundary.'),
 'input_ledger':E(OLD/'protocol/input-revision-ledger.v1.md','Pre-inference source/dependency/test-helper input construction revisions.'),
 'scoring':E(OLD/'protocol/scoring-v1.md','Target equality, repaired-target negative unit, T/F/U, within-request independent roots, coverage and no GT-absence FP.'),
 'dev_decision':E(OLD/'evaluation/development-decision.v1.md','Development main/subset separation, opposing local differences, retain v1 with zero concentrated iteration.'),
 'dev_metrics':E(OLD/'results/development-primary.metrics.v2.json','Main development target/pair/candidate results; exploratory or secondary records are not primary validation.'),
 'supp_auth':E(SUP/'protocol/user-authorization.v1.json','Explicit separately authorized supplement after original deadline.'),
 'supp_plan':E(SUP/'protocol/supplement-plan.v1.json','84 failed slots each get exactly one new attempt;10 original successes copied verbatim;no successful-slot rerun.'),
 'supp_freeze':E(SUP/'protocol/study.freeze.v1.json','Effective94-slot immutable study and inherited frozen controls.'),
 'supp_stop':E(SUP/'evaluation/user-stop.checkpoint.v1.json','User stop preserves partial adjudication at that time; not rewritten by resumed closeout.'),
 'inheritance':E(CLOSE/'evaluation/parent-inheritance-audit.formal-models.v1.json','Inherited request/config/output identity audit;10 precise reuses+84 new successes and no detected cross-split exact identity.'),
 'protected':E(CLOSE/'evaluation/parent-integrity-audit.formal-models.v1.json','Read-only bytes audit of5,974 unique indexed prior paths and2690 protected database/dataset/history entries; exact scope/limits stated.'),
 'assembly':E(CLOSE/'evaluation/validation.assembly-audit.v2.json','All request/candidate/target identities covered;177 independent second records;no new non-GT first-T lacks review;four real disagreements preserved U.'),
 'targets':E(CLOSE/'evaluation/validation.target-decisions.final.v2.json','Final per-request/target reports/nulls and evidence; contains secondary as well as primary mappings.'),
 'candidates':E(CLOSE/'evaluation/validation.candidate-decisions.final.v2.json','Final242 original finding decisions with roots, evidence, second reviews and unknowns.'),
 'components':E(CLOSE/'evaluation/root-component-decomposition.final.v2.json','Explicit compound-root members and provenance; retains original finding side table rather than silently changing units.'),
 'metrics':E(CLOSE/'results/validation.metrics.final.v2.json','Current authoritative quantitative validation results, including component and original-finding denominators and effective-result usage.'),
 'obligations':E(OLD/'evaluation/target-obligations.v1.json','Pre-validation retrospective explanatory mapping, not independent label GT or a completeness proof;25/45 primary cuts have alternatives.'),
 'yaxis':E(CLOSE/'evaluation/reviews/input-qualification.yaxis.local-target.v1.json','Known fixed-only static obstacles outside the local target import closure;no actual compiler result.'),
 'assembly_errata':E(CLOSE/'evaluation/assembly-errata.v2.json','Preserved versioned correction history; v2 supersedes v1 without overwriting earlier records.'),
}

sections=[
 {'section':1,'title':'工作位置与不可突破的边界','status':'evidence_ready_final_snapshot_pending',
  'requirements_checked':['独立研究目录、原分类/网站/数据集/历史只读','Python uv run与可追踪记录','接续遵循原目标及后续授权'],
  'evidence_keys':['scope','protected','supp_stop'],
  'satisfied':'独立收尾目录和已检查父材料的完整性有明确字节审计；原停止状态未覆盖。',
  'remaining':['Root报告/manifest/CONTINUE及最终closeout自身文件清单尚需终验；现有manifest仍为adjudication_in_progress。','完整性审计仅证明其列明索引范围；不要声称所有未索引下载归档、网站远端或不可观察后端状态均已证明不变。']},
 {'section':2,'title':'从数据库建立真实版本配对','status':'qualified_inventory_ready_with_irreducible_gaps',
  'requirements_checked':['稳定case→family→同一目标→真实buggy/fix→来源及哈希','修复建议/源码不足/仅buggy/待核验分开','补丁存在不自动构成negative'],
  'evidence_keys':['registry','selection','val_freeze','targets','yaxis'],
  'satisfied':'现有配对资格和冻结目标足以逐目标评估；修复只作为已核验同根因的负例。主集含45目标/40族，验证33目标/30族、16pair与17buggy-only，不能把全部项目写成已配对。',
  'remaining':['最终交付需要将来源清单、真实revision、输入hash、依赖/环境、限制与最终结果连成一个可导航索引，而不只给聚合数字。','源码闭包/可达性、部署对应性和策略争议仍有明确unknown；不重新judge或删除这些计划项。','没有进行整体编译、EVM动态复现或所有部署字节码对应验证；报告必须区分source-level有效与生产可利用性。']},
 {'section':3,'title':'扩大覆盖并冻结划分','status':'sampling_evidence_ready_stratified_reporting_pending',
  'requirements_checked':['初始40独立项目规模按实际可核验材料调整','项目族约25/75划分，同源/分叉/buggy-fix同侧','报告项目、family、目标、唯一代码版本、有效pair单位'],
  'evidence_keys':['registry','selection','families','dev_freeze','val_freeze','inheritance'],
  'satisfied':'主集40族，开发10族/验证30族；现有审计显示冻结family/input/body精确标识无跨侧交叉。研究是已接触历史材料的回顾性验证。',
  'remaining':['Root须给精确单位表：项目名称数、canonical family数、目标数、hash去重唯一源码输入/版本数、真实pair及独立pair-family数。不可用45+22等目标加法冒充唯一代码版本。','给出候选153条到入选、secondary、excluded的流转及证据/体量缺口；不能称全面数据库普查或随机代表性样本。','按来源、family、义务/问题性质分组，并披露每层分母与unknown；同族多finding不是独立跨项目证据。']},
 {'section':4,'title':'检测任务与答案隔离','status':'frozen_comparison_ready_limited_observability',
  'requirements_checked':['两组同模型、相同源码、可比预算与统一schema','buggy/fix独立上下文，不见diff/GT/标签/对方版本','相同输入哈希精确复用不增加样本或实际调用'],
  'evidence_keys':['model','roles','input_ledger','supp_plan','supp_freeze','inheritance'],
  'satisfied':'两组均Astra/medium、相同冻结source/body、无工具、一次input×arm；后续补充仅84失败槽再尝试，10成功结果精确复用。',
  'remaining':['报告需描述中性化输入规则、上下文、schema/CLI版本、seed不支持、并行度、timeout、retry=0和artifact hashes。','隔离审计验证可观察请求/日志/哈希，不能证明模型不可观察内部或既有训练记忆。','当前没有Luna或跨模型条件、框架消融/重复随机种子；不能推出模型规模交互、Luna上有效或义务框架通用因果增益。']},
 {'section':5,'title':'开发迭代与冻结验证','status':'procedural_evidence_ready_report_separation_needed',
  'requirements_checked':['先开发，集中迭代最多一次而非强制一次','验证前冻结、验证开放后不改提示词/模型/输入/评分','开发与验证分开，主结论用冻结验证'],
  'evidence_keys':['dev_decision','dev_metrics','model','val_freeze','supp_freeze','assembly_errata'],
  'satisfied':'保留v1、集中提示词/模型迭代0次，有开发依据；来源资格修订在验证前进行。收尾评分解析/复合根因展开有单独版本与原finding侧表。',
  'remaining':['Root应将开发、旧Pool探索、runtime probes、副集Superposition及验证明确分表；主validation不得混入开发收益。','说明事后评审/解析修正是评估收尾，不伪称预先冻结的新实验规则；保留四个真实二审分歧。','同一源码的证明复用不等于新的盲评；首审arm-redacted和二审已知上下文必须如实披露。']},
 {'section':6,'title':'配对裁决与误报评估','status':'authoritative_metrics_ready_remaining_reporting_tasks',
  'requirements_checked':['同一目标buggy/fix四格，unknown分开','全部候选T/F/U与同request独立根因单位','GT不完整不自动FP，新非GT/争议/关键差异独立二审','已知目标召回、修复目标误报、pair成功、coverage、precision界及逐族差异'],
  'evidence_keys':['scoring','assembly','targets','candidates','components','metrics'],
  'satisfied':'242原finding最终215T/27U；250展开根因观察为223T/27U。177独立二审记录，新增非GT初审T均有复核。主验证两组逐目标完全相同：24/33检出、5漏报、4unknown；fix目标误报0/16；pair成功10/16、14/16可裁决。',
  'remaining':['最终表应同时给原finding与根因展开口径；250不是跨arm/跨version的250个独立漏洞，7个compound原finding被明确展开。','Root需输出按family/source/问题性质的结果与关键漏报/unknown原因、候选观察集中度和新增/丢失差异；不能仅比较候选T数量。','0/16是已修复目标的false-alarm比例，不能叫全项目FPR或100%安全；precision T/(T+F)=100%必须和27U及界同时出现。','若使用统计推断，应处理项目族相关；单次运行/非随机样本无法证明等效或不存在收益，零已见差异也不是equivalence test。']},
 {'section':7,'title':'六小时时间安排','status':'historical_time_goal_not_met_separate_authorizations_documented',
  'requirements_checked':['原窗口六小时上限与不足如实记录','补充与收尾不覆盖原失败、停止和时间','实际调用/成功/失败/复用/耗时/成本分开'],
  'evidence_keys':['original_failure','original_audit','supp_auth','supp_plan','supp_stop','scope','metrics'],
  'satisfied':'原始94验证尝试仅10成功/84quota失败、无输入双组完成；六小时内未完成验证结论。补充运行独立授权，84新成功+10复用形成94有效槽；再次接续只裁决既有输出。',
  'remaining':['不能回写“六小时达成”；报告应分别列原6h、独立supplement推理、用户stop和授权closeout的实际时刻/完成内容。','Root仍需实际attempt去重成本ledger：原失败、补充新调用、精确reuse、开发/探索/probe各层分开；effective94 usage不可再加历史10成功。','调用latency之和不是并行墙钟；订阅美元金额和root/评审编排用量未完整可观测，应明确unknown而非按公开API单价估算。']},
 {'section':8,'title':'最终交付与验收','status':'report_package_under_construction_at_draft_time',
  'requirements_checked':['可追溯配对清单、分族/范围、输入/提示词/配置、原始输出/评审','冻结验证结论、失败局限、原分类未改核验和可接续文档','明确回答六个问题'],
  'evidence_keys':['registry','val_freeze','model','supp_freeze','targets','candidates','components','metrics','protected'],
  'satisfied':'核心证据、权威final.v2与父材料完整性审计已有，足以撰写有限范围科学结论。',
  'remaining':['本draft时未见CLOSE终版REPORT、分层结果/成本ledger、统一离线验证入口及最终自身checkpoint；root正生成，应在终验时按新路径/哈希补齐。','CLOSE manifest/README/CONTINUE应指向final.v2与生成/验证命令，保留v1及errata；不要修改OLD/SUP历史文档来冒充当时已完成。','最后核对所有引用存在、正文数字和JSON一致、主副集与时间层分离，并用新closeout清单冻结自身产物。']},
]

questions=[
 {'question':1,'text':'义务模型是否提高buggy检出并减少fix已修复目标误报？','answer_supported_now':'在该冻结Astra验证样本中未观察到提升或下降。两组33目标逐项结果完全相同，24检出/5漏报/4U；16修复目标均0误报；10/16配对成功。','evidence_keys':['metrics','targets'],'still_needed':['最终主结果表和unknown分母说明。'],'must_not_claim':['通用无效、统计等效、普遍减少误报或全项目低FPR。']},
 {'question':2,'text':'效果是否跨项目，还是集中于少数案例？','answer_supported_now':'主目标比较没有任何项目级增益或损失。候选根因观察义务115T/13U、基线108T/14U只是样本内已审报告量；需按family/input和版本聚集解释，不等于7个新独立漏洞。','evidence_keys':['metrics','components'],'still_needed':['family/source/问题性质分组表、非GT新增观察集中度与可比归并说明。'],'must_not_claim':['仅因更多T观察就证明跨项目检出收益。']},
 {'question':3,'text':'主要失败来自版本证据、规则恢复、路径理解还是模型定义？','answer_supported_now':'已有5个共同miss和4个共同unknown及具体评审材料，可做描述性归因；当前aggregate本身不能决定各机制的因果份额。四个unknown为Axelar、BOMBBA、LiquidX、Olas，须沿用现有目标决策理由而不是重新推断。','evidence_keys':['targets','candidates','assembly'],'still_needed':['按已有裁决整理失败/unknown原因矩阵，明确来源不足/策略未闭合与真实漏报区别。'],'must_not_claim':['没有消融或独立验证却把失败归因于B1–B7定义本身，或重新把unknown记miss/TN。']},
 {'question':4,'text':'B2/B3/B6边界是否可操作？','answer_supported_now':'可以报告已冻结回溯标注和具体source-review切分经验；25/45主目标存在接口切分替代，说明边界依赖选定checkpoint。没有独立标注一致性测量或形式化完备性证明。','evidence_keys':['obligations','model','assembly'],'still_needed':['用已保存案例说明事实真伪、真事实下策略选择、有效证据传递损坏的不同；同时列歧义、B7范围约束。'],'must_not_claim':['标签互斥、覆盖全部AC问题、形式化验证已完成、独立盲标一致性已验证。']},
 {'question':5,'text':'代价、退化和未解决问题是什么？','answer_supported_now':'有token/latency元数据、27未决根因观察和4个目标级unknown；义务组有效validation输出更多、latency总和更大，不能忽略评审负担。四个实际首/二审分歧已保留U。','evidence_keys':['metrics','assembly','original_failure','scope'],'still_needed':['实际去重调用与token成本ledger、并行墙钟说明、审查方法/局限汇总；美元成本和评审编排用量不可观测则记unknown。'],'must_not_claim':['总latency之和是墙钟、订阅有已知美元单价、源代码T等于真实可利用新漏洞。']},
 {'question':6,'text':'下一轮最值得验证的1–3项修改是什么？','answer_supported_now':'可作为事后假设提出：结构化策略证据与Required(q)门槛；明确B2/B3/B6检查点及反证字段；在用户偏好的Luna上做同模型两组对照并用Astra形成预注册模型×框架交互比较。','evidence_keys':['dev_decision','scope','obligations','assembly'],'still_needed':['从现有失败/歧义选择最多3项，预先定义可证伪预期和评价分母，另开后续实验后再执行。'],'must_not_claim':['当前Astra结果已验证Luna贡献、跨模型增益或完整形式化覆盖。']},
]

data={
 'schema_version':'goal-deliverable-checklist.draft.v1','created_at':datetime.now(timezone.utc).isoformat(),
 'reviewer':'assistant/taxonomy_review','method':'Read-only requirements/gap audit of already authoritative metadata, protocols and reviews; no candidate/source re-judgement, model/network call, parent mutation or pipeline rerun.',
 'snapshot_status':'Draft before root finishes final report/stratified tables/cost/reproduction package. Missing final artifacts here are time-bounded publication tasks, not claims that underlying evidence is absent.',
 'authoritative_metric_version':'validation.metrics.final.v2.json',
 'requirements_sections':sections,'final_questions':questions,'evidence_inventory':e,
 'priority_closeout_gaps':[
  {'priority':'required_before_final_claim','item':'Write bounded scientific REPORT separating original6h failure, separately authorized effective supplement and inference-free adjudication closeout.'},
  {'priority':'required_before_final_claim','item':'Publish exact unit/family/source/problem tables and all planned unknowns; preserve original-finding/component sensitivity and secondary exclusion.'},
  {'priority':'required_before_final_claim','item':'Publish actual deduplicated call/token ledger and elapsed-time semantics; no invented dollar figure and no double-count of copied successes.'},
  {'priority':'required_before_final_claim','item':'Add offline no-model replay/audit entrypoint, final versioned manifest/CONTINUE/index and closeout self-checkpoint.'},
  {'priority':'irreducible_current_design_limit','item':'Astra-only single-run retrospective selected database; no Luna/other-model results, no model×framework interaction, no stochastic repeatability or random representative inference.'},
  {'priority':'irreducible_current_design_limit','item':'Assistant source review and finite GT do not establish dynamic exploitability, clean projects, complete authorization taxonomy or a formal coverage theorem.'}],
 'protected_parent_policy':'Every prior OLD and supplement artifact remains immutable. This draft and its generator are new CLOSE-only records.'}
p=CLOSE/'evaluation/goal-deliverable-checklist.draft.v1.json'
with p.open('x') as f:json.dump(data,f,ensure_ascii=False,indent=2);f.write('\n')
print(p,hashlib.sha256(p.read_bytes()).hexdigest())
