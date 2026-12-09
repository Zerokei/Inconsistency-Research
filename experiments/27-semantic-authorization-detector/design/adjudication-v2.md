# Semantic Direct v2 人工裁决约定

`tools/evaluate_decision_v2.py template` 在 6 个模型输出完成后生成 `evaluation/decision-v2-adjudication.json`。该文件只供 evaluator 使用，不进入任何模型请求。

## Finding 裁决

- `eligible_claim_ids` 只表示 claim 覆盖了 oracle 要求的入口组，是必要条件而非自动 TP；不得手改。
- `hit` 要求入口、effect/对象、主体绑定、预期/实际授权差异、方向与前提均与 GT 同义；`matched_claim_ids` 至少一项。
- `miss` 表示项目输出有效但没有满足严格匹配的候选；不得保留 matched claim。
- `unknown` 只用于项目模型输出缺失或无效；不能用它隐藏语义漏报。
- `calibrated_abstention` 仅适用于 route-boundary anchor，要求 Detector 准确指出其证据上限和需要关系 Detector 的原因。

## Claim 可验证性

每条 `candidate_violation` 必须逐项复核六个布尔条件：

1. exact entry；
2. concrete effect/object；
3. principal/source/scope/temporal binding；
4. falsifiable expected relation；
5. calibrated evidence ceiling；
6. executable distinguishing condition。

`validation_ready` 必须等于六项逻辑与；评价器会拒绝不一致或遗漏。

## 合法近邻

`overlapping_candidate_claim_ids` 由入口交集自动生成，不得手改。若候选自身写出了足以区分固定合法近邻的主体、来源、参数或状态条件，`separable=true`；否则为 false。同入口产生候选只增加 Validator 负担，本身不计 FP。

