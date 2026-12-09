# 实验 126 · 按接收端实际执行的 caller 检查分流

registry 235，沿用实验 120 的 167 份接收入口。默认从源码构建 **112 份首轮 Taint 任务**，全部 11 个已知开发 GT 均在首轮。相比 124 实际的 158 份少 46 份；相比仅凭 124 已识别的 39 个检查进行排序的 128 份，再少 16 份。规则独立于 121 的 storage 排序；若只看 121 排到前面的 64 份，当前首轮有 41 份。[全量评分](results.json)

| 分流 | 份数 | 条件 |
|---|---:|---|
| 首轮 | 112 | 104 份未取得受支持的入口身份证据；另 8 份虽然有检查，但发现可能从公开入口更改授权的写入路径。 |
| 第二批 | 36 | 有生效的 caller 检查，授权配置、角色范围或潜在写路径还需核对。可单独生成 Taint 任务。 |
| 暂缓 | 19 | 9 份沿用 124 已追溯配置写入的单地址检查。另有 10 份取得数值角色表的授权证据，可以排除普通非成员直接进入。 |

## 具体判据

在实际接收实现及可确定的内部检查中查找拒绝未授权调用者的语句。支持经只读前置 modifier、后接简单参数 modifier 的鉴权、单值数值角色表、确定派发的内部检查，以及固定 storage 槽上的特定 Yul caller 比较／回退形式。裸比较、tx.origin、caller 自己的余额和可用其他条件放行的分支都不足以单独降级。编译类型、继承分发或执行次序无法确认时，保留首轮。124 的源码鉴权解析仍作为基线复用。[静态分流实现](gate.cjs)

Centrifuge 的 InvestmentManager 是可核验的具体增量。构造器写入初始成员；grant 把角色位置写成 1，但 grant 自身执行同一个角色检查；撤权写入 0。代码按同一存储声明枚举读写，并检查继承代码和内部库是否可能绕开这些写点。只有构造器播种、授予权限要通过同表检查且没有未解释存储路径的受支持形式，才将这类入口放入暂缓。该结论只排除未获该角色者直接调用 B.g；合法成员是否可跨池操作、受信任调用合约是否正确鉴权应另行判断。[授予、撤权及 auth](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L102) · [构造时登记](../../datasets/test_cases/centrifuge-m4/buggy/InvestmentManager.sol#L358)

对于 PrizePool.closeDraw 这样的入口，检查 drawManager 的代码仍被记录，但公开首次设置地址构成需要确认的写入路径，因此留在首轮。对其他未知授权配置，第二批只表达顺序。所有分流依据均保存在检测输入之外。[首次设置](../../datasets/test_cases/pooltogether-draw-h2/buggy/RngRelayAuction.sol#L9668) · [逐项分流](routing.json)

## 样本、对照与适用范围

| 集合 | 份数 | 首轮 | 第二批 | 暂缓 |
|---|---:|---:|---:|---:|
| 11 个已知目标 | 11 | 11 | 0 | 0 |
| 实验 125 的 24 个随机入口 | 24 | 10 | 10 | 4 |
| 上述两组以外的入口 | 132 | 91 | 26 | 15 |
| 与两个开发集合均不共享源码包的入口（上行子集） | 14 | 14 | 0 | 0 |

24 个随机对照中的 19 个人工确认身份检查，124 识别 6 个，本版识别 14 个；其他 5 个对照均留首轮。新增规则开发参考过这组样本。仍未识别的 5 个身份检查分别涉及跨合约 DAO 查询与多来源、外部工厂名单、写状态的外层 modifier，以及两个入口的类型解析不足。新增的 10 个数值角色入口均属于同一 Centrifuge 源码包，结论不能按 10 个独立项目解读。剩余 132 份只计算工作量，没有普遍复核标签。未测家族 Precision 和留出 GT 召回。[人工对照](../125-receiver-control-sample/README.md)

## 构建与复算

新源码调用 build(projectId, sources) 时，只为首轮组包；传入第三个参数 {includeSecondary:true} 时另外返回 secondaryPackets。rebuild 命令在新目录下分别交付 review 和 secondary 两套原格式任务。任务 ID、来源范围和证据内容与 120 对应包做逐字节 SHA-256 核对。

```sh
node --test experiments/126-receiver-gate-triage/gate.test.cjs
node experiments/126-receiver-gate-triage/run.cjs | diff - experiments/126-receiver-gate-triage/routing.json
node experiments/126-receiver-gate-triage/evaluate.cjs | diff - experiments/126-receiver-gate-triage/results.json
node experiments/126-receiver-gate-triage/rebuild.cjs --packets-parent /tmp
uv run --offline python experiments/126-receiver-gate-triage/verify_requests.py /path/to/rebuilt-directory
```

实际从 25 个非空源码包独立重建 112 + 36 个任务，148 份均通过原 Taint 请求构造和字节核验，推理调用 0 次。[请求摘要](prepared.json)
