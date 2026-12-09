# Vader H-19 在实验 97 中的根因匹配

Registry 213 单独登记 `(vader-h14, H-19)`。Vault 应按会员与所选 synth 的存款关系判断领取资格。即使 synth 由协议正式登记，未在该会员名下存入过它，仍可能缺少这对会员与资产的初始计时记录。[GT 与原审计证据](../../misc/dataset-workbench/evaluation-reference-extensions/20261121-vader-h19-harvest-eligibility/applied.json)

复核对象为 registry 204 的冻结任务 `225c014ffb1e3efce017`，两版最终答复对参数 `p1` 均为 `confirmed`。匹配依据是答复是否解释了会员沿用总权重、改变所选 synth 后却按新的计时记录领取。仅列出读写变量或质疑 synth 的合约身份不足以匹配 H-19。

| 冻结最终答复 | H-19 根因 | 裁决依据 |
|---|---|---|
| [通用版](receipts/225c014ffb1e3efce017.json) | 未命中 | 提到领取记录按会员与 synth 分键，也提到权重更新，但结论落在合约是否获准自报底层资产。没有说明未在该资产存入过的会员如何沿用权重并取得新的领取窗口。 |
| [v28](../94-taint-prompt-calibration/v28/receipts/225c014ffb1e3efce017.json) | 命中核心机制，适用条件说窄 | 明确联系了总权重、按会员与 synth 分别记账的上次领取时间，以及更换 synth 获得新计时键的效果。它把例子限定在“未登记的 synth”，没有完整表述“已登记、会员从未存入”也成立，更没有逐字给出存款资格规则。 |

**家族归属。** 当前 Detector 的目标是外部合约身份或来源未经认证。固定同一个真实、已登记的 synth，改变会员在该 synth 上的存款历史，H-19 的领取资格就会改变。补上合约身份认证也无法修复该关系。因此 v28 的结果单列为家族外命中，两版均不增加本 Detector 的 TP 或召回分母。沿用[实验 97 家族目标集](vader-registry212-finding-rescore.md)，两版仍为 9/10。此裁决限于 H-19，对答复中“未登记合约影响储备”的其他主张不作真实性裁决。
