# 离线复算与核验

在仓库根目录执行：

```sh
UV_CACHE_DIR=/private/tmp/authorization-obligations-uv-cache uv run --offline --no-sync python experiments/09-authorization-obligations/runs/20261023T021245Z-adjudication-closeout/tools/verify_final_checkpoint_v1.py
```

该入口只读，不调用检测器、评审模型或网络。它验证输入/裁决/父记录哈希、逐请求及目标覆盖、独立复核门槛、未知/分歧、原finding/独立根因单位，并重算全部最终结果与成本账。当前环境包含原本获取的源码；源归档缺失的新环境会明确失败，不能把缺文件当通过。

当前权威数据为 `validation.*.final.v2.json`；v1及errata原样保留。单独重算主公式可导入 `tools/aggregate_root_components_v1.py` 的 `evaluate(study,raw,candidate_rows,target_rows,on_conflict='raise')`，不会修改参数或裁决。其70项内存fixtures证明数据管道行为，不证明漏洞成立。

`assemble_validation_v2.py`、`summarize_final_v1.py`、`build_navigation_v1.py`、`write_report_v1.py` 记录生成方法，采用exclusive-create防覆盖；已存在的结果请用只读核验入口，不直接覆盖重跑。

两个父运行及 `PROGRESS-AT-STOP.md`、用户停止快照保持历史原样；Luna没有执行结果。
