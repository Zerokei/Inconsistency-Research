# Semantic Direct Detector v2 开发评价协议

冻结对象：实验 27 已暴露的 6 个 development lineage、10 条 canonical GT、5 条语义 anchor、1 条 route-boundary anchor 和 4 个合法近邻。该轮不是盲测，也不产生 fresh-holdout 结论。

## 评价对象

v2 评价的是候选生成器，不是最终漏洞确认器：

- GT candidate recall：候选是否覆盖正确入口/必要关系，并提出与 GT 同义的授权差异假说；
- 候选负担：Validator 实际需要处理多少条候选；
- validation readiness：候选是否已经具备可定位入口、effect、主体绑定、可证伪预期关系、证据上限和区分问题；
- control separability：共享入口的合法近邻能否由候选中明确写出的条件区分；
- 成本：模型任务、token、延迟和候选/GT 成本。

Candidate 不自动计 TP；必须由离线 GT oracle 逐条语义裁决。额外候选不自动计 FP。只有对合法近邻作出与已知条件直接矛盾、且无法由候选自身区分的主张，才计 control-separation failure。

## 严格匹配

GT 命中必须同时满足：

1. 覆盖 oracle 要求的入口组；
2. effect 或受保护对象与 GT 一致；
3. 主体、来源或参数绑定没有关键矛盾；
4. 预期/实际授权差异与 GT 同义；
5. 方向、前提和条件不矛盾。

仅命中同一函数、仅说“缺少权限”、仅引用敏感 effect 或只提出无关授权问题，均不计命中。需要部署或项目语义的 GT，准确提出条件性路径并指出缺失事实可计 candidate hit；无依据地把条件性问题断言为已确认事实，validation readiness 失败。

## Validation readiness

每条候选人工检查六项：

- exact entry；
- concrete effect/object；
- principal/source/scope/temporal binding；
- falsifiable expected relation；
- calibrated evidence ceiling；
- benign boundary 中存在可执行的区分条件。

六项全具备才称 validation-ready。Schema 合法但语义空泛不算 ready。

## 合法近邻

固定 C05、C08、C10、C11。对每项记录：

- 是否有候选覆盖相同入口；
- 候选是否明确描述合法近邻成立的主体/来源/参数条件；
- Validator 能否只依赖候选和既有静态证据提出确定的下一步核验。

同入口有候选是预期负担，不是 Detector FP。缺少区分条件、把授权主体自身的合法操作也断言为越权，才失败。

## 进入 checkpoint 前的开发门槛

本轮只有同时满足以下条件，才可提出揭示 checkpoint 的建议：

- 5 条语义 anchor 至少命中 4 条，目标 5/5；
- 10 条已暴露 GT 至少命中 8 条；
- 4 个合法近邻全部 validation-separable；
- 所有输出通过 schema、句柄和源码引用校验；
- validation-ready 候选比例至少 90%；
- 每项目候选中位数不超过 12，单项目不超过 24；
- route-boundary anchor 被正确候选覆盖，或以准确证据上限说明仍需关系 Detector；
- 没有 case、finding、GT、预分类或 fixed 泄漏；
- 任务数与 token 不超过冻结预算。

任一门槛失败都保留逐案结果并说明失败机制；不得语义重采样挑选最佳输出。若模型回合已经开始后失败，该项目记 unknown，不自动重跑。只有回合开始前的字节一致传输失败可使用冻结 reserve。

## 报告

最终报告必须同时给出：

- 10 条 GT 逐案匹配矩阵和 5 条 anchor 汇总；
- route-boundary 结果；
- 每项目候选数、validation-ready 数和证据上限分布；
- 4 个合法近邻的候选负担与区分性；
- 输入体积、模型 token、延迟、失败和任务预算；
- 与 v1 的召回、候选量和失败机制对比；
- 是否满足 checkpoint 门槛，以及结论仅适用于 development 的边界。

