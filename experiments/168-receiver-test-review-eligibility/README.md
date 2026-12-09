# 实验 168 · 将测试证据的必要条件提前到送审前

165 已要求两位复核者都给出“读取原命题所涉字段”的断言，才可撤回既有确报。168 在发起请求前先检查同一条件是否有可能满足。若静态提取器没有识别到任何可引用的断言，就保留原确报；对于仍待证的上游义务，一律保留原三问。沿用 165 的测试片段、提示词、模型、输出上限和逐根因计分。Vader 和 Decent 是按先前开发观察选择的项目。[预登记、请求与保留字段](manifest.json) · [实现](trial.py)

| 冻结开发队列，10 个家族 GT | 有效初判 | 触发入口 | 有效二审回执 | 家族 TP | FP | Other_TP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 165 | 32/32 | 7 | 11/14 | 9 | 0 | 3 | 1 | 100% | 90% |
| 168 | 32/32 | 4 | 8/8 | 9 | 0 | 3 | 1 | 100% | 90% |

3 个入口共 4 项既有确报均无可用断言，整包免审。另一个入口有混合效果，其中没有被测试观察到的代币分类效果也免审。余下 2 个既有报警入口、2 个有待证义务的入口各全新提交两次。四项新请求中，三个与 165 的请求内容逐字相同，另一个收窄了询问的效果集合。7 个项目外对照均未触发这层规则。[送审清单](manifest.json) · [逐项回执判定](decisions.json)

两个 Vader 根因的三条效果均转人工待证。家族外真阳性 3 个独立列出。Decent M-02 仍为 FN，两份新回答均判“正常路由收费”与“直接服务未收取该费用”成立，但未确认“直接服务同样欠费”。开发集的零确报 FP 不代表待证工作量为零，也不能推断独立项目上的 Precision。沿用 149 默认管线，保存 168 为开发候选。[逐根因评分](results.json) · [项目外端到端结果](../167-receiver-project-source-verdict/README.md)

```sh
uv run --offline python experiments/168-receiver-test-review-eligibility/trial.py verify | diff - experiments/168-receiver-test-review-eligibility/decisions.json
uv run --offline python experiments/165-receiver-duty-scope/score.py experiments/168-receiver-test-review-eligibility | diff - experiments/168-receiver-test-review-eligibility/results.json
```
