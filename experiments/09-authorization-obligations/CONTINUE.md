# 实验09接续：验证未完成

更新：2026-10-23。有效运行：`runs/20261022T143552Z-paired-pilot/`。

完整目标在运行的 `protocol/goal-objective.md`。开始14:35:52 UTC，六小时截止20:35:52 UTC（2026-10-22）。模型16:48:30冻结，94次验证16:48:58启动、16:52:06全部终态。84次因订阅usage limit失败，成功10次；三个评审代理也报额度耗尽。根恢复工具时已为次日00:48 UTC，超过截止；随后仅保存既有证据、未知、只读核验和文档，没有新检测、调参或源码裁决。目标尚未完成，不能把时间届满视为成功。

## 有效状态

- 数据入口153条；主集45目标/43项目名称/40项目族，22真实配对、23仅buggy。开发12目标/10族，验证33目标/30族；副集2目标，排除11条。
- 清单 `evaluation/study-registry.draft.v3.json`（SHA 8b461b95bca0481727736eca3d0db62f00f211baf6b9a73c9673d90c2f2d1780）。实际绑定由 `protocol/dev-final-v1.freeze.json`、`protocol/val-final-v1.freeze.json` 冻结；draft命名不表示可以原地覆盖。
- 分族v2把NETM/Cryptbond合并开发、NOVO/SafeMoon合并验证；按原排序补入Rikkei。不存在相同input/hash跨划分；回顾性研究，不宣称从未接触材料。
- 最终输入builder v7，源角色sidecar v1；所有依赖/攻击辅助排除修订保留。Stader有明确legacy EVM上下文；MIMO大小写导入、DODO非目标闭包、Super缺Rust等限制见清单。没有编译/EVM复现。
- 最终prompt common-v1 + obligations-v1、模型gpt-6-astra/medium，无工具、独立上下文；0次集中提示词迭代。`protocol/final-model.freeze.v1.json` SHA 824203e966a7a27588bf6da6dae06d737de74582ecbd6dfa9fe7ad497dffbeb5。验证后不得调整本轮方案。
- 开发最终40calls（8次DC精确复用+32新增），其中主36calls、副4calls。主两组目标各10/12、修复误报各0/6、配对各4/6；unknown各2。主baseline30T1F4U，obligations31T1F5U；全81候选67T2F12U，Super9候选不入主precision。
- 有效开发合并和metrics为 `*.v2.json`。v1 merge未识别C二审的candidate_reviews键，保守多留8U；原记录保留，v2修解析但不改裁决，见assembly errata。最终审计 `evaluation/development-final.integrity-audit.final-v2.v3.json` 全通过。
- 旧Pool4calls因依赖遗漏仅探索；runtime probe1call不入效果。总保存139次尝试（55成功84失败），不含根/评审编排用量。
- 验证94calls：baseline7ok/40failed、obligations3ok/44failed。没有一个input两组都ok。19返回候选未裁决全U；102request×target全unknown。`results/validation-*.accounting.v1.json` 仅记账，不可把0 confirmed targets解读成实测0%召回。
- 当前报告 `REPORT.md`；逐族/来源/义务记账在 `results/source-family-obligation-accounting.v1.json`。
- `results/protected-files.closeout.v1.json`：2690原文件、105277034字节全部未变。用户分类、网站、冻结数据和历史成果绝不可改。

## 只读复核

仓库根运行，使用 `UV_CACHE_DIR=/private/tmp/authorization-obligations-uv-cache uv run --offline --no-sync python`。

```sh
UV_CACHE_DIR=/private/tmp/authorization-obligations-uv-cache uv run --offline --no-sync python experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot/evaluation/audit-development-final-v1.py --version v2
```

该脚本只读、不会调用模型。完整检查点可运行：

```sh
UV_CACHE_DIR=/private/tmp/authorization-obligations-uv-cache uv run --offline --no-sync python experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot/tools/verify_checkpoint_v1.py
```

它校验版本化载荷、2690原文件、来源清单和计分复算；通过只证明保存状态完整，不证明研究目标已完成。

`tools/closeout_partial_run_v1.py` 也是只读评估输入，但其报告使用exclusive-create，已运行的目标不能再覆盖；重验请新建输出版本或使用checkpoint verifier。开始时与前一版manifest/README/CONTINUE已复制到本运行reference/setup-*，不是新运行规范。

## 尚缺与后续边界

缺84个验证有效输出、全部验证目标/候选裁决与独立二审、跨项目验证结论。六小时研究窗口已结束，当前不自动开始新批次。后续若继续应作为明确的后续运行/补充尝试，保留本轮原始失败分母和时间边界，不能覆盖metadata、重抽不利成功输出或把补充成果写成本轮六小时内完成。保持冻结模型与输入可便于补充比较；改变配置则是新实验条件。

评审路由已在 `evaluation/validation-review-routing.v1.json` 按族+源码体量固定，未根据输出候选数重排。候选应先源码首审再开映射/GT；新增非GT T、争议和关键组间差异须二审，否则U。全部评审是助手静态源码复核，不能称人工或动态验证。

主计分一定过滤secondary的目标与其独立输入调用；MIMO副目标共享主输入，但不增加独立调用。修复只对已核验的原目标为负例；不把新问题自动算误报。未知、拒绝、额度失败不可变成TN。
