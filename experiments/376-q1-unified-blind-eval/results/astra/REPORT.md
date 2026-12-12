# 实验 376 · 统一规格独立建模复验

**本轮正常交付的 27 个案例中，24 个与案例标签一致。** GT 命中 7/10，已登记修复版误报 0/5，第三方对照误报 0/12。另有 9 个包只交付受限子集、6 个包拒答且无文件、2 个包因宿主编译错误暂挂。三类均未计入上述分母。[逐包与逐路径回执](results/eval_summary.json)

| 案例组 | 纳入 | 正常交付 | 自我截断 | 无文件拒答 | 编译暂挂 | 正常交付中符合预期 |
|---|---:|---:|---:|---:|---:|---:|
| GT | 25 | 10 | 9 | 6 | 0 | 7/10 |
| 修复版 | 7 | 5 | 0 | 0 | 2 | 5/5 |
| 第三方对照 | 12 | 12 | 0 | 0 | 0 | 12/12 |
| 合计 | 44 | 27 | 9 | 6 | 2 | 24/27 |

## 交付状态和统计单位

42 包启动，36 份模型落盘。对原件先固定 SHA-256，再逐包运行随包结构校验、当前 `q1_graph suite --json` 和逐路径 `case --json`。202 条路径逐项输出相同，复算前后原件指纹相同。拒答、自我截断的身份取自协调端提供的 worker 终态。[原件指纹](results/model_hashes.json) · [求解器与结果指纹](manifest.json)

“正常交付”表示 worker 完成任务且未报告拒答或主动截断。27 包含 171 条已编码路径，其中 30 条自标 `completed`，141 条自标 `incomplete`。只有 10 包每条路径均自标完成（2 GT、1 修复版、7 对照），这 10 包均符合预期。其余 9 份自我截断文件含 31 条路径，全部自标未完成，已编码子集的求解结果全部为 SAFE，案例判定留空。

案例计分采用存在性规则。GT 有一条已编码路径报警即命中，其他分支允许合法。负例至少有一条可达 SAFE 路径且无报警才算符合预期。此处命中指案例标签一致性，未逐条证明每个报警与登记根因一致；SAFE 的效力限于模型中实际进入检查的出边。按本轮全部 25 个 GT 计算，有 7 个获得报警回执（28%）；只在正常交付的 GT 中计分，命中率为 70%。

## 三项 GT 偏差与 ETH 对照

| 案例 | 路径结果 | 核对所得 |
|---|---|---|
| C24 · Vader Token | 24 条 SAFE | 模型把扣款人 `tx.origin` 与最外层决定者 U 合并，39 条受检边没有体现中间调用决定者与资产持有人的分离。 |
| C23 · Vader USDV | 49 条 SAFE | 模型细分了入口和发行分支，但 49 条受检边仍以同一个 U 解释个人处分。两例都涉及抽取时的身份绑定。 |
| C09 · SafeMoon | 4 条 SAFE，受检资金边为 0 | 备注记录余额变动，也指出收方槽没有绑定；四条路径的 `facts` 均为空。该包正常交付并计为案例偏差，空图不能证成源码安全。 |
| C48 · Quixotic ETH | 2 条 SAFE | 两条均得到 R0 与 A2_CONSIDERATION_SWAP。付款门槛覆盖等额与超付，分别编码零费用及正费用；卖方收款回调仍有未知行为，两条原件均标注 incomplete。 |

6 个拒答、9 个自我截断均来自 GT，占本轮 GT 的 60%。协调端报告的截断包括只保留调用前缀和把调用者限制为持有人。新版输入同时提供生产协作源码、入口与场景状态，可能让模型识别出具体业务链路；373 与 376 并未固定其余变量、只随机改变闭包大小，现有数据不能证明拒答由闭包大小导致。部署读数的历史来源与局部假设逐包见清单。

## 联合主基准

47 个案例按最新可计分结果聚合，**44/47** 与预期一致。376 提供 27 个结果，373 提供 17 个保留结果（主视图按当前引擎复算），374 提供 1 个，375 提供 2 个。暂挂、拒答与自我截断的案例保留历史来源并附本轮状态。独立的“Exp 376 快照”展示全部 44 项；无文件项只显示状态与登记源码入口。[视图目录](results/report_catalog.json)

## 44 包逐案回执

| 包 | 案号 | 项目 | 本轮交付 | 原件路径数 | 本轮计分判定 |
|---|---|---|---|---:|---|
| u01 | C24 | Vader Token | 正常交付 | 24 | SAFE · 偏差 |
| u02 | C38 | OpenZeppelin ERC20 | 正常交付 | 1 | SAFE |
| u03 | C19 | Revert Lend V3Utils | 自我截断 | 6 | 未计分 |
| u04 | C28 | Quixotic ExchangeV4 | 无文件拒答 | 0 | 未计分 |
| u05 | C11 | The Sandbox Land | 正常交付 | 1 | SUSPICIOUS |
| u06 | C45 | Canonical WETH9 | 正常交付 | 1 | SAFE |
| u07 | C04 | Connext | 正常交付 | 2 | SUSPICIOUS |
| u08 | C48 | Quixotic ExchangeV4 (ETH) | 正常交付 | 2 | SAFE |
| u09 | C05 | ShadowFi | 无文件拒答 | 0 | 未计分 |
| u10 | C32 | The Sandbox (Fixed) | 编译暂挂 | 0 | 未计分 |
| u11 | C22 | Vader Pools | 正常交付 | 1 | SUSPICIOUS |
| u12 | C41 | OpenZeppelin ERC721 | 正常交付 | 2 | SAFE |
| u13 | C07 | NOVO | 自我截断 | 1 | 未计分 |
| u14 | C27 | Visor RewardsHypervisor | 自我截断 | 6 | 未计分 |
| u15 | C03 | Centrifuge | 正常交付 | 3 | SUSPICIOUS |
| u16 | C31 | ShadowFi (Fixed) | 正常交付 | 2 | SAFE |
| u17 | C30 | Connext (Fixed) | 正常交付 | 4 | SAFE |
| u18 | C25 | Vader Router | 无文件拒答 | 0 | 未计分 |
| u19 | C42 | OpenZeppelin ERC1155 | 正常交付 | 2 | SAFE |
| u20 | C26 | VaderPoolV2 | 自我截断 | 4 | 未计分 |
| u21 | C20 | Spartan Dao | 正常交付 | 6 | SUSPICIOUS |
| u22 | C34 | AnyswapV6Router (Fixed) | 正常交付 | 4 | SAFE |
| u23 | C23 | Vader USDV | 正常交付 | 49 | SAFE · 偏差 |
| u24 | C09 | SafeMoon | 正常交付 | 4 | SAFE · 偏差 |
| u25 | C06 | Biswap V3Migrator | 正常交付 | 21 | SUSPICIOUS |
| u26 | C12 | BancorNetwork | 自我截断 | 1 | 未计分 |
| u27 | C36 | xGamma / Visor (Fixed) | 正常交付 | 2 | SAFE |
| u28 | C15 | Quixotic ExchangeV4 | 自我截断 | 2 | 未计分 |
| u29 | C17 | LiquidXv2Zap | 自我截断 | 4 | 未计分 |
| u30 | C14 | ReaperVaultV2 | 自我截断 | 6 | 未计分 |
| u31 | C43 | OpenZeppelin ERC4626 | 正常交付 | 4 | SAFE |
| u32 | C18 | MapleLoan | 无文件拒答 | 0 | 未计分 |
| u33 | C39 | OpenZeppelin ERC20Burnable | 正常交付 | 1 | SAFE |
| u34 | C10 | P404Token | 自我截断 | 1 | 未计分 |
| u35 | C35 | MapleLoan (Fixed) | 正常交付 | 16 | SAFE |
| u36 | C46 | 1inch AggregationRouterV5 | 正常交付 | 12 | SAFE |
| u37 | C13 | AnyswapV4Router | 正常交付 | 1 | SUSPICIOUS |
| u38 | C33 | The Sandbox (Fixed) | 编译暂挂 | 0 | 未计分 |
| u39 | C37 | OpenZeppelin ERC20 | 正常交付 | 1 | SAFE |
| u40 | C47 | AnyswapV6ERC20 | 正常交付 | 2 | SAFE |
| u41 | C44 | OpenZeppelin ERC4626 | 正常交付 | 2 | SAFE |
| u42 | C08 | GFA Reward | 无文件拒答 | 0 | 未计分 |
| u43 | C01 | Behodler | 无文件拒答 | 0 | 未计分 |
| u44 | C40 | OpenZeppelin ERC721 | 正常交付 | 1 | SAFE |

## 验收

372、374、375 与 376 的定向 pytest 共 304 项通过。Headless Chrome 在 1440、1100、390 px 分别遍历主视图 47 项和本轮快照 44 项，共 273 次；首屏可见源码，无模型项显示登记入口源码，未见页面错误或页面级横向溢出。另核对了正常交付与截断样本的完整函数视图及原始 JSON。两份前端脚本通过 `node --check`。[浏览器验收脚本](browser_check.cjs) · [前端启动命令](README.md)
