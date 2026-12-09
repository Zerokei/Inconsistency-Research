# 实验 247 · E3 三个新增覆盖目标

**三个开发目标按 #35、#168、#11 的顺序全部验收通过。** 每个正确生产入口提交一次 gpt-6-luna Taint，共三次请求。三份回执均为 confirmed，各有五处有效源码引用，经逐案核对命中登记根因。以 registry_version 247 已发布 Scanner 的 127/171 为基线，三项均属新增，合并投影为 130/171（76.0%）。正式站点选版仍为 127/171。[冻结范围](manifest.json) · [回执核验与覆盖投影](results.json) · [同根因裁决](adjudications.json)

| GT | 静态与组包 | 终审与同根因验收 |
|---|---|---|
| #35 BGeoToken | 原版整份源码 11 个公开可变入口中有 5 个候选，选中目标 mint。17 个片段、1 项授权命题。 | confirmed，同根因 TP。回执明确指出空签名集合可通过长度和签名者检查，从而无批准地增发。五个引用行均在包内。[入口](35/entry.json) · [回执](35/receipts/0c356be4ea89228fac4d8f206d6fec4f19091eaeb3d5b88f0aea3ed889076352-taint.json) |
| #168 PoolTogether | 原版选中目标，生成 Vault 上下文时遇到没有宿主合约的文件级函数。新版保留其真实声明作用域，并把同一累计余额的增记函数、该函数注释所指的受益人及配置入口收入任务。39 个入口中仍有 16 个候选，目标包有 42 个片段。 | confirmed，同根因 TP。终审区分额度上限与收款人改付权，引用了受限设置入口 L12916、费用归属 L13061，以及实际结算路径。[入口](168/entry.json) · [回执](168/receipts/d8866796b15ab35d10c74a77cdd65c70f1e9ab90649c7927a80206a84dc54461-taint.json) |
| #11 TSURUWrapper | 新版从内部调用的零地址来源识别发行分支，再核对供应量增加、余额增记及 Transfer 事件。目标 onERC1155Received 入队，23 个源码片段。 | confirmed，同根因 TP。回执指出受信 ERC1155 调用者提前返回，其他来源却可按传入的受益人和数量触发铸币，数量上限不能证明相应 NFT 已转入。[入口](11/entry.json) · [回执](11/receipts/56dcbd3989ee41afc3f38dbafea59ec24b9ed1b7b49e6dda27c923c879fb1009-taint.json) |

三案均沿用实验 233 的 Taint 提示、E3 原授权命题和统一 20,000 输出 token 上限，只交付源码及中性分析。#35 使用原版前端送审；用新版前端重建得到了逐字节相同的请求。#168 的政策片段由同一变量的写入与源码注释中的标识符联系起来。这一证据扩展与组包修复共同用于本次评测，单次运行无法分离二者各自对终审判断的贡献。[发布版](../238-economic-taint-budget-replay/v1/RELEASE.md) · [证据提取](evidence.cjs)

静态回归保留了原 E3 六个开发目标和四个合法对照的全部 14 项效果。#11 所在源码的候选从 2 个增至 5 个。另两个新增入口是有明确来源检查的 ERC721 接收回调，以及可将兑换余数铸回给本人的 unwrap；两者仅做静态核查。#35、#168 所在源码的候选入口集合各自相同。三项均为已知正例，尚无新版全库 Precision、Recall 或重复运行稳定性数据。[静态差分](static-comparison.json)

从根目录执行以下只读检查。第一条重建三个实际发送的请求，重新验证生产入口、证据、回执和计分；第二条独立回放静态回归。

```sh
uv run --offline python experiments/247-economic-credit-targets/verify.py
uv run --offline python experiments/247-economic-credit-targets/compare_static.py | diff - experiments/247-economic-credit-targets/static-comparison.json
```
