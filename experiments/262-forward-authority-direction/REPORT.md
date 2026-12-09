# 实验 262 · C1 终审的授权方向与调用归属

针对[实验 259](../259-public-forwarding-authority/REPORT.md)的两种归因错误，修改终审输出及其验收规则。固定 259 r2 静态层和历史中性源码包，验证同入口两种额度能否分开、旧目标是否保留，以及跨分支和跨入口误报是否消失。[C1 定义](../../misc/planning/detector-families.md#c1-public-forwarding)

## 授权方向如何决定

实验 259 允许模型直接填写 `holder_allowance`，引用检查只验证行号存在。这允许正文写代理支出、标签却写持有人委托。262 让模型逐项返回授予者、获准者、被处分资产的原持有人、发生位置和授权边界。程序据此计算方向。单纯读取额度只能支持角色顺序，有余额、有效额度或真实部署均需另列依据。普通 CALL 的路径代号来自 259 r2 保留的结构路径，每项须引用所选终点及支持该效果的源码。[结构化终审与判定](review.py) · [路径及读操作的绑定](anchors.cjs)

同一入口中先发生的批准可能与有效的 C1 同时存在。程序用编译器声明核对直接的标准批准或内部库构造的批准指令，沿内部调用的实参核对获准者与末帧接收者是否来自同一入口参数，再用 AST 语句次序核对批准位置。在能够唯一绑定的前置授予处，原持有人与授予者均归为 B，获准者归为下游。未解析、跨上下文或存在实参改写的情况保留原有证据限制。该事实描述代码请求的授权，不证明历史链上已成功授予。原回执、模型原字段及校正依据可以分别核对。[编译器证据](grants.cjs) · [最终归因入口](finalize.py) · [逐字段校正](final.json)

## 配对回放

采用实验 108 的 registry_version 217 源码与中性证据包，复用 259 r2 的静态选择。选取原来全部 5 个目标，加上 259 将固定转账归错分支、将其他入口的仓位操作归错入口的两项，以及角色、队列均受限制的时间锁对照。8 项均为已见开发案例。两轮都用 `gpt-6-luna` / `high` 和共用 20,000 输出上限，各派发 8 次。第一轮检查逐效果记录；第二轮保持相同材料，要求分别回答进入入口前已有的受托权限、B 自己管理的权益、本次新授的权限。[首轮清单](manifest.json) · [分项复测清单](r2/manifest.json)

| 版本 | 完整回执 | 5 个预设目标中命中的根因 | #23 Chainge | #24 独立前置额度 |
|---|---:|---|---|---|
| 108 冻结基线 | 8/8 | #18、#36、#101、#173 | 漏报 | 在同入口确认 |
| 259 r2 冻结基线 | 8/8 | #36 | 漏报 | 正文指向 #24，字段误填持有人额度 |
| 262 首轮 | 7/8 | 0/5 | 待核 | 正确指出方向，模型将过宽与否留为未知 |
| 262 分项复测，加源码方向校正 | 8/8 | #18、#173 | 待核 | 归为代理向下游授予的独立发现，两条记录按同一位置计一次 |

分项复测的 8 个入口中，2 个 confirmed、2 个 refuted、4 个 unresolved。按指定根因与人工复核，2 TP、1 Other_TP、0 FP、3 FN，另有 1 个报警根因待裁。已裁决家族 Precision 为 2/2，Recall 为 2/5。待裁项涉及 Yield 的 Router 自有 LP 权益，与已确认的 LP 持有人委托分开。首轮 Revert Lend 的 permit 入口因输出截断无裁决，分项复测为待核。先前的两个分支或入口错配均没有再次确认；这两项仍属待核。Vader 时间锁在两轮中都判为受限。[首轮计分](scores.json) · [分项原始计分](r2/scores.json) · [源码校正后计分](final-scores.json)

- #23 的分项答复识别了提交者本次自付和代理授给外部目标的额度，后一项还指出授予范围超出本次用量。它未给出第三方持有人已有授权在该 CALL 上被使用的判断。程序可以核实 #24 的方向，不能从一个前置批准推出 #23。[逐项裁决](final-adjudications.json)
- #173 的答复正确区分 LP 持有人与获准的 Router，并列明额度和余额条件。#18 的两条静态路径均指向同一金库根因，只计一次。#101 仍待核。#36 的回执识别了历史管理操作，却把重建局部视图中的一个 selector 当作限制可选函数的依据，错判为 refuted。[回执与人工裁决](r2/adjudications.json)

## 单独补充接口声明

为区分“匿名证据包缺少接口声明”和“终审未建立授权关系”，又选取 #23、固定目标的 #18，以及时间锁合法对照。保持分项提示、模型及输出判据相同，只补充编译器在路径中解析到的接口声明。#23 从同一份登记源码补入 13 行 IERC20 声明，#18 补入 6 行。时间锁包逐字节相同，复用原回执。实际新增 2 次终审，全实验共派发 18 次。[新增行与请求哈希](interface-evidence/manifest.json)

补证后 #23 仍为 unresolved。回执区分了提交者本笔自付的额度与代理向目标的前置批准，但没有建立所选调用与第三方持有人既有委托的关系。#18 从 confirmed 转为 unresolved，时间锁仍为 refuted。三项属于已见对照，每个不同输入只有一次回执，无法将变化唯一归因于接口声明。授权方向校正可以采用；本轮结果不支持用新终审替换 108。[接口对照结果](interface-evidence/results.json)

## 离线核验

在仓库根目录执行以下命令。它们核对源码、请求指纹、已保存回执及逐效果计分。16 个回归检查覆盖相反方向在同入口共存、实际使用、错用读数、错引调用点、前置授予、样本外引用、合法操作以及源证据不足时保留待核。

```sh
uv run --offline pytest -q experiments/262-forward-authority-direction
uv run --offline python experiments/262-forward-authority-direction/run.py verify
uv run --offline python experiments/262-forward-authority-direction/r2/replay.py verify
uv run --offline python experiments/262-forward-authority-direction/score.py verify
uv run --offline python experiments/262-forward-authority-direction/score.py verify --revision r2
uv run --offline python experiments/262-forward-authority-direction/score.py verify --revision final
uv run --offline python experiments/262-forward-authority-direction/interface-evidence/retest.py verify
```
