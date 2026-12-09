# 当前 GT 清单移出 31 个首次初始化抢跑根因

registry_version 412 的清单修订 2 纳入 104 个案例、127 条 finding、123 个独立根因。父版有 154 个根因。本次移出其中 30 个依赖业务实例或待登记模板暴露首次初始化窗口的根因，以及 EtherCartel 的首次开市配置 #60。Vader 的 8 个根因各在 3 份案例中登记，合计移出 47 条 finding。每项的稳定 ID、入口及排除理由均可回查。[31 个根因和入口](manifest.json) · [当前清单](../../datasets/cohorts/overgrant-r412-v2.json) · [父版清单](../../datasets/cohorts/overgrant-r412.json)

## 范围边界

- EtherCartel 的 `seedMarket` 决定首次开市库存。外部调用者能否先行设置，取决于实例在合法开市前是否对外开放。该案按这一前提移出。原案另一条 V-1（#59）沿用父版的证据不足裁决。
- Unlock M-08（#131）也在移出范围。GT 同时接受普通实例初始化和待登记模板初始化两种匹配，两者共享首次初始化机会。原审计记录和两种匹配说明都保留在案例中。[Unlock GT](../../datasets/test_cases/unlock-m8/description/case.json)
- B1 保留 NGFSToken #30、PoolTogether #117、Stader #125、WalletLibrary #169 和 Behodler 的 `AC-INIT-CONFIG-CLOSE-01`。Behodler 的 `endConfiguration()` 决定配置期何时结束。若此时 DAO 已设为非零地址，关闭配置期后只有该 DAO 能调用 `setDAO`。[Behodler GT](../../datasets/test_cases/behodler-h1/description/case.json)

## 离线计分

按实验 301 的逐根因裁决重新计分。各工具在保留的 123 个根因上计算 TP 和 FN。Holograph M-01、Malt M-05、Unlock M-08 和 EtherCartel 在新版中已无纳入项，原先只归属这四案的独立误报也移出计分。21 个混合案例按其中纳入的 finding 继续计分。Scanner 论文选版在新分母上命中 94/123，ACTaint 命中 54/123。实验 303 的 Scanner 0.3.7 完整项目复测使用当时的 154 个根因。[本次逐项成绩](results.json) · [论文选版父版裁决](../301-overgrant-evaluation-r412/results.json) · [0.3.7 冻结复测](../303-scanner-037-full-rescan/REPORT.md)

在仓库根目录运行 `uv run --offline python experiments/305-initialization-scope-review/rescore.py` 可只读核验输入指纹、根因与 finding 归属、误报分组和成绩。加 `--sources` 可导出所选案例的源码路径及 SHA-256，加 `--write` 可重建本版清单和成绩。模型调用为 0 次。[冻结输入与预算](manifest.json)
