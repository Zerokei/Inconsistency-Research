# 实验 124 · 接收入口的调用者身份检查

在实验 120 的 167 个入口中识别出 39 个前置调用者身份检查。按接收合约自身源码，可将其中 9 个入口暂缓，158 个继续进入 TaskBuilder。11 个已知开发目标全部保留。按实验 121 的 storage 顺序先看 64 个入口时，新增条件只将首轮降到 63 个。本实验按 registry_version 235 计数，以一份接收入口任务为单位。

| 暂缓入口 | 数量 | 配置依据 |
|---|---:|---|
| Gro 的 Controller.addReferral、mintGToken 及 PnL.increaseGTokenLastAmount、decreaseGTokenLastAmount、emergencyPnL、recover | 6 | 分别核验 depositHandler 或 controller，设置它们要经过 owner。分析沿 owner 的写入追到构造器及受限的移交、放弃所有权路径。 |
| Vader v2 的 SynthFactory.createSynth、LPWrapper.createWrapper | 2 | 接收合约使用 owner 身份门，所有者的初始化和后续变更由源码约束。 |
| TraitForge 的 EntropyGenerator.getNextEntropy | 1 | 推进游标前校验 allowedCaller，后续更改该地址须经 owner。 |

## 规则

从 B.g 的实际实现进入，用类型化 AST 和声明引用识别前置 require/assert、失败时 revert 的 if、第一层 modifier 或确定派发的无参内部检查。标量条件须绑定 msg.sender 与配置地址。配置分析查看具体接收合约和基类的写点，顺着私有或内部写函数的所有已解析来路核对。构造期赋值、固定字段和受可信身份检查控制的写入可以提供依据。互相依赖的字段用迭代剔除所有带未受限写路径的依赖。暂缓项保存检查、字段声明和配置写入证据。[实现](gate.cjs) · [逐项依据](routing.json)

本轮暂缓限于「普通调用者直接进入这个 B.g」的授权问题，并假设按登记源码部署、初始配置可信。该判断不证明唯一授权者等于这条边上的 A、某个 A.f 是唯一合法入口，也不证明上游合约自身完备。由多成员角色集合拦截的入口继续审查操作与角色的适用范围。仅按 msg.sender 区分账本的入口沿用原队列。

在 167 个中，39 项观察到支持的检查，除了暂缓的 9 项，26 项的配置分析不完整，4 项的配置写入条件未证实。另有 108 项未匹配到本版支持的前置检查，20 项的接收端类型或跨文件解析不足。分析对未解析继承、可能隐藏写入的汇编／委托执行、存储引用与间接内部调用采取保留策略。同一字段的源码位置不能证明链上实际地址。

## 与人工对照的差别

12 条定向正常对照中有 8 条人工看到了显式调用者检查，本轮自动暂缓其中 3 条（N5、N6、N8）。PrizePool.closeDraw 是一个有意保留的例子。onlyDrawManager 会拦住外人，但当 drawManager 为空时，setDrawManager 允许首次设置。在没有部署配置证据时，单凭 modifier 无法证明普通调用者不能取得该身份。Timelock 的管理权移交和多工厂注册等入口也留在审查队列。其他候选未逐项裁决，9 份表示节省的任务数；Precision 和新增误报数尚未测量。[入口检查](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L9656) · [首次设置](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L9668) · [人工对照](../../misc/planning/cross-contract-call-pairs-r235.md) · [评分](results.json)

## 运行

新源码通过 build.cjs 的 build(projectId, sources) 运行实验 116 Detector、117 分流、120 地址关系筛选与本版接收端检查，再由原 TaskBuilder 仅为保留入口建包。普通调用者条件只决定分流，配置证据留在审计侧。全库重建命令覆盖实验 120 有保留入口的源码包，逐一核对完整分流决定、任务身份和中性任务字节。带 --packets-parent 时写入指定父目录下的新建目录，输出目录路径可供原 Taint 使用。

```sh
node --test experiments/124-receiver-caller-gate/gate.test.cjs
node experiments/124-receiver-caller-gate/run.cjs | diff - experiments/124-receiver-caller-gate/routing.json
node experiments/124-receiver-caller-gate/evaluate.cjs | diff - experiments/124-receiver-caller-gate/results.json
node experiments/124-receiver-caller-gate/rebuild.cjs --packets-parent /tmp
uv run --offline python experiments/124-receiver-caller-gate/verify_requests.py /path/to/rebuilt-packets
```

本轮实际从 25 个非空源码包重建了 158 份保留任务，逐份 SHA-256 与实验 120 相同，158 份均通过原 Taint 请求构造。推理调用数为 0。[请求摘要](prepared.json)
