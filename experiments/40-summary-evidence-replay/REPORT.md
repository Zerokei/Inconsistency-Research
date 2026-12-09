# 实验 40 · 冻结摘要能否改善同预算源码选择

在两个已讨论过的开发样本上作离线配对。先保存协议、生成四个包，再用 GT 复核。候选为实验 39 登记源码中按位置去重的状态声明（29、189），排除仅出现在补充编译上下文的声明。两组查询声明和全部直接读写函数；按源码位置去重，完整候选装不下则跳过。静态排序取读写函数中最好的实验 26 入口排名；并列时优先关联函数多者，再按位置键。辅助组仅将摘要全文准确提及变量名的候选前移，同组内保留静态顺序。模型解释、摘要中的函数名和 GT 均未进入证据包。辅助信号分别覆盖 19/29 和 36/189 个声明。这是名称提及实验，没有评价关系级选择。

每案每组上限 4096 个 o200k_base token（含位置头）。四包实际均为 4064。两个组各案分别选中 12 和 5 个状态声明。A.json、B.json 提供完整排序、每项增量成本及逐位置差分。

|案例|静态组|辅助组|对 GT 证据的影响|
|---|---|---|---|
|Curves H-04|curves 第 8，保留|第 8，保留|两组均有 setCurves、balanceOf、totalSupply、updateFeeCredit 和 addFees。增加 externalCurvesToSubject 声明，移除 _curvesTokenCounter 声明；关联函数均已通过其他候选入包，所以无函数变化。|
|PoolTogether Draw H-02|rngAuctionRelayer 第 53、rngAuction 第 56，均淘汰|分别第 33、第 35，仍淘汰|最终源码位置集合相同。保留 PrizePool.closeDraw，下游效果可见；均缺可信 relayer 声明和构造绑定、正常的 relay / encodeCalldata、接收端 rngComplete。|

PoolTogether 辅助组轮到两个符号时已用 4030，仅余 66 token，而增量分别为 267 和 213。摘要中将接收端与身份配置关联的完整论述，被二值提及信号压缩掉；本轮没有测更丰富的摘要表示。Curves 的 externalCurvesToSubject 从第 29 升至 19，35 token 的声明赶在同样大小的计数器声明之前入包。没有新增或挤掉目标证据，未运行下游检测。

摘要成本单列：Curves 21528 输入、2670 输出；PoolTogether 120646 输入、3144 输出；合计 147988。纯静态无摘要成本，本轮复用无新增推理。单一预算点和两个历史样本不能估计总体召回。复现用 node replay.cjs <含二进制 o200k_base.tiktoken 和 tikTokenizerWorker.js 的目录>。manifest.json 绑定输入与 tokenizer，protocol.json 记录规则。
