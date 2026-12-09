# 实验 165 · 区分正常业务收费与直接服务的收费义务

对每一条待证义务分别询问，正常服务是否欠特定权利人一项义务，直接服务是否也欠同一权利人相同义务，直接服务是否完成了受保护的业务效果却跳过该义务。三问都须指向生产证据，两份独立提交都三项肯定才晋升。已确认报警的降级沿用 164 的同字段断言条件。规则统一适用于所有已列出的待证义务。[预登记](manifest.json) · [问题及其适用范围](prompt.txt) · [裁决入口](compare.py)

| 同一开发集 | 家族 TP | FP | Other_TP | FN | 家族 Precision | 家族 Recall |
|---|---:|---:|---:|---:|---:|---:|
| 149 默认 | 9 | 3 | 3 | 1 | 75% | 90% |
| 165 | 9 | 0 | 3 | 1 | 100% | 90% |
| 165 相同回执去掉同字段条件 | 8 | 0 | 2 | 2 | 100% | 80% |

32 项均有历史有效初判。7 项触发双审，14 份新回执中 11 份有效，3 份因测试行引用不满足校验而回退。Vader 的 addLiquidity（两项效果、同一根因）和 sync（一个根因）从确报转到人工待证。三个家族外真阳性单列。7 个项目对照无确认报警，也未触发本次复核。项目和测试片段根据已知开发问题选择。[逐项状态](decisions.json) · [全量评分](results.json)

唯一家族 FN 是 Decent M-02。对于 Router 上的那条命题，两份分别回答三问的结果均为 yes、unknown、yes。证据支持 UTB 收费和直接路径缺少对应扣费，仍缺少证明直接服务也适用这项收费的独立依据。保留 GT 和 FN。164 新增的正常收费 FP 没有再次晋升。[正常测试的原始范围](../163-receiver-normal-tests/README.md) · [晋升规则用例](test_compare.py)

```sh
uv run --offline python experiments/165-receiver-duty-scope/trial165.py verify | diff - experiments/165-receiver-duty-scope/decisions.json
uv run --offline python experiments/165-receiver-duty-scope/score.py | diff - experiments/165-receiver-duty-scope/results.json
```
